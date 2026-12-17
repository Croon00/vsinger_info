"""Build the local 2026 KAMITSUBAKI recap from the read-only catalog and cached public uploads."""
from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import sys

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.db.catalog_session import get_catalog_session
from app.services.avatar_assets import PATH_PATTERN
from scripts.export_rk_recap import LIVE, START, KST, summarize

AGENCY = "KAMITSUBAKI"
STUDIO = 45  # Agency channel: credits come from titles or catalog recordings, never the channel.
CACHE = ROOT / ".tmp/kamitsubaki-uploads"
DEST = ROOT / "web/src/data/kamitsubaki-recap-2026.json"
SHORT_SECONDS = 90  # Shorts rarely run longer; real TV-size covers start around 110 seconds.
PREMIERE_SECONDS = 15 * 60
COVER = re.compile(r"歌ってみた|cover", re.I)
MV = re.compile(r"music video|\bMV\b|オリジナルMV", re.I)
CREDIT = re.compile(r"(?:covered|cover|\bby)\s*(.*)$", re.I)
DURATION = re.compile(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def seconds(duration):
    match = DURATION.fullmatch(duration or "PT0S")
    days, hours, minutes, secs = (int(x or 0) for x in match.groups()) if match else (0, 0, 0, 0)
    return days * 86400 + hours * 3600 + minutes * 60 + secs


def month(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(KST).month


def local_date(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(KST).date().isoformat()


def name_pattern(artists):
    """Match native names anywhere and romanized names as whole words."""
    names = []
    for artist in artists:
        names.append((re.escape(artist["name"]), artist["id"]))
        if artist.get("latin"):
            names.append((r"(?<![A-Za-z])" + re.escape(artist["latin"]) + r"(?![A-Za-z])", artist["id"]))
    return [(re.compile(p), i) for p, i in names]


def credited(text_, patterns, units):
    found = []
    for pattern, artist in patterns:
        if pattern.search(text_) and artist not in found:
            found.append(artist)
    # A unit credit also names its members, e.g. "空爽 (CIEL & Sooda)".
    for unit, members in units.items():
        if unit in found:
            found.extend(m for m in members if m not in found)
    return found


def classify(item, official=False):
    """Return live, short, mv, cover or other for one public upload."""
    title = item["snippet"]["title"]
    length = seconds(item["contentDetails"].get("duration"))
    work = official or COVER.search(title) or MV.search(title)
    # Premieres also carry stream times; a short work with a cover or MV title is a premiere.
    if item.get("liveStreamingDetails", {}).get("actualStartTime") and not (work and length <= PREMIERE_SECONDS):
        return "live"
    if length <= SHORT_SECONDS or "#shorts" in title.lower():
        return "short"
    if official or MV.search(title):
        return "mv"
    if COVER.search(title):
        return "cover"
    return "other"


def video_credits(item, kind, owner, patterns, units, recording_credits):
    title = item["snippet"]["title"]
    if item["id"] in recording_credits:
        return recording_credits[item["id"]]
    if kind == "cover":
        # Only the credit after "covered by" names singers; earlier names are often the original artist.
        match = CREDIT.search(title)
        named = credited(match.group(1), patterns, units) if match else []
    else:
        named = credited(title, patterns, units) if owner == STUDIO else []
    ids = ([owner] if owner != STUDIO else []) + [i for i in named if i != owner]
    return ids


def load_uploads():
    items = {}
    for path in sorted(CACHE.glob("*.json")):
        channel = json.loads(path.read_text(encoding="utf-8"))
        for item in channel["items"]:
            if item["snippet"]["channelId"] != path.stem:
                continue
            items[item["id"]] = dict(item, owner=channel["owner"], captured=channel["asOf"][:10])
    if not items:
        raise ValueError("Run scripts/fetch_kamitsubaki_recap.py first")
    return items


def build(uploads, artists, units, recording_credits, official, cutoff):
    patterns = name_pattern([a for a in artists if a["id"] != STUDIO])
    start, end = START.isoformat(), cutoff.isoformat()
    videos, channel = [], defaultdict(lambda: dict(uploads=0, shorts=0, streams=0, streamSeconds=0,
                                                   videos=0, months=[0] * 12))
    for item in uploads.values():
        published = datetime.fromisoformat(item["snippet"]["publishedAt"].replace("Z", "+00:00"))
        if not START <= published <= cutoff:
            continue
        kind = classify(item, item["id"] in official)
        owner = item["owner"]
        stats = channel[owner]
        stats["uploads"] += 1
        stats["months"][month(item["snippet"]["publishedAt"]) - 1] += 1
        if kind == "live":
            live = item["liveStreamingDetails"]
            stats["streams"] += 1
            if live.get("actualEndTime"):
                begin = datetime.fromisoformat(live["actualStartTime"].replace("Z", "+00:00"))
                finish = datetime.fromisoformat(live["actualEndTime"].replace("Z", "+00:00"))
                stats["streamSeconds"] += max(0, int((finish - begin).total_seconds()))
        elif kind == "short":
            stats["shorts"] += 1
        else:
            stats["videos"] += 1
        if kind in ("mv", "cover"):
            videos.append(dict(kind=kind, title=item["snippet"]["title"], video=item["id"],
                               date=local_date(item["snippet"]["publishedAt"]),
                               artists=video_credits(item, kind, owner, patterns, units, recording_credits),
                               views=int(item.get("statistics", {}).get("viewCount", 0)),
                               captured=item["captured"]))
    videos.sort(key=lambda v: (v["date"], v["title"]), reverse=True)
    channels = [dict(id=key, **value) for key, value in sorted(channel.items())]
    return videos, channels


RELEASES = """
    SELECT al.id, al.title_native title, al.album_type, al.release_month m, al.release_day d,
           al.cover_image_url, al.spotify_album_id,
           array_agg(DISTINCT aa.artist_id) artists,
           (SELECT count(*) FROM album_tracks t WHERE t.album_id=al.id) tracks
    FROM albums al JOIN album_artists aa ON aa.album_id=al.id JOIN artists a ON a.id=aa.artist_id
    JOIN agencies g ON g.id=a.agency_id
    WHERE g.name_native=:agency AND a.archived_at IS NULL AND al.archived_at IS NULL
      AND al.release_year=2026 AND al.release_month IS NOT NULL
    GROUP BY al.id ORDER BY al.release_month, al.release_day, al.id
"""


def releases(rows, cutoff):
    # Spotify sometimes lists the same single twice; keep one per title, date and credit.
    unique = {}
    for r in rows:
        date = f"2026-{r.m:02d}-{(r.d or 1):02d}"
        if date > cutoff.date().isoformat():
            continue
        key = (r.title, date, tuple(sorted(r.artists)))
        unique.setdefault(key, dict(date=date, title=r.title, type=r.album_type, tracks=r.tracks,
                                    artists=sorted(r.artists), image=r.cover_image_url,
                                    url=f"https://open.spotify.com/album/{r.spotify_album_id}"
                                    if r.spotify_album_id else None))
    return sorted(unique.values(), key=lambda r: (r["date"], r["title"]), reverse=True)


def recordings(session, cutoff):
    """Tracks released in 2026 per credited artist; unit tracks also count for members."""
    rows = session.execute(text("""
        SELECT DISTINCT r.id, ra.artist_id, r.title_native FROM recordings r
        JOIN album_tracks t ON t.recording_id=r.id JOIN albums al ON al.id=t.album_id
        JOIN recording_artists ra ON ra.recording_id=r.id JOIN artists a ON a.id=ra.artist_id
        JOIN agencies g ON g.id=a.agency_id
        WHERE g.name_native=:agency AND r.archived_at IS NULL AND al.archived_at IS NULL
          AND al.release_year=2026 AND make_date(2026, al.release_month, COALESCE(al.release_day, 1)) <= :day
        ORDER BY 1, 2
    """), dict(agency=AGENCY, day=cutoff.date())).all()
    tracks = {}
    for key, artist, title in rows:
        tracks.setdefault(key, dict(id=key, title=title, artists=[]))["artists"].append(artist)
    return list(tracks.values())


def voices(rows):
    """Compare distinct solo performances of the same catalog song."""
    plays = defaultdict(list)
    for row in rows:
        if row.song_id is not None:
            plays[row.id].append(row)
    songs = {}
    for cast in plays.values():
        r = cast[0]
        if len({p.singer for p in cast}) != 1 or r.start_seconds is None:
            continue
        song = songs.setdefault(r.song_id, dict(songId=r.song_id, title=r.title, takes={}))
        song["takes"].setdefault(r.singer, dict(singer=r.singer, video=r.video,
                                                seconds=r.start_seconds, date=local_date(r.aired.isoformat())))
    return [dict(song, takes=list(song["takes"].values())) for song in songs.values()
            if len(song["takes"]) > 1]


def utawaku(rows):
    """Overall song chart plus per-member performance and stream counts."""
    singers = defaultdict(list)
    for row in rows:
        singers[row.singer].append(row)
    return dict(**summarize(rows, 30), singers=sorted(
        (dict(id=key, performances=len({r.id for r in plays}), archives=len({r.archive_id for r in plays}),
              songs=len({r.song_id for r in plays if r.song_id is not None}))
         for key, plays in singers.items()), key=lambda s: (-s["performances"], s["id"])))


def avatar(url):
    return url[:-len("512.webp")] + "128.webp" if url and PATH_PATTERN.search(url) else url or None


def main():
    uploads = load_uploads()
    with contextmanager(get_catalog_session)() as session:
        now = session.scalar(text("SELECT CURRENT_TIMESTAMP")).astimezone(KST)
        cutoff = min(now, START.replace(year=2027) - timedelta(microseconds=1))
        artists = [dict(id=r.id, name=r.name_native, ko=r.name_ko, latin=r.name_latin, image=avatar(r.avatar_url))
                   for r in session.execute(text("""
            SELECT a.id, a.name_native, a.name_ko, a.name_latin, a.avatar_url FROM artists a
            JOIN agencies g ON g.id=a.agency_id WHERE g.name_native=:agency AND a.archived_at IS NULL ORDER BY a.id
        """), dict(agency=AGENCY)).all()]
        units = defaultdict(list)
        for group, member in session.execute(text("""
            SELECT gm.group_id, gm.member_id FROM artist_group_members gm JOIN artists g ON g.id=gm.group_id
            JOIN agencies ag ON ag.id=g.agency_id WHERE ag.name_native=:agency AND gm.left_on IS NULL
            ORDER BY gm.group_id, gm.member_id
        """), dict(agency=AGENCY)).all():
            units[group].append(member)
        recording_credits = defaultdict(list)
        for video, artist in session.execute(text("""
            SELECT DISTINCT v.platform_video_id, ra.artist_id FROM recordings r
            JOIN videos v ON v.id=r.official_video_id JOIN recording_artists ra ON ra.recording_id=r.id
            JOIN artists a ON a.id=ra.artist_id JOIN agencies g ON g.id=a.agency_id
            WHERE g.name_native=:agency AND r.archived_at IS NULL ORDER BY 1, 2
        """), dict(agency=AGENCY)).all():
            recording_credits[video].append(artist)
        videos, channels = build(uploads, artists, units, recording_credits, set(recording_credits), cutoff)
        release_rows = releases(session.execute(text(RELEASES), dict(agency=AGENCY)).all(), cutoff)
        catalog = recordings(session, cutoff)
        tracks = Counter(a for track in catalog for a in track["artists"])
        live = session.execute(text(LIVE.replace("'RK Music'", ":agency")),
                               dict(start=START, cutoff=cutoff, agency=AGENCY)).all()
        concerts = [dict(date=r.event_date.isoformat(), title=r.title, venue=r.venue, city=r.city,
                         format=r.event_format, status=r.status, artists=list(r.artists))
                    for r in session.execute(text("""
            SELECT c.id, c.event_date, c.title, c.venue, c.city, c.event_format, c.status,
                   array_agg(ca.artist_id ORDER BY ca.position, ca.artist_id) artists
            FROM concerts c JOIN concert_artists ca ON ca.concert_id=c.id JOIN artists a ON a.id=ca.artist_id
            JOIN agencies g ON g.id=a.agency_id
            WHERE g.name_native=:agency AND c.archived_at IS NULL AND c.status <> 'cancelled'
              AND c.event_date BETWEEN '2026-01-01' AND '2026-12-31'
            GROUP BY c.id ORDER BY c.event_date, c.id
        """), dict(agency=AGENCY)).all()]
    active = {a for r in release_rows for a in r["artists"]} | {a for v in videos for a in v["artists"]} \
        | {c["id"] for c in channels if c["uploads"]}
    members = [dict(id=a["id"], name=a["name"], ko=a["ko"], image=a["image"],
                    unit=units.get(a["id"], []), originals=tracks.get(a["id"], 0))
               for a in artists if a["id"] in active and a["id"] != STUDIO]
    data = dict(asOf=cutoff.isoformat(timespec="seconds"), members=members, releases=release_rows,
                 videos=videos, channels=channels, concerts=concerts, utawaku=utawaku(live),
                 recordings=catalog, voices=voices(live))
    if not (members and release_rows and videos and channels):
        raise ValueError("Missing recap records")
    DEST.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(len(members), "members", len(release_rows), "releases", Counter(v["kind"] for v in videos),
          len(concerts), "concerts", data["utawaku"]["performances"], "performances")


if __name__ == "__main__":
    main()
