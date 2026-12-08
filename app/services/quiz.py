"""Quiz logic: taste-type matching and listening-quiz rounds. Reads only; no writes or provider calls.

Taste profiles reuse the utawaku recommendation index (``app/services/utawaku_recommend.py``): the
same performance counts, eligible singers and song tags (``utawaku_song_tags.json``, an unreviewed
estimate list). Each song's tags are folded into four quiz axes. An artist's profile is how far
their repertoire leans toward each pole compared with the other eligible artists, so a population
that sings mostly ballads does not make every artist look "calm".
"""
from collections import Counter, defaultdict
import logging
import math
import random
import re
from threading import Lock
import time

from app.repositories import quiz as repository
from app.repositories import utawaku_recommend as recommend_repository
from app.services.cover_song_match import build_title_index, match_title
from app.schemas.quiz import AXES
from app.schemas.utawaku_recommend import ALL_TAGS, TAG_LABELS
from app.services import utawaku_recommend

TTL_SECONDS = 600
MIN_LABELED_PERFORMANCES = 30  # performances of songs with axis tags an artist needs to be compared
SINGER_MIN_PERFORMANCES = 20
# Cover quiz: every singer with at least one playable solo cover (2026-12-01 user request).
COVER_MIN_COVERS = 1
# Listening time before answering, by difficulty (2026-11-30 user request: easy ~2 min, normal 1 min, hard 30 s).
SINGER_LISTEN_SECONDS = {'easy': 120, 'normal': 60, 'hard': 30}
# Where the listening window starts within the song: beginning, middle, near the end. Rotated so a round
# mixes them. A song with less than SINGER_MIN_CLIP_ROOM seconds to spare always starts at the beginning.
SINGER_CLIP_POSITIONS = (0, 0.5, 0.9)
SINGER_MIN_CLIP_ROOM = 15
MAX_INFERRED_SONG_SECONDS = 180
ARTIST_MATCHES = 3
ARTIST_SONGS = 3  # representative songs per matched singer
ARTIST_SONG_CANDIDATES = 10  # looked up so songs without a public archive can give way
# Hikigatari preference (-1..1) blends into the match score with up to this weight (scaled by its square). A singer's fit is
# their 弾き語り share, saturating at HIKIGATARI_FULL_SHARE (or its complement for a negative answer).
HIKIGATARI_WEIGHT = 0.3
HIKIGATARI_FULL_SHARE = 0.5
TYPE_SONGS = 8
ORIGINAL_TASTE_AXES = ('energy', 'mood', 'sound')
ORIGINAL_ARTIST_MIN_SONGS = 3
TASTE_STYLE_WEIGHT = 0.3
TASTE_STYLE_QUESTIONS = 2
# (first pole tags, second pole tags) per axis, in type-code order. Tag keys: app/schemas/utawaku_recommend.py
AXIS_TAGS: dict[str, tuple[set[str], set[str]]] = {
    'energy': ({'calm'}, {'upbeat', 'powerful', 'grand'}),
    'mood': ({'bright', 'warm', 'healing'}, {'melancholic', 'dark'}),
    'origin': ({'anime', 'vocaloid'}, {'jpop'}),
    'sound': ({'band', 'piano', 'acoustic', 'orchestral'}, {'electronic'}),
}
logger = logging.getLogger(__name__)
_cache: dict[str, tuple[float, object]] = {}
_lock = Lock()


class QuizUnavailable(RuntimeError):
    """The quiz cannot be built from the current data (e.g. too few artists in scope)."""


def _cached(key, build):
    with _lock:
        hit = _cache.get(key)
        if hit and time.monotonic() - hit[0] < TTL_SECONDS:
            return hit[1]
    value = build()
    with _lock:
        _cache[key] = (time.monotonic(), value)
    return value


def song_vector(tags) -> list[float | None]:
    """Axis values in [-1, 1] from a song's tags; None when the song has no tag on that axis.

    Origin: an anime tie-in or vocaloid song counts as anime/vocaloid even when also tagged J-POP.
    Other axes use the balance of tags on each side (e.g. band + electronic → 0).
    """
    tags = set(tags)
    vector = []
    for axis, (first, second) in AXIS_TAGS.items():
        neg, pos = len(tags & first), len(tags & second)
        if axis == 'origin' and neg:
            pos = 0
        vector.append((pos - neg) / (pos + neg) if neg + pos else None)
    return vector


def song_code(vector) -> str:
    return ''.join('-' if not value else pos if value > 0 else neg
                   for value, (neg, pos) in zip(vector, AXES.values()))


def type_code(scores: list[float]) -> str:
    return ''.join(pos if score >= 0 else neg for score, (neg, pos) in zip(scores, AXES.values()))


def build_profiles(counts, vectors, min_labeled=MIN_LABELED_PERFORMANCES):
    """Relative 4-axis leaning per artist in [-1, 1] from (artist, song, n) counts."""
    sums = defaultdict(lambda: [[0.0, 0] for _ in AXES])
    totals = defaultdict(int)
    for artist_id, song_id, n in counts:
        vector = vectors.get(song_id)
        if not vector or all(value is None for value in vector):
            continue
        totals[artist_id] += n
        for axis, value in enumerate(vector):
            if value is not None:
                sums[artist_id][axis][0] += value * n
                sums[artist_id][axis][1] += n
    means = {artist: [total / count if count else 0.0 for total, count in axes]
             for artist, axes in sums.items() if totals[artist] >= min_labeled}
    if not means:
        return {}, totals
    profiles = {artist: [0.0] * len(AXES) for artist in means}
    for axis in range(len(AXES)):
        values = [m[axis] for m in means.values()]
        mean = sum(values) / len(values)
        spread = math.sqrt(sum((v - mean) ** 2 for v in values) / len(values)) or 1.0
        for artist, m in means.items():
            profiles[artist][axis] = max(-1.0, min(1.0, (m[axis] - mean) / (1.5 * spread)))
    return profiles, totals


def similarity(user: list[float], profile: list[float]) -> float:
    """Cosine similarity mapped to 0..1 (0.5 when either side has no leaning)."""
    dot = sum(u * p for u, p in zip(user, profile))
    norm = math.sqrt(sum(u * u for u in user)) * math.sqrt(sum(p * p for p in profile))
    return 0.5 if norm == 0 else round((1 + dot / norm) / 2, 4)


def match_score(scores: list[float], profile: list[float], hikigatari: float = 0, share: float = 0) -> float:
    """4-axis similarity blended with how well the singer's 弾き語り share fits the preference."""
    # Squared: a mild "sometimes" (0.5) only nudges, a strong answer can reorder the top three.
    weight = HIKIGATARI_WEIGHT * hikigatari * hikigatari
    fit = min(1.0, share / HIKIGATARI_FULL_SHARE)
    if hikigatari < 0:
        fit = 1 - fit
    return round((1 - weight) * similarity(scores, profile) + weight * fit, 4)


def matched_axes(code: str, user_code: str) -> int:
    return sum(letter == mine for letter, mine in zip(code, user_code))


def _song_styles(tags):
    return [tag for tag in tags if ALL_TAGS[tag][0] == 'style']


def _style_preferences(answers, available):
    counts = Counter(style for style in answers if style in available)
    return {style: n / TASTE_STYLE_QUESTIONS for style, n in counts.items()}


def _ranked_styles(counts):
    return [TAG_LABELS[tag] for tag, _ in sorted(counts.items(), key=lambda entry: (-entry[1], entry[0]))[:3]]


def _taste_data(session):
    index = utawaku_recommend.load_index(session, 'utawaku')
    eligible = {aid: s for aid, s in index['singers'].items() if s['total'] >= index['min_count']}
    vectors = {sid: song_vector(song['tags']) for sid, song in index['songs'].items() if song['tags']}
    codes = {sid: song_code(vector) for sid, vector in vectors.items()}
    counts = [(aid, sid, n) for aid, singer in eligible.items() for sid, n in singer['counts'].items()]
    profiles, totals = build_profiles(counts, vectors)
    by_artist = {aid: {sid: n for sid, n in singer['counts'].items() if sid in codes}
                 for aid, singer in eligible.items()}
    songs = {sid: dict(title=song['title'], title_ko=song['title_ko'], original_artist=song['artist_name'] or None,
                       style_tags=_song_styles(song['tags']))
             for sid, song in index['songs'].items() if sid in codes}
    features = {aid: [tag['label'] for tag in data['feature_tags']]
                for aid, data in index['profiles'].items()}
    hikigatari = {aid: (data.get('hikigatari', False), data.get('hikigatari_share', 0))
                  for aid, data in index['profiles'].items()}
    return dict(codes=codes, songs=songs, valid=set(codes), profiles=profiles, totals=totals,
                by_artist=by_artist, features=features, hikigatari=hikigatari,
                song_totals={sid: index['songs'][sid]['performance_count'] for sid in codes},
                song_singers={sid: index['songs'][sid]['singer_count'] for sid in codes},
                tag_source=index['tag_source'], artists=repository.artists(session, profiles))


# Song genres for the "같이 맞추기" genre filter (2026-12-05 user request). Genres come from the unreviewed
# song tag list (utawaku_song_tags.json). Like the origin axis above, an anime tie-in or vocaloid song is
# not J-POP even when also tagged J-POP.
SINGER_GENRES = ('anime', 'jpop', 'vocaloid')


def song_genres(tags) -> set[str]:
    genres = set(tags or ()) & set(SINGER_GENRES)
    return genres - {'jpop'} if genres & {'anime', 'vocaloid'} else genres


def song_genre_map() -> dict[int, frozenset[str]]:
    """song_id -> genres, for songs of the tag list that have one."""
    try:
        _, items = utawaku_recommend.tag_catalog()
    except utawaku_recommend.TagCatalogUnavailable:
        return {}
    return {song_id: frozenset(genres) for song_id, (_, tags) in items.items() if (genres := song_genres(tags))}


def taste_data(session):
    return _cached('taste', lambda: _taste_data(session))


def _song(data, song_id, user_code, clip=None):
    song = data['songs'][song_id]
    code = data['codes'][song_id]
    return dict(song_id=song_id, title=song['title'], title_ko=song['title_ko'],
                original_artist=song['original_artist'], type=code, matched_axes=matched_axes(code, user_code),
                performance_count=data['song_totals'].get(song_id, 0),
                singer_count=data['song_singers'].get(song_id, 0), clip=clip,
                styles=[TAG_LABELS[tag] for tag in song['style_tags']])


def taste_original_matches(session, scores, styles=()):
    """Rank original releases and their credited artists on the supported audio axes."""
    from app.services.quiz_room_pool import unplayable_videos

    try:
        index = utawaku_recommend.load_index(session, 'original')
    except utawaku_recommend.TagCatalogUnavailable:
        return [], []

    blocked = unplayable_videos()
    style_weights = _style_preferences(styles, {tag for song in index['songs'].values() for tag in song['tags']})
    style_weight = TASTE_STYLE_WEIGHT * sum(style_weights.values())
    preferences = dict(zip(AXES, scores))
    neutral = not any(preferences[axis] for axis in ORIGINAL_TASTE_AXES)
    ranked = []
    vectors = {}
    artist_counts = []
    artist_styles = defaultdict(Counter)
    release_totals = Counter()
    for song in index['songs'].values():
        if not song['video_id'] or song['video_id'] in blocked:
            continue
        tags = song['tags']
        song_styles = _song_styles(tags)
        for artist_id in song['credited_artist_ids']:
            artist_styles[artist_id].update(song_styles)
            release_totals[artist_id] += 1
        style_fit = sum(style_weights.get(tag, 0) for tag in song_styles)
        vector = dict(zip(AXES, song_vector(tags)))
        evidence = {axis: vector[axis] for axis in ORIGINAL_TASTE_AXES if vector[axis] is not None}
        if not evidence and not style_fit:
            continue
        song_id = song['song_id']
        vectors[song_id] = [evidence.get(axis) for axis in AXES]
        artist_counts.extend((artist_id, song_id, 1) for artist_id in song['credited_artist_ids'])
        contributions = {axis: preferences[axis] * value for axis, value in evidence.items()}
        score = sum(contributions.values()) + style_fit
        if score > 0 or neutral:
            matched = [axis for axis, contribution in contributions.items() if contribution > 0]
            ranked.append((round(score, 4), matched, song))

    ranked.sort(key=lambda item: (-item[0], -len(item[1]), item[2]['song_id']))
    profiles, totals = build_profiles(artist_counts, vectors, min_labeled=ORIGINAL_ARTIST_MIN_SONGS)
    user_vector = [preferences[axis] if axis in ORIGINAL_TASTE_AXES else 0 for axis in AXES]
    artist_picks = defaultdict(list)
    recommendations = []
    counts = Counter()
    for _, matched, song in ranked:
        credits = song['credited_artist_ids']
        release = dict(
            recording_id=song['song_id'], title=song['title'], title_ko=song['title_ko'],
            artist_name=song['artist_name'], video_id=song['video_id'], matched_axes=matched,
            styles=[TAG_LABELS[tag] for tag in _song_styles(song['tags'])],
        )
        for artist_id in credits:
            if artist_id in profiles and len(artist_picks[artist_id]) < ARTIST_SONGS:
                artist_picks[artist_id].append(release)
        if len(recommendations) < TYPE_SONGS and all(counts[artist_id] < 2 for artist_id in credits):
            counts.update(credits)
            recommendations.append(release)

    def score_artist(artist_id):
        base = similarity(user_vector, profiles[artist_id])
        if not style_weights:
            return base
        fit = sum(artist_styles[artist_id][tag] * weight for tag, weight in style_weights.items())
        return round((1 - style_weight) * base + TASTE_STYLE_WEIGHT * fit / release_totals[artist_id], 4)

    scores_by_artist = {a: score_artist(a) for a in artist_picks}
    best = sorted(artist_picks, key=lambda a: (-scores_by_artist[a], -totals[a], a))[:ARTIST_MATCHES]
    info = repository.artists(session, best) if best else {}
    artists = [dict(info[a], similarity=scores_by_artist[a], songs=artist_picks[a],
                    styles=_ranked_styles(artist_styles[a])) for a in best if a in info]
    return artists, recommendations


def taste_result(session, scores: list[float], hikigatari: float = 0, styles=()):
    data = taste_data(session)
    user_code = type_code(scores)
    style_weights = _style_preferences(styles, {tag for song in data['songs'].values() for tag in song['style_tags']})
    style_weight = TASTE_STYLE_WEIGHT * sum(style_weights.values())
    song_style_fit = {sid: sum(style_weights.get(tag, 0) for tag in song['style_tags'])
                      for sid, song in data['songs'].items()}

    def rank_song(song_id):
        return -(matched_axes(data['codes'][song_id], user_code) + song_style_fit[song_id])

    def score(artist_id, profile):
        base = match_score(scores, profile, hikigatari, data['hikigatari'].get(artist_id, (False, 0))[1])
        sung = data['by_artist'][artist_id]
        if not style_weights or not sung:
            return base
        fit = sum(song_style_fit[sid] * n for sid, n in sung.items()) / sum(sung.values())
        return round((1 - style_weight) * base + TASTE_STYLE_WEIGHT * fit, 4)

    ranked = sorted(data['profiles'].items(), key=lambda item: (-score(*item), item[0]))
    top = ranked[:ARTIST_MATCHES]
    # Representative songs: the artist's most-sung listed songs closest to the user's type. Songs with a
    # public archive of this singer come first, so a song that cannot be played gives way to the next one.
    pick_candidates = {}
    for artist_id, _ in top:
        sung = data['by_artist'].get(artist_id, {})
        pick_candidates[artist_id] = sorted(
            sung, key=lambda s: (rank_song(s), -sung[s], s))[:ARTIST_SONG_CANDIDATES]
    type_songs = sorted((s for s in data['valid'] if data['song_totals'].get(s)),
                        key=lambda s: (rank_song(s), -data['song_totals'][s], s))
    type_songs = [s for s in type_songs if matched_axes(data['codes'][s], user_code) >= (2 if song_style_fit[s] else 3)][:TYPE_SONGS]
    # Song list clips come from the best-matching singers who sang the song, else its latest public one.
    clip_pairs = {(a, s) for a, songs in pick_candidates.items() for s in songs}
    candidates = {song_id: [a for a, _ in ranked if song_id in data['by_artist'].get(a, {})][:5]
                  for song_id in type_songs}
    clip_pairs |= {(a, s) for s, singers in candidates.items() for a in singers}
    clips = repository.latest_clips(session, sorted(clip_pairs), prefer_hikigatari=hikigatari > 0)
    picks = {}
    for a, songs in pick_candidates.items():
        playable = [s for s in songs if (a, s) in clips][:ARTIST_SONGS]
        picks[a] = playable + [s for s in songs if s not in playable][:ARTIST_SONGS - len(playable)]
    song_clips = {s: next((clips[(a, s)] for a in singers if (a, s) in clips), None)
                  for s, singers in candidates.items()}
    fallback = repository.latest_song_clips(session, [s for s, row in song_clips.items() if row is None],
                                            prefer_hikigatari=hikigatari > 0)
    song_clips = {s: row or fallback.get(s) for s, row in song_clips.items()}
    singer_names = repository.artists(session, {row['artist_id'] for row in song_clips.values() if row})

    def clip(row):
        if not row:
            return None
        singer = singer_names.get(row['artist_id']) or data['artists'].get(row['artist_id']) or {}
        return dict(archive_id=row['archive_id'], video_id=row['video_id'], start_seconds=row['start_seconds'],
                    artist_id=row['artist_id'], artist_name=singer.get('name'), artist_name_ko=singer.get('name_ko'),
                    hikigatari=bool(row.get('hikigatari')))

    artists = []
    for artist_id, profile in top:
        info = data['artists'].get(artist_id, {})
        artist_songs = [_song(data, s, user_code, clip(clips.get((artist_id, s))))
                        for s in picks.get(artist_id, [])]
        style_counts = Counter()
        for sid, n in data['by_artist'][artist_id].items():
            for tag in data['songs'][sid]['style_tags']:
                style_counts[tag] += n
        artists.append(dict(id=artist_id, name=info.get('name') or '', name_ko=info.get('name_ko'),
                            avatar_url=info.get('avatar_url'), agency=info.get('agency'),
                            similarity=score(artist_id, profile),
                            profile=dict(zip(AXES, (round(v, 3) for v in profile))),
                            labeled_performances=data['totals'][artist_id],
                            feature_tags=data['features'].get(artist_id, []),
                            styles=_ranked_styles(style_counts),
                            hikigatari=data['hikigatari'].get(artist_id, (False, 0))[0],
                            hikigatari_share=data['hikigatari'].get(artist_id, (False, 0))[1],
                            song=artist_songs[0] if artist_songs else None, songs=artist_songs))
    songs = [_song(data, s, user_code, clip(song_clips[s])) for s in type_songs]
    original_artists, original_songs = taste_original_matches(session, scores, styles)
    return dict(type_code=user_code, scores=dict(zip(AXES, scores)), hikigatari=hikigatari,
                artists=artists, songs=songs, original_artists=original_artists, original_songs=original_songs,
                preferred_styles=[dict(value=tag, label=TAG_LABELS[tag]) for tag in dict.fromkeys(styles)],
                analyzed_artists=len(data['profiles']), analyzed_songs=len(data['valid']))


# ---- "Who sang it?" -------------------------------------------------------------------------

# Collab streams are left out of the listening quiz: their setlists credit every song to the channel
# owner even when the guest sang it (2026-12-01 user request). Relays (歌枠リレー) are solo streams.
COLLAB_WORDS = re.compile(r'コラボ|ｺﾗﾎﾞ|collab|ゲスト|guest|対談|デュエット|duet|セッション|合同歌枠'
                          r'|ふたりで|2人で|二人で|3人で|三人で', re.IGNORECASE)
# Pair hashtags that join two singers' names with no separator, so name matching cannot see them
# (ヨミ + NERO, written ネロ). Add new ones here when found.
COLLAB_TAGS = ('#ヨミネロ',)
HIRAGANA = re.compile('^[぀-ゟ]+$')


def name_patterns(names):
    """(artist_id, pattern) for names that can be found in a title without matching ordinary words.

    Latin names match as whole words ("shin" not in "Shine"); one-character and short hiragana names
    (e.g. えん) are skipped."""
    patterns = []
    for artist_id, name in names:
        name = (name or '').strip().lower()
        if len(name) < 2 or (len(name) < 3 and HIRAGANA.match(name)):
            continue
        if name.isascii():
            if len(name) < 3:
                continue
            patterns.append((artist_id, re.compile(r'(?<![a-z0-9])' + re.escape(name) + r'(?![a-z0-9])')))
        else:
            patterns.append((artist_id, re.compile(re.escape(name))))
    return patterns


def is_collab(title, singers, hosts, patterns, groups):
    """True when the stream looks like it has another performer besides the credited singer(s)."""
    title = (title or '').lower()
    if COLLAB_WORDS.search(title) or any(tag.lower() in title for tag in COLLAB_TAGS):
        return True
    own = set(singers)
    related = own | {g for g, m in groups if m in own} | {m for g, m in groups if g in own}
    if set(hosts) - related:
        return True
    return any(artist_id not in related and pattern.search(title) for artist_id, pattern in patterns)


def collab_archives(session):
    def build():
        patterns = name_patterns(repository.vtuber_names(session))
        groups = repository.group_pairs(session)
        return [row['id'] for row in repository.singer_archives(session)
                if is_collab(row['title'], row['singers'], row['hosts'], patterns, groups)]
    return _cached('singer-collab', build)


def singer_pool(session):
    def build():
        rows = repository.singer_pool(session, SINGER_MIN_PERFORMANCES, collab_archives(session))
        info = repository.artists(session, [row['id'] for row in rows])
        return [dict(info[row['id']], performances=row['n']) for row in rows if row['id'] in info]
    return _cached('singer-pool', build)


def pool_summary(session, source='utawaku'):
    pool = cover_singer_pool(session) if source == 'cover' else singer_pool(session)
    agencies = defaultdict(int)
    for artist in pool:
        if artist['agency']:
            agencies[artist['agency']] += 1
    return dict(artist_count=len(pool),
                min_performances=COVER_MIN_COVERS if source == 'cover' else SINGER_MIN_PERFORMANCES,
                agencies=[dict(name=name, artist_count=n) for name, n in
                          sorted(agencies.items(), key=lambda item: (-item[1], item[0]))])


def _public(artist):
    return {key: artist[key] for key in ('id', 'name', 'name_ko', 'avatar_url', 'agency')}


def choose_distractors(answer, pool, difficulty, song_singers, rng, size=3):
    """Pick wrong choices: hard prefers others who sang the same song, normal the same agency."""
    others = [artist for artist in pool if artist['id'] != answer['id']]
    rng.shuffle(others)
    tiers = []
    if difficulty == 'hard':
        tiers.append([a for a in others if a['id'] in song_singers])
    if difficulty in ('hard', 'normal') and answer['agency']:
        tiers.append([a for a in others if a['agency'] == answer['agency']])
    tiers.append(others)
    chosen = []
    for tier in tiers:
        for artist in tier:
            if len(chosen) == size:
                return chosen
            if artist not in chosen:
                chosen.append(artist)
    return chosen


def _singer_playback_end(row, listen=SINGER_LISTEN_SECONDS['normal']):
    """End of the song in the video. Without an end time: the song's recording length when known,
    else 180 s (or just the listening time for the last song of a stream); never past the next song."""
    start = row['start_seconds']
    end, next_start = row['end_seconds'], row.get('next_start_seconds')
    if end is None:
        known = row.get('song_seconds')
        end = start + int(known or (MAX_INFERRED_SONG_SECONDS if next_start is not None else listen))
    if next_start is not None:
        end = min(end, next_start)
    video_end = row.get('video_duration_seconds')
    return min(end, video_end) if video_end is not None and video_end > start else end


def _clip_start(start, end, listen, rng, positions):
    """First listening point between start and end: beginning, middle or near the end, rotated per round."""
    room = end - start - listen
    if room < SINGER_MIN_CLIP_ROOM:
        return start
    if not positions:
        positions.extend(SINGER_CLIP_POSITIONS)
        rng.shuffle(positions)
    return start + int(room * positions.pop())


def _answers(pool, count, rng):
    # Spread questions over different singers; repeat singers only when the pool is small.
    answers = rng.sample(pool, min(count, len(pool)))
    while len(answers) < count:
        answers.append(rng.choice(pool))
    return answers


def _song_payload(song):
    return dict(id=song['id'], title=song['title'], title_ko=song['title_ko'],
                original_artist=song['original_artist']) if song else None


def singer_round(session, *, difficulty='normal', count=10, agencies=(), source='utawaku', rng=None):
    rng = rng or random.Random()
    pool = cover_singer_pool(session) if source == 'cover' else singer_pool(session)
    if agencies:
        pool = [artist for artist in pool if artist['agency'] in set(agencies)]
    if len(pool) < 4:
        raise QuizUnavailable('not_enough_artists')
    answers = _answers(pool, count, rng)
    if source == 'cover':
        return _cover_round(session, pool, answers, difficulty, rng)
    # A repeated singer appears twice in the list and gets an independent random pick.
    rows = repository.random_performances(session, [artist['id'] for artist in answers], collab_archives(session))
    by_artist = defaultdict(list)
    for row in rows:
        by_artist[row['artist_id']].append(row)
    used, picked = set(), []
    for artist in answers:
        candidates = [row for row in by_artist.get(artist['id'], []) if row['performance_id'] not in used]
        if not candidates:
            continue
        row = candidates[0]
        used.add(row['performance_id'])
        picked.append((artist, row))
    singers = repository.song_singers(session, {row['song_id'] for _, row in picked})
    songs = repository.songs(session, {row['song_id'] for _, row in picked})
    questions = []
    clip_positions = []
    listen = SINGER_LISTEN_SECONDS[difficulty]
    for artist, row in picked:
        song = songs.get(row['song_id'])
        if not song:
            continue
        choices = [artist, *choose_distractors(artist, pool, difficulty, singers.get(row['song_id'], set()), rng)]
        rng.shuffle(choices)
        playback_end = _singer_playback_end(row, listen)
        clip_start = _clip_start(row['start_seconds'], playback_end, listen, rng, clip_positions)
        questions.append(dict(
            source='utawaku', performance_id=row['performance_id'], archive_id=row['archive_id'],
            video_id=row['video_id'],
            start_seconds=row['start_seconds'], end_seconds=row['end_seconds'], broadcast_at=row['broadcast_at'],
            clip_start_seconds=clip_start, playback_end_seconds=playback_end,
            listen_seconds=max(1, min(listen, playback_end - clip_start)),
            song=_song_payload(song), choices=[_public(choice) for choice in choices], answer_id=artist['id']))
    return dict(difficulty=difficulty, source='utawaku', questions=questions)


# ---- Cover videos ------------------------------------------------------------------------------
# Same quiz on singers' own cover videos (2026-12-01 user request). Covers carry no song_id: titles are
# matched to the song master like the recommendation does; unmatched covers are still asked, with the
# title hidden until the answer (the video title names the singer). The intro and the outro are skipped.
COVER_INTRO_SECONDS = 15
COVER_OUTRO_SECONDS = 5
COVER_MIN_SECONDS = 60


def cover_data(session):
    """artist_id -> playable solo covers [{cover_id, video_id, title, published_at, duration, song_id}]."""
    def build():
        credits = defaultdict(list)
        for row in recommend_repository.cover_rows(session):  # same visibility as the cover tab
            credits[row['cover_id']].append(row)
        durations = repository.public_video_durations(session, {rows[0]['video_id'] for rows in credits.values()})
        index = build_title_index(recommend_repository.song_names(session))
        covers = defaultdict(list)
        for cover_id, rows in credits.items():
            row = rows[0]
            duration = durations.get(row['video_id'])
            # One credited singer only; covers announced as collabs or duets are left out too. Other
            # VTuber names are not checked: a cover title usually names the original singer.
            if (len({r['artist_id'] for r in rows}) != 1 or not duration or duration < COVER_MIN_SECONDS
                    or is_collab(row['title'], [row['artist_id']], [], [], set())):
                continue
            names = {n for n in (row['name'], row.get('name_ko'), row.get('name_latin'), *(row.get('aliases') or ()))
                     if n and len(n) >= 2}
            covers[row['artist_id']].append(dict(
                cover_id=cover_id, video_id=row['video_id'], title=row['title'], published_at=row.get('published_at'),
                duration=duration, song_id=match_title(row['title'], index, exclude=names)))
        return dict(covers)
    return _cached('cover-data', build)


def cover_singer_pool(session):
    def build():
        covers = cover_data(session)
        ids = [artist_id for artist_id, items in covers.items() if len(items) >= COVER_MIN_COVERS]
        info = repository.artists(session, ids)
        return [dict(info[artist_id], performances=len(covers[artist_id])) for artist_id in ids if artist_id in info]
    return _cached('cover-pool', build)


def cover_clip(duration, listen, rng, positions):
    """(clip_start, playback_end) inside a cover video, skipping the intro and the outro."""
    end = max(1, duration - COVER_OUTRO_SECONDS)
    start = min(COVER_INTRO_SECONDS, max(0, end - listen))
    return _clip_start(start, end, listen, rng, positions), end


def _cover_round(session, pool, answers, difficulty, rng):
    covers = cover_data(session)
    used, picked = set(), []
    for artist in answers:
        candidates = [c for c in covers.get(artist['id'], []) if c['cover_id'] not in used]
        if candidates:
            cover = rng.choice(candidates)
            used.add(cover['cover_id'])
            picked.append((artist, cover))
    song_ids = {cover['song_id'] for _, cover in picked if cover['song_id']}
    singers = defaultdict(set)  # covers of the same song, for hard distractors
    for artist_id, items in covers.items():
        for item in items:
            if item['song_id'] in song_ids:
                singers[item['song_id']].add(artist_id)
    songs = repository.songs(session, song_ids)
    questions, positions = [], []
    listen = SINGER_LISTEN_SECONDS[difficulty]
    for artist, cover in picked:
        choices = [artist, *choose_distractors(artist, pool, difficulty, singers.get(cover['song_id'], set()), rng)]
        rng.shuffle(choices)
        clip_start, end = cover_clip(cover['duration'], listen, rng, positions)
        questions.append(dict(
            source='cover', cover_id=cover['cover_id'], video_id=cover['video_id'], video_title=cover['title'],
            start_seconds=0, end_seconds=cover['duration'], broadcast_at=cover['published_at'],
            clip_start_seconds=clip_start, playback_end_seconds=end,
            listen_seconds=max(1, min(listen, end - clip_start)),
            song=_song_payload(songs.get(cover['song_id'])),
            choices=[_public(choice) for choice in choices], answer_id=artist['id']))
    return dict(difficulty=difficulty, source='cover', questions=questions)
