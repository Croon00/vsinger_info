"""Read public uploads for the 2026 recap. No catalog writes."""
import asyncio
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.core.config import settings
from app.db.catalog_session import get_catalog_session
from app.integrations.youtube_catalog import YouTubeClient, YouTubeFailure

CACHE = ROOT / ".tmp/rk-uploads"
KST = timezone(timedelta(hours=9))
CHANNELS = """
    SELECT DISTINCT e.platform_id, a.id
    FROM external_accounts e JOIN artist_external_accounts ae ON ae.account_id=e.id
    JOIN artists a ON a.id=ae.artist_id JOIN agencies g ON g.id=a.agency_id
    WHERE g.name_native='RK Music' AND e.platform='youtube' AND e.collection_enabled
      AND a.archived_at IS NULL AND e.archived_at IS NULL ORDER BY a.id
"""


async def uploads(client, playlist):
    ids = []
    token = None
    while True:
        data = await client.get("playlistItems", part="contentDetails", playlistId=playlist,
                                maxResults=50, **({"pageToken": token} if token else {}))
        dates = []
        for item in data["items"]:
            entry = item["contentDetails"]
            date = entry.get("videoPublishedAt", "")
            dates.append(date)
            if date >= "2025-12-30":
                ids.append(entry["videoId"])
        token = data.get("nextPageToken")
        if not token or (dates and max(dates) < "2025-12-30"):
            break
    result = []
    for offset in range(0, len(ids), 50):
        data = await client.get("videos", part="snippet,contentDetails,liveStreamingDetails,statistics,status",
                                id=",".join(ids[offset:offset+50]),
                                fields="items(id,snippet(title,publishedAt,channelId),liveStreamingDetails(actualStartTime,actualEndTime),contentDetails(duration),statistics(viewCount),status(privacyStatus))")
        result.extend(v for v in data["items"] if v["status"]["privacyStatus"] == "public")
    return result


async def main():
    with contextmanager(get_catalog_session)() as session:
        channels = dict(session.execute(text(CHANNELS)).all())
    # Individual streams surfaced by the registered KMNZ uploads playlist.
    channels.update({"UCh5pc3_3l8ouUgdUAI2TtNg": 16, "UCCPGAOlGQ-SEiThLjS-teQw": 15,
                     "UCMxpgHUmLm5m-K-GkcBLQ9A": 14, "UCFJh3MwlerM5ZReA5911JEQ": 12,
                     "UC76CZmgDvzfaayKeeeJZR2g": 17,
                     "UC68J5pWEshmwhDH45qnpIsg": 13,  # @KMNZ (KMNCLUB)
                     "UCIZdHFI1j5glJBzYJrH99pw": 17})  # @VESPERBELL_MEMBERSHIP
    CACHE.mkdir(parents=True, exist_ok=True)
    client = YouTubeClient(settings.youtube_api_key)
    data = await client.get("channels", part="contentDetails", id=",".join(channels), maxResults=50)
    playlists = {c["id"]: c["contentDetails"]["relatedPlaylists"]["uploads"] for c in data["items"]}
    for channel, owner in channels.items():
        path = CACHE / (channel + ".json")
        if channel not in playlists:
            print(owner, "unavailable")
            continue
        if "--resume" in sys.argv and path.exists():
            continue
        items = await uploads(client, playlists[channel])
        path.write_text(json.dumps(dict(owner=owner, asOf=datetime.now(KST).isoformat(), items=items),
                                   ensure_ascii=False), encoding="utf-8")
        print(owner, len(items), flush=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except YouTubeFailure as exc:
        sys.exit(str(exc))

