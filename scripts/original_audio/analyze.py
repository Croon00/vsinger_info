"""Rank Discogs style candidates from local audio for a batch of original tracks."""

import argparse
import json
import re
import sqlite3
import subprocess
from collections import Counter, defaultdict
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter


VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
AUDIO_EXTENSIONS = {".aac", ".flac", ".m4a", ".mp3", ".mp4", ".ogg", ".opus", ".wav", ".webm"}
EMBEDDING = "discogs-effnet-bs64-1.pb"
HEAD = "genre_discogs400-discogs-effnet-1"
SAMPLE_RATE = 16000
FOCUS_STYLES = {"Electronic---Synth-pop": "신스팝", "Electronic---Dance-pop": "댄스팝"}


def read_batch(path):
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("배치 파일에는 곡 목록이 필요합니다.")
    batch = {}
    for row in rows:
        video_id = row["youtube_video_id"]
        if not isinstance(video_id, str) or not VIDEO_ID.fullmatch(video_id):
            raise ValueError("배치 파일에 잘못된 YouTube 영상 ID가 있습니다.")
        if video_id in batch:
            raise ValueError(f"배치 파일에 중복 영상 ID가 있습니다. {video_id}")
        batch[video_id] = {key: row.get(key) for key in ("title", "artist_name")}
    return batch


class DiscogsModel:
    def __init__(self, directory):
        import essentia
        import numpy as np
        from essentia.standard import TensorflowPredict2D, TensorflowPredictEffnetDiscogs

        essentia.log.infoActive = False
        essentia.log.warningActive = False
        self.np = np
        self.styles = json.loads((directory / f"{HEAD}.json").read_text(encoding="utf-8"))["classes"]
        if len(self.styles) != 400 or not FOCUS_STYLES.keys() <= set(self.styles):
            raise ValueError("Discogs400 라벨을 확인하세요.")
        self.embed = TensorflowPredictEffnetDiscogs(
            graphFilename=str(directory / EMBEDDING), output="PartitionedCall:1",
            lastBatchMode="same",
        )
        self.classify = TensorflowPredict2D(
            graphFilename=str(directory / f"{HEAD}.pb"),
            input="serving_default_model_Placeholder", output="PartitionedCall:0",
        )

    def analyze(self, path):
        decoded = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-map", "0:a:0",
             "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1"],
            capture_output=True, check=True, timeout=60,
        )
        audio = self.np.frombuffer(decoded.stdout, dtype="<f4").copy()
        if not audio.size or not self.np.any(audio):
            raise ValueError("분석할 오디오 신호가 없습니다.")
        predictions = self.classify(self.embed(audio))
        if (predictions.ndim != 2 or not predictions.shape[0]
                or predictions.shape[1] != len(self.styles) or not self.np.isfinite(predictions).all()):
            raise ValueError("모델 출력의 크기 또는 점수가 올바르지 않습니다.")
        scores = predictions.mean(axis=0)
        ranked = sorted(zip(self.styles, scores, strict=True), key=lambda pair: -pair[1])
        candidates = []
        focus = []
        for rank, (style, score) in enumerate(ranked, 1):
            entry = {"style": style, "label": FOCUS_STYLES.get(style, style),
                     "rank": rank, "score": round(float(score), 6)}
            if rank <= 5:
                candidates.append(entry)
            if style in FOCUS_STYLES:
                focus.append(entry)
        return {"audio_seconds": round(audio.size / SAMPLE_RATE, 3),
                "candidates": candidates, "focus_styles": focus}


def run(batch_path, audio_dir, models_dir, output_dir):
    started_at = datetime.now(UTC)
    started = perf_counter()
    batch = read_batch(batch_path)
    files = defaultdict(list)
    for path in audio_dir.iterdir():
        if path.is_file() and path.suffix.lower() in AUDIO_EXTENSIONS:
            files[path.stem].append(path)

    output_dir.mkdir(parents=True, exist_ok=True)
    items = []
    model = None
    model_seconds = 0.0
    with closing(sqlite3.connect(output_dir / "checkpoint.sqlite3", timeout=900)) as checkpoint:
        checkpoint.execute("""CREATE TABLE IF NOT EXISTS completed (
            video_id TEXT NOT NULL, model TEXT NOT NULL, result TEXT NOT NULL,
            PRIMARY KEY (video_id, model)
        )""")
        for video_id, metadata in batch.items():
            item = {"youtube_video_id": video_id, **metadata,
                    "source_url": f"https://www.youtube.com/watch?v={video_id}"}
            items.append(item)
            with checkpoint:
                # Keep the check and inference exclusive so overlapping runs skip successful tracks.
                checkpoint.execute("BEGIN IMMEDIATE")
                saved = checkpoint.execute("SELECT result FROM completed WHERE video_id=? AND model=?",
                                           (video_id, HEAD)).fetchone()
                if saved:
                    item.update(json.loads(saved[0]), status="skipped")
                    continue
                paths = files.get(video_id, [])
                if not paths:
                    item.update(status="waiting_for_audio")
                    continue
                if len(paths) > 1:
                    item.update(status="failed", error="ambiguous_audio", processing_seconds=0.0)
                    continue
                if model is None:
                    model_started = perf_counter()
                    model = DiscogsModel(models_dir)
                    model_seconds = perf_counter() - model_started
                track_started = perf_counter()
                try:
                    result = model.analyze(paths[0])
                except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
                    item.update(status="failed", error=type(exc).__name__,
                                processing_seconds=round(perf_counter() - track_started, 3))
                    continue
                result["processing_seconds"] = round(perf_counter() - track_started, 3)
                checkpoint.execute("INSERT INTO completed VALUES (?, ?, ?)",
                                   (video_id, HEAD, json.dumps(result, ensure_ascii=False)))
                item.update(result, status="completed")

    counts = Counter(item["status"] for item in items)
    candidate_counts = Counter(candidate["style"] for item in items
                               for candidate in item.get("candidates", []))
    report = {
        "started_at": started_at.isoformat(), "model": HEAD, "review_status": "pending",
        "summary": {"target": len(batch), **{status: counts[status] for status in (
            "completed", "skipped", "failed", "waiting_for_audio")},
            "elapsed_seconds": round(perf_counter() - started, 3),
            "model_initialization_seconds": round(model_seconds, 3)},
        "candidate_counts": dict(candidate_counts.most_common()), "items": items,
    }
    name = started_at.strftime("review-%Y%m%dT%H%M%S%fZ.json")
    destination = output_dir / name
    temporary = destination.with_suffix(".tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(destination)
    print(json.dumps({"report": str(destination), **report["summary"]}, ensure_ascii=False))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=Path, required=True)
    parser.add_argument("--audio-dir", type=Path, required=True)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.batch, args.audio_dir, args.models, args.output)
