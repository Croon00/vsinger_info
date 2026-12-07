"""Multiplayer original-song title quiz rooms over WebSocket (beta, 2026-12-01).

Rooms live in this process's memory only: the API runs as one uvicorn process (`python -m app.runtime`),
so every player of a room reaches the same hub. Nothing is stored in the database and rooms disappear
on restart. Players are nicknames with a reconnect token; there are no accounts.

Flow: lobby -> question (everyone plays the same clip from `play_at`) -> reveal -> ... -> finished.
The host changes settings, starts and moves to the next question; any later player becomes host when
the host leaves. Players type titles in the room chat; once the clip has started the server judges each
message. Title, singer and year are three separate answers, each scored once for the first player who
types it, in any order: the title gives 500 points plus a speed bonus, a singer's name and the year
(MV/cover publish year, stream broadcast year) give fixed points. The answer is revealed when all three
are found or time runs out. Wrong guesses stay in the chat; correct messages are replaced with
"OO님 정답!" so nobody else sees them, and a found answer typed again is refused privately.
In the choice mode everyone picks one of four titles; the answer is revealed when time runs out and every
correct pick gets the same points (no speed bonus). Chat lines that would give the answer away are refused.

The question carries the YouTube video ID so browsers can play it, so a player who opens developer
tools can find the answer. That is acceptable for a friends-only beta, not for public rankings.
"""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
import random
import secrets
import time
from typing import Any, Awaitable, Callable

from app.services import quiz as quiz_service
from app.services import quiz_room_pool as pool

MAX_PLAYERS = 8
MAX_ROOMS = 100
NAME_MAX = 12
CODE_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'  # no 0/O, 1/I
CODE_LENGTH = 5
COUNTS = tuple(range(10, 101, 10))  # 10..100 (2026-12-01 request)
LISTEN = (10, 15, 20, 30)
CHOICE_ONLY_LISTEN = (10,)  # too short to type a title: choice mode only (2026-12-02 request)
MODES = ('chat', 'choice')
HINT_BEFORE_END = 5     # chat mode: show the reading's first consonants this many seconds before the end
LEAD_MS = 5000          # countdown (5, 4, 3, 2, 1) while the player loads; everyone starts together
GRACE_MS = 1500         # late answers allowed for network delay
AUTO_NEXT_SECONDS = 15  # reveal moves on by itself if the host does not
IDLE_SECONDS = 30 * 60  # a room nobody is connected to is dropped after this
BASE_POINTS, SPEED_POINTS = 500, 500
# Chat mode partial points (2026-12-01 request): first to name a singer / the year, before or after the title.
PART_POINTS = dict(artist=300, year=100)
PART_LABELS = dict(artist='가수', year='연도')
TAKEN = dict(title='제목은', artist='가수는', year='연도는')  # "… 이미 누가 맞혔어요" with the right particle
CHAT_MAX = 50           # characters per chat message
CHAT_KEEP = 30          # recent messages sent in snapshots (for reconnects)
CHAT_BURST, CHAT_WINDOW = 5, 2.0  # at most 5 messages per 2 seconds per player

Send = Callable[[dict], Awaitable[None]]


class RoomError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def now_ms() -> int:
    return int(time.time() * 1000)


@dataclass
class Player:
    id: str
    token: str
    name: str
    score: int = 0
    color: int = 0  # 0..MAX_PLAYERS-1, the same name color on every screen
    send: Send | None = None
    joined: int = field(default_factory=now_ms)
    answers: dict[int, dict] = field(default_factory=dict)  # questions this player solved first
    parts: dict[int, int] = field(default_factory=dict)  # partial points per question (chat mode)
    recent: deque = field(default_factory=lambda: deque(maxlen=CHAT_BURST))

    @property
    def connected(self) -> bool:
        return self.send is not None


@dataclass
class Room:
    code: str
    host: str
    count: int = 10
    listen: int = 20
    mode: str = 'chat'  # chat | choice
    source: str = 'original'  # original | cover | utawaku
    target: str = 'title'  # title | singer (covers and utawaku only)
    agencies: list[str] = field(default_factory=list)  # whole groups (pool.GROUPS)
    artists: list[int] = field(default_factory=list)  # single singers mixed in with the groups
    genres: list[str] = field(default_factory=list)  # song genres (covers and utawaku); none means every song
    difficulty: str = 'random'  # covers and utawaku: pool.DIFFICULTIES, by how many singers sang the song
    players: dict[str, Player] = field(default_factory=dict)
    state: str = 'lobby'  # lobby | loading | question | reveal | finished
    questions: list[dict] = field(default_factory=list)
    index: int = -1
    play_at: int = 0
    winner: str | None = None  # player who solved the current question
    claimed: dict[str, str] = field(default_factory=dict)  # partial answer kind -> player who got it first
    hint_shown: bool = False
    hint_timer: asyncio.Task | None = None
    chat: deque = field(default_factory=lambda: deque(maxlen=CHAT_KEEP))
    chat_seq: int = 0
    timer: asyncio.Task | None = None
    last_active: float = field(default_factory=time.monotonic)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def question(self) -> dict | None:
        return self.questions[self.index] if 0 <= self.index < len(self.questions) else None

    def settings(self) -> dict:
        return dict(count=self.count, listen_seconds=self.listen, agencies=self.agencies, artists=self.artists,
                    genres=self.genres, difficulty=self.difficulty, mode=self.mode, source=self.source, target=self.target)


def clean_name(value: Any) -> str:
    name = ' '.join(str(value or '').split())[:NAME_MAX]
    if not name:
        raise RoomError('invalid_name', '닉네임을 입력해 주세요.')
    return name


class Hub:
    def __init__(self, songs_loader: Callable[[str], Awaitable[list[pool.Song]]], rng: random.Random | None = None):
        self.rooms: dict[str, Room] = {}
        self.load_songs = songs_loader
        self.rng = rng or random.Random()

    # ---- membership ---------------------------------------------------------------------------
    def _new_code(self) -> str:
        for _ in range(100):
            code = ''.join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
            if code not in self.rooms:
                return code
        raise RoomError('busy', '방을 만들 수 없어요. 잠시 후 다시 시도해 주세요.')

    def prune(self) -> None:
        cutoff = time.monotonic() - IDLE_SECONDS
        for code, room in list(self.rooms.items()):
            if room.last_active < cutoff and not any(p.connected for p in room.players.values()):
                if room.timer:
                    room.timer.cancel()
                self._cancel_hint(room)
                del self.rooms[code]

    async def create(self, name: Any, send: Send) -> tuple[Room, Player]:
        self.prune()
        if len(self.rooms) >= MAX_ROOMS:
            raise RoomError('busy', '지금은 방이 너무 많아요. 잠시 후 다시 시도해 주세요.')
        player = Player(id=secrets.token_hex(4), token=secrets.token_urlsafe(16), name=clean_name(name), send=send)
        room = Room(code=self._new_code(), host=player.id, players={player.id: player})
        self.rooms[room.code] = room
        await self._welcome(room, player)
        return room, player

    async def join(self, code: Any, name: Any, token: Any, send: Send) -> tuple[Room, Player]:
        room = self.rooms.get(str(code or '').strip().upper())
        if room is None:
            raise RoomError('room_not_found', '방을 찾을 수 없어요. 방 코드를 확인해 주세요.')
        async with room.lock:
            player = next((p for p in room.players.values() if token and secrets.compare_digest(p.token, str(token))), None)
            if player is not None:  # reconnect: keep score and answers
                old, player.send = player.send, send
                if old is not None:
                    asyncio.create_task(self._safe(old, dict(type='error', code='replaced',
                                                             message='다른 창에서 다시 접속했어요.')))
            else:
                name = clean_name(name)
                if len(room.players) >= MAX_PLAYERS:
                    raise RoomError('room_full', f'방이 가득 찼어요(최대 {MAX_PLAYERS}명).')
                if any(p.name == name for p in room.players.values()):
                    raise RoomError('name_taken', '이미 같은 닉네임이 있어요.')
                used = {p.color for p in room.players.values()}
                player = Player(id=secrets.token_hex(4), token=secrets.token_urlsafe(16), name=name, send=send,
                                color=min(set(range(MAX_PLAYERS)) - used))
                room.players[player.id] = player
            room.last_active = time.monotonic()
            if room.host not in room.players or not room.players[room.host].connected:
                room.host = player.id
        await self._welcome(room, player)
        await self.broadcast_room(room)
        return room, player

    async def leave(self, room: Room, player: Player, send: Send) -> None:
        """A socket closed. In the lobby the player leaves; during a game they can reconnect."""
        async with room.lock:
            if player.send is not send:
                return  # already replaced by a newer connection
            player.send = None
            room.last_active = time.monotonic()
            if room.state in ('lobby', 'finished'):
                room.players.pop(player.id, None)
            if room.host == player.id or room.host not in room.players:
                connected = sorted((p for p in room.players.values() if p.connected), key=lambda p: p.joined)
                if connected:
                    room.host = connected[0].id
            if not room.players:
                if room.timer:
                    room.timer.cancel()
                self._cancel_hint(room)
                self.rooms.pop(room.code, None)
                return
            # The only player still to pick left: everyone remaining has picked.
            everyone = self._everyone_picked(room)
        if everyone:
            await self._reveal(room, room.index)
        else:
            await self.broadcast_room(room)

    # ---- host actions -------------------------------------------------------------------------
    def _require_host(self, room: Room, player: Player) -> None:
        if room.host != player.id:
            raise RoomError('not_host', '방장만 할 수 있어요.')

    async def update_settings(self, room: Room, player: Player, data: dict) -> None:
        self._require_host(room, player)
        if room.state not in ('lobby', 'finished'):
            raise RoomError('in_game', '게임 중에는 설정을 바꿀 수 없어요.')
        count, listen = data.get('count', room.count), data.get('listen_seconds', room.listen)
        agencies, mode = data.get('agencies', room.agencies), data.get('mode', room.mode)
        source, artists = data.get('source', room.source), data.get('artists', room.artists)
        target, genres = data.get('target', room.target), data.get('genres', room.genres)
        difficulty = data.get('difficulty', room.difficulty)
        if difficulty not in pool.DIFFICULTIES:
            raise RoomError('invalid_settings', '설정 값을 확인해 주세요.')
        if not isinstance(genres, list) or any(g not in quiz_service.SINGER_GENRES for g in genres):
            raise RoomError('invalid_settings', '설정 값을 확인해 주세요.')
        if target not in pool.TARGETS:
            raise RoomError('invalid_settings', '설정 값을 확인해 주세요.')
        if source == 'original' and target == 'singer':
            if 'target' in data:
                raise RoomError('invalid_settings', '부른 사람 맞히기는 커버·우타와꾸에서 고를 수 있어요.')
            target = 'title'  # switched to originals, where each MV has one singer
        if count not in COUNTS or listen not in LISTEN or mode not in MODES or source not in pool.SOURCES or \
                not isinstance(agencies, list) or any(a not in pool.GROUPS for a in agencies) or \
                not isinstance(artists, list) or len(artists) > pool.MAX_PICKED_ARTISTS or \
                any(type(a) is not int or a <= 0 for a in artists):
            raise RoomError('invalid_settings', '설정 값을 확인해 주세요.')
        if mode == 'chat' and listen in CHOICE_ONLY_LISTEN:
            if data.get('listen_seconds') in CHOICE_ONLY_LISTEN:
                raise RoomError('invalid_settings', '10초는 4지선다에서만 고를 수 있어요.')
            listen = 15  # switched to the chat mode: the shortest time it allows
        room.count, room.listen, room.agencies, room.mode = count, listen, sorted(set(agencies)), mode
        room.source, room.artists, room.target = source, sorted(set(artists)), target
        room.genres = [g for g in quiz_service.SINGER_GENRES if g in genres]
        room.difficulty = difficulty
        await self.broadcast_room(room)

    async def start(self, room: Room, player: Player) -> None:
        self._require_host(room, player)
        if room.state not in ('lobby', 'finished'):
            raise RoomError('in_game', '이미 게임 중이에요.')
        room.state = 'loading'
        await self.broadcast_room(room)
        try:
            # Original MVs carry no genre: the genre pick applies to covers and utawaku only.
            genres = room.genres if room.source != 'original' else []
            songs = pool.scoped(await self.load_songs(room.source), room.agencies, room.artists, genres,
                                room.source, room.difficulty)
            questions = pool.draw(songs, count=room.count, listen=room.listen, rng=self.rng, target=room.target)
        except Exception as exc:
            room.state = 'lobby'
            await self.broadcast_room(room)
            if isinstance(exc, ValueError):
                raise RoomError('not_enough_songs', '고른 범위에 곡이 부족해요.') from exc
            raise RoomError('pool_unavailable', '곡 목록을 불러오지 못했어요. 잠시 후 다시 시도해 주세요.') from exc
        async with room.lock:
            room.questions, room.index = questions, -1
            room.chat.clear()
            for p in room.players.values():
                p.score, p.answers, p.parts = 0, {}, {}
        await self._next_question(room)

    async def to_lobby(self, room: Room, player: Player) -> None:
        """After a game: everyone stays in the room and the host can change settings before starting again."""
        self._require_host(room, player)
        if room.state != 'finished':
            raise RoomError('not_finished', '게임이 끝난 뒤에 대기실로 돌아갈 수 있어요.')
        async with room.lock:
            room.state = 'lobby'
            room.questions, room.index = [], -1
            for p in room.players.values():
                p.score, p.answers, p.parts = 0, {}, {}
        await self.broadcast_room(room)

    async def next(self, room: Room, player: Player) -> None:
        self._require_host(room, player)
        if room.state != 'reveal':
            raise RoomError('not_reveal', '정답 공개 뒤에 넘어갈 수 있어요.')
        await self._next_question(room)

    # ---- game loop ----------------------------------------------------------------------------
    def _schedule(self, room: Room, delay: float, action: Callable[[], Awaitable[None]]) -> None:
        if room.timer and room.timer is not asyncio.current_task():
            room.timer.cancel()

        async def run():
            await asyncio.sleep(delay)
            await action()
        room.timer = asyncio.create_task(run())

    async def _next_question(self, room: Room) -> None:
        async with room.lock:
            if room.index + 1 >= len(room.questions):
                room.state = 'finished'
                room.index = len(room.questions)
                if room.timer and room.timer is not asyncio.current_task():
                    room.timer.cancel()
            else:
                room.index += 1
                room.state = 'question'
                room.play_at = now_ms() + LEAD_MS
                room.winner = None
                room.claimed = {}
                room.hint_shown = False
                index = room.index
                question = room.question
                deadline = (LEAD_MS + question['listen_seconds'] * 1000 + GRACE_MS) / 1000
                self._schedule(room, deadline, lambda: self._reveal(room, index))
                self._cancel_hint(room)
                if room.mode == 'chat' and question.get('hint'):
                    hint_at = (LEAD_MS + max(0, question['listen_seconds'] - HINT_BEFORE_END) * 1000) / 1000
                    room.hint_timer = asyncio.create_task(self._hint_later(room, index, hint_at))
        room.last_active = time.monotonic()
        await self.broadcast_room(room)

    @staticmethod
    def _cancel_hint(room: Room) -> None:
        if room.hint_timer and room.hint_timer is not asyncio.current_task():
            room.hint_timer.cancel()
        room.hint_timer = None

    async def _hint_later(self, room: Room, index: int, delay: float) -> None:
        await asyncio.sleep(delay)
        await self._show_hint(room, index)

    async def _show_hint(self, room: Room, index: int) -> None:
        """Nobody has the title yet with a few seconds left: show the reading's first consonants."""
        async with room.lock:
            if room.state != 'question' or room.index != index or room.winner or room.hint_shown:
                return
            room.hint_shown = True
            text = ' · '.join(f'{h["label"]} {h["text"]}' for h in room.question['hint'])
            self._add_chat(room, 'system', f'초성 힌트: {text}')
        await self.broadcast_room(room)

    def _add_chat(self, room: Room, kind: str, text: str, player: Player | None = None) -> dict:
        room.chat_seq += 1
        entry = dict(id=room.chat_seq, kind=kind, text=text, at=now_ms(),
                     player=player.id if player else None, name=player.name if player else None)
        room.chat.append(entry)
        return entry

    async def chat(self, room: Room, player: Player, data: dict) -> None:
        """A chat line; while a clip plays, the first message matching the title, a singer or the year scores."""
        text = ' '.join(str(data.get('text') or '').split())[:CHAT_MAX]
        if not text:
            return
        clock = time.monotonic()
        if len(player.recent) == CHAT_BURST and clock - player.recent[0] < CHAT_WINDOW:
            raise RoomError('slow', '너무 빨리 보내고 있어요. 잠깐 쉬었다 보내 주세요.')
        player.recent.append(clock)
        solved = entry = None
        async with room.lock:
            question = room.question
            open_question = room.state == 'question' and question is not None
            if open_question and room.mode == 'choice' and pool.is_correct(text, question['answers']):
                raise RoomError('spoiler', '정답이 보일 수 있어 보내지 않았어요.')
            judging = open_question and room.mode == 'chat'
            title = judging and pool.is_correct(text, question['answers'])
            part = None if title or not judging else self._part(question, text)
            if title or part:
                elapsed = now_ms() - room.play_at
                limit = question['listen_seconds'] * 1000
                if elapsed < 0:
                    # Correct before the clip even started: keep it private instead of spoiling it.
                    raise RoomError('too_early', '노래가 시작된 뒤에 맞혀 주세요.')
                if (part and part in room.claimed) or (title and room.winner):
                    # Someone already has it: do not show the title, name or year to the others.
                    taken = part or ('artist' if question.get('target') == 'singer' else 'title')
                    raise RoomError('claimed', f'{TAKEN[taken]} 이미 누가 맞혔어요.')
                if elapsed <= limit + GRACE_MS:
                    if title:
                        points = BASE_POINTS + round(SPEED_POINTS * max(0.0, 1 - elapsed / limit))
                        player.answers[room.index] = dict(correct=True, points=points, ms=elapsed)
                        room.winner = player.id
                        label = '가수' if question.get('target') == 'singer' else '제목'
                        entry = self._add_chat(room, 'correct', f'{player.name}님 {label} 정답! +{points}', player)
                    else:
                        points = PART_POINTS[part]
                        room.claimed[part] = player.id
                        player.parts[room.index] = player.parts.get(room.index, 0) + points
                        entry = self._add_chat(room, 'part', f'{player.name}님 {PART_LABELS[part]} 정답! +{points}',
                                               player)
                    if room.winner and all(kind in room.claimed for kind in self._kinds(question)):
                        solved = room.index  # nothing left to find
            if entry is None:
                entry = self._add_chat(room, 'chat', text, player)
            room.last_active = time.monotonic()
        if solved is not None:
            await self._reveal(room, solved)  # the snapshot carries the chat entry
        elif entry['kind'] in ('correct', 'part'):
            await self.broadcast_room(room)  # the snapshot shows the found answer and carries the chat entry
        else:
            await self.broadcast(room, dict(type='chat', message=entry))

    @staticmethod
    def _kinds(question: dict) -> list[str]:
        """Partial answers this question has: the singer (not when the singer is the main answer) and the
        year (not when the clip's year is unknown)."""
        return [*(['artist'] if question.get('artist_answers') else []), *(['year'] if question.get('year') else [])]

    def _found(self, room: Room, question: dict) -> list[dict]:
        """Chat mode: the answers found so far, in title/singer/year order, shown to everyone as they come."""
        song = question['song']
        singer = song['artist'] + (f" ({song['artist_ko']})" if song.get('artist_ko') and song['artist_ko'] != song['artist'] else '')
        main = dict(value=singer) if question.get('target') == 'singer' else dict(
            value=song['clean_title'], ko_translation=song.get('ko_translation'), ko_reading=song.get('ko_reading'))
        values = dict(title=main,
                      artist=dict(value=song['artist']), year=dict(value=f'{question["year"]}년'))
        who = dict(room.claimed)
        if room.winner:
            who['title'] = room.winner
        found = []
        for kind in ('title', *self._kinds(question)):
            player = room.players.get(who.get(kind) or '')
            if player is None:
                continue
            points = player.answers[room.index]['points'] if kind == 'title' else PART_POINTS[kind]
            found.append(dict(kind=kind, player=player.id, name=player.name, points=points, **values[kind]))
        return found

    @staticmethod
    def _part(question: dict, text: str) -> str | None:
        """Which partial answer a chat line gives: a singer's name or the MV's publish year (2024, 2024년)."""
        if pool.is_correct(text, question.get('artist_answers') or []):
            return 'artist'
        year = question.get('year')
        if year and pool.normalize_answer(text) in (str(year), f'{year}년'):
            return 'year'
        return None

    @staticmethod
    def _choice_points(correct: bool, elapsed_ms: int, listen_seconds: int) -> int:
        """Choice mode (2026-12-02 request): a correct pick scores like a chat title, more the sooner it
        is confirmed; a wrong pick scores nothing."""
        if not correct:
            return 0
        return BASE_POINTS + round(SPEED_POINTS * max(0.0, 1 - elapsed_ms / (listen_seconds * 1000)))

    @staticmethod
    def _everyone_picked(room: Room) -> bool:
        """Choice mode: every connected player has confirmed a pick for the current question."""
        connected = [p for p in room.players.values() if p.connected]
        return (room.mode == 'choice' and room.state == 'question' and bool(connected)
                and all(room.index in p.answers for p in connected))

    async def answer(self, room: Room, player: Player, data: dict) -> None:
        """Choice mode: one confirmed pick per question; revealed when everyone connected has picked or
        when time runs out."""
        index, choice = data.get('index'), data.get('choice')
        async with room.lock:
            question = room.question
            if room.mode != 'choice' or room.state != 'question' or index != room.index or question is None:
                raise RoomError('closed', '이미 끝난 문제예요.')
            if not isinstance(choice, int) or isinstance(choice, bool) or not 0 <= choice < len(question['options']):
                raise RoomError('invalid_answer', '보기를 다시 골라 주세요.')
            if index in player.answers:
                return
            elapsed = now_ms() - room.play_at
            if elapsed < 0:
                raise RoomError('too_early', '노래가 시작된 뒤에 골라 주세요.')
            if elapsed > question['listen_seconds'] * 1000 + GRACE_MS:
                raise RoomError('closed', '시간이 지났어요.')
            correct = choice == question['correct']
            player.answers[index] = dict(choice=choice, correct=correct, points=self._choice_points(
                correct, elapsed, question['listen_seconds']), ms=elapsed)
            everyone = self._everyone_picked(room)
        if everyone:
            await self._reveal(room, index)
        else:
            await self.broadcast_room(room)

    async def _reveal(self, room: Room, index: int) -> None:
        async with room.lock:
            if room.state != 'question' or room.index != index:
                return
            room.state = 'reveal'
            self._cancel_hint(room)
            for p in room.players.values():
                p.score += p.answers.get(index, {}).get('points', 0) + p.parts.get(index, 0)
            song = room.question['song']
            title = song['clean_title']
            if room.mode == 'choice':
                right = sum(1 for p in room.players.values() if p.answers.get(index, {}).get('correct'))
                self._add_chat(room, 'system', f'정답은 「{title}」 · {right}명 정답')
            else:
                extra = ''.join([f' · {song["artist"]}' if song.get('artist') else '',
                                 f' · {song["year"]}년' if song.get('year') else ''])
                self._add_chat(room, 'system', (f'정답은 「{title}」' if room.winner
                                                else f'아무도 못 맞혔어요. 정답은 「{title}」') + extra)
            self._schedule(room, AUTO_NEXT_SECONDS, lambda: self._auto_next(room, index))
        await self.broadcast_room(room)

    async def _auto_next(self, room: Room, index: int) -> None:
        if room.state == 'reveal' and room.index == index:
            await self._next_question(room)

    # ---- messages -----------------------------------------------------------------------------
    def snapshot(self, room: Room, viewer: Player | None = None) -> dict:
        question = room.question
        players = sorted(room.players.values(), key=lambda p: p.joined)
        data: dict[str, Any] = dict(
            code=room.code, state=room.state, host=room.host, settings=room.settings(),
            index=room.index, total=len(room.questions), server_now=now_ms(),
            players=[dict(id=p.id, name=p.name, score=p.score, connected=p.connected, color=p.color,
                          answered=room.state in ('question', 'reveal') and room.index in p.answers)
                     for p in players],
            chat=list(room.chat),
        )
        if question is not None and room.state in ('question', 'reveal'):
            data['question'] = dict(
                index=room.index, video_id=question['video_id'], clip_start=question['clip_start'],
                listen_seconds=question['listen_seconds'], play_at=room.play_at,
            )
            if room.hint_shown:
                data['question']['hint'] = question['hint']
            data['question']['target'] = question.get('target', 'title')
            if question.get('prompt'):
                data['question']['prompt'] = question['prompt']
            if room.mode == 'chat':
                data['question'].update(kinds=['title', *self._kinds(question)],
                                        found=self._found(room, question))
            if room.mode == 'choice':
                data['question'].update(
                    options=question['options'],
                    my_choice=(viewer.answers.get(room.index) or {}).get('choice') if viewer else None)
        if question is not None and room.state == 'reveal':
            winner = room.players.get(room.winner) if room.winner else None
            solved = winner.answers.get(room.index) if winner else None
            data['reveal'] = dict(
                song=question['song'],
                winner=dict(player=winner.id, name=winner.name, points=solved['points'],
                            seconds=round(max(0, solved['ms']) / 1000, 1)) if solved else None,
            )
            if room.mode == 'chat':
                data['reveal']['parts'] = [
                    dict(kind=kind, player=pid, name=room.players[pid].name, points=PART_POINTS[kind])
                    for kind, pid in room.claimed.items() if pid in room.players]
            if room.mode == 'choice':
                data['reveal'].update(correct=question['correct'], results=[
                    dict(player=p.id, choice=p.answers[room.index]['choice'],
                         correct=p.answers[room.index]['correct'], points=p.answers[room.index]['points'])
                    for p in players if room.index in p.answers])
        if room.state == 'finished':
            ranked = sorted(players, key=lambda p: (-p.score, p.joined))
            data['ranking'] = [dict(player=p.id, name=p.name, score=p.score,
                                    correct=sum(1 for a in p.answers.values() if a['correct'])) for p in ranked]
        return data

    @staticmethod
    async def _safe(send: Send, message: dict) -> bool:
        try:
            await send(message)
            return True
        except Exception:
            return False

    async def _welcome(self, room: Room, player: Player) -> None:
        if player.send:
            await self._safe(player.send, dict(type='welcome', you=dict(id=player.id, token=player.token),
                                               room=self.snapshot(room, player)))

    async def broadcast(self, room: Room, message: dict) -> None:
        for player in list(room.players.values()):
            if player.send:
                await self._safe(player.send, message)

    async def broadcast_room(self, room: Room) -> None:
        for player in list(room.players.values()):
            if player.send:
                await self._safe(player.send, dict(type='room', room=self.snapshot(room, player)))
