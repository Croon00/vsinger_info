"""SQL for concert announcements from stored X posts (spec 024, migration 011)."""
from __future__ import annotations

from app.repositories.concert_presentation import save_presentation

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.integrations.concert_announcements import EXTRACTOR_VERSION, ShowFacts

COLLECTOR = "x-announcement"
JST = timezone(timedelta(hours=9))


@dataclass(frozen=True)
class ClaimedPost:
    item_id: int
    source_url: str
    external_id: str
    raw_text: str
    published_at: datetime
    links: list[tuple[str | None, str]]
    attempt_count: int


def tables_ready(session: Session) -> bool:
    return bool(session.execute(text(
        "SELECT to_regclass('public.concert_announcement_extractions') IS NOT NULL"
    )).scalar_one())


def claim_posts(session: Session, *, handles: list[str], since: datetime, owner: str,
                limit: int, lease_seconds: int = 600) -> list[ClaimedPost]:
    """Lease new posts of the target accounts, then due retries and expired leases, newest first
    so upcoming concerts appear before old announcements are backfilled."""
    lease = {"owner": owner, "lease": lease_seconds}
    ids = session.execute(text("""
        INSERT INTO concert_announcement_extractions (source_item_id,status,lease_owner,lease_expires_at)
        SELECT si.id,'processing',:owner,clock_timestamp() + (:lease * interval '1 second')
        FROM source_items si JOIN external_accounts ea ON ea.id=si.external_account_id
        WHERE ea.platform='x' AND ea.archived_at IS NULL
          AND (CAST(:all_accounts AS boolean) OR lower(ltrim(btrim(ea.handle),'@')) = ANY(:handles))
          AND si.published_at >= :since
          AND NOT EXISTS (SELECT 1 FROM concert_announcement_extractions x WHERE x.source_item_id=si.id)
        ORDER BY si.published_at DESC, si.id DESC
        LIMIT :limit
        ON CONFLICT (source_item_id) DO NOTHING
        RETURNING source_item_id
    """), {**lease, "handles": [h.lower().lstrip("@") for h in handles], "all_accounts": "*" in handles,
           "since": since, "limit": limit}).scalars().all()
    if len(ids) < limit:
        ids += session.execute(text("""
            UPDATE concert_announcement_extractions x
            SET status='processing',lease_owner=:owner,
                lease_expires_at=clock_timestamp() + (:lease * interval '1 second')
            WHERE x.source_item_id IN (
              SELECT d.source_item_id FROM concert_announcement_extractions d
              JOIN source_items si ON si.id=d.source_item_id
              WHERE (d.status='retry' AND d.next_attempt_at <= clock_timestamp())
                 OR (d.status='processing' AND d.lease_expires_at < clock_timestamp())
              ORDER BY si.published_at DESC, si.id DESC
              FOR UPDATE OF d SKIP LOCKED LIMIT :limit)
            RETURNING x.source_item_id
        """), {**lease, "limit": limit - len(ids)}).scalars().all()
    if not ids:
        return []
    rows = session.execute(text("""
        SELECT si.id, si.source_url, si.external_id, si.raw_text, si.published_at, x.attempt_count
        FROM source_items si JOIN concert_announcement_extractions x ON x.source_item_id=si.id
        WHERE si.id = ANY(:ids) ORDER BY si.published_at DESC, si.id DESC
    """), {"ids": list(ids)}).mappings().all()
    links: dict[int, list[tuple[str | None, str]]] = {}
    for link in session.execute(text("""
        SELECT source_item_id, short_url, expanded_url FROM source_item_links
        WHERE source_item_id = ANY(:ids) ORDER BY source_item_id, position
    """), {"ids": list(ids)}).mappings():
        links.setdefault(link["source_item_id"], []).append((link["short_url"], link["expanded_url"]))
    return [ClaimedPost(r["id"], r["source_url"], r["external_id"], r["raw_text"], r["published_at"],
                        links.get(r["id"], []), r["attempt_count"]) for r in rows]


def finish_post(session: Session, item_id: int, *, owner: str, status: str, model: str | None = None,
                linked_urls: list[str] | None = None, result: dict | None = None,
                concert_ids: list[int] | None = None, error: str | None = None,
                attempted: bool = False, retry_at: datetime | None = None) -> bool:
    """Record a final or retry state while the lease is still ours."""
    updated = session.execute(text("""
        UPDATE concert_announcement_extractions SET
          status=:status, attempt_count=attempt_count + :attempted,
          next_attempt_at=:retry_at, lease_owner=NULL, lease_expires_at=NULL,
          extractor_version=:version, model=COALESCE(:model, model),
          linked_urls=CAST(:linked AS jsonb), result=COALESCE(CAST(:result AS jsonb), result),
          concert_ids=CAST(:concerts AS jsonb), last_error=:error,
          processed_at=CASE WHEN :status='retry' THEN NULL ELSE clock_timestamp() END
        WHERE source_item_id=:id AND status='processing' AND lease_owner=:owner
    """), {"id": item_id, "owner": owner, "status": status, "attempted": int(attempted),
           "retry_at": retry_at, "version": EXTRACTOR_VERSION, "model": model,
           "linked": json.dumps(linked_urls or []),
           "result": json.dumps(result, ensure_ascii=False) if result is not None else None,
           "concerts": json.dumps(concert_ids or []), "error": (error or None) and error[:500]})
    return updated.rowcount == 1


def _document_id(session: Session, post: ClaimedPost) -> int:
    """One source document per post; the post text is kept unchanged."""
    existing = session.execute(text("""
        SELECT id FROM source_documents
        WHERE source_kind='announcement' AND source_url=:url AND source_metadata->>'collector'=:collector
        ORDER BY id LIMIT 1
    """), {"url": post.source_url, "collector": COLLECTOR}).scalar_one_or_none()
    if existing:
        return existing
    content = post.raw_text.strip() or post.source_url
    return session.execute(text("""
        INSERT INTO source_documents
          (source_kind,source_url,external_id,captured_at,content_text,content_hash,source_metadata)
        VALUES ('announcement',:url,:external_id,clock_timestamp(),:content,:hash,CAST(:meta AS jsonb))
        RETURNING id
    """), {"url": post.source_url, "external_id": post.external_id, "content": content,
           "hash": hashlib.sha256(content.encode("utf-8")).hexdigest(),
           "meta": json.dumps({"collector": COLLECTOR, "source_item_id": post.item_id,
                               "published_at": post.published_at.isoformat()})}).scalar_one()


def _matching_concert(session: Session, show: ShowFacts, artist_ids: list[int]) -> dict | None:
    """Same date and a shared catalog artist; different known start times stay separate."""
    rows = session.execute(text("""
        SELECT c.id, c.starts_at, c.venue, c.city, d.source_metadata->>'collector' AS collector,
               d.source_metadata->>'published_at' AS applied_published_at
        FROM concerts c LEFT JOIN source_documents d ON d.id=c.source_document_id
        WHERE c.archived_at IS NULL AND c.status <> 'cancelled'
          AND COALESCE((c.starts_at AT TIME ZONE COALESCE(c.timezone_name,'Asia/Tokyo'))::date, c.event_date)=:day
          AND EXISTS (SELECT 1 FROM concert_artists ca WHERE ca.concert_id=c.id AND ca.artist_id = ANY(:ids))
        ORDER BY c.id
    """), {"day": show.event_date, "ids": artist_ids}).mappings().all()
    exact = [r for r in rows if show.starts_at and r["starts_at"] == show.starts_at]
    loose = [r for r in rows if not show.starts_at or r["starts_at"] is None]
    found = (exact or loose or [None])[0]
    return dict(found) if found else None


def _not_older(post: ClaimedPost, applied: str | None) -> bool:
    if not applied:
        return True
    try:
        return post.published_at >= datetime.fromisoformat(applied)
    except ValueError:
        return True


def _status(show: ShowFacts) -> str:
    return "completed" if show.event_date < datetime.now(JST).date() else "scheduled"


_LABEL_NOISE = re.compile(r"[\s　・/／:：()（）\[\]【】「」『』〈〉<>＜＞\-–—~〜～!！]+")
_LABEL_SUFFIX = re.compile(r"(?:のお知らせ|お申し込み|申し込み|申込み|申込|受付期間|受付|期間|開始|販売期間|のご案内)+$")


def window_key(label: str) -> str:
    """Same sale phase written differently across posts ('先行(抽選)申し込み' / '…申し込み受付')."""
    key = _LABEL_NOISE.sub("", label).casefold()
    return _LABEL_SUFFIX.sub("", key) or key


def _upsert_windows(session: Session, concert_id: int, show: ShowFacts, *, overwrite: bool) -> None:
    existing = session.execute(text("""
        SELECT id, label FROM concert_ticket_windows WHERE concert_id=:concert ORDER BY id
    """), {"concert": concert_id}).mappings().all()
    by_key: dict[str, int] = {}
    for row in existing:
        by_key.setdefault(window_key(row["label"] or ""), row["id"])
    windows = list(show.ticket_windows)
    if not windows and (show.price_text or show.ticket_url):
        windows = [None]  # A price/link without sale phases gets one summary row.
    for window in windows:
        label = window.label if window else "공연 정보"
        values = {
            "concert": concert_id, "label": label,
            "opens": window.opens_at if window else None,
            "closes": window.closes_at if window else None,
            "url": (window.url if window else None) or show.ticket_url,
            "price": show.price_text,
        }
        current = by_key.get(window_key(label))
        if current is None:
            by_key[window_key(label)] = session.execute(text("""
                INSERT INTO concert_ticket_windows (concert_id,label,opens_at,closes_at,url,price_text)
                VALUES (:concert,:label,:opens,:closes,:url,:price) RETURNING id
            """), values).scalar_one()
        elif overwrite:
            session.execute(text("""
                UPDATE concert_ticket_windows SET opens_at=COALESCE(:opens,opens_at),
                  closes_at=COALESCE(:closes,closes_at), url=COALESCE(:url,url),
                  price_text=COALESCE(:price,price_text)
                WHERE id=:id AND (COALESCE(:closes,closes_at) IS NULL OR COALESCE(:opens,opens_at) IS NULL
                                  OR COALESCE(:closes,closes_at) >= COALESCE(:opens,opens_at))
            """), values | {"id": current})
        else:
            session.execute(text("""
                UPDATE concert_ticket_windows SET price_text=COALESCE(price_text,:price), url=COALESCE(url,:url)
                WHERE id=:id
            """), values | {"id": current})


def save_show(session: Session, post: ClaimedPost, show: ShowFacts, artist_ids: list[int]) -> tuple[int, bool] | None:
    """Create or complement one concert. Returns (concert_id, created) or None if left alone.

    - x-announcement concerts are updated when this post is not older than the applied one;
      an older post (backfill runs newest first) only fills empty fields.
    - Official-page concerts (public-live-sites) only get empty venue/city and new ticket rows.
    - Any other (hand-curated) concert is never changed.
    """
    session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                    {"key": f"concert-day:{show.event_date.isoformat()}"})
    match = _matching_concert(session, show, artist_ids)
    if match and match["collector"] not in (COLLECTOR, "public-live-sites"):
        return None
    if match:
        concert_id = match["id"]
        own = match["collector"] == COLLECTOR and _not_older(post, match["applied_published_at"])
        if own:
            session.execute(text("""
                UPDATE concerts SET title=:title, event_format=:format,
                  venue=COALESCE(:venue,venue), city=COALESCE(:city,city), status=:status,
                  starts_at=COALESCE(:starts,starts_at),
                  timezone_name=CASE WHEN COALESCE(:starts,starts_at) IS NULL THEN NULL ELSE :zone END,
                  time_precision=CASE WHEN COALESCE(:starts,starts_at) IS NULL THEN 'date' ELSE 'datetime' END,
                  source_document_id=:doc
                WHERE id=:id
            """), {"id": concert_id, "title": show.title, "format": show.event_format,
                   "venue": show.venue, "city": show.city, "status": _status(show),
                   "starts": show.starts_at, "zone": show.timezone_name,
                   "doc": _document_id(session, post)})
            session.execute(text("""
                INSERT INTO concert_artists (concert_id,artist_id,position)
                SELECT :id, a, COALESCE((SELECT max(position)+1 FROM concert_artists WHERE concert_id=:id),0) + o - 1
                FROM unnest(CAST(:ids AS integer[])) WITH ORDINALITY u(a,o)
                ON CONFLICT (concert_id,artist_id) DO NOTHING
            """), {"id": concert_id, "ids": artist_ids})
        else:
            session.execute(text("""
                UPDATE concerts SET venue=COALESCE(venue,:venue), city=COALESCE(city,:city),
                  event_format=CASE WHEN event_format='online' THEN 'hybrid' ELSE event_format END
                WHERE id=:id
            """), {"id": concert_id, "venue": show.venue, "city": show.city})
        save_presentation(session, concert_id, show, replace=own)
        _upsert_windows(session, concert_id, show, overwrite=own)
        return concert_id, False
    concert_id = session.execute(text("""
        INSERT INTO concerts (title,event_format,event_date,starts_at,timezone_name,time_precision,
                              city,venue,status,source_document_id)
        VALUES (:title,:format,:day,:starts,:zone,:precision,:city,:venue,:status,:doc)
        RETURNING id
    """), {"title": show.title, "format": show.event_format, "day": show.event_date,
           "starts": show.starts_at, "zone": show.timezone_name if show.starts_at else None,
           "precision": "datetime" if show.starts_at else "date", "city": show.city,
           "venue": show.venue, "status": _status(show),
           "doc": _document_id(session, post)}).scalar_one()
    for position, artist_id in enumerate(artist_ids):
        session.execute(text("""
            INSERT INTO concert_artists (concert_id,artist_id,position) VALUES (:c,:a,:p)
            ON CONFLICT (concert_id,artist_id) DO NOTHING
        """), {"c": concert_id, "a": artist_id, "p": position})
    save_presentation(session, concert_id, show, replace=True)
    _upsert_windows(session, concert_id, show, overwrite=True)
    return concert_id, True


def announcement_concert_for(session: Session, event_date, artist_ids: list[int], starts_at=None) -> int | None:
    """An X-announcement concert the official-page collector should complement, not duplicate."""
    return session.execute(text("""
        SELECT c.id FROM concerts c JOIN source_documents d ON d.id=c.source_document_id
        WHERE c.archived_at IS NULL AND c.status <> 'cancelled'
          AND d.source_metadata->>'collector'=:collector
          AND COALESCE((c.starts_at AT TIME ZONE COALESCE(c.timezone_name,'Asia/Tokyo'))::date, c.event_date)=:day
          AND EXISTS (SELECT 1 FROM concert_artists ca WHERE ca.concert_id=c.id AND ca.artist_id = ANY(:ids))
          AND (CAST(:start AS timestamptz) IS NULL OR c.starts_at IS NULL OR c.starts_at=:start)
        ORDER BY c.starts_at NULLS LAST, c.id LIMIT 1
    """), {"collector": COLLECTOR, "day": event_date, "ids": artist_ids, "start": starts_at}).scalar_one_or_none()
