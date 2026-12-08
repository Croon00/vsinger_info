"""Read-only aggregates for utawaku-based artist recommendation."""
from sqlalchemy import text

from app.repositories.shared_youtube import COVER_CREDITS_CTE, SHARED_PARAMS
from app.repositories.youtube_cover_rules import COVER_TITLE_PARAMS, COVER_TITLE_SQL
from app.repositories.youtube_video_format import SHORT_MARKER, SHORT_VISIBILITY

# A stream (or cover video) whose title says the singer plays their own accompaniment (弾き語り).
# Title-only: streams that do not say so are missed, and a partly 弾き語り stream counts whole.
# Fixed literal (no user input), also matched in Python for cover titles.
HIKIGATARI_PATTERN = '弾き語り|弾語り|ひきがたり|hikigatari'
# Same title-only rule for streams sung without accompaniment (アカペラ).
ACAPELLA_PATTERN = 'アカペラ|a ?cappella|acappella|acapella'
# Same title-only rule for sleep-inducing streams (睡眠導入, 安眠, 寝落ち, 眠れない夜に ...).
# Bare 眠 / おやすみ are left out: "眠い" chat and songs titled おやすみ are not sleep streams.
SLEEP_PATTERN = '睡眠|安眠|寝落ち|寝かしつけ|子守[歌唄]|眠れ|眠りたい|眠るまで|眠くなるまで|眠たくなるまで|おやすみ前'
# Same title-only rule for genre-only streams: the genre word, then within 8 characters 縛り, 限定, オンリー,
# only or のみ (アニソン縛り, アニメソング限定, ボカロONLY, 令和アニソンのみ ...), or だけ right after it (ボカロだけ).
# A looser だけ is left out ("好きなだけ", "一曲だけ"), and so is the bare genre word: "アニソンもボカロも" streams mix genres.
def _only_pattern(genre: str) -> str:
    return f'({genre}).{{0,8}}(縛り|しばり|シバリ|縛って|限定|オンリー|only|のみ)|({genre})(曲)?だけ'


# Both also count when the title names the stream itself (アニソン歌枠, アニメソング歌枠, Anime Song Karaoke, ボカロ歌枠).
ANISONG_PATTERN = _only_pattern('アニソン|アニメ|anime|anison|anisong') + '|(アニソン|アニメソング|アニメ曲) ?歌枠|anime ?songs?'
VOCALOID_PATTERN = _only_pattern('ボカロ|ボーカロイド|vocaloid') + '|(ボカロ|ボーカロイド|vocaloid)(曲)? ?歌枠|vocaloid ?songs?'
# Instrument streams, by the same title-only rule. Piano covers ピアノ伴奏 and piano 弾き語り alike;
# unplugged covers アコースティック, アコギ, guitar and ukulele streams.
PIANO_PATTERN = 'ピアノ|piano|ぴあの'
UNPLUGGED_PATTERN = 'アコースティック|acoustic|アコステ|アコギ|ギター|guitar|ウクレレ|ukulele'

# Same visibility rules as the utawaku song tab (song_explore.explore kind='utawaku'),
# limited to performances matched to a song master.
SINGER_SONG_COUNTS_SQL = f"""SELECT a.id artist_id,a.name_native name,a.name_ko,g.name_native agency,
    p.song_id,count(DISTINCT p.id) n,count(DISTINCT p.id) FILTER (WHERE v.title ~* '{HIKIGATARI_PATTERN}') hiki
  FROM performances p JOIN live_archives l ON l.id=p.archive_id
  JOIN videos v ON v.id=l.video_id
  JOIN songs s ON s.id=p.song_id AND s.archived_at IS NULL
  LEFT JOIN performance_artists pa ON pa.performance_id=p.id
  JOIN artists a ON a.id=COALESCE(pa.artist_id,l.primary_artist_id)
  LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
  WHERE p.archived_at IS NULL AND l.archived_at IS NULL AND v.archived_at IS NULL
    AND v.availability IN ('public','unlisted','unknown')
    AND a.archived_at IS NULL AND a.show_in_catalog
  GROUP BY a.id,g.name_native,p.song_id"""

SONGS_SQL = """SELECT s.id song_id,s.title_native title,s.title_ko,
    COALESCE((SELECT string_agg(ar.name_native,' · ' ORDER BY sa.position,sa.id)
      FROM song_artists sa JOIN artists ar ON ar.id=sa.artist_id AND ar.archived_at IS NULL
      WHERE sa.song_id=s.id),'') artist_name
  FROM songs s WHERE s.id=ANY(CAST(:ids AS integer[]))"""


def singer_song_counts(session):
    return [dict(row) for row in session.execute(text(SINGER_SONG_COUNTS_SQL)).mappings()]


def songs(session, ids):
    return [dict(row) for row in session.execute(text(SONGS_SQL), {'ids': sorted(ids)}).mappings()]


# Cover videos credited to catalog singers, with the same visibility rules as the cover tab
# (song_explore.explore kind='cover'). Covers carry no song_id; titles are matched in memory.

COVER_ROWS_SQL = f"""WITH {COVER_CREDITS_CTE} SELECT c.id cover_id,v.platform_video_id video_id,v.title,v.published_at,
    a.id artist_id,a.name_native name,
    a.name_ko,g.name_native agency,a.name_latin,
    ARRAY(SELECT al.alias FROM artist_aliases al WHERE al.artist_id=a.id) aliases
  FROM covers c JOIN videos v ON v.id=c.video_id
  JOIN external_accounts ea ON ea.id=v.source_account_id AND ea.archived_at IS NULL
  JOIN cover_credits cc ON cc.cover_id=c.id JOIN artists a ON a.id=cc.artist_id
  LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
  LEFT JOIN collection_states cs ON cs.external_account_id=v.source_account_id
  WHERE c.archived_at IS NULL AND v.archived_at IS NULL AND v.platform='youtube'
    AND v.availability IN ('public','unlisted','unknown') AND a.archived_at IS NULL AND a.show_in_catalog
    AND {SHORT_VISIBILITY} AND {COVER_TITLE_SQL}"""

SONG_NAMES_SQL = """SELECT s.id,s.title_native,s.title_latin,
    array_remove(array_agg(DISTINCT ar.name_native),NULL)||array_remove(array_agg(DISTINCT al.alias),NULL) artists
  FROM songs s LEFT JOIN song_artists sa ON sa.song_id=s.id
  LEFT JOIN artists ar ON ar.id=sa.artist_id AND ar.archived_at IS NULL
  LEFT JOIN artist_aliases al ON al.artist_id=ar.id
  WHERE s.archived_at IS NULL GROUP BY s.id"""


def cover_rows(session):
    params = {'short_marker': SHORT_MARKER, **COVER_TITLE_PARAMS, **SHARED_PARAMS}
    return [dict(row) for row in session.execute(text(COVER_ROWS_SQL), params).mappings()]


def song_names(session):
    return [dict(row) for row in session.execute(text(SONG_NAMES_SQL)).mappings()]


def original_releases(session, music_tags):
    from app.repositories.song_explore import explore

    release_rows = []
    while True:
        page = explore(session, kind='original', agency='all', q='', order='latest',
                       offset=len(release_rows), limit=5000, published_only=True,
                       music_tags=music_tags, include_original_credits=True, exclude_instrumentals=True)
        release_rows.extend(page['items'])
        if not page['items'] or len(release_rows) >= page['total']:
            break
    artist_ids = {artist_id for row in release_rows for artist_id in row['credited_artist_ids']}
    artists = session.execute(text("""SELECT a.id artist_id,a.name_native name,a.name_ko,
        g.name_native agency FROM artists a LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
        WHERE a.id=ANY(CAST(:ids AS integer[]))"""), {'ids': sorted(artist_ids)}).mappings()
    return release_rows, {row['artist_id']: dict(row) for row in artists}
