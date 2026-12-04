"""Read-only rows for searching and grouping cover videos by the song they cover (Korean title, original artist
names, songs covered by one artist only).

Covers carry no song_id: `app.services.catalog_read.matching_cover_keys` matches the titles in memory with the
same matcher that fills `song_title_ko` on the cover tab.
"""
from sqlalchemy import text

from app.repositories.shared_youtube import COVER_CREDITS_CTE, SHARED_PARAMS
from app.repositories.youtube_cover_rules import COVER_TITLE_PARAMS, COVER_TITLE_SQL
from app.repositories.youtube_video_format import SHORT_MARKER, SHORT_VISIBILITY

# Same visibility as the cover tab (song_explore.explore kind='cover'): public, not Shorts, cover-marked title.
COVER_TITLES_SQL = f"""WITH {COVER_CREDITS_CTE} SELECT c.id cover_id,v.title,
    array_remove(array_agg(DISTINCT a.name_native),NULL) singers
  FROM covers c JOIN videos v ON v.id=c.video_id
  JOIN external_accounts ea ON ea.id=v.source_account_id AND ea.archived_at IS NULL
  JOIN cover_credits cc ON cc.cover_id=c.id JOIN artists a ON a.id=cc.artist_id AND a.archived_at IS NULL
  LEFT JOIN collection_states cs ON cs.external_account_id=v.source_account_id
  WHERE c.archived_at IS NULL AND v.archived_at IS NULL AND v.platform='youtube'
    AND v.availability IN ('public','unlisted','unknown') AND {SHORT_VISIBILITY} AND {COVER_TITLE_SQL}
  GROUP BY c.id,v.title"""

SONG_SEARCH_SQL = """SELECT s.id,concat_ws(' ',s.title_native,s.title_latin,s.title_ko,
    string_agg(DISTINCT concat_ws(' ',ar.name_native,ar.name_ko,ar.name_latin),' '),
    string_agg(DISTINCT al.alias,' ')) search_text
  FROM songs s LEFT JOIN song_artists sa ON sa.song_id=s.id
  LEFT JOIN artists ar ON ar.id=sa.artist_id AND ar.archived_at IS NULL
  LEFT JOIN artist_aliases al ON al.artist_id=ar.id
  WHERE s.archived_at IS NULL GROUP BY s.id"""


def cover_titles(session):
    """Every live cover: id, video title and credited singer names (to keep them out of title matching)."""
    return [dict(row) for row in session.execute(text(COVER_TITLES_SQL),
                                                          {'short_marker': SHORT_MARKER, **COVER_TITLE_PARAMS, **SHARED_PARAMS}).mappings()]


def song_search_texts(session):
    """song id -> titles (native, latin, Korean) and original artist names (native, Korean, latin, aliases)."""
    return dict(session.execute(text(SONG_SEARCH_SQL)).all())
