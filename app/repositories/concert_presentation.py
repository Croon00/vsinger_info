"""Optional presentation data, shared by both concert collectors after revision 012."""
from sqlalchemy import text


def available(session):
    return session.execute(text("SELECT to_regclass('public.concert_presentation') IS NOT NULL")).scalar_one()


def save_presentation(session, concert_id, event, *, replace, page_price=None):
    params = dict(id=concert_id, title=event.title, venue=event.venue,
                  title_ko=getattr(event, "title_ko", None), venue_ko=getattr(event, "venue_ko", None),
                  image=event.key_visual_url, stream=event.stream_url,
                  price=page_price, replace=replace)
    if not any(params[k] for k in ("title_ko", "venue_ko", "image", "stream", "price")) or not available(session):
        return
    session.execute(text("""
        INSERT INTO concert_presentation AS p
            (concert_id,title_original,title_ko,venue_original,venue_ko,key_visual_url,stream_url,price_text)
        VALUES (:id,:title,:title_ko,:venue,:venue_ko,:image,:stream,:price)
        ON CONFLICT (concert_id) DO UPDATE SET
          title_original=CASE WHEN excluded.title_ko IS NOT NULL AND (:replace OR p.title_ko IS NULL)
                              THEN excluded.title_original ELSE p.title_original END,
          title_ko=CASE WHEN :replace THEN COALESCE(excluded.title_ko,p.title_ko)
                        ELSE COALESCE(p.title_ko,excluded.title_ko) END,
          venue_original=CASE WHEN excluded.venue_ko IS NOT NULL AND (:replace OR p.venue_ko IS NULL)
                              THEN excluded.venue_original ELSE p.venue_original END,
          venue_ko=CASE WHEN :replace THEN COALESCE(excluded.venue_ko,p.venue_ko)
                        ELSE COALESCE(p.venue_ko,excluded.venue_ko) END,
          key_visual_url=CASE WHEN :replace THEN COALESCE(excluded.key_visual_url,p.key_visual_url)
                              ELSE COALESCE(p.key_visual_url,excluded.key_visual_url) END,
          stream_url=CASE WHEN :replace THEN COALESCE(excluded.stream_url,p.stream_url)
                          ELSE COALESCE(p.stream_url,excluded.stream_url) END,
          price_text=COALESCE(excluded.price_text,p.price_text)
    """), params)

def missing_translations(session):
    """Bound the daily batch and prioritize current and upcoming events."""
    if not available(session):
        return []
    return session.execute(text("""
        SELECT c.id,
          CASE WHEN p.title_original IS DISTINCT FROM c.title OR p.title_ko IS NULL THEN c.title END title,
          CASE WHEN p.venue_original IS DISTINCT FROM c.venue OR p.venue_ko IS NULL THEN c.venue END venue
        FROM concerts c
        LEFT JOIN concert_presentation p ON p.concert_id=c.id
        WHERE c.archived_at IS NULL AND c.status <> 'cancelled'
          AND ((c.title ~ '[ぁ-ヿ一-鿿]' AND (p.title_original IS DISTINCT FROM c.title OR p.title_ko IS NULL))
            OR (c.venue ~ '[ぁ-ヿ一-鿿]' AND (p.venue_original IS DISTINCT FROM c.venue OR p.venue_ko IS NULL)))
        ORDER BY abs(c.event_date - CURRENT_DATE), c.id LIMIT 20
    """)).mappings().all()


def save_translations(session, rows, translated):
    for row in rows:
        title = translated.get(f"{row['id']}:title")
        venue = translated.get(f"{row['id']}:venue")
        if not (title or venue):
            continue
        session.execute(text("""
            INSERT INTO concert_presentation AS p (concert_id,title_original,title_ko,venue_original,venue_ko)
            SELECT id,:title,:ko,:venue,:place FROM concerts
            WHERE id=:id AND (CAST(:title AS text) IS NULL OR title=:title)
                         AND (CAST(:venue AS text) IS NULL OR venue=:venue)
            ON CONFLICT (concert_id) DO UPDATE SET
              title_original=CASE WHEN excluded.title_ko IS NULL THEN p.title_original ELSE excluded.title_original END,
              title_ko=COALESCE(excluded.title_ko,p.title_ko),
              venue_original=CASE WHEN excluded.venue_ko IS NULL THEN p.venue_original ELSE excluded.venue_original END,
              venue_ko=COALESCE(excluded.venue_ko,p.venue_ko)
        """), dict(row, ko=title, place=venue))
