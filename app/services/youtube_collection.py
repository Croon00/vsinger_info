"""Independent YouTube workflow. No X, legacy SQL, or management UI dependencies."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse
import re

from app.core.config import settings
from app.integrations.youtube_catalog import YouTubeClient, YouTubeFailure, purpose
from app.services.youtube_setlist import POLICY, select_setlist
from app.services.youtube_setlist_rules import RULE_POLICY
from app.repositories import youtube_collection as repository
from app.schemas.worker_jobs import (
    SELECTION_OUTPUT_RETRY_LIMIT, SELECTION_RETRY_LIMIT, JobRequest, selection_retry_delay_seconds,
)
from app.services.youtube_original import POLICY as ORIGINAL_POLICY, eligible as original_eligible, decide as decide_original


def client():
    return YouTubeClient(settings.youtube_api_key)


def _translate(exc):
    from app.services.music_jobs import RetryableJobError, PermanentJobError
    if exc.retry:
        raise RetryableJobError(retry_after=exc.retry_after,
                                code='rate_limited' if exc.reason in ('quotaExceeded', 'dailyLimitExceeded') else None) from None
    raise PermanentJobError(exc.reason) from None


async def collect_poll(job, payload):
    from app.services.music_jobs import db_call, PermanentJobError
    state = await db_call(repository.poll_state, job.external_account_id)
    captured = datetime.now(UTC)
    provider = client()
    honk_memberships = None
    try:
        from app.integrations.honk_youtube import CHANNEL, collect_memberships
        if payload.channel_id == CHANNEL:
            honk_memberships = await collect_memberships(provider)
        if payload.backfill_video_ids:
            videos = await provider.videos(list(dict.fromkeys(payload.backfill_video_ids)))
            playlist, truncated = None, False
            if {v.id for v in videos} != set(payload.backfill_video_ids):
                raise PermanentJobError('Backfill contains unavailable videos; submit available IDs separately')
        else:
            playlist, videos, truncated = await provider.recent(payload.channel_id)
            # A long scheduled/live video can fall outside the newest uploads
            # window. Remember its ID until a later poll observes completion.
            pending = state['provider_state'].get('youtube_pending_video_ids', [])
            known = {v.id for v in videos}
            missing = [v for v in pending if isinstance(v, str) and re.fullmatch(r'[A-Za-z0-9_-]{11}', v) and v not in known][:200]
            if missing:
                videos.extend(await provider.videos(missing))
    except YouTubeFailure as exc:
        _translate(exc)
    if payload.backfill_video_ids and any(v.channel_id != payload.channel_id for v in videos):
        raise PermanentJobError('Channel mismatch')
    # An uploads playlist can include a video whose current owner is another
    # channel. Ignore that entry while continuing to poll the requested owner.
    videos = [video for video in videos if video.channel_id == payload.channel_id]
    last = state['last_polled_at']
    gap = bool(truncated and last and all(v.published_at and v.published_at > last for v in videos))
    from app.integrations.youtube_channel_statistics import ChannelStatistics
    statistics = getattr(provider, 'channel_statistics', None)
    from app.integrations.nurojunk_youtube import CHANNEL as NURO_CHANNEL, memberships
    if payload.channel_id == NURO_CHANNEL:
        honk_memberships = memberships(videos)
    return dict(state=state, captured_at=captured, playlist=playlist, truncated=truncated, gap=gap,
                honk_memberships=honk_memberships,
                videos=videos, purposes={v.id: purpose(v) or ('original' if original_eligible(v) else None) for v in videos},
                channel_statistics=statistics.model_dump(mode='json') if isinstance(statistics, ChannelStatistics) else None)


async def collect_video(job, payload):
    from app.services.music_jobs import db_call, PermanentJobError
    before = await db_call(repository.snapshot, payload.youtube_video_id)
    captured = datetime.now(UTC)
    result = dict(snapshot=before, captured_at=captured, video=None, rows=[], comment=None,
                  extractor=POLICY, outcome='unavailable')
    provider = client()
    try:
        videos = await provider.videos([payload.youtube_video_id])
        if not videos:
            # Public API cannot distinguish deletion from an inaccessible private video.
            result['outcome'] = 'private_or_deleted'
            return result
        video = videos[0]
        if video.id != payload.youtube_video_id or video.channel_id != payload.channel_id:
            raise PermanentJobError('Channel or video mismatch')
        result['video'] = video
        if video.availability == 'private':
            result['outcome'] = 'private_or_deleted'
            return result
        if payload.purpose == 'original':
            from app.repositories.youtube_original import scope
            current_scope = await db_call(scope, job.external_account_id)
            decision = decide_original(video, current_scope)
            result.update(original=decision.model_dump(), extractor=ORIGINAL_POLICY,
                          outcome='collected' if decision.status in ('new_original', 'link_recording') else decision.status)
            return result
        if purpose(video) != payload.purpose:
            result['outcome'] = 'not_eligible'
            return result
        if payload.purpose == 'cover':
            result['extractor'] = 'cover-title-v3'
            result['outcome'] = 'collected'
            return result
        due = video.ended_at + timedelta(hours=24)
        if captured < due:
            result.update(outcome='not_due' if payload.wait_count < 168 else 'wait_exhausted', due_at=due)
            return result
        comments, truncated = await provider.comments(video.id)
        result['comments_truncated'] = truncated
        if not comments:
            result['outcome'] = 'waiting' if payload.wait_count < 168 else 'wait_exhausted'
            return result
        result.update(await select_setlist(comments, video.duration_seconds, payload.judged_digest))
        status = result['selection']['status']
        rules_selected = result['selection'].get('method') == 'rules'
        result['selection']['model'] = None if rules_selected else settings.openai_model
        if status == 'selected':
            result.update(outcome='collected', extractor=RULE_POLICY if rules_selected else 'openai:' + settings.openai_model)
        elif status == 'no_songs':
            result['outcome'] = 'waiting' if payload.wait_count < 168 else 'wait_exhausted'
        elif ((status == 'transient_error' and payload.selection_retry_count < SELECTION_RETRY_LIMIT)
              or (status == 'invalid_response' and payload.selection_retry_count < SELECTION_OUTPUT_RETRY_LIMIT)):
            result['outcome'] = 'selection_retry'
            result['due_at'] = datetime.now(UTC) + timedelta(seconds=selection_retry_delay_seconds(
                payload.selection_retry_count, result['selection']['retry_after_seconds']))
        else:
            result['outcome'] = 'review_required'
        return result
    except YouTubeFailure as exc:
        if exc.reason in ('commentsDisabled', 'videoNotFound'):
            result['outcome'] = 'comments_disabled' if exc.reason == 'commentsDisabled' else 'private_or_deleted'
            return result
        _translate(exc)


def url_request(*, account_id: int, channel_id: str, url: str, purpose: str = 'archive', request_run: str = 'initial') -> JobRequest:
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError('Expected a public HTTPS YouTube URL')
    parts = parsed.path.strip('/').split('/')
    video_id = None
    if parsed.hostname == 'youtu.be' and len(parts) == 1:
        video_id = parts[0]
    elif parsed.hostname in ('youtube.com', 'www.youtube.com', 'm.youtube.com'):
        if parsed.path == '/watch':
            values = parse_qs(parsed.query).get('v', [])
            video_id = values[0] if len(values) == 1 else None
        elif len(parts) == 2 and parts[0] in ('live', 'shorts'):
            video_id = parts[1]
    if not video_id or not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
        raise ValueError('Expected an exact YouTube video URL')
    request = JobRequest(job_type='youtube_collect', external_account_id=account_id,
                        payload=dict(channel_id=channel_id, youtube_video_id=video_id, purpose=purpose, request_run=request_run))
    request.parsed_payload()
    return request


def handlers():
    from app.services.music_jobs import Handler
    return {'youtube_poll': Handler(collect_poll, repository.persist_poll, timeout_seconds=600,
                                   poll_interval_seconds=settings.youtube_poll_interval_seconds),
            'youtube_collect': Handler(collect_video, repository.persist_collect, timeout_seconds=180)}
