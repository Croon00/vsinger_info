"""Read KAMITSUBAKI public uploads for the 2026 recap. No catalog writes."""
import asyncio
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import sys

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.core.config import settings
from app.db.catalog_session import get_catalog_session
from app.integrations.youtube_catalog import YouTubeClient, YouTubeFailure
from scripts.fetch_rk_recap import KST, uploads

CACHE = ROOT / ".tmp/kamitsubaki-uploads"
# Every registered YouTube channel of the agency, including sub and club channels.
CHANNELS = """
    SELECT DISTINCT e.platform_id, a.id
    FROM external_accounts e JOIN artist_external_accounts ae ON ae.account_id=e.id
    JOIN artists a ON a.id=ae.artist_id JOIN agencies g ON g.id=a.agency_id
    WHERE g.name_native='KAMITSUBAKI' AND e.platform='youtube'
      AND a.archived_at IS NULL AND e.archived_at IS NULL ORDER BY a.id
"""


async def main():
    with contextmanager(get_catalog_session)() as session:
        channels = dict(session.execute(text(CHANNELS)).all())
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
