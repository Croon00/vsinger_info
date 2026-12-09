"""Map the normalized catalog to frontend read contracts."""
import logging
import re
import unicodedata

from pydantic import ValidationError

from app.repositories.catalog_read import CatalogReadRepository
from app.schemas.utawaku_recommend import TAG_LABELS
from app.services.avatar_assets import avatar_variants, public_base
from app.services.original_audio_tags import audio_tag_catalog, original_tag_selection

logger = logging.getLogger(__name__)

class CatalogRead:
    def __init__(self, session):
        self.repository = CatalogReadRepository(session)
        self._artists = None
        self._artist_by_id = {}
    @property
    def query_ms(self): return self.repository.query_ms
    @property
    def query_count(self): return self.repository.query_count

    def artists(self):
        if self._artists is None:
            self._artists = self.repository.artists()
            image_base = public_base()
            for artist in self._artists:
                artist["avatar_variants"] = avatar_variants(artist.get("spotify_image_url"), image_base)
        return self._artists
    def artist(self, artist_id):
        if self._artists is not None:
            return next((a for a in self._artists if a["id"] == artist_id), None)
        if artist_id not in self._artist_by_id:
            rows = self.repository.artists(artist_id=artist_id)
            artist = rows[0] if rows else None
            if artist is not None:
                artist["avatar_variants"] = avatar_variants(artist.get("spotify_image_url"), public_base())
            self._artist_by_id[artist_id] = artist
        return self._artist_by_id[artist_id]
    def stream_groups(self):
        return self.repository.stream_groups()

    def live_streams(self, offset, limit, include_upcoming=False):
        result = self.repository.live_streams(offset, limit, include_upcoming)
        image_base = public_base()
        for row in result['items']:
            row['avatar_variants'] = avatar_variants(row.get('avatar_url'), image_base)
        return result

    def lives(self, artist_id, offset, limit):
        result = self.repository.lives(artist_id,offset,limit)
        for row in result["items"]:
            row["artist_id"] = artist_id
        return result
    def covers(self, artist_id, offset, limit, order='latest'):
        return self.repository.covers(artist_id, offset, limit, order)
    def live(self, key): return self.repository.live(key)
    def explore_songs(self, **kwargs):
        from app.repositories.song_explore import explore
        single_artist = kwargs.pop('single_artist', False)  # utawaku/cover only; the router rejects originals
        if kwargs.get('kind') == 'original':
            from app.services.music_tags import MusicTagCatalogUnavailable, tag_rows
            try:
                kwargs['music_tags'] = tag_rows()
            except MusicTagCatalogUnavailable:
                if kwargs.get('genres') or kwargs.get('moods'):
                    raise
                kwargs['music_tags'] = []
            if kwargs.get('q'):
                kwargs['recording_ids'] = matching_title_answer_recordings(kwargs['q'])
            page = with_title_answers(explore(self.repository.session, repository=self.repository, **kwargs))
            if any(row.get('youtube_video_id') for row in page['items']):
                try:
                    estimates = audio_tag_catalog()
                except (OSError, UnicodeError, ValidationError):
                    logger.warning('Original audio tag catalog is unreadable')
                else:
                    for row in page['items']:
                        reviewed = [*row.get('genres', []), *row.get('moods', [])]
                        _, inferred = original_tag_selection(estimates, row.get('youtube_video_id'), reviewed)
                        row['audio_tags'] = [dict(value=tag, label=TAG_LABELS[tag]) for tag in inferred]
            return with_korean_names(self.repository.session, page, 'original')
        if kwargs.get('kind') == 'cover' and kwargs.get('q'):
            kwargs['song_keys'] = matching_cover_keys(self.repository.session, kwargs['q'])
        if single_artist:
            kwargs['only_keys'] = (single_artist_cover_keys if kwargs.get('kind') == 'cover'
                                   else single_artist_utawaku_keys)(self.repository.session)
        page = explore(self.repository.session, repository=self.repository, **kwargs)
        if kwargs.get('kind') == 'utawaku':
            page = with_artwork(self.repository.session, page)
        return with_korean_names(self.repository.session, page, kwargs.get('kind'))
    def cover_siblings(self, key, limit=100):
        """Covers whose title matches the same song as cover ``key`` (including it), most viewed first."""
        from sqlalchemy import text
        from app.repositories.song_explore import explore
        session = self.repository.session
        covers, _, _ = _cover_song_index(session)
        song_id = covers.get(int(key.split(':')[1]))
        if not song_id:
            return dict(song_id=None, song_title=None, song_title_ko=None, items=[])
        keys = [f'cover:{cover_id}' for cover_id, matched in covers.items() if matched == song_id]
        page = explore(session, repository=self.repository, kind='cover', agency='all', q='', order='high',
                       offset=0, limit=limit, only_keys=keys)
        title = session.execute(text('SELECT title_native,title_ko FROM songs WHERE id=:id'), {'id': song_id}).first()
        return dict(song_id=song_id, song_title=title and title[0], song_title_ko=title and title[1],
                    items=with_korean_names(session, page, 'cover')['items'])
    def song_performers(self, song_key, agency):
        from app.repositories.song_explore import performers
        return performers(self.repository, song_key, agency)
    def search_performers(self, q, agency='all', artist_id=None):
        return self.repository.search_performers(q,agency,artist_id)
    def search(self, q, offset, limit, artist_id=None, song_key=None, agency=None, artist_ids=None, start=None, end=None):
        return self.repository.search(q,offset,limit,artist_id,song_key,agency,artist_ids,start,end)
    def concerts(self, offset, limit, artist_id=None, start=None, end=None):
        return self._concert_dates(self.repository.concerts(offset,limit,artist_id,start,end))
    def concert(self, key):
        rows = self._concert_dates(self.repository.concerts(0,1,key=key))["items"]
        if not rows: return None
        rows[0]["ticket_windows"] = [
            {**w, "opens_at": w["opens_at"].isoformat() if w["opens_at"] else None,
             "closes_at": w["closes_at"].isoformat() if w["closes_at"] else None}
            for w in self.repository.concert_ticket_windows(key)]
        return rows[0]
    @staticmethod
    def _concert_dates(page):
        for row in page["items"]:
            value = row["starts_at"] or row.pop("event_date", None)
            row["starts_at"] = value.isoformat() if value else ""
        return page
    def albums(self, artist_id): return self.repository.albums(artist_id=artist_id)
    def album(self, key):
        rows = self.repository.albums(key=key)
        if not rows: return None
        rows[0]["tracks"] = self.repository.tracks(key)
        return rows[0]
    def lyrics(self, key): return self.repository.lyrics(key)

    def statistics(self, artist_id):
        rows, months = self.repository.statistic_rows(artist_id)
        songs, originals = [], {}
        rank, previous = 0, None
        for index,row in enumerate(rows):
            if previous != row["count"]: rank = index+1
            previous = row["count"]
            songs.append({"key":row["song_key"],"title":row["title"],"titleKo":row["title_ko"],
                          "artist":row["artist"],"artistKo":row["artist_ko"],
                          "searchText":row["search"],"count":row["count"],"rank":rank,"lastPerformedAt":row["last_date"]})
            for artist in row["originals"]:
                entry = originals.setdefault(artist["key"],{**artist,"count":0})
                entry["nameKo"] = entry.get("nameKo") or artist.get("nameKo")
                entry["count"] += row["count"]
        total = sum(s["count"] for s in songs)
        ranked = sorted(originals.values(),key=lambda a:(-a["count"],a["key"]))
        for artist in ranked: artist["percentage"] = artist["count"]/total*100 if total else 0
        return {"archives":sum(m["total"] for m in months),"archivesWithSetlist":sum(m["with_setlist"] for m in months),
                "performances":total,"uniqueSongs":len(songs),"uniqueArtists":len(ranked),"songs":songs,"artists":ranked,
                "activity":[{"month":m["month_key"],"count":m["activity_count"]} for m in months if m["month_key"] and m["activity_count"]]}


def with_title_answers(page):
    """Add the title quiz translation and reading (file answers plus hand edits) to original items."""
    from app.services.quiz_room_pool import title_answers
    answers = title_answers()
    for item in page['items']:
        found = answers.get(item.get('recording_id')) or answers.get(item.get('lyrics_recording_id')) or {}
        item['title_translation_ko'] = found.get('ko_translation')
        item['title_reading_ko'] = found.get('ko_reading')
    return page


def matching_title_answer_recordings(q):
    """Recording ids whose title quiz answers (Korean translation, reading, hanja reading, aliases) contain
    ``q``, compared like `matching_cover_keys`. These are the Korean titles shown on original items."""
    from app.services.cover_song_match import norm
    from app.services.quiz_room_pool import title_answers
    needle = norm(q)
    if len(needle) < MIN_SONG_QUERY:
        return []
    return sorted(recording_id for recording_id, found in title_answers().items()
                  if needle in norm(' '.join(filter(None, [found.get('ko_translation'), found.get('ko_reading'),
                                                           found.get('ko_hanja'), *(found.get('aliases') or [])]))))


_title_index: tuple[float, dict] | None = None


def _cover_title_index(session):
    """Song titles for matching cover video titles (same matcher as recommendations), cached 10 min."""
    global _title_index
    import time
    from app.repositories.utawaku_recommend import song_names
    from app.services.cover_song_match import build_title_index
    if _title_index is None or time.monotonic() - _title_index[0] > 600:
        _title_index = (time.monotonic(), build_title_index(song_names(session)))
    return _title_index[1]


_cover_songs: tuple[float, dict, dict, dict] | None = None
MIN_SONG_QUERY = 2  # normalized characters; shorter queries only use the title/singer ILIKE


def matching_cover_keys(session, q):
    """Cover keys (`cover:<id>`) whose matched song has ``q`` in its titles (including Korean) or its
    original artists' names (native, Korean, latin, aliases). Both sides are cached 10 min."""
    from app.services.cover_song_match import norm
    needle = norm(q)
    if len(needle) < MIN_SONG_QUERY:
        return []
    covers, _, texts = _cover_song_index(session)
    songs = {song_id for song_id, value in texts.items() if needle in value}
    return [f'cover:{cover_id}' for cover_id, song_id in covers.items() if song_id in songs]


_TITLE_ZERO_WIDTH = re.compile('[\u200b-\u200f\u2060\ufeff\ufe0f]')
_TITLE_BRACKETS = re.compile(r'[(\[【〔〈《<][^)\]】〕〉》>]*(?:[)\]】〕〉》>]|$)')
_TITLE_TILDE = re.compile(r'[~〜][^~〜]*(?:[~〜]|$)')
_TITLE_DASH = re.compile(r'\s[-‐–—―].*$|[-‐–—―][^-‐–—―]+[-‐–—―]\s*$')
_TITLE_SUFFIX = re.compile(r'\s*[/|]')


def base_title(title):
    """Comparison key for utawaku titles typed differently in setlists: width/case, zero-width marks, leading
    tildes, setlist numbers, bracketed or tilde subtitles, ' - ' tails and a trailing '/ artist' are dropped. Display stays as is;
    this only groups titles for counting. Falls back to the plain normalized title when nothing would be left."""
    from app.services.cover_song_match import norm
    plain = _TITLE_ZERO_WIDTH.sub('', unicodedata.normalize('NFKC', title or '')).strip()
    value = re.sub(r'^[^\w「『]+', '', plain)
    value = re.sub(r'^\d{1,3}\.\s*(?=[^\d\s])', '', value)  # setlist numbering: '15.テルーの唄'
    head, *rest = _TITLE_SUFFIX.split(value, maxsplit=1)
    if rest and len(norm(head)) >= 2:  # keeps '1/3の純情な感情'
        value = head
    for pattern in (_TITLE_BRACKETS, _TITLE_TILDE, _TITLE_DASH):
        stripped = pattern.sub(' ', value)
        if norm(stripped):
            value = stripped
    return norm(value) or norm(plain)


_utawaku_single: tuple[float, list[str]] | None = None


def single_artist_utawaku_keys(session):
    """Utawaku song keys whose base title (`base_title`) was sung by exactly one public catalog artist across
    every key with that title. Same-titled different songs count together (the filter errs toward excluding).
    Cached 10 min."""
    global _utawaku_single
    import time
    from collections import defaultdict
    from app.repositories.song_explore import utawaku_key_singers
    if _utawaku_single is None or time.monotonic() - _utawaku_single[0] > 600:
        rows = utawaku_key_singers(session)
        singers = defaultdict(set)
        titles = {}
        for key, title, artists in rows:
            titles[key] = base_title(title)
            singers[titles[key]].update(artists)
        _utawaku_single = (time.monotonic(), sorted(key for key, title in titles.items() if len(singers[title]) == 1))
    return _utawaku_single[1]


def single_artist_cover_keys(session):
    """Cover keys whose matched song was covered by exactly one artist across all covers. Covers whose title
    matches no song are left out: whether others covered the same song cannot be told."""
    from collections import defaultdict
    covers, singers, _ = _cover_song_index(session)
    by_song = defaultdict(set)
    for cover_id, song_id in covers.items():
        if song_id:
            by_song[song_id] |= singers[cover_id]
    return [f'cover:{cover_id}' for cover_id, song_id in covers.items()
            if song_id and len(by_song[song_id]) == 1]


def _cover_song_index(session):
    """(cover id -> matched song id, cover id -> credited singer names, song id -> normalized search text),
    cached 10 min."""
    global _cover_songs
    import time
    from app.repositories.cover_song_search import cover_titles, song_search_texts
    from app.services.cover_song_match import match_title, norm
    if _cover_songs is None or time.monotonic() - _cover_songs[0] > 600:
        index = _cover_title_index(session)
        rows = cover_titles(session)
        covers = {row['cover_id']: match_title(row['title'], index, exclude=row['singers']) for row in rows}
        singers = {row['cover_id']: set(row['singers']) for row in rows}
        texts = {song_id: norm(value) for song_id, value in song_search_texts(session).items()}
        _cover_songs = (time.monotonic(), covers, singers, texts)
    return _cover_songs[1:]


_YOUTUBE_ID = re.compile(r'[A-Za-z0-9_-]{11}')


def with_artwork(session, page):
    """Utawaku songs on this page get ``image_url``/``image_source``: the original's official MV
    thumbnail (``mv``), else its album cover (``album``, Spotify), else nothing (the card keeps its
    music-note placeholder). MV and album must be credited to one of the song's original
    artists (song_artists), so a VTuber's cover album that carries the song is not taken. Only songs matched to a song master have an original image.
    Display only; nothing is fetched or stored."""
    from sqlalchemy import text
    items = page['items']
    song_ids = [int(item['key'][5:]) for item in items if str(item.get('key', '')).startswith('song:')]
    found = {}
    if song_ids and session is not None:
        for song_id, video_id, cover in session.execute(text("""SELECT s.id,
              (SELECT v.platform_video_id FROM recordings r JOIN videos v ON v.id=r.official_video_id
                WHERE r.song_id=s.id AND r.archived_at IS NULL AND v.archived_at IS NULL
                  AND v.availability IN ('public','unlisted','unknown')
                  AND EXISTS(SELECT 1 FROM recording_artists ra JOIN song_artists sa ON sa.artist_id=ra.artist_id
                    WHERE ra.recording_id=r.id AND sa.song_id=s.id)
                ORDER BY v.published_at NULLS LAST,r.id LIMIT 1),
              (SELECT a.cover_image_url FROM recordings r JOIN album_tracks t ON t.recording_id=r.id
                JOIN albums a ON a.id=t.album_id
                WHERE r.song_id=s.id AND r.archived_at IS NULL AND a.archived_at IS NULL
                  AND a.cover_image_url LIKE 'https://%'
                  AND EXISTS(SELECT 1 FROM album_artists aa JOIN song_artists sa ON sa.artist_id=aa.artist_id
                    WHERE aa.album_id=a.id AND sa.song_id=s.id)
                ORDER BY a.release_year NULLS LAST,a.release_month NULLS LAST,a.release_day NULLS LAST,a.id LIMIT 1)
            FROM songs s WHERE s.id=ANY(:ids)"""), {'ids': song_ids}).all():
            if video_id and _YOUTUBE_ID.fullmatch(video_id):
                found[song_id] = (f'https://i.ytimg.com/vi/{video_id}/mqdefault.jpg', 'mv')
            elif cover:
                found[song_id] = (cover, 'album')
    for item in items:
        key = str(item.get('key', ''))
        image = found.get(int(key[5:])) if key.startswith('song:') else None
        item['image_url'], item['image_source'] = image or (None, None)
    return page


def with_korean_names(session, page, kind):
    """Add `artist_name_ko` (singers' Korean names; utawaku: original artists'), for covers `song_title_ko`
    (Korean title of the song matched from the video title) and for utawaku songs one artist sang in the
    current scope `singer_name`/`singer_name_ko`. Display only; nothing is stored."""
    from sqlalchemy import text
    items = page['items']
    if kind not in ('cover', 'original', 'utawaku', 'acoustic') or not items or session is None:
        return page
    if kind == 'utawaku':
        ids = [item['singer_id'] for item in items if item.get('singer_id')]
        singers = {row[0]: row[1:] for row in session.execute(text(
            'SELECT id,name_native,name_ko FROM artists WHERE id=ANY(:ids)'), {'ids': ids}).all()} if ids else {}
        for item in items:
            item['singer_name'], item['singer_name_ko'] = singers.get(item.pop('singer_id', None), (None, None))
    split = lambda value: [part for part in (value or '').split(' · ') if part]
    names = {name for item in items for name in split(item.get('artist_name'))}
    korean = dict(session.execute(text("""SELECT DISTINCT ON (name_native) name_native,name_ko FROM artists
        WHERE name_native=ANY(:names) AND archived_at IS NULL AND name_ko IS NOT NULL
        ORDER BY name_native,show_in_catalog DESC,id"""), {'names': list(names)}).all()) if names else {}
    for item in items:
        parts = split(item.get('artist_name'))
        item['artist_name_ko'] = (' · '.join(korean.get(p, p) for p in parts)
                                  if any(p in korean for p in parts) else None)
    if kind == 'cover':
        from app.services.cover_song_match import match_title
        index = _cover_title_index(session)
        matched = {item['key']: match_title(item['title'], index, exclude=split(item.get('artist_name')))
                   for item in items}
        ids = [sid for sid in matched.values() if sid]
        titles = dict(session.execute(text("""SELECT id,title_ko FROM songs WHERE id=ANY(:ids)
            AND title_ko IS NOT NULL"""), {'ids': ids}).all()) if ids else {}
        for item in items:
            item['song_title_ko'] = titles.get(matched[item['key']])
    return page
