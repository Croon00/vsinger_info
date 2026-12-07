"""Multiplayer original-song title quiz rooms (beta). See `app/services/quiz_rooms.py`."""
import json
import secrets
import time
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import require_api_key
from app.db.catalog_session import catalog_runtime_session, get_catalog_session
from app.services import quiz_room_pool as pool
from app.services.quiz_rooms import Hub, RoomError

router = APIRouter(prefix='/quiz/rooms', tags=['quiz'])
MAX_MESSAGE_BYTES = 8192  # settings may list up to pool.MAX_PICKED_ARTISTS singer ids


class PoolAgency(BaseModel):
    name: str
    count: int


class PoolArtist(BaseModel):
    id: int
    name: str
    name_ko: str | None
    group: str  # one of pool.SELECTABLE_AGENCIES, or 'others' (other agencies and independents)
    agency: str | None
    count: int


class RoomPool(BaseModel):
    total: int
    min_songs: int
    agencies: list[PoolAgency]  # pool.GROUPS: the four agencies, then 'others'
    artists: list[PoolArtist]  # singers with at least one askable title, most titles first
    # covers and utawaku: askable titles per difficulty (easy, normal, hard); empty for originals
    difficulties: list[PoolAgency] = []


def _load_songs(source: str) -> list[pool.Song]:
    with catalog_runtime_session() as session:
        return pool.load(session, source)


async def _songs(source: str) -> list[pool.Song]:
    return await run_in_threadpool(_load_songs, source)


hub = Hub(_songs)


@router.get('/pool', response_model=RoomPool, dependencies=[Depends(require_api_key)])
def room_pool(session: Annotated[Session, Depends(get_catalog_session)], response: Response,
              source: Annotated[str, Query(pattern='^(original|cover|utawaku)$')] = 'original',
              genre: Annotated[list[Literal['anime', 'jpop', 'vocaloid']] | None, Query(max_length=3)] = None,
              difficulty: Literal['random', 'easy', 'normal', 'hard'] = 'random'):
    """Clip counts per source for the room setup screen (cached for 10 minutes).

    ``genre`` (covers and utawaku): count only songs of these genres (any of them).
    ``difficulty`` (covers and utawaku): count only songs of that difficulty; ``difficulties`` always counts
    each level (within the genre pick)."""
    if not settings.quiz_rooms_enabled:
        raise HTTPException(404, 'Not Found')
    response.headers['Cache-Control'] = 'private, max-age=300'
    songs = pool.load(session, source)
    if source != 'original':
        songs = pool.by_genre(songs, genre)
    levels = pool.difficulty_counts(songs, source)
    songs = pool.by_difficulty(songs, source, difficulty)
    return dict(pool.summary(songs, pool.artist_names(session)), difficulties=levels)


@router.websocket('/ws')
async def room_socket(websocket: WebSocket):
    # Open by default since 2026-12-02; QUIZ_ROOMS_ENABLED=false closes it.
    if not settings.quiz_rooms_enabled:
        await websocket.close(code=1008)
        return
    if settings.api_key and not secrets.compare_digest(websocket.headers.get('x-api-key') or '', settings.api_key):
        await websocket.close(code=1008)
        return
    await websocket.accept()

    async def send(message: dict) -> None:
        await websocket.send_text(json.dumps(message, ensure_ascii=False))

    room = player = None
    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw.encode()) > MAX_MESSAGE_BYTES:
                await send(dict(type='error', code='too_large', message='메시지가 너무 커요.'))
                continue
            try:
                data = json.loads(raw)
                if not isinstance(data, dict):
                    raise ValueError
            except ValueError:
                await send(dict(type='error', code='invalid_message', message='잘못된 메시지예요.'))
                continue
            kind = data.get('type')
            try:
                if kind == 'ping':
                    await send(dict(type='pong', server_now=int(time.time() * 1000)))
                elif room is None:
                    if kind == 'create':
                        room, player = await hub.create(data.get('name'), send)
                    elif kind == 'join':
                        room, player = await hub.join(data.get('code'), data.get('name'), data.get('token'), send)
                    else:
                        raise RoomError('not_joined', '먼저 방에 들어가 주세요.')
                elif kind == 'settings':
                    await hub.update_settings(room, player, data.get('settings') or {})
                elif kind == 'start':
                    await hub.start(room, player)
                elif kind == 'chat':
                    await hub.chat(room, player, data)
                elif kind == 'answer':
                    await hub.answer(room, player, data)
                elif kind == 'next':
                    await hub.next(room, player)
                elif kind == 'lobby':
                    await hub.to_lobby(room, player)
                else:
                    raise RoomError('unknown', '알 수 없는 요청이에요.')
            except RoomError as exc:
                await send(dict(type='error', code=exc.code, message=exc.message))
    except WebSocketDisconnect:
        pass
    finally:
        if room is not None and player is not None:
            await hub.leave(room, player, send)
