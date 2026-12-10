import os
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Railway와 로컬 .env에서 읽어오는 앱 전체 설정입니다."""

    app_name: str = "UtaMowa (우타모와)"
    # The only normal runtime DB is the guarded unified catalog.
    database_url: str | None = None
    new_database_instance_id: str | None = None
    catalog_schema_version: str = "catalog-v2"
    api_key: str | None = None
    lyrics_editor_key: str | None = Field(default=None, repr=False)
    discord_bot_token: str | None = None
    worker_idle_seconds: int = Field(default=900, ge=1, le=86400)
    agent_interval_seconds: int = 86400
    agent_enabled: bool = False
    avatar_worker_enabled: bool = True
    agent_run_on_start: bool = False
    runtime_cutover_enabled: bool = False
    live_site_monitor_enabled: bool = True
    # Concert dates from stored official X posts (spec 024). Needs OPENAI_API_KEY and migration 011.
    concert_announcement_enabled: bool = True
    # "*" = every X account whose posts are collected (agency and artist accounts).
    concert_announcement_x_handles: str = "*"
    concert_announcement_lookback_days: int = Field(default=120, ge=1, le=730)
    concert_announcement_poll_seconds: int = Field(default=1800, ge=60, le=86400)
    # Title quiz rooms (beta, 2026-12-01): off unless set; only local development turns it on for now.
    quiz_rooms_enabled: bool = True  # QUIZ_ROOMS_ENABLED=false closes the title quiz rooms
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    x_provider: Literal["auto", "twscrape", "x_api"] = "auto"
    x_bearer_token: str | None = None
    twscrape_auth_token: str | None = None
    twscrape_ct0: str | None = None
    twscrape_username: str = "schedule_music"
    twscrape_db_path: str = "data/twscrape_accounts.db"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4.1-mini"
    openai_audio_model: str = "whisper-1"
    lyrics_audio_fallback_max_seconds: int = 500
    lyrics_audio_direct_download: bool = True
    openai_audio_max_upload_mb: int = 24
    youtube_transcript_proxy_http_url: str | None = None
    youtube_transcript_proxy_https_url: str | None = None
    webshare_proxy_username: str | None = None
    webshare_proxy_password: str | None = None
    webshare_proxy_locations: str | None = None
    ytdlp_proxy_url: str | None = None
    youtube_api_key: str | None = None
    holodex_api_key: str | None = Field(default=None, repr=False)
    holodex_poll_seconds: int = Field(default=3600, ge=60, le=3600)
    holodex_live_check_seconds: int = Field(default=180, ge=180, le=3600)
    youtube_poll_interval_seconds: int = Field(default=86400, ge=60)
    youtube_live_discovery_seconds: int = Field(default=1800, ge=60)
    youtube_live_check_seconds: int = Field(default=60, ge=30)
    youtube_auto_link_max_tracks: int = 50
    youtube_auto_link_concurrency: int = 4
    lyrics_context_extract_max_chars: int = 15000
    spotify_client_id: str | None = None
    spotify_client_secret: str | None = None
    aws_endpoint_url_s3: str | None = None
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_region: str | None = None
    avatar_bucket: str = "artists-avator"

    # Some integrations (for example twscrape's TWS_HTTP_BACKEND) read their
    # own environment variables directly. They must not prevent app settings
    # from loading when present in a local dotenv file.
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator(
        "discord_bot_token",
        "database_url",
        "new_database_instance_id",
        "api_key",
        "lyrics_editor_key",
        "x_bearer_token",
        "twscrape_auth_token",
        "twscrape_ct0",
        "openai_api_key",
        "youtube_transcript_proxy_http_url",
        "youtube_transcript_proxy_https_url",
        "webshare_proxy_username",
        "webshare_proxy_password",
        "webshare_proxy_locations",
        "ytdlp_proxy_url",
        "youtube_api_key",
        "holodex_api_key",
        "spotify_client_id",
        "spotify_client_secret",
        "aws_endpoint_url_s3",
        "aws_access_key_id",
        "aws_secret_access_key",
        "aws_region",
        mode="before",
    )
    @classmethod
    def empty_string_to_none(cls, value):
        """Railway/.env의 빈 문자열 값을 Optional 필드에서 None처럼 다루게 합니다."""
        if value == "":
            return None
        return value

    @model_validator(mode="after")
    def reject_old_database_setting(self):
        if os.environ.get("NEW_DATABASE_URL") or dotenv_values(Path(".env")).get("NEW_DATABASE_URL"):
            raise ValueError("NEW_DATABASE_URL is retired; configure DATABASE_URL only")
        return self

    @property
    def cors_allowed_origin_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_allowed_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
