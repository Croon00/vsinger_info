"""Analyze a YouTube URL or an exported batch and save review candidates locally."""

import argparse
import json
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from threading import Event
from time import perf_counter
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from analyze import AUDIO_EXTENSIONS, EMBEDDING, HEAD, VIDEO_ID, read_batch


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WORK = ROOT / "db-migration/reports/original-audio-2026-12-07"
CHUNK_SIZE = 16


def youtube_id(url):
    parsed = urlsplit(url)
    host = parsed.hostname
    if parsed.scheme != "https" or parsed.username or parsed.password:
        raise ValueError("HTTPS YouTube URL을 사용하세요.")
    path = parsed.path.strip("/").split("/")
    if host == "youtu.be" and len(path) == 1:
        video_id = path[0]
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}:
        if path == ["watch"]:
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        elif len(path) == 2 and path[0] in {"shorts", "live", "embed"}:
            video_id = path[1]
        else:
            video_id = ""
    else:
        video_id = ""
    if not VIDEO_ID.fullmatch(video_id):
        raise ValueError("YouTube 영상 ID를 확인하세요.")
    return video_id


def write_json(path, data):
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def saved_results(results):
    path = results / "checkpoint.sqlite3"
    if not path.is_file():
        return {}
    with closing(sqlite3.connect(path, timeout=30)) as connection:
        return {video_id: json.loads(data) for video_id, data in connection.execute(
            "SELECT video_id, result FROM completed WHERE model = ?", (HEAD,)
        )}


def acquire(video_id, audio_dir, yt_dlp, throttled, js_runtime="node"):
    started = perf_counter()
    entry = {"youtube_video_id": video_id}
    if any(p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
           for p in audio_dir.glob(f"{video_id}.*")):
        return {**entry, "status": "local_reused", "elapsed_seconds": 0.0}
    if throttled.is_set():
        return {**entry, "status": "waiting_rate_limit", "elapsed_seconds": 0.0}
    command = [*yt_dlp, "--ignore-config", "--no-playlist", "--no-progress", "--no-warnings",
               "--socket-timeout", "20", "--retries", "1", "--fragment-retries", "1",
               "--js-runtimes", js_runtime, "-f", "bestaudio", "-o", str(audio_dir / "%(id)s.%(ext)s"),
               "--", f"https://www.youtube.com/watch?v={video_id}"]
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=90)
    except subprocess.TimeoutExpired:
        entry.update(status="download_failed", error="timeout")
    else:
        if result.returncode == 0:
            entry["status"] = "downloaded"
        else:
            error = result.stderr.lower()
            code = re.search(r"(?:http error|http status)\s+(\d{3})", error)
            reason = f"http_{code[1]}" if code else "extractor_failure"
            if reason == "http_429" or "confirm you" in error or "captcha" in error:
                throttled.set()
                entry.update(status="waiting_rate_limit", error=reason)
            else:
                entry.update(status="download_failed", error=reason)
    return {**entry, "elapsed_seconds": round(perf_counter() - started, 3)}


def analyze_chunk(docker, work, models, batch_path):
    if docker:
        command = [*docker, "python", "/code/analyze.py", "--batch",
                   f"/work/{batch_path.relative_to(work).as_posix()}", "--audio-dir", "/work/audio",
                   "--models", "/models", "--output", "/work/results"]
    else:
        command = [sys.executable, str(Path(__file__).with_name("analyze.py")), "--batch", str(batch_path),
                   "--audio-dir", str(work / "audio"), "--models", str(models),
                   "--output", str(work / "results")]
    output = subprocess.run(command, check=True, capture_output=True, encoding="utf-8", errors="replace")
    result = json.loads(output.stdout.strip().splitlines()[-1])
    result_path = work / "results" / Path(result["report"]).name
    return json.loads(result_path.read_text(encoding="utf-8"))["items"]


def run(batch, work, models, yt_dlp, image, jobs, *, local=False, js_runtime="node"):
    started = perf_counter()
    audio = work / "audio"
    results = work / "results"
    per_video = results / "by-video"
    audio.mkdir(parents=True, exist_ok=True)
    per_video.mkdir(parents=True, exist_ok=True)
    docker = ["docker", "run", "--rm", "--network", "none",
              "--mount", f"type=bind,source={Path(__file__).resolve().parent},target=/code,readonly",
              "--mount", f"type=bind,source={models},target=/models,readonly",
              "--mount", f"type=bind,source={work},target=/work", image] if not local else []
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = results / f"url-run-{run_id}"
    run_dir.mkdir()
    progress_path = results / ("full-review.json" if len(batch) > 1 else f"url-review-{next(iter(batch))}.json")
    throttled = Event()
    downloaded = {}
    failures = {}

    with closing(sqlite3.connect(results / "url-job-lock.sqlite3", timeout=1)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        completed = {i: data for i, data in saved_results(results).items() if i in batch}
        previous = set(completed)

        def item(video_id):
            return {"youtube_video_id": video_id, **batch[video_id],
                    "source_url": f"https://www.youtube.com/watch?v={video_id}"}

        def persist(state):
            counts = Counter(f["status"] for f in failures.values())
            summary = {"target": len(batch), "completed": len(completed), "reused": len(previous),
                       "newly_completed": len(completed) - len(previous),
                       "download_failed": counts["download_failed"], "analysis_failed": counts["analysis_failed"],
                       "waiting": len(batch) - len(completed) - counts["download_failed"] - counts["analysis_failed"],
                       "elapsed_seconds": round(perf_counter() - started, 3)}
            rows = [{**item(i), **completed[i], "status": "completed", "review_status": "pending"}
                    if i in completed else {**item(i), **failures.get(i, {"status": "waiting"})} for i in batch]
            tags = Counter(tag["style"] for row in completed.values() for tag in row.get("candidates", []))
            write_json(progress_path, {"run_id": run_id, "state": state, "model": HEAD,
                                       "review_status": "pending", "summary": summary,
                                       "candidate_counts": dict(tags.most_common()), "items": rows})
            write_json(run_dir / "acquisition.json", downloaded)
            print(json.dumps({"state": state, **summary}), flush=True)

        for i, data in completed.items():
            path = per_video / f"{i}.json"
            if not path.exists():
                write_json(path, {**item(i), **data, "model": HEAD, "review_status": "pending"})
        pending = [i for i in batch if i not in previous]
        persist("running")
        try:
            if pending:
                for filename in (EMBEDDING, f"{HEAD}.pb", f"{HEAD}.json"):
                    if not (models / filename).is_file():
                        raise FileNotFoundError(models / filename)
                if not local:
                    subprocess.run(["docker", "image", "inspect", image], check=True, stdout=subprocess.DEVNULL)
            with ThreadPoolExecutor(max_workers=jobs) as pool:
                for offset in range(0, len(pending), CHUNK_SIZE):
                    ids = pending[offset:offset + CHUNK_SIZE]
                    acquired = pool.map(lambda i: acquire(i, audio, yt_dlp, throttled, js_runtime), ids)
                    for row in acquired:
                        video_id = row["youtube_video_id"]
                        downloaded[video_id] = row
                        if row["status"] not in {"downloaded", "local_reused"}:
                            failures[video_id] = row
                    ready = [i for i in ids if i not in failures]
                    if ready:
                        batch_path = run_dir / f"batch-{offset:04d}.json"
                        write_json(batch_path, [item(i) for i in ready])
                        for row in analyze_chunk(docker, work, models, batch_path):
                            video_id = row.pop("youtube_video_id")
                            if row.pop("status") in {"completed", "skipped"}:
                                completed[video_id] = row
                                write_json(per_video / f"{video_id}.json",
                                           {**item(video_id), **row, "model": HEAD, "review_status": "pending"})
                            else:
                                failures[video_id] = {**row, "status": "analysis_failed"}
                    persist("running")
                    if throttled.is_set():
                        break
        except (OSError, subprocess.SubprocessError, ValueError):
            completed.update({i: data for i, data in saved_results(results).items() if i in batch})
            persist("interrupted")
            raise
        state = "paused_by_provider" if throttled.is_set() else "finished_with_failures" if failures else "finished"
        persist(state)
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("url", nargs="?")
    source.add_argument("--batch", type=Path)
    parser.add_argument("--work", type=Path, default=DEFAULT_WORK)
    parser.add_argument("--models", type=Path, default=ROOT / ".tmp/original-audio-models")
    parser.add_argument("--yt-dlp-dir", type=Path, default=ROOT / ".tmp/original-audio-ytdlp")
    parser.add_argument("--image", default="utamowa-original-audio:1")
    parser.add_argument("--local", action="store_true", help="Run Essentia using the current Python instead of Docker.")
    parser.add_argument("--js-runtime", default="node")
    parser.add_argument("--jobs", type=int, choices=(1, 2, 3), default=2)
    args = parser.parse_args()
    try:
        batch = read_batch(args.batch) if args.batch else {youtube_id(args.url): {}}
    except ValueError as exc:
        parser.error(str(exc))
    yt_dlp = [sys.executable, "-m", "yt_dlp"]
    if (args.yt_dlp_dir / "yt_dlp").is_dir():
        yt_dlp = [sys.executable, "-c", "import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); "
                  "runpy.run_module('yt_dlp',run_name='__main__')", str(args.yt_dlp_dir.resolve())]
    return run(batch, args.work.resolve(), args.models.resolve(), yt_dlp, args.image, args.jobs,
               local=args.local, js_runtime=args.js_runtime)


if __name__ == "__main__":
    raise SystemExit(main())
