"""Build the local 2026 RK Music recap from the read-only catalog."""
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.rk_recap_catalog import COVER_VIDEOS, ORIGINAL_VIDEOS, MEMBERS, build_catalog, uploads
from app.db.catalog_session import get_catalog_session
from app.services.avatar_assets import PATH_PATTERN
from app.repositories.shared_youtube import COVER_CREDITS_CTE, SHARED_PARAMS
from app.repositories.song_explore import UTAWAKU_FROM_SQL, UTAWAKU_VISIBLE_SQL, explore

KST = timezone(timedelta(hours=9))
START = datetime(2026, 1, 1, tzinfo=KST)
DEST = ROOT / "web/src/data/rk-recap-2026.json"

LIVE = f"""
    SELECT p.id, p.archive_id, s.id song_id, s.title_native title,
           v.platform_video_id video, p.start_seconds,
           COALESCE(l.broadcast_at, v.published_at) aired,
           a.id singer, a.name_native artist
    {UTAWAKU_FROM_SQL}
    JOIN agencies ag ON ag.id=a.agency_id AND ag.archived_at IS NULL
    WHERE {UTAWAKU_VISIBLE_SQL} AND a.archived_at IS NULL AND a.show_in_catalog
      AND ag.name_native='RK Music' AND v.platform='youtube'
      AND COALESCE(l.broadcast_at, v.published_at) BETWEEN :start AND :cutoff
    ORDER BY aired DESC, p.id DESC, a.id
"""


def summarize(rows, limit=None):
    # Rows are newest first. Count a duet once overall and once per participant.
    performances = {r.id: r for r in rows}
    songs = defaultdict(list)
    participants = defaultdict(dict)
    for row in rows:
        participants[row.id][row.singer] = row.artist
    for row in performances.values():
        if row.song_id is not None:
            songs[row.song_id].append(row)
    ranked = sorted(songs.items(), key=lambda item: (-len(item[1]), item[0]))
    top = []
    for key, plays in ranked[:limit]:
        example = next((p for p in plays if p.start_seconds is not None), plays[0])
        artists = participants[example.id]
        top.append(dict(songId=key, title=example.title, count=len(plays),
                        video=example.video, seconds=example.start_seconds,
                        date=example.aired.astimezone(KST).date().isoformat(),
                        artist=' · '.join(artists.values())))
    return dict(performances=len(performances), songs=len(songs),
                archives=len({r.archive_id for r in rows}), top=top)


def live_stats(rows):
    singers = defaultdict(list)
    months = defaultdict(list)
    for row in rows:
        singers[row.singer].append(row)
        months[row.aired.astimezone(KST).month].append(row)
    return dict(
        overall=summarize(rows),
        singers=[dict(id=key, name=plays[0].artist, **summarize(plays))
                 for key, plays in sorted(singers.items(), key=lambda item: item[1][0].artist)],
        months=[summarize(months[m], 1) for m in range(1, 13)],
    )


def filter_ids(credits, kind):
    ids = set(credits)
    for group, members in MEMBERS.items():
        if group in credits and kind == "original":
            ids.update(members)
        if set(members).intersection(credits):
            ids.add(group)
    return sorted(ids)


def videos(session, kind, cutoff, fetched, catalog):
    page = explore(session, kind=kind, agency="RK Music", q="", order="high",
                   offset=0, limit=1000, start=START.date(), end=cutoff.date(),
                   published_only=True, mv_only=True, exclude_instrumentals=True,
                   include_original_credits=True)
    if page["total"] > len(page["items"]):
        raise ValueError("Incomplete video page")
    names = {a["id"]: a["name"] for a in catalog["artists"]}
    credits = defaultdict(set)
    if kind == "cover":
        ids = [r["youtube_video_id"] for r in page["items"]]
        for video, artist in session.execute(text(f"""
            WITH {COVER_CREDITS_CTE}
            SELECT v.platform_video_id, cc.artist_id FROM cover_credits cc
            JOIN covers c ON c.id=cc.cover_id JOIN videos v ON v.id=c.video_id
            WHERE v.platform_video_id=ANY(:ids) AND v.platform='youtube'
        """), dict(**SHARED_PARAMS, ids=ids)):
            if artist in names:
                credits[video].add(artist)
    unique = {}
    for row in page["items"]:
        if row["published_at"] <= cutoff:
            key = row["youtube_video_id"]
            unique.setdefault(key, row)
            credits[key].update(row.get("credited_artist_ids", []))
    reviewed = dict(ORIGINAL_VIDEOS if kind == "original" else COVER_VIDEOS)
    if kind == "original":
        for track in catalog["releases"]:
            if track["video"] in fetched:
                reviewed.setdefault(track["video"], (track["title"], track["artists"]))
    for key, (title, artists) in reviewed.items():
        published = datetime.fromisoformat(fetched[key]["snippet"]["publishedAt"])
        if START <= published <= cutoff:
            credits[key].update(artists)
            unique.setdefault(key, dict(title=title, artist_name=" · ".join(names[i] for i in artists),
                                        key=key, youtube_video_id=key, published_at=published, view_count=None))
    filters = {key: filter_ids(credits[key], kind) for key in unique}
    if not all(filters.values()):
        raise ValueError("Video without artist credits")
    for key, row in unique.items():
        fresh = fetched.get(key)
        if fresh and "viewCount" in fresh["statistics"]:
            row["view_count"] = int(fresh["statistics"]["viewCount"])
            row["views_updated_at"] = datetime.fromisoformat(fresh["captured"]).replace(tzinfo=KST)
    ranked = sorted((r for r in unique.values() if r["view_count"] is not None),
                    key=lambda r: (-r["view_count"], r["title"], r["key"]))
    top = [dict(title=r["title"], artist=r["artist_name"], video=r["youtube_video_id"],
                artists=filters[r["youtube_video_id"]],
                views=r["view_count"], date=r["published_at"].astimezone(KST).date().isoformat(),
                captured=r["views_updated_at"].astimezone(KST).date().isoformat())
           for r in ranked]
    totals = [dict(id=i, name=name, total=sum(i in ids for ids in filters.values()))
              for i, name in names.items()]
    return dict(total=len(unique), measured=len(ranked), top=top, artists=totals)


def add_avatars(session, singers):
    # Live chart rows show small singer avatars; use the stored 128px variant when managed.
    urls = dict(session.execute(text("SELECT id, avatar_url FROM artists WHERE id=ANY(:ids)"),
                                dict(ids=[s["id"] for s in singers])).all())
    for singer in singers:
        url = urls.get(singer["id"])
        singer["image"] = (url[:-len("512.webp")] + "128.webp"
                           if url and PATH_PATTERN.search(url) else url or None)


def main():
    fetched = uploads()
    with contextmanager(get_catalog_session)() as session:
        now = session.scalar(text("SELECT CURRENT_TIMESTAMP")).astimezone(KST)
        cutoff = min(now, START.replace(year=2027) - timedelta(microseconds=1))
        rows = session.execute(text(LIVE), dict(start=START, cutoff=cutoff)).all()
        catalog, streams = build_catalog(session, fetched, cutoff)
        data = dict(asOf=cutoff.isoformat(timespec="seconds"), **live_stats(rows),
                    original=videos(session, "original", cutoff, fetched, catalog),
                    cover=videos(session, "cover", cutoff, fetched, catalog))
        add_avatars(session, data["singers"])
    if not all(data[k]["top"] for k in ("overall", "original", "cover")):
        raise ValueError("Missing recap records")
    DEST.parent.mkdir(exist_ok=True)
    # Keep the first rows available immediately, fetch the full live chart on demand.
    charts = {}
    for group in [data["overall"], *data["singers"]]:
        charts[group.get("id", 0)] = group["top"]
        group["top"] = group["top"][:5]
    for name, payload in (("catalog", catalog), ("streams", streams), ("live", charts)):
        DEST.with_name(f"rk-{name}-2026.json").write_text(
            json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    DEST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
