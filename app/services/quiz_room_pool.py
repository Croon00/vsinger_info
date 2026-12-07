"""Clips for the multiplayer "title quiz" rooms (beta, 2026-12-01).

Three sources, chosen by the host:
- original: original songs with an official-channel MV, the same list as the world cup's "MV만" scope
  (`explore_songs(kind='original', published_only=True, mv_only=True)`), public videos with a known length.
- cover: singers' own solo cover videos, the "누가 불렀게?" cover pool (`quiz.cover_data`), only covers whose
  title matched a song. The year is the video's YouTube publish year.
- utawaku: solo setlist rows of public singing streams outside collab streams, the "누가 불렀게?" rules;
  up to six singers per song. The clip stays inside the song; the year is the stream's broadcast year.
Nothing is written; each list is cached in process memory for 10 minutes.

Difficulty (covers and utawaku, 2026-12-07): how many catalog singers sang the song in that source (covers: solo
cover videos in the pool; utawaku: every playable solo setlist take, not only the six kept per song). Songs many
singers sang are easy, songs one or two sang are hard (`DIFFICULTY_SINGERS`).

In the chat mode players type the title in the room chat; the choice mode also gets four options. Accepted answers per recording come from
`app/resources/quiz/original_title_answers.json` (clean title, Korean translation and reading, aliases;
unreviewed model-written data used only for judging), with hand edits in `quiz_title_answers` (revision 010)
replacing the same recordings; see app/services/quiz_title_answers.py. Songs without that data are asked only when their
title can be typed as is (no kana or kanji).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
import logging
from pathlib import Path
import random
import re
import time
import unicodedata
from threading import Lock

from sqlalchemy import text

from app.repositories import quiz as quiz_repository
from app.services import quiz as quiz_service
from app.services.catalog_read import CatalogRead

TTL_SECONDS = 600
# Agencies that can be picked on their own, like "누가 불렀게?"; every other singer (other agencies and
# independents) is in the OTHER group. Single singers of any group can also be picked and mixed.
SELECTABLE_AGENCIES = ('KAMITSUBAKI', 'RK Music', 'RIOT MUSIC', 'Re:AcT')
OTHER = 'others'
GROUPS = (*SELECTABLE_AGENCIES, OTHER)
MAX_PICKED_ARTISTS = 500
MIN_SONGS = 4
INTRO_SECONDS = 15
OUTRO_SECONDS = 10
ANSWERS_FILE = Path(__file__).resolve().parents[1] / 'resources/quiz/original_title_answers.json'
# Same fields keyed by song_id, for covers and utawaku songs that have no recording to hang answers on
# (songs seeded from setlists, 2026-12-06). Used only when the song's recording has no answers.
SONG_ANSWERS_FILE = Path(__file__).resolve().parents[1] / 'resources/quiz/song_title_answers.json'
# Clips the embedded player cannot play (not embeddable, KR-blocked, age-restricted), checked with
# scripts/check_quiz_room_playback.py; they are never asked.
UNPLAYABLE_FILE = Path(__file__).resolve().parents[1] / 'resources/quiz/unplayable_videos.json'
FUZZY_MIN_LENGTH = 5  # answers this long accept one typo
SOURCES = ('original', 'cover', 'utawaku')
# What players name: the song title, or (covers and utawaku, where many singers sing the same song) the singer.
TARGETS = ('title', 'singer')
UTAWAKU_PER_SONG = 6      # singers kept per song (one random stream each)
UTAWAKU_MIN_SECONDS = 30  # shortest usable song segment in a stream
UTAWAKU_FALLBACK_LISTEN = 30  # segment length when the stream gives no end, length or next song
# Singer-count bounds (inclusive, None = no upper bound) per difficulty. Picked from the 2026-12-07 askable titles:
# covers 1,227 (one singer 621, 2-3: 393, 4+: 213), utawaku 3,085 (quartiles 2 / 6 / 14 singers).
DIFFICULTIES = ('random', 'easy', 'normal', 'hard')
DIFFICULTY_SINGERS = {
    'cover': dict(easy=(4, None), normal=(2, 3), hard=(1, 1)),
    'utawaku': dict(easy=(10, None), normal=(3, 9), hard=(1, 2)),
}
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Song:
    video_id: str
    recording_id: int | None
    title: str
    title_ko: str | None
    artist: str
    artist_ids: frozenset[int]
    agencies: frozenset[str]
    duration: int
    artist_names: tuple[str, ...] = ()  # every name and alias of the singers, for the singer bonus
    year: int | None = None  # MV/cover publish year or stream broadcast year, for the year bonus
    offset: int = 0  # where the song starts in the video (utawaku: setlist time)
    aliases: tuple[str, ...] = ()  # song aliases, accepted as titles
    original_artist: str | None = None  # covers and utawaku: who released the song
    artist_ko: str | None = None  # Korean name(s) of the singers, same order as `artist`
    groups: frozenset[str] = frozenset()  # GROUPS the singers belong to (OTHER for unknown singers)
    avatar_url: str | None = None  # covers and utawaku: the singer's profile image (singer options)
    genres: frozenset[str] = frozenset()  # covers and utawaku: quiz_service.SINGER_GENRES of the song
    song_id: int | None = None  # covers and utawaku: song master id (song-keyed answers)
    singers: int = 0  # covers and utawaku: how many singers sang this song in the source (difficulty)

    @property
    def key(self) -> str:
        return normalize(self.title)


def normalize(value: str) -> str:
    return re.sub(r'[\s\W_]+', '', (value or '').casefold())


_cache: dict[str, tuple[float, list[Song]]] = {}
_lock = Lock()


def load(session, source: str = 'original', now: float | None = None, include_unplayable: bool = False) -> list[Song]:
    """Clips of one source, cached for TTL_SECONDS; unplayable videos are left out unless asked for."""
    now = time.monotonic() if now is None else now
    with _lock:
        cached = _cache.get(source)
    if cached and now - cached[0] < TTL_SECONDS:
        songs = cached[1]
    else:
        songs = _LOADERS[source](session)
        with _lock:
            _cache[source] = (now, songs)
    if include_unplayable:
        return songs
    blocked = unplayable_videos()
    return [song for song in songs if song.video_id not in blocked] if blocked else songs


@lru_cache(maxsize=2)
def _load_unplayable(path: str, mtime: int) -> frozenset[str]:
    return frozenset(json.loads(Path(path).read_text(encoding='utf-8')).get('items', {}))


def unplayable_videos() -> frozenset[str]:
    try:
        return _load_unplayable(str(UNPLAYABLE_FILE), UNPLAYABLE_FILE.stat().st_mtime_ns)
    except FileNotFoundError:
        return frozenset()


def _artists(session) -> dict[int, dict]:
    """artist_id -> native name, Korean name, agency, profile image and every name/alias (singer bonus answers)."""
    rows = session.execute(text('''SELECT a.id,a.name_native,a.name_ko,g.name_native,a.avatar_url,
            ARRAY_REMOVE(ARRAY[a.name_ko,a.name_latin] || ARRAY(SELECT al.alias FROM artist_aliases al
              WHERE al.artist_id=a.id), NULL) FROM artists a
            LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL WHERE a.archived_at IS NULL'''))
    return {artist_id: dict(name=name, name_ko=name_ko, agency=agency, avatar_url=avatar_url or None,
                            names=tuple(dict.fromkeys([name, *(others or [])])))
            for artist_id, name, name_ko, agency, avatar_url, others in rows}


def group_of(agency: str | None) -> str:
    return agency if agency in SELECTABLE_AGENCIES else OTHER


def song_groups(song: Song) -> frozenset[str]:
    if song.groups:
        return song.groups
    return frozenset(a for a in song.agencies if a in SELECTABLE_AGENCIES) or frozenset({OTHER})


def _song_info(session, song_ids) -> dict[int, dict]:
    """Song master title, Korean title, aliases, original singer and the recording that has answer data."""
    songs = quiz_repository.songs(session, song_ids)
    aliases = quiz_repository.song_aliases(session, song_ids)
    answer_recordings = quiz_repository.recording_songs(session, list(title_answers()))
    genres = quiz_service.song_genre_map()
    return {song_id: dict(row, aliases=tuple(aliases.get(song_id, ())), genres=genres.get(song_id, frozenset()),
                          recording_id=answer_recordings.get(song_id)) for song_id, row in songs.items()}


def _sung(song: dict, artist: dict, artist_id: int, **fields) -> Song:
    return Song(recording_id=song['recording_id'], title=song['title'], title_ko=song['title_ko'],
                artist=artist['name'], artist_ko=artist.get('name_ko'), artist_ids=frozenset({artist_id}),
                agencies=frozenset({artist['agency']} - {None}), artist_names=artist['names'],
                groups=frozenset({group_of(artist['agency'])}), avatar_url=artist.get('avatar_url'),
                aliases=song['aliases'], original_artist=song['original_artist'],
                genres=song.get('genres', frozenset()), song_id=song.get('id'), **fields)


def _load_cover(session) -> list[Song]:
    covers = [(artist_id, cover) for artist_id, items in quiz_service.cover_data(session).items()
              for cover in items if cover['song_id']]
    artists = _artists(session)
    info = _song_info(session, {cover['song_id'] for _, cover in covers})
    years = quiz_repository.video_years(session, {cover['video_id'] for _, cover in covers})
    singers: dict[int, set[int]] = {}
    for artist_id, cover in covers:
        if artist_id in artists:
            singers.setdefault(cover['song_id'], set()).add(artist_id)
    return [_sung(info[cover['song_id']], artists[artist_id], artist_id, video_id=cover['video_id'],
                  duration=int(cover['duration']), year=years.get(cover['video_id']),
                  singers=len(singers[cover['song_id']]))
            for artist_id, cover in covers if cover['song_id'] in info and artist_id in artists]


def _load_utawaku(session) -> list[Song]:
    rows = quiz_repository.utawaku_room_rows(session, quiz_service.collab_archives(session), UTAWAKU_PER_SONG)
    artists = _artists(session)
    info = _song_info(session, {row['song_id'] for row in rows})
    counts = quiz_repository.song_singer_counts(session, sorted(unplayable_videos()))
    songs = []
    for row in rows:
        if row['song_id'] not in info or row['artist_id'] not in artists:
            continue
        row = dict(row, song_seconds=int(row['song_seconds']) if row['song_seconds'] is not None else None)
        length = quiz_service._singer_playback_end(row, UTAWAKU_FALLBACK_LISTEN) - row['start_seconds']
        if length < UTAWAKU_MIN_SECONDS:
            continue
        songs.append(_sung(info[row['song_id']], artists[row['artist_id']], row['artist_id'],
                           video_id=row['video_id'], duration=int(length), offset=int(row['start_seconds']),
                           year=row['broadcast_year'], singers=counts.get(row['song_id'], 1)))
    return songs


def _load_original(session) -> list[Song]:
    items = CatalogRead(session).explore_songs(kind='original', agency='all', q='', order='name', offset=0,
                                               limit=1_000_000, published_only=True, mv_only=True)['items']
    video_ids = sorted({i['youtube_video_id'] for i in items if i.get('youtube_video_id')})
    durations = quiz_repository.public_video_durations(session, video_ids)
    years = quiz_repository.video_years(session, video_ids)
    artists = _artists(session)
    by_name: dict[str, list[tuple[int, str | None]]] = {}
    for artist_id, artist in artists.items():
        by_name.setdefault(artist['name'], []).append((artist_id, artist['agency']))
    songs, seen = [], set()
    for item in items:
        video_id, title = item.get('youtube_video_id'), (item.get('title') or '').strip()
        duration = durations.get(video_id)
        if not video_id or video_id in seen or not title or not duration or duration < 60:
            continue
        seen.add(video_id)
        names = [name for name in (item.get('artist_name') or '').split(' · ') if name]
        matched = [m for name in names for m in by_name.get(name, [])]
        korean = [next((artists[a]['name_ko'] for a, _ in by_name.get(name, []) if artists[a].get('name_ko')), name)
                  for name in names]
        songs.append(Song(video_id=video_id, recording_id=item.get('recording_id'), title=title, title_ko=(item.get('title_ko') or '').strip() or None,
                          artist=' · '.join(names), artist_ids=frozenset(a for a, _ in matched),
                          artist_ko=' · '.join(korean) if korean != names else None,
                          agencies=frozenset(g for _, g in matched if g), duration=int(duration),
                          # A credited name without an artist row counts as OTHER.
                          groups=frozenset({group_of(g) for _, g in matched}
                                           | ({OTHER} if any(not by_name.get(n) for n in names) else set())),
                          artist_names=tuple(dict.fromkeys([*names, *(n for a, _ in matched for n in artists[a]['names'])])),
                          year=years.get(video_id)))
    return songs


_LOADERS = dict(original=_load_original, cover=_load_cover, utawaku=_load_utawaku)


def summary(songs: list[Song], artists: dict[int, dict] | None = None) -> dict:
    """Distinct askable titles (a cover or utawaku song has many clips but is asked once per round),
    per group and per singer. `artists` (id -> name, name_ko, agency) names the singers; others are left out."""
    answers = title_answers()
    askable = [s for s in songs if answer_entry(s, answers) is not None]
    per_artist: dict[int, set[str]] = {}
    for song in askable:
        for artist_id in song.artist_ids:
            per_artist.setdefault(artist_id, set()).add(song.key)
    singers = [dict(id=artist_id, name=artists[artist_id]['name'], name_ko=artists[artist_id].get('name_ko'),
                    group=group_of(artists[artist_id]['agency']), agency=artists[artist_id]['agency'],
                    count=len(keys))
               for artist_id, keys in per_artist.items() if artists and artist_id in artists]
    singers.sort(key=lambda a: (-a['count'], a['name']))
    return dict(total=len({s.key for s in askable}), min_songs=MIN_SONGS, agencies=[
        dict(name=name, count=len({s.key for s in askable if name in song_groups(s)})) for name in GROUPS],
        artists=singers)


def by_genre(songs: list[Song], genres: list[str] | None = None) -> list[Song]:
    """Songs of any of ``genres`` (covers and utawaku, 2026-12-05); everything when none is picked."""
    picked = set(genres or ())
    return [s for s in songs if s.genres & picked] if picked else list(songs)


def difficulty_of(song: Song, source: str) -> str | None:
    """easy / normal / hard by how many singers sang the song; None for originals."""
    for level, (low, high) in DIFFICULTY_SINGERS.get(source, {}).items():
        if song.singers >= low and (high is None or song.singers <= high):
            return level
    return None


def by_difficulty(songs: list[Song], source: str, difficulty: str = 'random') -> list[Song]:
    """Songs of one difficulty (covers and utawaku); everything for 'random' or originals."""
    if difficulty == 'random' or source not in DIFFICULTY_SINGERS:
        return list(songs)
    return [s for s in songs if difficulty_of(s, source) == difficulty]


def difficulty_counts(songs: list[Song], source: str) -> list[dict]:
    """Askable titles per difficulty (covers and utawaku), for the setup screen; empty for originals."""
    if source not in DIFFICULTY_SINGERS:
        return []
    answers = title_answers()
    keys: dict[str, set[str]] = {level: set() for level in DIFFICULTY_SINGERS[source]}
    for song in songs:
        level = difficulty_of(song, source)
        if level and answer_entry(song, answers) is not None:
            keys[level].add(song.key)
    return [dict(name=level, count=len(found)) for level, found in keys.items()]


def scoped(songs: list[Song], agencies: list[str], artists: list[int] | None = None,
           genres: list[str] | None = None, source: str = 'original', difficulty: str = 'random') -> list[Song]:
    """Songs of the picked groups or of the picked singers (either matches), then of the picked genres and
    difficulty; everything when nothing is picked."""
    songs = by_difficulty(by_genre(songs, genres), source, difficulty)
    groups, picked = set(agencies), set(artists or ())
    if not groups and not picked:
        return list(songs)
    return [s for s in songs if song_groups(s) & groups or s.artist_ids & picked]


def artist_names(session) -> dict[int, dict]:
    """artist_id -> native name, Korean name and agency, for the setup screen."""
    rows = session.execute(text("""SELECT a.id,a.name_native,a.name_ko,g.name_native FROM artists a
            LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL WHERE a.archived_at IS NULL"""))
    return {artist_id: dict(name=name, name_ko=name_ko, agency=agency) for artist_id, name, name_ko, agency in rows}


def clip_start(song: Song, listen: int, rng: random.Random) -> int:
    """A start inside the song body: skip the intro and keep the listening window before the outro."""
    latest = song.duration - OUTRO_SECONDS - listen
    if latest <= INTRO_SECONDS:
        return song.offset + max(0, min(INTRO_SECONDS, song.duration - listen))
    # Mostly the first half, where the hook usually is, sometimes later.
    upper = INTRO_SECONDS + (latest - INTRO_SECONDS) * (0.6 if rng.random() < 0.75 else 1.0)
    return song.offset + int(rng.uniform(INTRO_SECONDS, upper))


def normalize_answer(value: str) -> str:
    """Compare typed answers ignoring width, case, spaces, punctuation and katakana/hiragana."""
    text = unicodedata.normalize('NFKC', value or '').casefold()
    out = []
    for ch in text:
        if not unicodedata.category(ch)[0] in 'LN':
            continue
        if 'ァ' <= ch <= 'ヶ':  # katakana -> hiragana
            ch = chr(ord(ch) - 0x60)
        out.append(ch)
    return ''.join(out)


CHOSEONG = 'ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ'


def initials(value: str) -> str:
    """Hangul syllables to their first consonants (미라이 쇼메이 -> ㅁㄹㅇ ㅅㅁㅇ); other characters stay."""
    return ''.join(CHOSEONG[(ord(ch) - 0xAC00) // 588] if '\uac00' <= ch <= '\ud7a3' else ch
                   for ch in value or '')


_HANGUL = re.compile('[가-힣]')


def hints(display: dict) -> list[dict]:
    """First consonants of the reading and of the translation (or Korean title); all are accepted answers.
    Only Korean text is hinted: initials of a Latin title would be the title itself."""
    rows = []
    reading = display.get('ko_reading')
    if reading:
        rows.append(dict(label='독음', text=initials(reading)))
    translation = display.get('ko_translation') or display.get('title_ko')
    if translation and normalize_answer(translation) != normalize_answer(reading or ''):
        rows.append(dict(label='번역' if display.get('ko_translation') else '한국어 제목', text=initials(translation)))
    return [row for row in rows if _HANGUL.search(display.get('ko_reading') if row['label'] == '독음'
                                                   else translation)]


def _within_one_edit(a: str, b: str) -> bool:
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = j = 0
    edited = False
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            i += 1
            j += 1
            continue
        if edited:
            return False
        edited = True
        if len(a) == len(b):
            i += 1
        j += 1
    return True


def is_correct(typed: str, answers: list[str]) -> bool:
    """Exact match after normalizing; answers of five or more characters accept one typo."""
    guess = normalize_answer(typed)
    if not guess:
        return False
    return any(guess == answer or (len(answer) >= FUZZY_MIN_LENGTH and _within_one_edit(guess, answer))
               for answer in answers)


@lru_cache(maxsize=4)
def _load_answers(path: str, mtime: int) -> dict[int, dict]:
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    return {int(key): value for key, value in data['items'].items()}


def file_title_answers() -> dict[int, dict]:
    try:
        return _load_answers(str(ANSWERS_FILE), ANSWERS_FILE.stat().st_mtime_ns)
    except FileNotFoundError:
        logger.error('Quiz title answers are missing from the application resources')
        return {}


def song_title_answers() -> dict[int, dict]:
    """song_id -> answers for songs without recording answers; empty when the file is absent."""
    try:
        return _load_answers(str(SONG_ANSWERS_FILE), SONG_ANSWERS_FILE.stat().st_mtime_ns)
    except FileNotFoundError:
        return {}


def title_answers() -> dict[int, dict]:
    """Resource file answers with hand edits (`quiz_title_answers`) replacing the same recordings."""
    from app.services import quiz_title_answers
    return quiz_title_answers.merged(file_title_answers(), quiz_title_answers.edited_answers())


def clear_cache() -> None:
    with _lock:
        _cache.clear()


_UNTYPEABLE = re.compile('[぀-ヿ㐀-鿿豈-﫿]')  # hiragana, katakana, kanji
_BRACKETED = re.compile(r'\s*[(（\[［【〖「『][^)）\]］】〗」』]*[)）\]］】〗」』]\s*')


def answer_entry(song: Song, answers: dict[int, dict]) -> dict | None:
    """Display fields and normalized accepted answers for a song, or None when it cannot be asked."""
    data = answers.get(song.recording_id) if song.recording_id is not None else None
    if data is None and song.song_id is not None:
        data = song_title_answers().get(song.song_id)
    typeable = [v for v in (song.title, song.title_ko, *song.aliases) if v and not _UNTYPEABLE.search(v)]
    if data is None and not typeable:
        return None
    clean = (data or {}).get('clean_title') or song.title
    translation = (data or {}).get('ko_translation')
    reading = (data or {}).get('ko_reading')
    hanja = (data or {}).get('ko_hanja')  # Korean reading of a kanji-only title: 透影 -> 투영
    raw = [v for v in (song.title, clean, song.title_ko, translation, reading, hanja,
                       *((data or {}).get('aliases') or []), *song.aliases) if v]
    # Also accept each form without bracketed subtitles, e.g. "(… Remix)" or "(St. Elmo's fire)".
    accepted = sorted({normalize_answer(f) for v in raw for f in (v, _BRACKETED.sub(' ', v))} - {''})
    if not accepted:
        return None
    return dict(display=dict(title=song.title, clean_title=clean, title_ko=song.title_ko,
                             ko_translation=translation, ko_reading=reading, ko_hanja=hanja),
                answers=accepted)


def distractors(answer: Song, candidates: list[Song], rng: random.Random, count: int = 3) -> list[Song]:
    """Same singer first, then same agency, then anyone; titles never repeat the answer or each other."""
    used = {answer.key}
    groups = [
        [s for s in candidates if s.artist_ids & answer.artist_ids],
        [s for s in candidates if s.agencies & answer.agencies],
        list(candidates),
    ]
    picked: list[Song] = []
    for group in groups:
        rng.shuffle(group)
        for song in group:
            if len(picked) == count:
                return picked
            if song.key and song.key not in used:
                used.add(song.key)
                picked.append(song)
    return picked


def singer_distractors(answer: Song, songs: list[Song], rng: random.Random, count: int = 3) -> list[Song]:
    """Other singers, one clip each: those who also sang this song first (the title gives nothing away),
    then singers of the same group, then anyone."""
    groups = song_groups(answer)
    tiers = [
        [s for s in songs if s.key == answer.key],
        [s for s in songs if song_groups(s) & groups],
        list(songs),
    ]
    used, picked = {answer.artist}, []
    for tier in tiers:
        rng.shuffle(tier)
        for song in tier:
            if len(picked) == count:
                return picked
            if song.artist not in used:
                used.add(song.artist)
                picked.append(song)
    return picked


def _singer_label(song: Song) -> str:
    return f'{song.artist} ({song.artist_ko})' if song.artist_ko and song.artist_ko != song.artist else song.artist


def draw(songs: list[Song], *, count: int, listen: int, rng: random.Random,
         answers: dict[int, dict] | None = None, target: str = 'title') -> list[dict]:
    """Questions with accepted chat answers and four options (choice mode); one clip per title, singers
    spread as evenly as possible. `target='singer'` asks who sings the clip: the title is shown, the
    singer's names are the answers and the options are four singers."""
    answers = title_answers() if answers is None else answers
    by_title: dict[str, tuple[Song, dict]] = {}
    for song in rng.sample(songs, len(songs)):
        if song.key in by_title:
            continue
        entry = answer_entry(song, answers)
        if entry is not None:
            by_title[song.key] = (song, entry)
    unique = list(by_title.values())
    if len(unique) < MIN_SONGS:
        raise ValueError('not_enough_songs')
    if target == 'singer' and len({s.artist for s in songs}) < 2:
        raise ValueError('not_enough_songs')  # one singer: nothing to tell apart
    # Round-robin over singers so one prolific singer does not fill the round.
    by_artist: dict[str, list[tuple[Song, dict]]] = {}
    for pair in unique:
        by_artist.setdefault(pair[0].artist, []).append(pair)
    queues = list(by_artist.values())
    rng.shuffle(queues)
    picked: list[tuple[Song, dict]] = []
    while len(picked) < min(count, len(unique)):
        for queue in queues:
            if queue and len(picked) < count:
                picked.append(queue.pop())
    rng.shuffle(picked)
    entries = {song.key: entry for song, entry in unique}
    candidates = [song for song, _ in unique]
    questions = []
    for song, entry in picked:
        display = entry['display']
        names = sorted({normalize_answer(n) for n in song.artist_names or song.artist.split(' · ')} - {''})
        question = dict(
            video_id=song.video_id,
            clip_start=clip_start(song, listen, rng),
            listen_seconds=min(listen, song.duration),
            year=song.year,
            target=target,
            song=dict(**display, artist=song.artist, artist_ko=song.artist_ko, year=song.year,
                      video_id=song.video_id, original_artist=song.original_artist),
        )
        if target == 'singer':
            options = [song, *singer_distractors(song, songs, rng)]
            rng.shuffle(options)
            question.update(
                answers=names,
                # Chat-mode hint near the end: first consonants of the singer's Korean name.
                hint=[dict(label='이름', text=initials(song.artist_ko))]
                if song.artist_ko and _HANGUL.search(song.artist_ko) else [],
                artist_answers=[],  # the singer is the answer, not a partial one
                correct=options.index(song),
                options=[dict(title=o.artist, title_ko=o.artist_ko, artist='', artist_ko=None,
                              ko_translation=None, ko_reading=None, original_artist=None,
                              avatar_url=o.avatar_url) for o in options],
                # The song is shown while answering.
                prompt=dict(title=display['clean_title'], ko_translation=display['ko_translation'] or song.title_ko,
                            ko_reading=display['ko_reading'], original_artist=song.original_artist),
            )
        else:
            options = [song, *distractors(song, candidates, rng)]
            rng.shuffle(options)
            question.update(
                answers=entry['answers'],
                # Chat-mode hint near the end: first consonants of the reading and translation.
                hint=hints(display),
                # Chat-mode partial points: any name or alias of a singer, and the publish year.
                artist_answers=names,
                correct=options.index(song),
                # Each option shows its Korean translation/reading (answer data), and who released the
                # song (covers and utawaku: the original singer, since every option has the same singer).
                options=[dict(title=entries[o.key]['display']['clean_title'], title_ko=o.title_ko, artist=o.artist,
                              artist_ko=o.artist_ko, ko_translation=entries[o.key]['display']['ko_translation'],
                              ko_reading=entries[o.key]['display']['ko_reading'], original_artist=o.original_artist)
                         for o in options],
            )
        questions.append(question)
    return questions
