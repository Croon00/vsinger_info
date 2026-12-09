"""Versioned, UI-independent inputs for the retained music collectors."""
from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

JobType = Literal['youtube_poll', 'youtube_collect', 'spotify_collect']
ChannelId = Annotated[str, Field(pattern=r'^UC[A-Za-z0-9_-]{22}$')]


class Payload(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    version: Literal[1] = 1
    request_run: str = Field(default='initial', min_length=1, max_length=120,
                             pattern=r'^[A-Za-z0-9._:+-]+$')


class YouTubePoll(Payload):
    channel_id: ChannelId
    # Explicit, bounded historical selection. Routine polls never backfill.
    backfill_video_ids: list[Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{11}$')]] = Field(default_factory=list, max_length=200)


# Setlist model selection retries (2026-12-01). Provider outages and rate limits (transient_error)
# can last hours, so they back off 1h, 2h, 4h, 8h, 16h, 24h (about 55h in total). An unusable
# model output (invalid_response) rarely changes on retry, so it keeps the original two retries.
SELECTION_RETRY_LIMIT = 6
SELECTION_OUTPUT_RETRY_LIMIT = 2
SELECTION_RETRY_MAX_DELAY_SECONDS = 24 * 3600


def selection_retry_delay_seconds(retry_count: int, retry_after_seconds: float = 0) -> float:
    return max(min(3600 * 2 ** retry_count, SELECTION_RETRY_MAX_DELAY_SECONDS), retry_after_seconds)


class YouTubeCollect(Payload):
    channel_id: ChannelId
    youtube_video_id: str = Field(pattern=r'^[A-Za-z0-9_-]{11}$')
    purpose: Literal['archive', 'cover', 'original'] = 'archive'
    extraction_version: str = Field(default='1', pattern=r'^[A-Za-z0-9._-]{1,40}$')
    wait_count: int = Field(default=0, ge=0, le=168)
    selection_retry_count: int = Field(default=0, ge=0, le=SELECTION_RETRY_LIMIT)
    # Comment-set digest the model already judged no_songs; waiting re-checks reuse it.
    judged_digest: str | None = Field(default=None, pattern=r'^[0-9a-f]{32}$')


class SpotifyCollect(Payload):
    spotify_artist_id: str = Field(pattern=r'^[A-Za-z0-9]{22}$')
    link_youtube: bool = False
    album_offset: int = Field(default=0, ge=0, le=1000)
    # The listing is paged one album group at a time, in ALBUM_GROUPS order.
    album_group: Literal['album', 'single', 'appears_on', 'compilation'] = 'album'
    # Set only on follow-up jobs for albums the search pass found beyond the listing.
    album_ids: list[Annotated[str, Field(pattern=r'^[A-Za-z0-9]{22}$')]] = Field(default_factory=list, max_length=10)


PAYLOAD_MODELS = {
    'youtube_poll': YouTubePoll,
    'youtube_collect': YouTubeCollect,
    'spotify_collect': SpotifyCollect,
}


class JobRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True)
    job_type: JobType
    external_account_id: int = Field(gt=0)
    video_id: int | None = Field(default=None, gt=0)
    payload: dict
    max_attempts: int = Field(default=5, ge=1, le=100)

    def parsed_payload(self) -> Payload:
        return PAYLOAD_MODELS[self.job_type].model_validate(self.payload)

    def key(self) -> str:
        payload = self.parsed_payload().model_dump()
        # Preserve keys of already queued v1 jobs when the new counter is zero.
        if payload.get('selection_retry_count') == 0:
            payload.pop('selection_retry_count')
        if 'judged_digest' in payload and payload['judged_digest'] is None:
            payload.pop('judged_digest')
        canonical = json.dumps(payload, sort_keys=True,
                               separators=(',', ':'), ensure_ascii=True)
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        return f'{self.job_type}:v1:{self.external_account_id}:{digest}'


def account_identity(job_type: str, payload: Payload) -> tuple[str, str]:
    if job_type == 'spotify_collect':
        return 'spotify', payload.spotify_artist_id
    return 'youtube', payload.channel_id


class WorkerReadiness(BaseModel):
    ready: bool
    database_verified: bool
    workers_enabled: bool
    registered_handlers: list[str] = Field(default_factory=list)
    unimplemented_handlers: list[str] = Field(default_factory=list)
    missing_credentials: list[str] = Field(default_factory=list)
    optional_features: dict[str, bool] = Field(default_factory=dict)
    active_accounts: dict[str, int] = Field(default_factory=dict)
    workers: dict = Field(default_factory=dict)
    queue: dict = Field(default_factory=dict)
