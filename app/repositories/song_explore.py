"""Read-only, paginated song exploration with scoped aggregates."""
from app.repositories.catalog_read import CatalogReadRepository
from app.repositories.youtube_video_format import SHORT_MARKER, SHORT_VISIBILITY
from app.repositories.youtube_cover_rules import COVER_TITLE_SQL, COVER_TITLE_PARAMS
from app.repositories.original_song_groups import ORIGINAL_GROUPS_CTE
from app.repositories.released_cover_rules import RELEASED_COVER_PARAMS, RELEASED_COVER_SQL
from app.repositories.shared_youtube import COVER_CREDITS_CTE, SHARED_PARAMS
import json

ORIGINAL_ARTIST_SQL = """a.archived_at IS NULL AND
  (a.show_in_catalog OR EXISTS(SELECT 1 FROM original_groups sm WHERE sm.group_id=a.id))"""
ORIGINAL_VIDEO_JOIN_SQL = """LEFT JOIN videos v ON v.id=r.official_video_id AND v.archived_at IS NULL
  AND v.availability IN ('public','unlisted','unknown') AND v.platform='youtube'"""
ORIGINAL_RECORDING_SQL = f"""r.archived_at IS NULL
  AND NOT EXISTS(SELECT 1 FROM covers c WHERE c.video_id=r.official_video_id AND c.archived_at IS NULL AND {COVER_TITLE_SQL})
  AND NOT {RELEASED_COVER_SQL}"""
ORIGINAL_RECORDING_PARAMS = COVER_TITLE_PARAMS | RELEASED_COVER_PARAMS
INSTRUMENTAL_MARKER = r'\m(?:instru[n]?mental|off[[:space:]_-]*vocal)\M'
# Uploads from a channel an artist owns (MVs and other official uploads), as opposed to
# auto-generated "- Topic" distribution audio, whose accounts are not owned by any artist.
OFFICIAL_CHANNEL_VIDEO_SQL = """EXISTS(SELECT 1 FROM artist_external_accounts mv_owner
  WHERE mv_owner.account_id=v.source_account_id AND mv_owner.relationship='owner')"""
UTAWAKU_KEY_SQL = """CASE WHEN s.id IS NOT NULL THEN 'song:'||s.id::text ELSE
              'raw:'||md5(lower(btrim(p.raw_title))||'/'||lower(btrim(COALESCE(p.raw_artist,'')))) END"""
UTAWAKU_FROM_SQL = """FROM performances p JOIN live_archives l ON l.id=p.archive_id
          JOIN videos v ON v.id=l.video_id LEFT JOIN songs s ON s.id=p.song_id AND s.archived_at IS NULL
          LEFT JOIN performance_artists pa ON pa.performance_id=p.id
          JOIN artists a ON a.id=COALESCE(pa.artist_id,l.primary_artist_id)"""
UTAWAKU_VISIBLE_SQL = """p.archived_at IS NULL AND l.archived_at IS NULL AND v.archived_at IS NULL
            AND v.availability IN ('public','unlisted','unknown')"""


def utawaku_key_singers(session):
    """Every utawaku song key with its display title and the public catalog artists who sang it, regardless of
    agency/artist filters (input to the service's single-artist filter)."""
    from sqlalchemy import text
    return session.execute(text(f"""SELECT {UTAWAKU_KEY_SQL} key,min(COALESCE(s.title_native,p.raw_title)) title,
        array_agg(DISTINCT a.id) artists {UTAWAKU_FROM_SQL}
      WHERE {UTAWAKU_VISIBLE_SQL} AND a.archived_at IS NULL AND a.show_in_catalog GROUP BY 1""")).all()


AGENCY_SCOPE_SQL = """(:agency='all' OR (:agency='independent' AND g.id IS NULL) OR g.name_native=:agency)
  AND (cardinality(CAST(:agency_names AS text[]))=0 OR g.name_native=ANY(CAST(:agency_names AS text[])))"""


def original_song_ids(session, song_ids):
    """Identify songs that have a recording eligible for the original catalog."""
    from sqlalchemy import text

    return set(session.execute(text(f"""WITH {ORIGINAL_GROUPS_CTE}
        SELECT DISTINCT r.song_id
        FROM recordings r
        JOIN recording_artists ra ON ra.recording_id=r.id
        JOIN artists credited ON credited.id=ra.artist_id AND credited.archived_at IS NULL
        LEFT JOIN original_groups og ON og.member_id=ra.artist_id
        JOIN artists a ON a.id=COALESCE(og.group_id,ra.artist_id)
        {ORIGINAL_VIDEO_JOIN_SQL}
        WHERE r.song_id=ANY(:ids) AND {ORIGINAL_RECORDING_SQL} AND {ORIGINAL_ARTIST_SQL}
    """), ORIGINAL_RECORDING_PARAMS | {'ids': song_ids}).scalars())


def explore(session, *, kind, agency, q, order, offset, limit, repository=None, style='all', artist_ids=None, agency_names=None, start=None, end=None, genres=None, moods=None, music_tags=None, published_only=False, mv_only=False, song_keys=None, recording_ids=None, only_keys=None, include_original_credits=False, exclude_instrumentals=False):
    """``song_keys``: extra entry keys that match ``q`` through their matched song (cover tab).
    ``recording_ids``: recordings whose Korean title answers match ``q`` (original tab).
    ``only_keys``: restrict to these entry keys (single-artist songs, resolved by the service).
    ``exclude_instrumentals``: original recommendation omits releases marked as backing tracks.
    ``kind='acoustic'``: utawaku streams (one entry per stream, ``live:<archive id>``) whose title says
    弾き語り, アカペラ, a sleep-inducing word (睡眠導入 ...) or an anime-song-only / vocaloid-only word
    (アニソン縛り, ボカロ縛り ...), ピアノ or an acoustic instrument (アコースティック, アコギ, ギター ...);
    ``style`` keeps one of them (hikigatari, acapella, sleep, anisong, vocaloid, piano, unplugged)."""
    repo = repository or CatalogReadRepository(session)
    params = {'agency': agency, 'agency_names': agency_names or [], 'artists':artist_ids or [], 'start':start,'end':end,'song_keys': list(song_keys or []), 'only_keys': list(only_keys or []), 'recording_ids': list(recording_ids or []), 'query': '%' + q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%', 'short_marker': SHORT_MARKER, **COVER_TITLE_PARAMS, **RELEASED_COVER_PARAMS, **SHARED_PARAMS}
    scope = f"a.archived_at IS NULL AND a.show_in_catalog AND {AGENCY_SCOPE_SQL}"
    if kind == 'acoustic':
        from app.repositories.utawaku_recommend import ACAPELLA_PATTERN, ANISONG_PATTERN, HIKIGATARI_PATTERN, SLEEP_PATTERN, VOCALOID_PATTERN, PIANO_PATTERN, UNPLUGGED_PATTERN
        patterns = {'hikigatari': HIKIGATARI_PATTERN, 'acapella': ACAPELLA_PATTERN, 'sleep': SLEEP_PATTERN, 'anisong': ANISONG_PATTERN, 'vocaloid': VOCALOID_PATTERN, 'piano': PIANO_PATTERN, 'unplugged': UNPLUGGED_PATTERN}
        params.update(hiki=HIKIGATARI_PATTERN, acap=ACAPELLA_PATTERN, sleep=SLEEP_PATTERN, anisong=ANISONG_PATTERN, vocaloid=VOCALOID_PATTERN, piano=PIANO_PATTERN, unplugged=UNPLUGGED_PATTERN,
                      style_pattern=patterns.get(style, '|'.join(patterns.values())))
        sql = f"""WITH streams AS MATERIALIZED (
          SELECT l.id,l.primary_artist_id,v.platform_video_id,v.title,COALESCE(l.broadcast_at,v.published_at) published_at,
            v.title ~* :hiki hikigatari,v.title ~* :acap acapella,v.title ~* :sleep sleep,v.title ~* :anisong anisong,v.title ~* :vocaloid vocaloid,
            v.title ~* :piano piano,v.title ~* :unplugged unplugged
          FROM live_archives l JOIN videos v ON v.id=l.video_id
          WHERE l.archived_at IS NULL AND v.archived_at IS NULL AND v.availability IN ('public','unlisted','unknown')
            AND v.title ~* :style_pattern
        ), credited AS (
          SELECT s.id archive_id,a.id artist_id,a.name_native,
            concat_ws(' ',a.name_native,a.name_ko,a.name_latin,
              (SELECT string_agg(al.alias,' ') FROM artist_aliases al WHERE al.artist_id=a.id)) search
          FROM streams s JOIN artists a ON a.id=s.primary_artist_id
            OR EXISTS(SELECT 1 FROM archive_artists aa WHERE aa.archive_id=s.id AND aa.artist_id=a.id)
          LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
          WHERE {scope}
        ) SELECT 'live:'||s.id::text key,s.title,NULL::text title_ko,
          string_agg(DISTINCT c.name_native,' · ' ORDER BY c.name_native) artist_name,
          s.platform_video_id youtube_video_id,NULL::bigint view_count,NULL::timestamptz views_updated_at,
          (SELECT count(*) FROM performances p WHERE p.archive_id=s.id AND p.archived_at IS NULL) performance_count,
          NULL::bigint artist_count,s.id archive_id,NULL::integer start_seconds,s.published_at,
          s.hikigatari,s.acapella,s.sleep,s.anisong,s.vocaloid,s.piano,s.unplugged,
          concat_ws(' ',string_agg(DISTINCT c.search,' '),
            (SELECT string_agg(concat_ws(' ',p.raw_title,p.raw_artist,so.title_native,so.title_ko),' ')
             FROM performances p LEFT JOIN songs so ON so.id=p.song_id AND so.archived_at IS NULL
             WHERE p.archive_id=s.id AND p.archived_at IS NULL)) search_text
          FROM streams s JOIN credited c ON c.archive_id=s.id
          GROUP BY s.id,s.title,s.platform_video_id,s.published_at,s.hikigatari,s.acapella,s.sleep,s.anisong,s.vocaloid,s.piano,s.unplugged
          HAVING cardinality(CAST(:artists AS integer[]))=0 OR bool_or(c.artist_id=ANY(CAST(:artists AS integer[])))"""
    elif kind == 'utawaku':
        sql = f"""WITH artist_search AS MATERIALIZED (
          SELECT a.id,concat_ws(' ',a.name_native,a.name_ko,a.name_latin,
            (SELECT string_agg(al.alias,' ') FROM artist_aliases al WHERE al.artist_id=a.id)) singer_search
          FROM artists a WHERE a.archived_at IS NULL AND a.show_in_catalog
        ), eligible AS (
          SELECT p.id,s.id song_id,p.raw_title,p.raw_artist,p.start_seconds,p.archive_id,
            v.platform_video_id,COALESCE(l.broadcast_at,v.published_at) published_at,a.id artist_id,
            {UTAWAKU_KEY_SQL} key,
            COALESCE(s.title_native,p.raw_title) title,s.title_ko,
            asearch.singer_search
          {UTAWAKU_FROM_SQL}
          JOIN artist_search asearch ON asearch.id=a.id
          LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
          WHERE {UTAWAKU_VISIBLE_SQL} AND {scope}
            AND (cardinality(CAST(:artists AS integer[]))=0 OR a.id=ANY(CAST(:artists AS integer[])))
        ) SELECT key,min(title) title,min(title_ko) title_ko,
          COALESCE((SELECT string_agg(ar.name_native,' · ' ORDER BY sa.position,sa.id)
            FROM song_artists sa JOIN artists ar ON ar.id=sa.artist_id AND ar.archived_at IS NULL
            WHERE sa.song_id=min(e.song_id)),min(raw_artist),'') artist_name,
          count(DISTINCT id) performance_count,count(DISTINCT artist_id) artist_count,
          CASE WHEN count(DISTINCT artist_id)=1 THEN min(artist_id) END singer_id,
          (array_agg(archive_id ORDER BY published_at DESC NULLS LAST,id DESC))[1] archive_id,
          (array_agg(start_seconds ORDER BY published_at DESC NULLS LAST,id DESC))[1] start_seconds,
          NULL::text youtube_video_id,NULL::bigint view_count,NULL::timestamptz views_updated_at,
          max(published_at) published_at,concat_ws(' ',string_agg(DISTINCT singer_search,' '),
            (SELECT string_agg(concat_ws(' ',ar.name_native,ar.name_ko,ar.name_latin,
              (SELECT string_agg(al.alias,' ') FROM artist_aliases al WHERE al.artist_id=ar.id)),' ')
              FROM song_artists sa JOIN artists ar ON ar.id=sa.artist_id AND ar.archived_at IS NULL
              WHERE sa.song_id=min(e.song_id))) search_text
          FROM eligible e GROUP BY key"""
    else:
        common = """v.platform_video_id youtube_video_id,
          (cs.provider_state->'youtube_video_statistics'->v.platform_video_id->>'view_count')::bigint view_count,
          (cs.provider_state->'youtube_video_statistics'->v.platform_video_id->>'captured_at')::timestamptz views_updated_at,
          v.published_at,NULL::bigint performance_count,NULL::bigint artist_count,
          NULL::integer archive_id,NULL::integer start_seconds"""
        if kind == 'cover':
            cover_scope = f"""a.archived_at IS NULL AND
              (a.show_in_catalog OR EXISTS(SELECT 1 FROM shared_members shared
                WHERE shared.group_id=a.id AND shared.account_id=v.source_account_id))
              AND {AGENCY_SCOPE_SQL}"""
            sql = f"""WITH {COVER_CREDITS_CTE} SELECT 'cover:'||c.id::text key,v.title title,NULL::text title_ko,
              string_agg(DISTINCT a.name_native,' · ' ORDER BY a.name_native) artist_name,{common},
              string_agg(DISTINCT concat_ws(' ',a.name_native,a.name_ko,a.name_latin,
                (SELECT string_agg(al.alias,' ') FROM artist_aliases al WHERE al.artist_id=a.id)),' ') search_text
              FROM covers c JOIN videos v ON v.id=c.video_id
              JOIN external_accounts ea ON ea.id=v.source_account_id AND ea.archived_at IS NULL
              JOIN cover_credits cc ON cc.cover_id=c.id
              JOIN artists a ON a.id=cc.artist_id LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
              LEFT JOIN collection_states cs ON cs.external_account_id=v.source_account_id
              WHERE c.archived_at IS NULL AND v.archived_at IS NULL AND v.platform='youtube'
                AND v.availability IN ('public','unlisted','unknown') AND {cover_scope}
                AND {SHORT_VISIBILITY}
                AND {COVER_TITLE_SQL}
              GROUP BY c.id,v.id,cs.external_account_id
              HAVING cardinality(CAST(:artists AS integer[]))=0 OR bool_or(a.id=ANY(CAST(:artists AS integer[])))"""
        else:
            instrumental_filter = ''
            if exclude_instrumentals:
                params['instrumental_marker'] = INSTRUMENTAL_MARKER
                instrumental_filter = """AND NOT (
                  concat_ws(' ',r.title_native,r.version_label,v.title) ~* :instrumental_marker)"""
            # Singles and albums can reference different recordings of the
            # same YouTube upload. Collapse those before counting/pagination;
            # recordings without a visible video keep their own identity.
            # Grouping applies only to original-song display/filtering; stored
            # artist credits and the other song tabs retain their identities.
            sql = f"""WITH {ORIGINAL_GROUPS_CTE}, original_credits AS (
              SELECT ra.recording_id,ra.artist_id source_artist_id,COALESCE(og.group_id,ra.artist_id) artist_id
              FROM recording_artists ra LEFT JOIN original_groups og ON og.member_id=ra.artist_id
            ) SELECT 'recording:'||min(r.id)::text key,min(r.title_native) title,min(r.title_ko) title_ko,
              string_agg(DISTINCT a.name_native,' · ' ORDER BY a.name_native) artist_name,{common},
              min(r.id) recording_id,min(r.id) FILTER (WHERE EXISTS(SELECT 1 FROM recording_lyrics rl
                WHERE rl.recording_id=r.id AND rl.archived_at IS NULL)) lyrics_recording_id,
              {'array_agg(DISTINCT a.id ORDER BY a.id) AS credited_artist_ids,' if include_original_credits else ''}
              string_agg(DISTINCT concat_ws(' ',r.title_native,r.title_ko,a.name_native,a.name_ko,a.name_latin,credited.name_native,credited.name_ko,credited.name_latin,
                (SELECT string_agg(al.alias,' ') FROM artist_aliases al WHERE al.artist_id=a.id),
                (SELECT string_agg(concat_ws(' ',member.name_native,member.name_ko,member.name_latin),' ')
                 FROM artists member WHERE member.id IN
                   (SELECT sm.member_id FROM original_groups sm WHERE sm.group_id=a.id)),
                (SELECT string_agg(DISTINCT sm.group_name,' ') FROM original_groups sm WHERE sm.member_id=a.id)),' ') search_text
              FROM recordings r JOIN original_credits ra ON ra.recording_id=r.id
              JOIN artists credited ON credited.id=ra.source_artist_id AND credited.archived_at IS NULL
              JOIN artists a ON a.id=ra.artist_id LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
              {ORIGINAL_VIDEO_JOIN_SQL}
              LEFT JOIN collection_states cs ON cs.external_account_id=v.source_account_id
              WHERE {ORIGINAL_RECORDING_SQL} AND {ORIGINAL_ARTIST_SQL}
                AND {AGENCY_SCOPE_SQL}{' AND ' + OFFICIAL_CHANNEL_VIDEO_SQL if mv_only else ''}
                {instrumental_filter}
              GROUP BY CASE WHEN v.id IS NULL THEN r.id END,v.id,cs.external_account_id
              HAVING cardinality(CAST(:artists AS integer[]))=0 OR bool_or(
                a.id=ANY(CAST(:artists AS integer[])) OR ra.source_artist_id=ANY(CAST(:artists AS integer[])) OR EXISTS(
                  SELECT 1 FROM original_groups sm WHERE sm.group_id=a.id
                    AND sm.member_id=ANY(CAST(:artists AS integer[]))))"""
    if kind == 'original':
        params.update(music_tags=json.dumps(music_tags or []), genres=genres or [], moods=moods or [])
        sql = f"""SELECT entries.*,COALESCE(tags.genres,'{{}}'::text[]) genres,
          COALESCE(tags.moods,'{{}}'::text[]) moods,COALESCE(tags.sources,'[]'::jsonb) music_tag_sources
          FROM ({sql}) entries LEFT JOIN jsonb_to_recordset(CAST(:music_tags AS jsonb))
            tags(youtube_video_id text,recording_key text,recording_title text,recording_artist text,genres text[],moods text[],sources jsonb)
            ON tags.youtube_video_id=entries.youtube_video_id OR
              (entries.youtube_video_id IS NULL AND tags.recording_key=entries.key
                AND tags.recording_title=entries.title AND tags.recording_artist=entries.artist_name)
          WHERE (cardinality(CAST(:genres AS text[]))=0 OR tags.genres && CAST(:genres AS text[]))
            AND (cardinality(CAST(:moods AS text[]))=0 OR tags.moods && CAST(:moods AS text[]))"""
    extra_match = ''
    if kind == 'original':
        extra_match = """ OR recording_id=ANY(CAST(:recording_ids AS integer[]))
      OR lyrics_recording_id=ANY(CAST(:recording_ids AS integer[]))"""
    sql = f"""SELECT * FROM ({sql}) entries WHERE (concat_ws(' ',title,title_ko,artist_name,search_text) ILIKE :query
      OR key=ANY(CAST(:song_keys AS text[])){extra_match})"""
    if only_keys is not None:
        sql += " AND key=ANY(CAST(:only_keys AS text[]))"
    if kind == 'utawaku':
        sql += " AND NULLIF(btrim(artist_name),'') IS NOT NULL"
    else:
        sql += """ AND (CAST(:start AS date) IS NULL OR (published_at AT TIME ZONE 'Asia/Seoul')::date>=:start)
          AND (CAST(:end AS date) IS NULL OR (published_at AT TIME ZONE 'Asia/Seoul')::date<=:end)"""
    if published_only:
        sql += " AND youtube_video_id ~ '^[A-Za-z0-9_-]{11}$' AND published_at <= CURRENT_TIMESTAMP"
    if order == 'name':
        ordering = 'q.title,q.key'
    elif order == 'latest':
        ordering = 'q.published_at DESC NULLS LAST,q.key'
    elif order in ('artists_high', 'artists_low'):
        ordering = (f"q.artist_count {'ASC' if order == 'artists_low' else 'DESC'} NULLS LAST,"
                    "q.performance_count DESC,q.title,q.key")
    else:
        metric = 'performance_count' if kind in ('utawaku', 'acoustic') else 'view_count'
        ordering = f"q.{metric} {'ASC' if order == 'low' else 'DESC'} NULLS LAST,q.title,q.key"
    return repo.page(sql, params, offset, limit, ordering)


def performers(repository, song_key, agency):
    params = {'agency': agency, 'key': song_key}
    if song_key.startswith('song:'):
        condition = 'p.song_id=:song_id AND s.id IS NOT NULL'
        params['song_id'] = int(song_key.split(':')[1])
    else:
        condition = "s.id IS NULL AND 'raw:'||md5(lower(btrim(p.raw_title))||'/'||lower(btrim(COALESCE(p.raw_artist,''))))=:key"
    return repository.rows(f"""SELECT DISTINCT a.id,a.name_native name,a.name_ko display_name
      FROM performances p JOIN live_archives l ON l.id=p.archive_id JOIN videos v ON v.id=l.video_id
      LEFT JOIN songs s ON s.id=p.song_id AND s.archived_at IS NULL
      LEFT JOIN performance_artists pa ON pa.performance_id=p.id
      JOIN artists a ON a.id=COALESCE(pa.artist_id,l.primary_artist_id)
      LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
      WHERE p.archived_at IS NULL AND l.archived_at IS NULL AND v.archived_at IS NULL
        AND v.availability IN ('public','unlisted','unknown') AND a.archived_at IS NULL AND a.show_in_catalog
        AND (:agency='all' OR (:agency='independent' AND g.id IS NULL) OR g.name_native=:agency)
        AND {condition} ORDER BY a.name_native,a.id""", params)
