"""Artist recommendation from utawaku (karaoke stream) song history. Test stage.

Two inputs, usable together:
- ``song_ids``: songs the user picked. Each singer gets an IDF-weighted, log-scaled share of how
  often they sang those songs, so songs everyone sings count less than distinctive ones.
- ``mode='versatile'``: favours singers whose repertoire mix is closest to all singers combined.
- ``tags``: genre/sound/energy/emotion tags from ``utawaku_song_tags.json``. Within a group any
  selected tag matches (OR); across groups a song weighs the share of selected groups it matches
  (all groups → 1, one of two → 0.5). Each singer gets the smoothed share of their tagged
  performances weighted this way. ``hikigatari`` (group 'perform') is not a song tag: it matches a
  performance in a stream whose title says 弾き語り, so it is counted per (singer, song).

Reads only; aggregates are cached for a few minutes. Tags are an unreviewed estimate list
(see the file's ``source``), not verified classification.
"""
from collections import Counter
from functools import lru_cache
import logging
import math
from pathlib import Path
import re
import time
from threading import Lock

from app.repositories import utawaku_recommend as repository
from app.services.cover_song_match import build_title_index, match_title, norm
from app.services.music_tags import MusicTagCatalogUnavailable, tag_rows
from app.services.original_audio_tags import audio_tag_catalog, original_tag_selection
from app.repositories.utawaku_recommend import HIKIGATARI_PATTERN
from app.schemas.utawaku_recommend import (ALL_TAGS, CoverTitleTagCatalog, GROUP_LABELS, PERFORM_TAGS, TAGS,
                                           ORIGINAL_STYLE_TAGS, UtawakuSongTagCatalog)

TAGS_FILE = Path(__file__).resolve().parents[1] / 'resources/classification/utawaku_song_tags.json'
# Optional: covers of songs missing from the song master, identified and tagged from their titles.
COVER_TAGS_FILE = TAGS_FILE.with_name('cover_title_tags.json')
ORIGINAL_GENRE = 'vsinger-original'
ORIGINAL_LEGACY_FUNK_TAGS = (
    'style-jazz-jazz', 'style-funk-funk', 'style-electronic-disco', 'style-electronic-nu-disco',
)
TTL_SECONDS = 600
MIN_SINGER_PERFORMANCES = 30  # fewer identified songs than this is too little history to rank
MIN_COVERS = 8  # cover videos matched to tagged songs; covers are far fewer than live performances
TAG_PRIOR = 40  # pseudo-performances pulling small samples toward the overall tag share
FEATURE_LIFT = 1.4  # a tag is a singer's feature when its share is this much above the overall share
# (1.15 gave every singer a feature; 1.4 leaves ~10% of singers with none, shown as balanced)
FEATURE_MIN_SHARE = 0.05
FEATURE_MIN_COUNT = 3  # records with the tag; keeps 1-2 covers of a rare tag from becoming a feature
FEATURE_MAX = 3
VERSATILITY_PRIOR = 100  # tagged performances needed before the index is trusted at half weight
# Badge: at least this share of a singer's identified records are 弾き語り (overall ~11% on 2026-11-30,
# so 0.2 is about 1.8x; 12 of 99 utawaku candidates), with at least min_count // 3 such records.
HIKIGATARI_MIN_SHARE = 0.2
HIKIGATARI_RE = re.compile(HIKIGATARI_PATTERN, re.IGNORECASE)
logger = logging.getLogger(__name__)
_cache: dict[str, tuple[float, dict]] = {}
_lock = Lock()


class TagCatalogUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=2)
def _load_tags(path: str, modified: int):
    catalog = UtawakuSongTagCatalog.model_validate_json(Path(path).read_text(encoding='utf-8'))
    return catalog.source, {item.song_id: (item.title, list(dict.fromkeys(item.tags))) for item in catalog.items}


@lru_cache(maxsize=2)
def _load_cover_tags(path: str, modified: int):
    catalog = CoverTitleTagCatalog.model_validate_json(Path(path).read_text(encoding='utf-8'))
    return {item.video_id: item.model_dump() for item in catalog.items}


def cover_title_tags():
    try:
        return _load_cover_tags(str(COVER_TAGS_FILE), COVER_TAGS_FILE.stat().st_mtime_ns)
    except FileNotFoundError:
        return {}


def tag_catalog():
    try:
        return _load_tags(str(TAGS_FILE), TAGS_FILE.stat().st_mtime_ns)
    except FileNotFoundError as exc:
        logger.error('Utawaku song tag list is missing from the application resources')
        raise TagCatalogUnavailable from exc


def load_original_index(session, now):
    try:
        estimates = audio_tag_catalog()
        reviewed = tag_rows()
    except (FileNotFoundError, MusicTagCatalogUnavailable) as exc:
        raise TagCatalogUnavailable from exc

    with _lock:
        cached = _cache.get('original')
        if (cached and now - cached[0] < TTL_SECONDS and cached[1]['tag_items'] is estimates
                and cached[1]['reviewed'] is reviewed):
            return cached[1]

    releases, artists = repository.original_releases(session, reviewed)
    songs, counts, tags_by_song = [], [], {}
    for release in releases:
        song_id, video_id = release['recording_id'], release['youtube_video_id']
        song = {k: release[k] for k in ('title', 'title_ko', 'artist_name')}
        songs.append(dict(song, song_id=song_id, video_id=video_id,
                          credited_artist_ids=release['credited_artist_ids']))
        supported, inferred = original_tag_selection(estimates, video_id, release['genres'] + release['moods'])
        tags_by_song[song_id] = (song['title'], list(dict.fromkeys([ORIGINAL_GENRE, *supported, *inferred])))
        counts.extend(dict(artists[artist_id], song_id=song_id, n=1, video_id=video_id)
                      for artist_id in release['credited_artist_ids'])

    index = build_index(counts, songs, tags_by_song, min_count=1, source='original')
    index.update(tag_items=estimates, reviewed=reviewed, tag_source=estimates.source)
    with _lock:
        _cache['original'] = (now, index)
    return index


def build_index(count_rows, song_rows, tag_items, min_count=MIN_SINGER_PERFORMANCES, source='utawaku'):
    """Group (singer, song, count) rows; attach tags only when the stored title still matches."""
    singers: dict[int, dict] = {}
    song_perf, song_singers, song_hiki = Counter(), Counter(), Counter()
    for row in count_rows:
        singer = singers.setdefault(row['artist_id'], dict(
            artist_id=row['artist_id'], name=row['name'], name_ko=row['name_ko'], agency=row['agency'],
            counts={}, hiki={}))
        singer['counts'][row['song_id']] = singer['counts'].get(row['song_id'], 0) + row['n']
        if row.get('video_id'):  # cover source: a video to play for this (singer, song)
            singer.setdefault('videos', {})[row['song_id']] = row['video_id']
        if row.get('hiki'):
            singer['hiki'][row['song_id']] = singer['hiki'].get(row['song_id'], 0) + row['hiki']
            song_hiki[row['song_id']] += row['hiki']
        song_perf[row['song_id']] += row['n']
        song_singers[row['song_id']] += 1
    songs = {}
    for row in song_rows:
        tagged = tag_items.get(row['song_id'])
        tags = tagged[1] if tagged and tagged[0] == row['title'] else []
        if tagged and not tags and tagged[1]:
            logger.warning('Utawaku tag skipped: song %s title changed', row['song_id'])
        songs[row['song_id']] = dict(row, performance_count=song_perf[row['song_id']],
                                     singer_count=song_singers[row['song_id']], tags=tags,
                                     hikigatari_count=song_hiki[row['song_id']])
    for singer in singers.values():
        singer['total'] = sum(singer['counts'].values())
        singer['hiki_total'] = sum(singer['hiki'].values())
    index = dict(singers=singers, songs=songs, min_count=min_count, source=source)
    index['profiles'] = build_profiles(index)
    return index


def _tag_mass(counts, songs):
    mass, tagged = Counter(), 0
    for sid, n in counts.items():
        if songs[sid]['tags']:
            tagged += n
            for tag in songs[sid]['tags']:
                mass[tag] += n
    return mass, tagged


def _balance(mass, tagged, base):
    """How close a singer's tag shares are to the overall shares (1 = same mix as everyone combined).

    Mean absolute log ratio of each tag's share to the overall share, weighted by the overall share,
    so a repertoire leaning hard toward any tag (or avoiding a common one) scores low.
    """
    weight = sum(base.values())
    if not weight:
        return 0.0
    gap = sum(b * abs(math.log((mass[tag] / tagged + 0.005) / (b + 0.005))) for tag, b in base.items()) / weight
    return math.exp(-gap)


def build_profiles(index):
    """Per-singer tag shares compared with all eligible singers (feature tags, versatility)."""
    songs = index['songs']
    eligible = [s for s in index['singers'].values() if s['total'] >= index['min_count']]
    pooled = Counter()
    for singer in eligible:
        for sid, n in singer['counts'].items():
            pooled[sid] += n
    base_mass, base_total = _tag_mass(pooled, songs)
    base = {tag: base_mass[tag] / base_total for tag in TAGS if base_mass[tag]} if base_total else {}
    profiles = {}
    for singer in index['singers'].values():
        mass, tagged = _tag_mass(singer['counts'], songs)
        if not tagged:
            continue
        features = []
        for tag, (_, label) in TAGS.items():
            share = mass[tag] / tagged
            if (base.get(tag, 0) >= 0.01 and share >= FEATURE_MIN_SHARE and mass[tag] >= FEATURE_MIN_COUNT
                    and share / base[tag] >= FEATURE_LIFT):
                features.append(dict(value=tag, label=label, share=round(share, 4), lift=round(share / base[tag], 2)))
        features.sort(key=lambda item: -item['lift'])
        hiki_share = singer['hiki_total'] / singer['total'] if singer['total'] else 0
        profiles[singer['artist_id']] = dict(
            hikigatari=(hiki_share >= HIKIGATARI_MIN_SHARE
                        and singer['hiki_total'] >= max(FEATURE_MIN_COUNT, index['min_count'] // 3)),
            hikigatari_share=round(hiki_share, 4), hikigatari_performances=singer['hiki_total'],
            tagged_performances=tagged,
            feature_tags=features[:FEATURE_MAX],
            balanced=not features,
            versatility=round(_balance(mass, tagged, base) * tagged / (tagged + VERSATILITY_PRIOR), 4),
        )
    return profiles


def profile(index, artist_id):
    singer = index['singers'].get(artist_id)
    data = index['profiles'].get(artist_id)
    if not singer or not data or singer['total'] < index['min_count']:
        return dict(artist_id=artist_id, available=False, source=index['source'],
                    tagged_performances=data['tagged_performances'] if data else 0,
                    feature_tags=[], balanced=False, versatility=None)
    return dict(artist_id=artist_id, available=True, source=index['source'], **data)


def cover_count_rows(cover_rows, song_names, title_tags=None, song_tags=None):
    """Count covers per (singer, song).

    A cover counts toward the song master entry its title matches when that song has tags. Otherwise
    its title-level tags (``title_tags`` by YouTube id) are used: covers the model identified as the
    same song/artist share one pseudo song with a negative id. Returns (rows, pseudo_songs, stats);
    ``pseudo_songs`` maps id -> dict(title, artist_name, tags) for songs outside the master.
    """
    title_tags, song_tags = title_tags or {}, song_tags or {}
    by_title = build_title_index(song_names)
    singers: dict[int, set[str]] = {}
    for row in cover_rows:
        singers.setdefault(row['cover_id'], set()).update(
            name for name in (row['name'], row.get('name_ko'), row.get('name_latin'), *(row.get('aliases') or ()))
            if name and len(name) >= 2)
    resolved, pseudo, pseudo_keys, counts, hiki, info = {}, {}, {}, {}, Counter(), {}
    latest: dict[tuple[int, int], tuple] = {}  # (singer, song) -> (published_at, video_id) of the newest cover
    matched = tagged_by_title = 0
    for row in cover_rows:
        cover_id = row['cover_id']
        if cover_id not in resolved:
            song_id = match_title(row['title'], by_title, exclude=singers[cover_id])
            matched += bool(song_id)
            item = title_tags.get(row.get('video_id'))
            if not (song_id and song_tags.get(song_id)) and item and item['is_song'] and item['tags']:
                key = (norm(item['song']), norm(item['artist']))
                if key not in pseudo_keys:
                    pseudo_keys[key] = -(len(pseudo_keys) + 1)
                    pseudo[pseudo_keys[key]] = dict(title=item['song'] or row['title'],
                                                    artist_name=item['artist'] or '', tags=item['tags'])
                song_id = pseudo_keys[key]
                tagged_by_title += 1
            resolved[cover_id] = song_id
        song_id = resolved[cover_id]
        info[row['artist_id']] = row
        if song_id:
            key = (row['artist_id'], song_id)
            counts[key] = counts.get(key, 0) + 1
            hiki[key] += bool(HIKIGATARI_RE.search(row['title'] or ''))
            stamp = (str(row.get('published_at') or ''), row.get('video_id') or '')
            if row.get('video_id') and stamp > latest.get(key, ('', '')):
                latest[key] = stamp
    rows = [dict(artist_id=aid, name=info[aid]['name'], name_ko=info[aid]['name_ko'], agency=info[aid]['agency'],
                 song_id=sid, n=n, hiki=hiki[(aid, sid)])
            | ({'video_id': latest[(aid, sid)][1]} if (aid, sid) in latest else {})
            for (aid, sid), n in counts.items()]
    return rows, pseudo, dict(covers=len(resolved), matched_covers=matched, title_tagged_covers=tagged_by_title)


def load_index(session, source='utawaku', now=None):
    """``source``: 'utawaku' (live karaoke performances) or 'cover' (official cover videos)."""
    now = time.monotonic() if now is None else now
    if source == 'original':
        return load_original_index(session, now)
    tag_source, tag_items = tag_catalog()
    with _lock:
        cached = _cache.get(source)
        if (cached and now - cached[0] < TTL_SECONDS and cached[1]['tag_items'] is tag_items
                and (source != 'cover' or cached[1].get('cover_tags') is cover_title_tags())):
            return cached[1]
    stats, pseudo = {}, {}
    if source == 'cover':
        song_tags = {sid: tags for sid, (_, tags) in tag_items.items() if tags}
        counts, pseudo, stats = cover_count_rows(repository.cover_rows(session), repository.song_names(session),
                                                 cover_title_tags(), song_tags)
        min_count = MIN_COVERS
    else:
        counts, min_count = repository.singer_song_counts(session), MIN_SINGER_PERFORMANCES
    song_rows = repository.songs(session, {row['song_id'] for row in counts if row['song_id'] > 0})
    index_tags = tag_items
    if pseudo:
        song_rows += [dict(song_id=sid, title=p['title'], title_ko=None, artist_name=p['artist_name'])
                      for sid, p in pseudo.items()]
        index_tags = {**tag_items, **{sid: (p['title'], p['tags']) for sid, p in pseudo.items()}}
    index = build_index(counts, song_rows, index_tags, min_count=min_count, source=source)
    index.update(tag_items=tag_items, tag_source=tag_source, stats=stats,
                 cover_tags=cover_title_tags() if source == 'cover' else None)
    with _lock:
        _cache[source] = (now, index)
    return index


def artist_profile(session, artist_id):
    """Utawaku traits when the singer has enough live history, otherwise traits from cover videos."""
    result = profile(load_index(session, 'utawaku'), artist_id)
    if result['available']:
        return result
    cover = profile(load_index(session, 'cover'), artist_id)
    return cover if cover['available'] else result


def options(index):
    tag_counts = Counter(tag for song in index['songs'].values() for tag in song['tags'])
    agencies = sorted({s['agency'] for s in index['singers'].values()
                       if s['agency'] and s['total'] >= index['min_count']})
    original = index['source'] == 'original'
    style_tags = TAGS | ORIGINAL_STYLE_TAGS if original else TAGS
    tags = [dict(value=value, label=label, group=group, song_count=tag_counts[value])
            for value, (group, label) in style_tags.items()
            if (group != 'genre' or (value == ORIGINAL_GENRE) == original)
            and (not original or value != 'funk')
            and (value not in ORIGINAL_STYLE_TAGS or tag_counts[value])]
    if not original:
        tags.append(dict(value='hikigatari', label=PERFORM_TAGS['hikigatari'][1], group='perform',
                         song_count=sum(1 for song in index['songs'].values() if song.get('hikigatari_count'))))
    return dict(
        groups=[dict(value=value, label=label) for value, label in GROUP_LABELS.items()
                if not original or any(tag['group'] == value and tag['song_count'] for tag in tags)],
        tags=tags,
        tag_source=index['tag_source'],
        tagged_song_count=sum(1 for song in index['songs'].values() if song['tags']),
        agencies=agencies,
        source=index['source'], min_count=index['min_count'],
        candidate_count=sum(1 for s in index['singers'].values() if s['total'] >= index['min_count']),
        **index.get('stats', {}),
    )


def _expand_original_funk(tags):
    return [value for tag in tags for value in (ORIGINAL_LEGACY_FUNK_TAGS if tag == 'funk' else (tag,))]


def _selected_groups(tags):
    """(selected song tag groups, whether hikigatari is selected)."""
    groups: dict[str, set[str]] = {}
    for tag in tags:
        groups.setdefault(ALL_TAGS[tag][0], set()).add(tag)
    return [group for name, group in groups.items() if name != 'perform'], 'perform' in groups


def _matches(song_tags, groups):
    """Number of selected song tag groups the song matches; OR inside a group."""
    tags = set(song_tags)
    return sum(1 for group in groups if group & tags)


def song_page(index, *, q='', tags=(), offset=0, limit=24):
    needle = q.strip().casefold()
    if index['source'] == 'original':
        tags = _expand_original_funk(tags)
    groups, hiki = _selected_groups(tags)
    items = [song for song in index['songs'].values()
             if _matches(song['tags'], groups) == len(groups) and (not hiki or song.get('hikigatari_count'))
             and (not needle or needle in ' '.join(filter(None, (song['title'], song['title_ko'],
                                                                 song['artist_name']))).casefold())]
    items.sort(key=lambda song: (-song['performance_count'], song['song_id']))
    return dict(items=items[offset:offset + limit], total=len(items), offset=offset, limit=limit)


def _song_scores(singers, songs, song_ids):
    selected = [sid for sid in song_ids if sid in songs]
    if not selected:
        return {}, {}
    population = len(singers)
    idf = {sid: math.log((population + 1) / (songs[sid]['singer_count'] + 1)) + 1 for sid in selected}
    best = {sid: max((s['counts'].get(sid, 0) for s in singers), default=0) for sid in selected}
    ceiling = sum(idf[sid] * math.log1p(best[sid]) for sid in selected) or 1
    scores, weights = {}, {}
    for singer in singers:
        scores[singer['artist_id']] = sum(idf[sid] * math.log1p(singer['counts'].get(sid, 0))
                                          for sid in selected) / ceiling
        weights[singer['artist_id']] = {sid: 1.0 for sid in selected}
    return scores, weights


def _tag_scores(singers, songs, tags):
    """Per performance: share of selected groups matched. Hikigatari is matched by the stream, so a
    song weighs differently per singer. With only hikigatari selected every identified song counts."""
    groups, hiki = _selected_groups(tags)
    size = len(groups) + hiki
    if not size:
        return {}, {}
    song_hits = {sid: _matches(song['tags'], groups) for sid, song in songs.items() if song['tags'] or not groups}
    totals, matched, weights = {}, {}, {}
    for singer in singers:
        aid, total, hit, weight = singer['artist_id'], 0, 0.0, {}
        for sid, n in singer['counts'].items():
            if sid not in song_hits:
                continue
            value = n * song_hits[sid] + (singer['hiki'].get(sid, 0) if hiki else 0)
            total += n
            hit += value / size
            if value:
                weight[sid] = value / (n * size)
        totals[aid], matched[aid], weights[aid] = total, hit, weight
    base = (sum(matched.values()) / sum(totals.values())) if sum(totals.values()) else 0
    shares = {aid: (matched[aid] + TAG_PRIOR * base) / (totals[aid] + TAG_PRIOR) for aid in totals}
    top = max(shares.values(), default=0) or 1
    return {aid: share / top for aid, share in shares.items()}, weights


def _versatility_scores(singers, profiles, standalone):
    values = {s['artist_id']: profiles.get(s['artist_id'], {}).get('versatility', 0) for s in singers}
    # Indices cluster in a narrow band; min-max spreads them so they can outweigh a tag share gap.
    low, high = min(values.values(), default=0), max(values.values(), default=0)
    span = (high - low) or 1
    # Alone it ranks whole repertoires; combined it only reweights songs chosen by the other inputs.
    weights = {s['artist_id']: ({sid: 1.0 for sid in s['counts']} if standalone else {}) for s in singers}
    return {aid: (value - low) / span for aid, value in values.items()}, weights


def recommend(index, *, song_ids=(), tags=(), agency='all', limit=12, mode='specialist'):
    """``mode='versatile'`` mixes in how evenly a singer's whole repertoire spreads over tags."""
    songs = index['songs']
    if index['source'] == 'original':
        if len(tags) > 1:
            tags = [tag for tag in tags if tag != ORIGINAL_GENRE]
        tags = _expand_original_funk(tags)
    singers = [s for s in index['singers'].values() if s['total'] >= index['min_count']
               and (agency == 'all' or (agency == 'independent' and not s['agency']) or s['agency'] == agency)]
    parts = [part for part in (_song_scores(singers, songs, song_ids), _tag_scores(singers, songs, tags)) if part[0]]
    if mode == 'versatile':
        parts.append(_versatility_scores(singers, index['profiles'], standalone=not parts))
    if not parts:
        return dict(items=[], candidate_count=len(singers))
    groups, hiki = _selected_groups(tags)
    picked = set(song_ids)
    items = []
    for singer in singers:
        aid = singer['artist_id']
        relevant: dict[int, float] = {}
        for _, weights in parts:
            for sid, weight in weights[aid].items():
                relevant[sid] = max(relevant.get(sid, 0), weight)
        uses = sorted(((sid, n) for sid, n in singer['counts'].items() if relevant.get(sid)),
                      key=lambda pair: (-pair[1] * relevant[pair[0]], pair[0]))

        def matching(sid, n):
            # A song that matches only through hikigatari counts only its 弾き語り performances.
            if not hiki or sid in picked or _matches(songs[sid]['tags'], groups):
                return n
            return singer['hiki'].get(sid, 0)

        matched = sum(matching(sid, n) for sid, n in uses)
        if not matched:
            continue
        profile_data = index['profiles'].get(aid, {})
        items.append(dict(
            feature_tags=profile_data.get('feature_tags', []), balanced=profile_data.get('balanced', False),
            versatility=profile_data.get('versatility'), hikigatari=profile_data.get('hikigatari', False),
            hikigatari_share=profile_data.get('hikigatari_share', 0),
            hikigatari_performances=profile_data.get('hikigatari_performances', 0),
            artist_id=aid, name=singer['name'], name_ko=singer['name_ko'], agency=singer['agency'],
            score=round(sum(scores[aid] for scores, _ in parts) / len(parts), 4),
            total_performances=singer['total'], matched_performances=matched,
            match_share=round(matched / singer['total'], 4), matched_song_count=len(uses),
            top_songs=[dict(song_id=sid, title=songs[sid]['title'], title_ko=songs[sid].get('title_ko'),
                            artist_name=songs[sid]['artist_name'], count=n,
                            video_id=singer.get('videos', {}).get(sid))
                       for sid, n in uses[:5]],
        ))
    items.sort(key=lambda item: (-item['score'], -item['matched_performances'], item['artist_id']))
    return dict(items=items[:limit], candidate_count=len(singers))
