"""Quiz contracts: taste-type test and the "who sang it" listening quiz (read-only)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field
from app.schemas.music_tags import MusicTagOption

# Each axis is written as (negative pole, positive pole); a type code lists the axes in this order.
AXES: dict[str, tuple[str, str]] = {'energy': ('C', 'U'), 'mood': ('B', 'M'), 'origin': ('A', 'J'),
                                    'sound': ('R', 'E')}
TasteStyle = Literal['rock', 'ballad', 'synth-pop', 'dance-pop', 'style-jazz-jazz']


class AxisScores(BaseModel):
    energy: float = Field(ge=-1, le=1)
    mood: float = Field(ge=-1, le=1)
    origin: float = Field(ge=-1, le=1)
    sound: float = Field(ge=-1, le=1)


class PerformanceClip(BaseModel):
    archive_id: int
    video_id: str
    start_seconds: int
    artist_id: int
    artist_name: str | None = None
    artist_name_ko: str | None = None
    hikigatari: bool = Field(default=False, description='제목에 弾き語り가 있는 방송')


class TasteSong(BaseModel):
    song_id: int
    title: str
    title_ko: str | None = None
    original_artist: str | None = None
    type: str
    matched_axes: int
    performance_count: int
    singer_count: int
    clip: PerformanceClip | None = None
    styles: list[str] = Field(default_factory=list)


class TasteOriginalSong(BaseModel):
    recording_id: int
    title: str
    title_ko: str | None = None
    artist_name: str
    video_id: str
    matched_axes: list[Literal['energy', 'mood', 'sound']] = Field(default_factory=list)
    styles: list[str] = Field(default_factory=list)


class QuizArtist(BaseModel):
    id: int
    name: str
    name_ko: str | None = None
    avatar_url: str | None = None
    agency: str | None = None


class TasteOriginalArtistMatch(QuizArtist):
    similarity: float = Field(ge=0, le=1)
    songs: list[TasteOriginalSong] = Field(default_factory=list, max_length=3)
    styles: list[str] = Field(default_factory=list)


class TasteArtistMatch(QuizArtist):
    similarity: float = Field(ge=0, le=1)
    profile: AxisScores
    labeled_performances: int
    feature_tags: list[str] = []  # the recommendation's feature tags (labels), e.g. '보카로'
    styles: list[str] = Field(default_factory=list)
    hikigatari: bool = Field(default=False, description='추천 기능의 히키가타리 배지')
    hikigatari_share: float = Field(default=0, description='곡이 식별된 가창 중 弾き語り 방송 비율')
    song: TasteSong | None = Field(default=None, description='songs의 첫 곡(이전 계약 호환)')
    songs: list[TasteSong] = Field(default_factory=list, max_length=3,
                                   description='대표곡 최대 3곡, 이 VTuber의 공개 아카이브가 있는 곡 우선')


class TasteResult(BaseModel):
    type_code: str
    scores: AxisScores
    hikigatari: float = Field(default=0, ge=-1, le=1, description='히키가타리 선호(-1 반주 음원 ~ 1 弾き語り)')
    artists: list[TasteArtistMatch]
    songs: list[TasteSong]
    original_artists: list[TasteOriginalArtistMatch] = Field(default_factory=list, max_length=3)
    original_songs: list[TasteOriginalSong] = Field(default_factory=list, max_length=8)
    preferred_styles: list[MusicTagOption] = Field(default_factory=list, max_length=2)
    analyzed_artists: int
    analyzed_songs: int


class SingerQuizSong(BaseModel):
    id: int
    title: str
    title_ko: str | None = None
    original_artist: str | None = None


class SingerQuestion(BaseModel):
    source: Literal['utawaku', 'cover'] = 'utawaku'
    performance_id: int | None = Field(default=None, description='우타와꾸 문제의 세트리스트 행')
    archive_id: int | None = Field(default=None, description='우타와꾸 문제의 방송')
    cover_id: int | None = Field(default=None, description='커버 문제의 커버 영상')
    video_title: str | None = Field(default=None, description='커버 영상 제목. 가창자 이름이 들어 있어 답한 뒤에만 표시')
    video_id: str
    start_seconds: int
    end_seconds: int | None = None
    clip_start_seconds: int | None = Field(default=None, ge=0, description='첫 듣기 시작 시각(영상 기준 초)')
    playback_end_seconds: int | None = Field(default=None, ge=0, description='답변 전 듣기 종료 상한(영상 기준 초)')
    listen_seconds: int | None = Field(default=None, ge=1, description='답변 전 들려주는 길이(난이도별 120·60·30초, 곡이 짧으면 그만큼)')
    broadcast_at: datetime | None = Field(default=None, description='우타와꾸 방송 시각 또는 커버 영상 공개 시각')
    song: SingerQuizSong | None = Field(default=None, description='곡 목록과 연결되지 않은 커버는 null')
    choices: list[QuizArtist] = Field(min_length=2, max_length=4)
    answer_id: int


class SingerRound(BaseModel):
    difficulty: Literal['easy', 'normal', 'hard']
    source: Literal['utawaku', 'cover'] = 'utawaku'
    questions: list[SingerQuestion]


class SingerPoolAgency(BaseModel):
    name: str
    artist_count: int


class SingerPool(BaseModel):
    artist_count: int
    min_performances: int
    agencies: list[SingerPoolAgency]
