"""Utawaku world cup (2026-12-04): pick one song, then compare every singer's singing-stream take of it.

Read-only. Each singer is represented by their most recent public take of the song (latest broadcast); videos the
embedded player cannot play (`quiz_room_pool.unplayable_videos`) are skipped so an older take is used instead.
Finished runs are kept in the browser only: a stream video holds many songs, so the video-keyed world cup statistics
do not apply.
"""
from __future__ import annotations

import time
import unicodedata
from threading import Lock

from app.repositories import quiz as quiz_repository
from app.repositories import worldcup_utawaku as repository
from app.services.quiz import _singer_playback_end
from app.services.quiz_room_pool import unplayable_videos

MIN_SINGERS = 2
TTL_SECONDS = 600
# Last song of a stream with no end time and no known song length: play this long.
LAST_SONG_SECONDS = 240

_cache: tuple[float, list[dict]] | None = None
_lock = Lock()


def _fold(value: str | None) -> str:
    return unicodedata.normalize('NFKC', value or '').casefold()


def _song_options(session, now: float) -> list[dict]:
    """Songs with at least MIN_SINGERS singers, most singers first, cached for TTL_SECONDS."""
    global _cache
    with _lock:
        cached = _cache
    if cached and now - cached[0] < TTL_SECONDS:
        return cached[1]
    counts = repository.song_singer_counts(session, MIN_SINGERS, sorted(unplayable_videos()))
    info = quiz_repository.songs(session, counts)
    items = [dict(song_id=song_id, title=row['title'], title_ko=row['title_ko'],
                  original_artist=row['original_artist'], singers=counts[song_id])
             for song_id, row in info.items()]
    items.sort(key=lambda item: (-item['singers'], _fold(item['title_ko'] or item['title']), item['song_id']))
    with _lock:
        _cache = (now, items)
    return items


def song_page(session, q: str = '', offset: int = 0, limit: int = 100, now: float | None = None) -> dict:
    """Songs ordered by singer count (desc), then title; ``q`` matches title, Korean title or original artist."""
    items = _song_options(session, time.monotonic() if now is None else now)
    needle = _fold(q.strip())
    if needle:
        items = [item for item in items
                 if any(needle in _fold(item[field]) for field in ('title', 'title_ko', 'original_artist'))]
    return dict(items=items[offset:offset + limit], total=len(items), offset=offset, limit=limit)


def bracket(session, song_id: int) -> dict | None:
    """The song and each singer's latest playable take, newest broadcast first; None when fewer than 2 singers."""
    song = quiz_repository.songs(session, [song_id]).get(song_id)
    if not song:
        return None
    takes = repository.latest_takes(session, song_id, sorted(unplayable_videos()))
    artists = quiz_repository.artists(session, {take['artist_id'] for take in takes})
    entries = []
    for take in takes:
        artist = artists.get(take['artist_id'])
        if not artist:
            continue
        row = dict(take, song_seconds=int(take['song_seconds']) if take['song_seconds'] is not None else None)
        end = _singer_playback_end(row, LAST_SONG_SECONDS)
        entries.append(dict(
            artist_id=take['artist_id'], name=artist['name'], name_ko=artist['name_ko'],
            avatar_url=artist['avatar_url'], agency=artist['agency'], video_id=take['video_id'],
            video_title=take['video_title'] or '', start_seconds=int(take['start_seconds']),
            end_seconds=int(end) if end and end > take['start_seconds'] else None,
            broadcast_at=take['broadcast_at']))
    if len(entries) < MIN_SINGERS:
        return None
    return dict(song_id=song_id, title=song['title'], title_ko=song['title_ko'],
                original_artist=song['original_artist'], entries=entries)
