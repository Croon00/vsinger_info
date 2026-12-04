"""Read-only SQL for the utawaku world cup: one song, every catalog singer's latest singing-stream take.

Uses the quizzes' single-singer setlist rows (`quiz.SINGLE_SINGER`) so each take has one clear singer, and only
public videos (embeddable playback) with a setlist start time.
"""
from sqlalchemy import text

from app.repositories.quiz import PLAYABLE, SINGLE_SINGER

TAKES = f"""{SINGLE_SINGER} AND {PLAYABLE} AND p.start_seconds IS NOT NULL
   AND NOT (v.platform_video_id=ANY(CAST(:blocked AS text[])))"""


def song_singer_counts(session, min_singers, blocked=()):
    """song_id -> number of distinct singers with a playable take, for songs sung by ``min_singers`` or more."""
    rows = session.execute(text(f"""SELECT p.song_id,count(DISTINCT pa.artist_id) singers {TAKES}
      GROUP BY 1 HAVING count(DISTINCT pa.artist_id)>=:min"""),
        {'min': min_singers, 'blocked': list(blocked)}).all()
    return dict(rows)


def latest_takes(session, song_id, blocked=()):
    """Each singer's most recent playable take of ``song_id`` (latest broadcast, then latest row).

    Carries what `quiz._singer_playback_end` needs: end time, next setlist start, video and song length."""
    rows = session.execute(text(f"""WITH take AS (SELECT DISTINCT ON (pa.artist_id)
        pa.artist_id,p.id performance_id,p.archive_id,p.start_seconds,p.end_seconds,
        v.platform_video_id video_id,v.title video_title,v.duration_seconds video_duration_seconds,l.broadcast_at
        {TAKES} AND p.song_id=:song
        ORDER BY pa.artist_id,l.broadcast_at DESC NULLS LAST,p.id DESC)
      SELECT take.*,
        (SELECT min(n.start_seconds) FROM performances n WHERE n.archive_id=take.archive_id
           AND n.archived_at IS NULL AND n.start_seconds>take.start_seconds) next_start_seconds,
        (SELECT round(percentile_cont(0.5) WITHIN GROUP (ORDER BY r.duration_ms)/1000) FROM recordings r
         WHERE r.song_id=:song AND r.archived_at IS NULL AND r.duration_ms BETWEEN 60000 AND 900000) song_seconds
      FROM take ORDER BY take.broadcast_at DESC NULLS LAST"""),
        {'song': song_id, 'blocked': list(blocked)}).mappings()
    return [dict(row) for row in rows]
