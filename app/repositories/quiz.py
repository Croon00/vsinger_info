"""Read-only SQL for the quizzes.

Listening questions use only single-singer setlist rows so the answer is unambiguous. Taste-result
clips use the recommendation's crediting (performance singer, else the archive's primary artist).
"""
from sqlalchemy import text

from app.repositories.utawaku_recommend import HIKIGATARI_PATTERN

# A performance sung by exactly one catalog artist, in a visible archive. A credit for a group the
# singer belongs to does not count as a second singer: unit streams record a member's solo as
# "group + member" (e.g. HONK THE HORN + MOCO).
SINGLE_SINGER = """FROM performances p
 JOIN performance_artists pa ON pa.performance_id=p.id
 JOIN artists a ON a.id=pa.artist_id AND a.archived_at IS NULL AND a.show_in_catalog
 JOIN live_archives l ON l.id=p.archive_id AND l.archived_at IS NULL
 JOIN videos v ON v.id=l.video_id AND v.archived_at IS NULL
 WHERE p.archived_at IS NULL AND p.song_id IS NOT NULL
   AND NOT EXISTS(SELECT 1 FROM performance_artists other
                  WHERE other.performance_id=p.id AND other.artist_id<>pa.artist_id
                    AND NOT EXISTS(SELECT 1 FROM artist_group_members gm
                                   WHERE gm.group_id=other.artist_id AND gm.member_id=pa.artist_id))"""
# Same crediting as utawaku_recommend.SINGER_SONG_COUNTS_SQL.
CREDITED = """FROM performances p
 JOIN live_archives l ON l.id=p.archive_id AND l.archived_at IS NULL
 JOIN videos v ON v.id=l.video_id AND v.archived_at IS NULL
 LEFT JOIN performance_artists pa ON pa.performance_id=p.id
 JOIN artists a ON a.id=COALESCE(pa.artist_id,l.primary_artist_id) AND a.archived_at IS NULL AND a.show_in_catalog
 WHERE p.archived_at IS NULL AND p.song_id IS NOT NULL"""
# Embeddable playback needs a public video; members-only archives are usually 'unknown'.
PLAYABLE = "v.availability='public'"
HIKIGATARI = f"(v.title ~* '{HIKIGATARI_PATTERN}')"
VISIBLE = "v.availability IN ('public','unlisted','unknown')"


def artists(session, artist_ids):
    rows = session.execute(text("""SELECT a.id,a.name_native name,a.name_ko,a.avatar_url,g.name_native agency
      FROM artists a LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
      WHERE a.id=ANY(:ids)"""), {'ids': list(artist_ids)}).mappings()
    return {row['id']: dict(row) for row in rows}


def songs(session, song_ids):
    rows = session.execute(text("""SELECT s.id,s.title_native title,s.title_ko,
      (SELECT string_agg(oa.name_native,' · ' ORDER BY sa.position,sa.id) FROM song_artists sa
       JOIN artists oa ON oa.id=sa.artist_id AND oa.archived_at IS NULL WHERE sa.song_id=s.id) original_artist
      FROM songs s WHERE s.id=ANY(:ids) AND s.archived_at IS NULL"""), {'ids': list(song_ids)}).mappings()
    return {row['id']: dict(row) for row in rows}


def latest_clips(session, pairs, prefer_hikigatari=False):
    """Most recent public performance credited to each (artist_id, song_id) pair.

    ``prefer_hikigatari``: a 弾き語り stream wins over a newer one without it."""
    if not pairs:
        return {}
    first = f'{HIKIGATARI} DESC,' if prefer_hikigatari else ''
    rows = session.execute(text(f"""SELECT DISTINCT ON (a.id,p.song_id)
      a.id artist_id,p.song_id,p.archive_id,v.platform_video_id video_id,p.start_seconds,{HIKIGATARI} hikigatari
      {CREDITED} AND {PLAYABLE}
      AND (a.id,p.song_id) IN (SELECT * FROM unnest(CAST(:artists AS int[]),CAST(:songs AS int[])))
      ORDER BY a.id,p.song_id,{first}l.broadcast_at DESC NULLS LAST,p.id DESC"""),
        {'artists': [a for a, _ in pairs], 'songs': [s for _, s in pairs]}).mappings()
    return {(row['artist_id'], row['song_id']): dict(row) for row in rows}


def latest_song_clips(session, song_ids, prefer_hikigatari=False):
    """Most recent public performance of each song by any catalog artist."""
    if not song_ids:
        return {}
    first = f'{HIKIGATARI} DESC,' if prefer_hikigatari else ''
    rows = session.execute(text(f"""SELECT DISTINCT ON (p.song_id)
      a.id artist_id,p.song_id,p.archive_id,v.platform_video_id video_id,p.start_seconds,{HIKIGATARI} hikigatari
      {CREDITED} AND {PLAYABLE} AND p.song_id=ANY(:songs)
      ORDER BY p.song_id,{first}l.broadcast_at DESC NULLS LAST,p.id DESC"""), {'songs': list(song_ids)}).mappings()
    return {row['song_id']: dict(row) for row in rows}


NOT_EXCLUDED = "NOT (l.id=ANY(CAST(:excluded AS int[])))"


def singer_archives(session):
    """Archives with playable solo performances: title, credited singers and hosts (for collab checks)."""
    rows = session.execute(text(f"""SELECT l.id,v.title,array_agg(DISTINCT pa.artist_id) singers,
        (SELECT coalesce(array_agg(aa.artist_id),'{{}}') FROM archive_artists aa WHERE aa.archive_id=l.id) hosts
      {SINGLE_SINGER} AND {PLAYABLE} GROUP BY l.id,v.title""")).mappings()
    return [dict(row) for row in rows]


def vtuber_names(session):
    """Native names of visible catalog artists that own a YouTube channel, minus agency names."""
    return session.execute(text("""SELECT DISTINCT a.id,a.name_native FROM artists a
      JOIN artist_external_accounts ae ON ae.artist_id=a.id AND ae.relationship='owner'
      JOIN external_accounts e ON e.id=ae.account_id AND e.platform='youtube' AND e.archived_at IS NULL
      WHERE a.archived_at IS NULL AND a.show_in_catalog
        AND NOT EXISTS(SELECT 1 FROM agencies g WHERE lower(g.name_native)=lower(a.name_native))""")).all()


def group_pairs(session):
    return {tuple(row) for row in session.execute(text('SELECT group_id,member_id FROM artist_group_members')).all()}


def singer_pool(session, min_performances, excluded=()):
    """Catalog artists with enough playable solo performances outside ``excluded`` archives."""
    return [dict(row) for row in session.execute(text(f"""SELECT pa.artist_id id,count(*) n
      {SINGLE_SINGER} AND {PLAYABLE} AND {NOT_EXCLUDED} GROUP BY 1 HAVING count(*)>=:min"""),
        {'min': min_performances, 'excluded': list(excluded)}).mappings()]


def random_performances(session, artist_ids, excluded=()):
    """One random playable solo performance for each artist.

    ``song_seconds``: median length of the song's recordings (1-15 min) when any is known; setlist rows
    carry no end time (2026-11-30: none of the playable solo rows had one)."""
    rows = session.execute(text(f"""SELECT t.artist_id,x.*,
        (SELECT min(n.start_seconds) FROM performances n
         WHERE n.archive_id=x.archive_id AND n.archived_at IS NULL
           AND n.start_seconds>x.start_seconds) next_start_seconds,
        (SELECT round(percentile_cont(0.5) WITHIN GROUP (ORDER BY r.duration_ms)/1000) FROM recordings r
         WHERE r.song_id=x.song_id AND r.archived_at IS NULL
           AND r.duration_ms BETWEEN 60000 AND 900000) song_seconds
      FROM unnest(CAST(:artists AS int[])) t(artist_id)
      CROSS JOIN LATERAL (SELECT p.id performance_id,p.archive_id,p.song_id,p.start_seconds,p.end_seconds,
        v.platform_video_id video_id,v.duration_seconds video_duration_seconds,l.broadcast_at
        {SINGLE_SINGER} AND {PLAYABLE} AND {NOT_EXCLUDED} AND pa.artist_id=t.artist_id
        ORDER BY random() LIMIT 1) x"""), {'artists': list(artist_ids), 'excluded': list(excluded)}).mappings()
    return [dict(row) for row in rows]


def song_singers(session, song_ids):
    """Artists with a visible solo performance of each song (for hard distractors)."""
    rows = session.execute(text(f"""SELECT p.song_id,array_agg(DISTINCT pa.artist_id) artists
      {SINGLE_SINGER} AND {VISIBLE} AND p.song_id=ANY(:songs) GROUP BY 1"""), {'songs': list(song_ids)}).all()
    return {song_id: set(artist_ids) for song_id, artist_ids in rows}


def public_video_durations(session, video_ids):
    """platform_video_id -> duration_seconds for public YouTube videos with a known length."""
    if not video_ids:
        return {}
    rows = session.execute(text("""SELECT platform_video_id,duration_seconds FROM videos
      WHERE platform='youtube' AND platform_video_id=ANY(:ids) AND archived_at IS NULL
        AND availability='public' AND duration_seconds IS NOT NULL"""), {'ids': list(video_ids)}).all()
    return dict(rows)


def utawaku_room_rows(session, excluded=(), per_song=6):
    """Room quiz (utawaku source): up to ``per_song`` playable solo performances per song, one per singer,
    picked at random, with what `_singer_playback_end` needs and the broadcast year (Asia/Seoul)."""
    rows = session.execute(text(f"""WITH pick AS (SELECT DISTINCT ON (p.song_id,pa.artist_id)
        p.id performance_id,p.song_id,pa.artist_id,p.archive_id,p.start_seconds,p.end_seconds,
        v.platform_video_id video_id,v.duration_seconds video_duration_seconds,
        EXTRACT(YEAR FROM l.broadcast_at AT TIME ZONE 'Asia/Seoul')::int broadcast_year
        {SINGLE_SINGER} AND {PLAYABLE} AND {NOT_EXCLUDED} AND p.start_seconds IS NOT NULL
        ORDER BY p.song_id,pa.artist_id,random()),
      few AS (SELECT * FROM (SELECT pick.*,row_number() OVER (PARTITION BY song_id ORDER BY random()) rn
                             FROM pick) z WHERE rn<=:per_song),
      lengths AS (SELECT r.song_id,
          round(percentile_cont(0.5) WITHIN GROUP (ORDER BY r.duration_ms)/1000) song_seconds
        FROM recordings r WHERE r.song_id IN (SELECT song_id FROM few) AND r.archived_at IS NULL
          AND r.duration_ms BETWEEN 60000 AND 900000 GROUP BY r.song_id)
      SELECT few.*,lengths.song_seconds,
        (SELECT min(n.start_seconds) FROM performances n WHERE n.archive_id=few.archive_id
           AND n.archived_at IS NULL AND n.start_seconds>few.start_seconds) next_start_seconds
      FROM few LEFT JOIN lengths USING (song_id)"""),
        {'excluded': list(excluded), 'per_song': per_song}).mappings()
    return [dict(row) for row in rows]


def song_singer_counts(session, blocked=()):
    """song_id -> distinct singers with a playable solo setlist take (utawaku difficulty)."""
    rows = session.execute(text(f"""SELECT p.song_id,count(DISTINCT pa.artist_id) {SINGLE_SINGER} AND {PLAYABLE}
      AND p.start_seconds IS NOT NULL AND NOT (v.platform_video_id=ANY(CAST(:blocked AS text[]))) GROUP BY 1"""),
        {'blocked': list(blocked)}).all()
    return dict(rows)


def song_aliases(session, song_ids):
    rows = session.execute(text('SELECT song_id,alias FROM song_aliases WHERE song_id=ANY(:ids)'),
                           {'ids': list(song_ids)}).all()
    aliases = {}
    for song_id, alias in rows:
        aliases.setdefault(song_id, []).append(alias)
    return aliases


def recording_songs(session, recording_ids):
    """song_id -> lowest recording id among ``recording_ids`` linked to it."""
    rows = session.execute(text("""SELECT song_id,min(id) FROM recordings WHERE id=ANY(:ids)
      AND song_id IS NOT NULL AND archived_at IS NULL GROUP BY song_id"""), {'ids': list(recording_ids)}).all()
    return dict(rows)


def video_years(session, video_ids):
    """platform_video_id -> YouTube publish year (Asia/Seoul) for videos with a known publish time."""
    if not video_ids:
        return {}
    rows = session.execute(text("""SELECT platform_video_id,
        EXTRACT(YEAR FROM published_at AT TIME ZONE 'Asia/Seoul')::int FROM videos
      WHERE platform='youtube' AND platform_video_id=ANY(:ids) AND archived_at IS NULL
        AND published_at IS NOT NULL"""), {'ids': list(video_ids)}).all()
    return dict(rows)
