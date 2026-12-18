"""New catalog SQL. All queries are reads; no collector or legacy identity heuristics."""
from time import perf_counter
from app.repositories.original_song_groups import ORIGINAL_GROUPS_CTE
from sqlalchemy import text
from app.repositories.youtube_video_format import SHORT_MARKER, SHORT_VISIBILITY
from app.repositories.youtube_cover_rules import COVER_TITLE_SQL, COVER_TITLE_PARAMS
from app.repositories.shared_youtube import SHARED_MEMBERS_CTE, COVER_CREDITS_CTE, SHARED_PARAMS

LIVE_FROM = """FROM live_archives l JOIN videos v ON v.id=l.video_id
 LEFT JOIN LATERAL (SELECT ar.id,ar.name_native FROM artists ar WHERE ar.archived_at IS NULL AND ar.show_in_catalog
 AND (ar.id=l.primary_artist_id OR EXISTS(SELECT 1 FROM archive_artists aa WHERE aa.archive_id=l.id AND aa.artist_id=ar.id))
 ORDER BY (ar.id=l.primary_artist_id) DESC NULLS LAST,ar.id LIMIT 1) a ON true"""
LIVE_VISIBLE = "l.archived_at IS NULL AND v.archived_at IS NULL AND v.availability IN ('public','unlisted','unknown')"
LIVE_COLUMNS = """l.id,a.id artist_id,COALESCE(a.name_native,'') artist_name,
 'https://www.youtube.com/watch?v='||v.platform_video_id youtube_url,
 v.platform_video_id youtube_video_id,v.title video_title,l.broadcast_at,v.published_at,v.duration_seconds"""
# Gather the artist's archive IDs through indexed relationships before reading
# archive details. UNION preserves one archive even when several credits match.
SCOPE = """l.id IN (
 SELECT id FROM live_archives WHERE primary_artist_id=:artist
 UNION SELECT archive_id FROM archive_artists WHERE artist_id=:artist
 UNION SELECT sp.archive_id FROM performance_artists spa
 JOIN performances sp ON sp.id=spa.performance_id
 WHERE spa.artist_id=:artist AND sp.archived_at IS NULL)
 AND (NOT EXISTS(SELECT 1 FROM artists requested WHERE requested.id=:artist AND requested.slug IN ('moco','bambi','sakuya','kagura'))
      OR (EXISTS(SELECT 1 FROM external_accounts he WHERE he.id=v.source_account_id
           AND he.platform='youtube' AND he.archived_at IS NULL AND he.platform_id =
             (SELECT CASE WHEN requested.slug IN ('moco','bambi') THEN 'UCQXuGcIoseWY5HmW6-U7teg'
                          ELSE 'UCuvYHCPdMxfvjW_F9w5LmRA' END FROM artists requested WHERE requested.id=:artist))
          AND NOT EXISTS(SELECT 1 FROM covers hc WHERE hc.video_id=v.id AND hc.archived_at IS NULL)))"""
# Distinct work IDs remain distinct even when their titles match.
PERFORMANCE_SQL = """SELECT p.id,p.archive_id,p.ordinal,p.start_seconds,p.song_id,
 COALESCE(s.title_native,p.raw_title) song_title,s.title_ko song_title_ko,
 COALESCE(orig.names,p.raw_artist,'') original_artist,orig.names_ko original_artist_ko,
 COALESCE(orig.artists,CASE WHEN p.raw_artist IS NOT NULL AND btrim(p.raw_artist)<>'' THEN
 jsonb_build_array(jsonb_build_object('key','raw:'||lower(btrim(p.raw_artist)),'name',p.raw_artist)) ELSE '[]'::jsonb END) originals,
 CASE WHEN s.id IS NOT NULL THEN 'song:'||s.id::text ELSE 'raw:'||md5(lower(btrim(p.raw_title))||'/'||lower(btrim(COALESCE(p.raw_artist,'')))) END song_key,
 concat_ws(' ',s.title_native,s.title_ko,s.title_latin,p.raw_title,p.raw_artist,orig.search) search_text,
 singer.artist_id singer_id,singer.name_native singer_name,singer.name_ko singer_name_ko
 FROM performances p LEFT JOIN songs s ON s.id=p.song_id AND s.archived_at IS NULL
 LEFT JOIN LATERAL (
 SELECT string_agg(oa.name_native,' · ' ORDER BY sa.position,sa.id) names,
 string_agg(COALESCE(oa.name_ko,oa.name_native),' · ' ORDER BY sa.position,sa.id) names_ko,
 string_agg(concat_ws(' ',oa.name_native,oa.name_ko,oa.name_latin,
 (SELECT string_agg(al.alias,' ') FROM artist_aliases al WHERE al.artist_id=oa.id)),' ') search,
 jsonb_agg(jsonb_build_object('key','artist:'||oa.id::text,'name',oa.name_native,'nameKo',oa.name_ko) ORDER BY sa.position,sa.id) artists
 FROM song_artists sa JOIN artists oa ON oa.id=sa.artist_id AND oa.archived_at IS NULL WHERE sa.song_id=s.id
 ) orig ON true
 LEFT JOIN LATERAL (
 SELECT pa.artist_id,va.name_native,va.name_ko FROM performance_artists pa
 JOIN artists va ON va.id=pa.artist_id AND va.archived_at IS NULL
 WHERE pa.performance_id=p.id ORDER BY
 (pa.artist_id=(SELECT host.primary_artist_id FROM live_archives host WHERE host.id=p.archive_id)) DESC NULLS LAST,
 pa.position,pa.id LIMIT 1
 ) singer ON true WHERE p.archived_at IS NULL"""

# Match on narrow rows first; constructing PERFORMANCE_SQL for every candidate
# makes a paged search pay for all setlist display fields and lateral aggregates.
SEARCH_CANDIDATES_SQL = f"""WITH matched_artists AS MATERIALIZED (
 SELECT a.id,a.name_native,a.name_ko,a.name_latin FROM artists a
 WHERE a.archived_at IS NULL AND (a.name_native ILIKE :query OR a.name_ko ILIKE :query
 OR a.name_latin ILIKE :query OR EXISTS (
 SELECT 1 FROM artist_aliases al WHERE al.artist_id=a.id AND al.alias ILIKE :query))
), matched_names AS MATERIALIZED (
 SELECT lower(btrim(n.name)) name FROM matched_artists a
 CROSS JOIN LATERAL (VALUES (a.name_native),(a.name_ko),(a.name_latin)) n(name)
 WHERE n.name IS NOT NULL
 UNION
 SELECT lower(btrim(al.alias)) FROM artist_aliases al
 JOIN matched_artists a ON a.id=al.artist_id
), matched_song_aliases AS MATERIALIZED (
 SELECT DISTINCT al.song_id FROM song_aliases al
 JOIN songs s ON s.id=al.song_id AND s.archived_at IS NULL
 WHERE al.alias ILIKE :query
), candidates AS MATERIALIZED (
 SELECT p.id,p.archive_id,p.ordinal,COALESCE(l.broadcast_at,v.published_at) broadcast_at
 FROM performances p JOIN live_archives l ON l.id=p.archive_id
 JOIN videos v ON v.id=l.video_id
 LEFT JOIN songs s ON s.id=p.song_id AND s.archived_at IS NULL
 WHERE p.archived_at IS NULL AND {LIVE_VISIBLE} AND (
 concat_ws(' ',s.title_native,s.title_ko,s.title_latin,p.raw_title,p.raw_artist) ILIKE :query
 OR s.id IN (SELECT song_id FROM matched_song_aliases)
 OR l.primary_artist_id IN (SELECT id FROM matched_artists)
 OR EXISTS (SELECT 1 FROM performance_artists pa WHERE pa.performance_id=p.id
   AND pa.artist_id IN (SELECT id FROM matched_artists))
 OR EXISTS (SELECT 1 FROM song_artists sa WHERE sa.song_id=s.id
   AND sa.artist_id IN (SELECT id FROM matched_artists))
 OR (p.song_id IS NULL AND lower(btrim(p.raw_artist)) IN (SELECT name FROM matched_names))
))"""

class CatalogReadRepository:
    def __init__(self, session):
        self.session = session
        self.query_ms = 0.0
        self.query_count = 0

    def rows(self, sql, params=None):
        started = perf_counter()
        result = [dict(row) for row in self.session.execute(text(sql), params or {}).mappings()]
        self.query_ms += (perf_counter()-started)*1000
        self.query_count += 1
        return result

    def page(self, sql, params, offset, limit, order):
        rows = self.rows(f"SELECT q.*,count(*) OVER() _total FROM ({sql}) q ORDER BY {order} LIMIT :limit OFFSET :offset",
                         {**params,"limit":limit,"offset":offset})
        total = rows[0]["_total"] if rows else (self.rows(f"SELECT count(*) n FROM ({sql}) q",params)[0]["n"] if offset else 0)
        for row in rows:
            row.pop("_total", None)
        return {"items": rows, "total": total, "offset": offset, "limit": limit}

    def stream_groups(self):
        return self.rows('''WITH channels AS (
            SELECT e.id account_id,a.id artist_id,a.agency_id,a.entity_kind,
                   COALESCE(cs.provider_state @> '{"youtube_live_only": true}',false) live_only
            FROM external_accounts e JOIN artist_external_accounts ae ON ae.account_id=e.id
            JOIN artists a ON a.id=ae.artist_id
            LEFT JOIN collection_states cs ON cs.external_account_id=e.id
            WHERE e.platform='youtube' AND e.archived_at IS NULL AND a.archived_at IS NULL
              AND (e.collection_enabled OR cs.provider_state @> '{"youtube_live_only": true}')
              AND (a.show_in_catalog OR (a.entity_kind='group' AND ae.relationship='owner'
                   AND cs.provider_state @> '{"youtube_live_only": true}'))
        ), grouped AS (
            SELECT 'agency:'||g.id::text key,g.name_native name,'agency' kind,c.account_id
            FROM channels c JOIN agencies g ON g.id=c.agency_id AND g.archived_at IS NULL
            UNION
            SELECT 'group:'||g.id::text,COALESCE(g.name_ko,g.name_native),'group',c.account_id
            FROM channels c JOIN artists g ON g.entity_kind='group' AND g.archived_at IS NULL
              AND (g.show_in_catalog OR (c.live_only AND g.id=c.artist_id))
              AND (g.id=c.artist_id OR EXISTS (SELECT 1 FROM artist_group_members m
                   WHERE m.group_id=g.id AND m.member_id=c.artist_id AND m.left_on IS NULL))
        ) SELECT key,name,kind,array_agg(DISTINCT account_id ORDER BY account_id) account_ids
          FROM grouped GROUP BY key,name,kind ORDER BY kind,lower(name),key''')

    def live_streams(self, offset, limit, include_upcoming=False):
        # A worker-owned snapshot; GET never contacts YouTube or starts a job.
        # Expired observations must not appear as currently live.
        return self.page('''SELECT e.id account_id,e.platform_id channel_id,
            a.id artist_id,COALESCE(a.name_ko,a.name_native) artist_name,COALESCE(a.avatar_url,'') avatar_url,
            s.video_id,s.title,s.started_at,s.scheduled_at,s.status,
            CASE WHEN s.status='live' AND cs.provider_state->'youtube_live_snapshot'->>'provider'='holodex'
                 THEN COALESCE(cs.provider_state->'youtube_live_snapshot'->>'live_checked_at',
                               cs.provider_state->'youtube_live_snapshot'->>'checked_at')::timestamptz
                 ELSE (cs.provider_state->'youtube_live_snapshot'->>'checked_at')::timestamptz END checked_at
            FROM external_accounts e JOIN collection_states cs ON cs.external_account_id=e.id
            JOIN LATERAL (
                SELECT ar.id,ar.name_native,ar.name_ko,ar.avatar_url FROM artist_external_accounts ae
                JOIN artists ar ON ar.id=ae.artist_id
                WHERE ae.account_id=e.id AND ar.archived_at IS NULL
                  AND (ar.show_in_catalog OR (ar.entity_kind='group' AND ae.relationship='owner'
                       AND cs.provider_state @> '{"youtube_live_only": true}'))
                ORDER BY (ae.relationship='owner') DESC,ae.is_primary DESC,ae.position,ar.id LIMIT 1
            ) a ON true
            CROSS JOIN LATERAL (
              SELECT x.*,'live' status FROM jsonb_to_recordset(
                COALESCE(cs.provider_state->'youtube_live_snapshot'->'streams','[]'::jsonb)
              ) AS x(video_id text,title text,started_at timestamptz,scheduled_at timestamptz)
              UNION ALL
              SELECT x.*,'upcoming' status FROM jsonb_to_recordset(
                COALESCE(cs.provider_state->'youtube_live_snapshot'->'upcoming','[]'::jsonb)
              ) AS x(video_id text,title text,started_at timestamptz,scheduled_at timestamptz)
              WHERE :include_upcoming
            ) s
            WHERE e.platform='youtube' AND e.archived_at IS NULL
              AND (e.collection_enabled OR cs.provider_state @> '{"youtube_live_only": true}')
              AND e.platform_id ~ '^UC[A-Za-z0-9_-]{22}$'
              AND s.video_id ~ '^[A-Za-z0-9_-]{11}$'
              AND CASE WHEN s.status='live' AND cs.provider_state->'youtube_live_snapshot'->>'provider'='holodex'
                       THEN COALESCE(cs.provider_state->'youtube_live_snapshot'->>'live_checked_at',
                                     cs.provider_state->'youtube_live_snapshot'->>'checked_at')::timestamptz
                       ELSE (cs.provider_state->'youtube_live_snapshot'->>'checked_at')::timestamptz END
                    BETWEEN clock_timestamp() - CASE
                        WHEN s.status='upcoming' AND cs.provider_state->'youtube_live_snapshot'->>'provider'='holodex'
                        THEN interval '75 minutes' ELSE interval '15 minutes' END
                    AND clock_timestamp()
            ''', {'include_upcoming': include_upcoming}, offset, limit,
            "CASE WHEN q.status='live' THEN 0 ELSE 1 END,q.started_at DESC NULLS LAST,q.scheduled_at ASC NULLS LAST,q.account_id,q.video_id")

    def artists(self, artist_id=None):
        return self.rows(f"""WITH {SHARED_MEMBERS_CTE}, {ORIGINAL_GROUPS_CTE} SELECT a.id,a.name_native name,a.name_ko display_name,a.name_latin,
        g.name_native agency,a.bio profile_intro,a.avatar_url spotify_image_url,a.theme_color,a.debut_date,
        (yt.stats->>'subscriber_count')::bigint youtube_subscriber_count,
        (yt.stats->>'created_at')::timestamptz youtube_channel_created_at,
        (yt.stats->>'captured_at')::timestamptz youtube_statistics_updated_at,
        yt.shared_from youtube_statistics_source,
        COALESCE(sp.genres->'genres','[]'::jsonb) spotify_genres,
        (sp.genres->>'captured_at')::timestamptz spotify_genres_updated_at,
        (SELECT jsonb_build_object('id',og.group_id,'name',og.group_name,'agency',ga.name_native)
         FROM original_groups og JOIN artists grp ON grp.id=og.group_id
         LEFT JOIN agencies ga ON ga.id=grp.agency_id AND ga.archived_at IS NULL
         WHERE og.member_id=a.id) original_song_group,
        CASE WHEN a.birthday_month IS NOT NULL AND a.birthday_day IS NOT NULL THEN
          lpad(a.birthday_month::text,2,'0')||'-'||lpad(a.birthday_day::text,2,'0') END birthday,
        ARRAY[a.id] related_artist_ids,
        ARRAY(SELECT alias FROM artist_aliases WHERE artist_id=a.id ORDER BY id) name_aliases,
        COALESCE((SELECT jsonb_agg(jsonb_build_object('source_type',
          CASE WHEN e.platform='website' THEN 'official_site' ELSE e.platform END,
          'value',e.url,'label',ae.label,'is_active',true) ORDER BY ae.position,ae.id)
          FROM artist_external_accounts ae JOIN external_accounts e ON e.id=ae.account_id
          WHERE ae.artist_id=a.id AND e.archived_at IS NULL),'[]'::jsonb)
        || CASE WHEN yt.shared_from IS NOT NULL AND NOT EXISTS (
          SELECT 1 FROM artist_external_accounts ae JOIN external_accounts e ON e.id=ae.account_id
          WHERE ae.artist_id=a.id AND e.url=yt.url AND e.archived_at IS NULL)
          THEN jsonb_build_array(jsonb_build_object('source_type','youtube','value',yt.url,'label','YouTube','is_active',true))
          ELSE '[]'::jsonb END sources
        FROM artists a LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
        LEFT JOIN LATERAL (
          SELECT cs.provider_state->'youtube_channel_statistics' stats,ch.shared_from,ch.url
          FROM (
            SELECT e.id account_id,e.url,NULL::text shared_from,1 priority,ae.position,ae.id link_id
            FROM artist_external_accounts ae JOIN external_accounts e ON e.id=ae.account_id
            WHERE ae.artist_id=a.id AND ae.relationship='owner' AND e.platform='youtube' AND e.archived_at IS NULL
            UNION ALL
            SELECT sm.account_id,e.url,sm.group_name,0,sm.position,sm.link_id
            FROM shared_members sm JOIN external_accounts e ON e.id=sm.account_id WHERE sm.member_id=a.id AND sm.is_statistics_source
          ) ch LEFT JOIN collection_states cs ON cs.external_account_id=ch.account_id
          ORDER BY ch.priority,ch.position,ch.link_id LIMIT 1
        ) yt ON true
        LEFT JOIN LATERAL (
          -- Representative owned Spotify account; genres are never merged across accounts.
          SELECT cs.provider_state->'spotify_artist_genres' genres
          FROM artist_external_accounts ae JOIN external_accounts e ON e.id=ae.account_id
          LEFT JOIN collection_states cs ON cs.external_account_id=e.id
          WHERE ae.artist_id=a.id AND ae.relationship='owner' AND e.platform='spotify' AND e.archived_at IS NULL
          ORDER BY ae.is_primary DESC,ae.position,ae.id LIMIT 1
        ) sp ON true
        WHERE a.archived_at IS NULL AND a.show_in_catalog
        AND (CAST(:artist_id AS integer) IS NULL OR a.id=:artist_id)
        ORDER BY lower(a.name_native),a.id""", {"artist_id": artist_id, **SHARED_PARAMS})

    def lives(self, artist_id, offset, limit):
        return self.page(f"""SELECT {LIVE_COLUMNS},
          (SELECT count(*) FROM performances p WHERE p.archive_id=l.id AND p.archived_at IS NULL) performance_count
          {LIVE_FROM} WHERE {LIVE_VISIBLE} AND {SCOPE}""",
                         {"artist":artist_id},offset,limit,"COALESCE(q.broadcast_at,q.published_at) DESC NULLS LAST,q.id DESC")

    COVER_ORDERS = {
        'latest': 'q.published_at DESC NULLS LAST,q.id DESC',
        'oldest': 'q.published_at ASC NULLS LAST,q.id',
        # Unknown counts go last; ties keep the newest first.
        'views': 'q.view_count DESC NULLS LAST,q.published_at DESC NULLS LAST,q.id DESC',
    }

    def covers(self, artist_id, offset, limit, order='latest'):
        return self.page(f"""WITH {COVER_CREDITS_CTE} SELECT c.id,v.platform_video_id youtube_video_id,
          'https://www.youtube.com/watch?v='||v.platform_video_id youtube_url,
          v.title,v.published_at,v.duration_seconds,
          (cs.provider_state->'youtube_video_statistics'->v.platform_video_id->>'view_count')::bigint view_count,
          (cs.provider_state->'youtube_video_statistics'->v.platform_video_id->>'captured_at')::timestamptz views_updated_at
          FROM covers c JOIN videos v ON v.id=c.video_id
          LEFT JOIN collection_states cs ON cs.external_account_id=v.source_account_id
          WHERE c.archived_at IS NULL AND v.archived_at IS NULL AND v.platform='youtube'
          AND v.availability IN ('public','unlisted','unknown')
          AND {SHORT_VISIBILITY}
          AND {COVER_TITLE_SQL}
          AND EXISTS (SELECT 1 FROM cover_credits cc WHERE cc.cover_id=c.id AND cc.artist_id=:artist)""",
          {'artist': artist_id, 'short_marker': SHORT_MARKER, **COVER_TITLE_PARAMS, **SHARED_PARAMS}, offset, limit, self.COVER_ORDERS[order])

    def live(self, key):
        rows = self.rows(f"SELECT {LIVE_COLUMNS} {LIVE_FROM} WHERE {LIVE_VISIBLE} AND l.id=:id", {"id":key})
        if not rows:
            return None
        row = rows[0]
        row["performances"] = self.rows(f"SELECT * FROM ({PERFORMANCE_SQL}) p WHERE archive_id=:id ORDER BY ordinal,id", {"id":key})
        return row

    def search_performers(self, query, agency='all', artist_id=None):
        pattern = '%' + query.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        return self.rows(SEARCH_CANDIDATES_SQL + """ SELECT DISTINCT a.id,a.name_native name,a.name_ko display_name
          FROM candidates c JOIN performances p ON p.id=c.id JOIN live_archives l ON l.id=p.archive_id
          LEFT JOIN performance_artists pa ON pa.performance_id=p.id
          JOIN artists a ON a.id=COALESCE(pa.artist_id,l.primary_artist_id)
          LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
          WHERE a.archived_at IS NULL AND a.show_in_catalog
            AND (CAST(:artist AS integer) IS NULL OR a.id=:artist)
            AND (:agency='all' OR g.name_native=:agency OR (:agency='independent' AND g.id IS NULL))
          ORDER BY a.name_native,a.id""", {'query':pattern,'agency':agency,'artist':artist_id})

    def search(self, query, offset, limit, artist_id=None, song_key=None, agency=None, artist_ids=None, start=None, end=None):
        pattern = "%" + query.replace("\\","\\\\").replace("%","\\%").replace("_","\\_") + "%"
        params = {"query":pattern,"offset":offset,"limit":limit,"artist":artist_id,"song_key":song_key,"agency":agency,
                  'artists':artist_ids or [],'start':start,'end':end}
        # Scope before pagination so other singers cannot fill the first page.
        scope = """ AND (CAST(:artist AS integer) IS NULL OR EXISTS (SELECT 1 FROM performance_artists pa
          WHERE pa.performance_id=p.id AND pa.artist_id=:artist)
          OR (NOT EXISTS(SELECT 1 FROM performance_artists pa WHERE pa.performance_id=p.id) AND l.primary_artist_id=:artist))
          AND (CAST(:agency AS text) IS NULL OR :agency='all' OR EXISTS (
            SELECT 1 FROM artists ar LEFT JOIN agencies ag ON ag.id=ar.agency_id AND ag.archived_at IS NULL
            WHERE ar.archived_at IS NULL AND ar.show_in_catalog AND
              (EXISTS(SELECT 1 FROM performance_artists pa WHERE pa.performance_id=p.id AND pa.artist_id=ar.id)
               OR (NOT EXISTS(SELECT 1 FROM performance_artists pa WHERE pa.performance_id=p.id) AND ar.id=l.primary_artist_id))
              AND (ag.name_native=:agency OR (:agency='independent' AND ag.id IS NULL))))
          AND (CAST(:song_key AS text) IS NULL OR :song_key=CASE WHEN s.id IS NOT NULL THEN 'song:'||s.id::text
          ELSE 'raw:'||md5(lower(btrim(p.raw_title))||'/'||lower(btrim(COALESCE(p.raw_artist,'')))) END)
          AND (cardinality(CAST(:artists AS integer[]))=0 OR EXISTS (
            SELECT 1 FROM performance_artists pa WHERE pa.performance_id=p.id AND pa.artist_id=ANY(CAST(:artists AS integer[])))
            OR (NOT EXISTS(SELECT 1 FROM performance_artists pa WHERE pa.performance_id=p.id)
                AND l.primary_artist_id=ANY(CAST(:artists AS integer[]))))
          AND (CAST(:start AS date) IS NULL OR (COALESCE(l.broadcast_at,v.published_at) AT TIME ZONE 'Asia/Seoul')::date>=:start)
          AND (CAST(:end AS date) IS NULL OR (COALESCE(l.broadcast_at,v.published_at) AT TIME ZONE 'Asia/Seoul')::date<=:end)"""
        candidates = SEARCH_CANDIDATES_SQL[:-1] + scope + ')'
        rows = self.rows(f"""{candidates}, page AS MATERIALIZED (
        SELECT candidates.*,count(*) OVER() _total FROM candidates
        ORDER BY broadcast_at DESC NULLS LAST,archive_id DESC,ordinal,id
        LIMIT :limit OFFSET :offset)
        SELECT p.*,COALESCE(:artist,selected_singer.id,p.singer_id,l.primary_artist_id) artist_id,
        COALESCE((SELECT ar.name_native FROM artists ar WHERE ar.id=:artist),selected_singer.name_native,p.singer_name,a.name_native,'') artist_name,
        CASE WHEN CAST(:artist AS integer) IS NOT NULL THEN (SELECT ar.name_ko FROM artists ar WHERE ar.id=:artist)
          ELSE COALESCE(selected_singer.name_ko,p.singer_name_ko) END artist_name_ko,
        'https://www.youtube.com/watch?v='||v.platform_video_id youtube_url,
        v.title video_title,page.broadcast_at,
        (page.broadcast_at AT TIME ZONE 'Asia/Seoul')::date performed_on,page._total
        FROM page JOIN LATERAL (SELECT * FROM ({PERFORMANCE_SQL}) detail
          WHERE detail.id=page.id) p ON true
        JOIN live_archives l ON l.id=page.archive_id
        LEFT JOIN LATERAL (SELECT ar.id,ar.name_native,ar.name_ko FROM performance_artists pa
          JOIN artists ar ON ar.id=pa.artist_id AND ar.archived_at IS NULL
          WHERE pa.performance_id=page.id AND pa.artist_id=ANY(CAST(:artists AS integer[]))
          ORDER BY pa.position,pa.id LIMIT 1) selected_singer ON true
        JOIN videos v ON v.id=l.video_id LEFT JOIN artists a ON a.id=l.primary_artist_id AND a.archived_at IS NULL
        ORDER BY page.broadcast_at DESC NULLS LAST,page.archive_id DESC,page.ordinal,page.id""",params)
        total = rows[0].pop("_total") if rows else (
            self.rows(candidates + " SELECT count(*) n FROM candidates",params)[0]["n"]
            if offset else 0)
        for row in rows[1:]:
            row.pop("_total")
        return {"items":rows,"total":total,"offset":offset,"limit":limit}

    def statistic_rows(self, artist_id):
        cte = f"""WITH archives AS (SELECT l.id,COALESCE(l.broadcast_at,v.published_at) happened
        {LIVE_FROM} WHERE {LIVE_VISIBLE} AND {SCOPE}),
        entries AS (SELECT p.*,a.happened FROM ({PERFORMANCE_SQL}) p JOIN archives a ON a.id=p.archive_id
        WHERE EXISTS (SELECT 1 FROM performance_artists pa WHERE pa.performance_id=p.id AND pa.artist_id=:artist))"""
        # Attach aliases after grouping: repeated performances of a song do not
        # each aggregate aliases, and archived songs using raw keys get none.
        songs = self.rows(cte+""", grouped_songs AS (
        SELECT song_key,MIN(song_title) title,
        MIN(NULLIF(btrim(song_title_ko),'')) title_ko,MIN(original_artist) artist,
        MIN(NULLIF(btrim(original_artist_ko),'')) artist_ko,
        originals,COUNT(*) count,MAX(happened) last_date,string_agg(DISTINCT search_text,' ') search,
        MAX(song_id) FILTER (WHERE song_key='song:'||song_id::text) alias_song_id
        FROM entries GROUP BY song_key,originals)
        SELECT g.song_key,g.title,g.title_ko,g.artist,g.artist_ko,g.originals,g.count,g.last_date,
        concat_ws(' ',g.search,al.aliases) search
        FROM grouped_songs g LEFT JOIN LATERAL (
          SELECT string_agg(alias,' ' ORDER BY id) aliases FROM song_aliases WHERE song_id=g.alias_song_id
        ) al ON true ORDER BY g.count DESC,g.song_key""",{"artist":artist_id})
        months = self.rows(cte+""" SELECT count(*) total,count(*) FILTER(WHERE EXISTS
        (SELECT 1 FROM entries e WHERE e.archive_id=archives.id)) with_setlist,
        to_char(happened AT TIME ZONE 'Asia/Seoul','YYYY-MM') month_key,
        count(*) FILTER(WHERE happened<=CURRENT_TIMESTAMP) activity_count
        FROM archives GROUP BY month_key ORDER BY month_key NULLS LAST""",{"artist":artist_id})
        return songs, months

    def concerts(self, offset, limit, artist_id=None, start=None, end=None, key=None):
        from app.repositories.concert_presentation import available
        presentation = "concert_presentation" if available(self.session) else """(
            SELECT NULL::integer concert_id,NULL::text price_text,NULL::text key_visual_url,
            NULL::text stream_url,NULL::text title_original,NULL::text title_ko,
            NULL::text venue_original,NULL::text venue_ko WHERE false)"""
        day = "COALESCE((c.starts_at AT TIME ZONE 'Asia/Seoul')::date,c.event_date)"
        return self.page(f"""SELECT c.id,participants.ids artist_ids,
        COALESCE(CAST(:artist AS integer),participants.ids[1]) artist_id,c.title,
        c.starts_at,c.event_date,c.city,c.venue,c.event_format,c.status,
        'live_event' event_type,doc.source_url,doc.source_kind,ticket.url ticket_url,
        COALESCE(price.price_text,p.price_text) price_text,p.key_visual_url,p.stream_url,
        CASE WHEN p.title_original=c.title THEN p.title_ko END title_ko,
        CASE WHEN p.venue_original=c.venue THEN p.venue_ko END venue_ko
        FROM concerts c
        LEFT JOIN {presentation} p ON p.concert_id=c.id
        JOIN LATERAL (SELECT array_agg(ca.artist_id ORDER BY ca.position,ca.id) ids
          FROM concert_artists ca JOIN artists a ON a.id=ca.artist_id
          WHERE ca.concert_id=c.id AND a.archived_at IS NULL AND a.show_in_catalog) participants ON participants.ids IS NOT NULL
        LEFT JOIN source_documents doc ON doc.id=c.source_document_id
        LEFT JOIN LATERAL (SELECT url FROM concert_ticket_windows WHERE concert_id=c.id AND url IS NOT NULL
          ORDER BY opens_at NULLS LAST,id LIMIT 1) ticket ON true
        LEFT JOIN LATERAL (SELECT price_text FROM concert_ticket_windows WHERE concert_id=c.id AND price_text IS NOT NULL
          ORDER BY opens_at NULLS LAST,id LIMIT 1) price ON true
        WHERE c.archived_at IS NULL AND c.status<>'cancelled'
        AND (CAST(:artist AS integer) IS NULL OR :artist=ANY(participants.ids))
        AND (CAST(:start AS date) IS NULL OR {day}>=:start)
        AND (CAST(:end AS date) IS NULL OR {day}<:end)
        AND (CAST(:key AS integer) IS NULL OR c.id=:key)""",
        {"artist":artist_id,"start":start,"end":end,"key":key},offset,limit,"COALESCE(q.starts_at,q.event_date::timestamp AT TIME ZONE 'Asia/Seoul') NULLS LAST,q.id")

    def concert_ticket_windows(self, concert_id):
        return self.rows("""SELECT label,opens_at,closes_at,url,price_text FROM concert_ticket_windows
        WHERE concert_id=:id ORDER BY opens_at NULLS LAST,id""",{"id":concert_id})

    def albums(self, artist_id=None, key=None):
        # is_primary: the listed artist is an album-level credit (own release) rather than
        # only a track credit (appears on). NULL when no artist scopes the read.
        # A member of an approved original-song group (VESPERBELL, HONK THE HORN, ...) also
        # lists the group's releases, matching the original-song tab; credits are unchanged.
        return self.rows(f"""WITH {ORIGINAL_GROUPS_CTE}, scope AS MATERIALIZED (
          SELECT CAST(:artist AS integer) id WHERE CAST(:artist AS integer) IS NOT NULL
          UNION SELECT og.group_id FROM original_groups og WHERE og.member_id=CAST(:artist AS integer)
        ) SELECT a.id::text id,a.title_native name,a.title_ko name_ko,a.album_type,
        concat_ws('-',a.release_year::text,lpad(a.release_month::text,2,'0'),lpad(a.release_day::text,2,'0')) release_date,
        a.cover_image_url image_url,
        CASE WHEN a.spotify_album_id IS NOT NULL THEN 'https://open.spotify.com/album/'||a.spotify_album_id END spotify_url,
        (SELECT count(*) FROM album_tracks t JOIN recordings r ON r.id=t.recording_id AND r.archived_at IS NULL WHERE t.album_id=a.id) total_tracks,
        CASE WHEN CAST(:artist AS integer) IS NULL THEN NULL
          ELSE EXISTS (SELECT 1 FROM album_artists aa WHERE aa.album_id=a.id AND aa.artist_id IN (SELECT id FROM scope)) END is_primary
        FROM albums a WHERE a.archived_at IS NULL
        AND (CAST(:key AS integer) IS NULL OR a.id=:key)
        AND (CAST(:artist AS integer) IS NULL
          OR EXISTS (SELECT 1 FROM album_artists aa WHERE aa.album_id=a.id AND aa.artist_id IN (SELECT id FROM scope))
          OR EXISTS (SELECT 1 FROM album_tracks t JOIN recordings r ON r.id=t.recording_id AND r.archived_at IS NULL
            JOIN recording_artists ra ON ra.recording_id=r.id
            WHERE t.album_id=a.id AND ra.artist_id IN (SELECT id FROM scope)))
        ORDER BY a.release_year DESC NULLS LAST,a.release_month DESC NULLS LAST,a.release_day DESC NULLS LAST,a.id DESC""",
        {"artist":artist_id,"key":key})

    def tracks(self, album_id):
        """Album tracks with who performs each one.

        Spotify's own track credits (revision 006) come first, so a track on an artist's
        album that the artist does not perform (a guest track, another person's remix) is
        shown under its real performers. A credit whose Spotify ID is a registered owner
        account shows that catalog artist's names. A recording joined by ISRC holds several
        Spotify track IDs; the credits of its earliest stored one are used. Without
        provider credits (before 006 or before backfill) the registered recording credits
        are used, and an empty list means the track has no known performer.
        """
        registered = """SELECT jsonb_agg(jsonb_build_object('artist_id',a.id,'name',a.name_native,'name_ko',a.name_ko)
          ORDER BY ra.position,ra.id) FROM recording_artists ra
          JOIN artists a ON a.id=ra.artist_id AND a.archived_at IS NULL AND a.show_in_catalog
          WHERE ra.recording_id=r.id"""
        present = self.rows("SELECT to_regclass('public.recording_provider_credits') IS NOT NULL present")[0]["present"]
        artists = f"COALESCE(({registered}),'[]'::jsonb)"
        if present:
            artists = f"""COALESCE((SELECT jsonb_agg(jsonb_build_object('artist_id',owner.id,
              'name',COALESCE(owner.name_native,c.name),'name_ko',owner.name_ko) ORDER BY c.position)
              FROM recording_provider_credits c
              LEFT JOIN LATERAL (SELECT ar.id,ar.name_native,ar.name_ko FROM external_accounts ea
                JOIN artist_external_accounts e ON e.account_id=ea.id AND e.relationship='owner'
                JOIN artists ar ON ar.id=e.artist_id AND ar.archived_at IS NULL AND ar.show_in_catalog
                WHERE ea.platform='spotify' AND ea.platform_id=c.provider_artist_id AND ea.archived_at IS NULL
                ORDER BY ar.id LIMIT 1) owner ON true
              WHERE c.platform='spotify' AND c.track_id=(SELECT x.external_id FROM recording_external_ids x
                WHERE x.recording_id=r.id AND x.platform='spotify' AND EXISTS (SELECT 1 FROM recording_provider_credits pc
                  WHERE pc.platform='spotify' AND pc.track_id=x.external_id) ORDER BY x.id LIMIT 1)),
              ({registered}),'[]'::jsonb)"""
        return self.rows(f"""SELECT t.id::text id,r.id recording_id,r.song_id,r.title_native name,r.title_ko name_ko,
        r.duration_ms,t.disc_number,t.track_number,
        EXISTS(SELECT 1 FROM recording_lyrics rl WHERE rl.recording_id=r.id AND rl.archived_at IS NULL) has_lyrics,
        (SELECT 'https://www.youtube.com/watch?v='||v.platform_video_id FROM videos v
          WHERE v.id=r.official_video_id AND v.platform='youtube' AND v.archived_at IS NULL
            AND v.availability IN ('public','unlisted')) youtube_url,
        {artists} artists
        FROM album_tracks t JOIN recordings r ON r.id=t.recording_id AND r.archived_at IS NULL
        WHERE t.album_id=:id ORDER BY t.disc_number,t.track_number,t.id""",{"id":album_id})

    def lyrics(self, recording_id):
        rows = self.rows("""SELECT r.id recording_id,r.song_id,l.version,r.title_native original_title,
        COALESCE((SELECT string_agg(a.name_native,' · ' ORDER BY ra.position,ra.id) FROM recording_artists ra
          JOIN artists a ON a.id=ra.artist_id AND a.archived_at IS NULL WHERE ra.recording_id=r.id),'') artist_name,
        l.original_lyrics,COALESCE(l.translation_ko,'') translation_ko,COALESCE(l.pronunciation_ko,'') pronunciation_ko,
        d.source_url lyrics_source_url,COALESCE(d.source_kind,'') lyrics_source_type,false needs_review
        FROM recording_lyrics l JOIN recordings r ON r.id=l.recording_id
        LEFT JOIN source_documents d ON d.id=l.source_document_id
        WHERE r.id=:id AND r.archived_at IS NULL AND l.archived_at IS NULL""",{"id":recording_id})
        return rows[0] if rows else None
