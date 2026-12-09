from __future__ import annotations

import asyncio
import logging
import os

import uvicorn

from app.agents.scheduler import agent_loop
from app.agents.live_site_monitor import live_site_loop
from app.agents.concert_announcement_monitor import concert_announcement_loop
from app.api.main import app
from app.bots.discord_bot import start_discord_bot
from app.core.config import settings
from app.services.music_jobs import music_worker_loop
from app.services.avatar_jobs import avatar_worker_loop


async def _serve_api() -> None:
    """Railway가 지정한 PORT에서 FastAPI 서버를 실행합니다."""
    port = int(os.getenv("PORT", "8000"))
    config = uvicorn.Config(app, host="0.0.0.0", port=port, log_level="info")
    server = uvicorn.Server(config)
    await server.serve()


async def main() -> None:
    """API를 실행하고 전환 승인 뒤에만 Discord/수집 runtime을 시작합니다."""
    logging.basicConfig(level=logging.INFO)
    tasks = [_serve_api()]
    if settings.live_site_monitor_enabled:
        tasks.append(live_site_loop())
    if settings.concert_announcement_enabled:
        # Reads X posts already stored by the X scheduler; never calls X itself.
        tasks.append(concert_announcement_loop())

    if settings.runtime_cutover_enabled:
        tasks.append(start_discord_bot())
        if settings.agent_enabled:
            tasks.append(agent_loop())
            tasks.append(music_worker_loop())
            if settings.avatar_worker_enabled:
                tasks.append(avatar_worker_loop())
        else:
            logging.info("Agent loop is disabled by AGENT_ENABLED=false.")
    else:
        logging.info(
            "Discord and collection runtime are locked by "
            "RUNTIME_CUTOVER_ENABLED=false."
        )

    await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
