"""Same-song cover world cup (2026-12-07): pick one song, then compare the cover videos different singers made of it.

Read-only. Candidates are the cover world cup's pool (the cover tab's explore query with ``published_only``); each
cover is matched to a song by its video title (`catalog_read._cover_song_index`, the cover tab's matcher, since
covers carry no song_id). One entry per credited singer set (a solo cover and a duet are separate entries), the
most viewed when a singer set covered the song more than once. Finished runs are kept in the browser only.
"""
from __future__ import annotations

import time
import unicodedata
from threading import Lock

from app.repositories import quiz as quiz_repository
from app.repositories import worldcup_cover_song as repository
from app.services import catalog_read

MIN_SINGERS = 2
TTL_SECONDS = 600

_cache: tuple[float, dict[int, list[dict]], list[dict]] | None = None
_lock = Lock()


def _fold(value: str | None) -> str:
    return unicodedata.normalize('NFKC', value or '').casefold()


def _split(value: str | None) -> list[str]:
    return [part for part in (value or '').split(' · ') if part]


def group_covers(entries: list[dict], matched: dict[int, int | None]) -> dict[int, list[dict]]:
    """song id -> one cover per credited singer set (most viewed first), for songs with MIN_SINGERS or more sets."""
    by_song: dict[int, dict[tuple[str, ...], dict]] = {}
    for entry in entries:
        key = str(entry.get('key') or '')
        if not key.startswith('cover:') or not entry.get('youtube_video_id'):
            continue
        song_id = matched.get(int(key[6:]))
        singers = tuple(sorted(_split(entry.get('artist_name'))))
        if not song_id or not singers:
            continue
        current = by_song.setdefault(song_id, {}).get(singers)
        if current is None or (entry.get('view_count') or -1) > (current.get('view_count') or -1):
            by_song[song_id][singers] = entry
    views = lambda entry: (-(entry.get('view_count') or -1), str(entry['key']))
    return {song_id: sorted(covers.values(), key=views) for song_id, covers in by_song.items()
            if len(covers) >= MIN_SINGERS}


def _load(session, now: float) -> tuple[dict[int, list[dict]], list[dict]]:
    global _cache
    with _lock:
        cached = _cache
    if cached and now - cached[0] < TTL_SECONDS:
        return cached[1], cached[2]
    entries = catalog_read.CatalogRead(session).explore_songs(
        kind='cover', agency='all', q='', order='high', offset=0, limit=1_000_000, published_only=True)['items']
    matched, _, _ = catalog_read._cover_song_index(session)
    groups = group_covers(entries, matched)
    info = quiz_repository.songs(session, groups)
    groups = {song_id: covers for song_id, covers in groups.items() if song_id in info}
    options = [dict(song_id=song_id, title=info[song_id]['title'], title_ko=info[song_id]['title_ko'],
                    original_artist=info[song_id]['original_artist'], singers=len(covers))
               for song_id, covers in groups.items()]
    options.sort(key=lambda item: (-item['singers'], _fold(item['title_ko'] or item['title']), item['song_id']))
    with _lock:
        _cache = (now, groups, options)
    return groups, options


def song_page(session, q: str = '', offset: int = 0, limit: int = 100, now: float | None = None) -> dict:
    """Songs ordered by cover singer count (desc), then title; ``q`` matches title, Korean title or original artist."""
    _, items = _load(session, time.monotonic() if now is None else now)
    needle = _fold(q.strip())
    if needle:
        items = [item for item in items
                 if any(needle in _fold(item[field]) for field in ('title', 'title_ko', 'original_artist'))]
    return dict(items=items[offset:offset + limit], total=len(items), offset=offset, limit=limit)


def bracket(session, song_id: int, now: float | None = None) -> dict | None:
    """The song and one cover per singer set, most viewed first; None when fewer than 2 singer sets covered it."""
    groups, _ = _load(session, time.monotonic() if now is None else now)
    covers = groups.get(song_id)
    song = quiz_repository.songs(session, [song_id]).get(song_id) if covers else None
    if not song:
        return None
    profiles = repository.singer_profiles(session, {name for cover in covers for name in _split(cover['artist_name'])})
    entries = []
    for cover in covers:
        names = _split(cover['artist_name'])
        found = [profiles.get(name, {}) for name in names]
        solo = found[0] if len(names) == 1 else {}
        entries.append(dict(
            cover_id=int(cover['key'][6:]), video_id=cover['youtube_video_id'], video_title=cover['title'] or '',
            singers=names, singers_ko=[profile.get('name_ko') or name for name, profile in zip(names, found)],
            avatar_url=solo.get('avatar_url'),
            agency=' · '.join(dict.fromkeys(profile['agency'] for profile in found if profile.get('agency'))) or None,
            view_count=cover.get('view_count'), published_at=cover.get('published_at')))
    return dict(song_id=song_id, title=song['title'], title_ko=song['title_ko'],
                original_artist=song['original_artist'], entries=entries)
