"""Read-only SQL for the same-song cover world cup: singer profiles for the credited names of cover videos."""
from sqlalchemy import text


def singer_profiles(session, names):
    """name_native -> Korean name, avatar and agency (catalog artists first when a name is shared)."""
    if not names:
        return {}
    rows = session.execute(text("""SELECT DISTINCT ON (a.name_native) a.name_native name,a.name_ko,a.avatar_url,
        g.name_native agency
      FROM artists a LEFT JOIN agencies g ON g.id=a.agency_id AND g.archived_at IS NULL
      WHERE a.name_native=ANY(:names) AND a.archived_at IS NULL
      ORDER BY a.name_native,a.show_in_catalog DESC,a.id"""), {'names': sorted(names)}).mappings()
    return {row['name']: dict(row) for row in rows}
