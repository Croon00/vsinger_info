"""Calendar concerts from official X announcements already stored in source_items (spec 024).

Runs apart from the X scheduler: X collection and Discord delivery never wait on it.
collect (X scheduler) -> deduplicate (one extraction row per source item) -> rule filter
-> classify + extract (one LLM call, schema checked) -> persist concerts.
"""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import openai

from app.core.config import settings
from app.db.catalog_session import catalog_runtime_session, catalog_url
from app.integrations.concert_announcements import (
    ShowFacts, build_prompt, expand_text, extract_announcement, normalize, read_linked_pages,
    rule_candidate,
)
from app.integrations.live_site_pages import USER_AGENT, PublicSiteReader
from app.repositories import concert_announcements as repo
from app.repositories.public_lives import _contains_alias, catalog_artist_rows

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 4
BATCH = 20
MAX_BATCHES = 5
PROVIDER_PAUSE = timedelta(hours=1)
# Quota, key, permission or outage: not the post's fault, so attempts are not spent.
PROVIDER_ERRORS = (openai.RateLimitError, openai.AuthenticationError, openai.PermissionDeniedError,
                   openai.APIConnectionError, openai.InternalServerError)


class ProviderPaused(Exception):
    """The model provider cannot serve requests now; stop this cycle."""


def _compact(value: str) -> str:
    return re.sub(r"\s+", "", value).casefold()


def artist_ids_for_show(rows: list[dict], show: ShowFacts) -> list[int]:
    """Catalog artists named as performers (exact name first), then in the title."""
    found: list[int] = []
    for performer in show.performers:
        key = _compact(performer)
        exact = [r["id"] for r in rows if any(
            name and _compact(name) == key
            for name in (r["name_native"], r["name_ko"], r["name_latin"], *r["aliases"]))]
        found.extend(exact or [r["id"] for r in rows if any(
            name and _contains_alias(performer, name)
            for name in (r["name_native"], r["name_ko"], r["name_latin"], *r["aliases"]))])
    found.extend(r["id"] for r in rows if any(
        name and _contains_alias(show.title, name)
        for name in (r["name_native"], r["name_ko"], r["name_latin"], *r["aliases"])))
    return list(dict.fromkeys(found))


def _handles() -> list[str]:
    return [h.strip().lstrip("@") for h in settings.concert_announcement_x_handles.split(",") if h.strip()]


def _retry_at(attempt: int) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=30 * 2 ** max(0, attempt - 1))


async def process_announcements_once(*, extract=extract_announcement, reader: PublicSiteReader | None = None,
                                     max_batches: int = MAX_BATCHES) -> dict[str, int]:
    counters = dict.fromkeys((
        "claimed", "skipped_rule", "llm_calls", "not_concert", "no_event", "no_artist",
        "saved_posts", "concerts_created", "concerts_updated", "retry", "failed", "provider_paused"), 0)
    if not catalog_url() or not settings.openai_api_key or not _handles():
        logger.info("Concert announcements skipped: DATABASE_URL, OPENAI_API_KEY or handles unset")
        return counters
    with catalog_runtime_session() as session:
        if not repo.tables_ready(session):
            logger.info("Concert announcements skipped: migration 011 is not applied")
            return counters
    owner = f"concert-{uuid4()}"
    since = datetime.now(timezone.utc) - timedelta(days=settings.concert_announcement_lookback_days)
    artists = await asyncio.to_thread(catalog_artist_rows)
    media = {}
    page_cache: dict[str, str | None] = {}
    async with httpx.AsyncClient(headers={"User-Agent": USER_AGENT, "Accept-Language": "ja,ko;q=0.9,en;q=0.8"},
                                 follow_redirects=True) as client:
        reader = reader or PublicSiteReader(client)
        for _ in range(max_batches):
            with catalog_runtime_session() as session:
                posts = repo.claim_posts(session, handles=_handles(), since=since, owner=owner, limit=BATCH)
            if not posts:
                break
            counters["claimed"] += len(posts)
            for index, post in enumerate(posts):
                try:
                    await _process_post(post, owner=owner, artists=artists, reader=reader,
                                        cache=page_cache, media=media, extract=extract, counters=counters)
                except ProviderPaused:
                    counters["provider_paused"] = 1
                    await asyncio.to_thread(_release, posts[index + 1:], owner)
                    return counters
    return counters


def _release(posts: list[repo.ClaimedPost], owner: str) -> None:
    """Hand back claimed posts untouched (no attempt spent) for the next cycle."""
    retry_at = datetime.now(timezone.utc) + PROVIDER_PAUSE
    with catalog_runtime_session() as session:
        for post in posts:
            repo.finish_post(session, post.item_id, owner=owner, status="retry",
                             retry_at=retry_at, error="provider paused")


async def _process_post(post: repo.ClaimedPost, *, owner, artists, reader, cache, extract, counters, media=None) -> None:
    def finish(**values) -> None:
        with catalog_runtime_session() as session:
            repo.finish_post(session, post.item_id, owner=owner, **values)

    if not rule_candidate(post.raw_text):
        counters["skipped_rule"] += 1
        await asyncio.to_thread(finish, status="skipped_rule")
        return
    links = [expanded for _, expanded in post.links]
    if media is None:
        media = {}
    pages = await read_linked_pages(reader, links, cache, media=media)
    body = expand_text(post.raw_text, post.links)
    prompt = build_prompt(body, post.published_at, links, pages)
    # Dates must be written in the post or a linked page; the prompt's post-date line does not count.
    grounding = "\n".join([body, *(cache[url] for url in pages if cache[url])])
    try:
        counters["llm_calls"] += 1
        result = await extract(prompt)
    except PROVIDER_ERRORS as exc:
        logger.warning("Concert extraction paused: model provider unavailable (%s)", type(exc).__name__)
        await asyncio.to_thread(_release, [post], owner)
        raise ProviderPaused from exc
    except Exception as exc:  # timeout or schema failure of this post: retry safely later
        attempt = post.attempt_count + 1
        final = attempt >= MAX_ATTEMPTS
        counters["failed" if final else "retry"] += 1
        logger.warning("Concert extraction failed for item %s (%s)", post.item_id, type(exc).__name__)
        await asyncio.to_thread(finish, status="failed" if final else "retry", attempted=True,
                                linked_urls=links, error=type(exc).__name__,
                                retry_at=None if final else _retry_at(attempt))
        return
    payload = result.model_dump()
    common = {"attempted": True, "linked_urls": links, "result": payload, "model": settings.openai_model}
    if result.kind not in ("live_event", "ticket"):
        counters["not_concert"] += 1
        await asyncio.to_thread(finish, status="not_concert", **common)
        return
    sources = [media[url] for url in pages if url in media]
    shows = normalize(result, post.published_at, set(links), grounding,
                      images={image for image, _ in sources if image},
                      streams={link for _, rows in sources for link, _ in rows})
    if not shows:
        counters["no_event"] += 1
        await asyncio.to_thread(finish, status="no_event", **common)
        return

    def persist() -> tuple[bool, list[int], int, int]:
        matched, ids, created, updated = False, [], 0, 0
        with catalog_runtime_session() as session:
            for show in shows:
                artist_ids = artist_ids_for_show(artists, show)
                if not artist_ids:
                    continue
                matched = True
                saved = repo.save_show(session, post, show, artist_ids)
                if saved and saved[0] not in ids:  # two shows may land on one date-only entry
                    ids.append(saved[0])
                    created += int(saved[1])
                    updated += int(not saved[1])
            repo.finish_post(session, post.item_id, owner=owner,
                             status="saved" if matched else "no_artist", concert_ids=ids, **common)
        return matched, ids, created, updated

    matched, ids, created, updated = await asyncio.to_thread(persist)
    counters["saved_posts" if matched else "no_artist"] += 1
    counters["concerts_created"] += created
    counters["concerts_updated"] += updated


async def concert_announcement_loop() -> None:
    while True:
        try:
            logger.info("Concert announcements processed: %s", await process_announcements_once())
        except Exception:
            logger.exception("Concert announcement processing failed")
        await asyncio.sleep(settings.concert_announcement_poll_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(asyncio.run(process_announcements_once()))
