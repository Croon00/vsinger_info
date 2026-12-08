"""Contracts for the test-stage utawaku artist recommendation (read-only)."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from app.schemas.original_style_tags import ORIGINAL_STYLE_LABELS

RecommendSource = Literal['utawaku', 'cover', 'original']
TagGroup = Literal['genre', 'sound', 'style', 'energy', 'emotion', 'vocal', 'perform']
UtawakuTag = Literal['anime', 'jpop', 'vocaloid', 'western', 'other', 'vsinger-original',
                     'band', 'piano', 'acoustic', 'orchestral', 'electronic',
                     'rock', 'ballad', 'funk', 'synth-pop', 'dance-pop',
                     'calm', 'upbeat', 'powerful', 'grand',
                     'bright', 'warm', 'healing', 'melancholic', 'dreamy', 'dark',
                     'high_notes', 'fast_lyrics', 'rap', 'duet']
# How a singer performed in the stream, not a song tag: 'hikigatari' (弾き語り, playing their own
# guitar/piano) comes from stream titles, so it never appears in the song tag files.
PerformTag = Literal['hikigatari']
OriginalStyleTag = Literal[tuple(ORIGINAL_STYLE_LABELS)]
SongTag = UtawakuTag | OriginalStyleTag
RecommendTag = SongTag | PerformTag
# Sound/style keys reuse the original-song genre tags, energy/emotion the mood tags
# (app/schemas/music_tags.py); vocal is specific to karaoke singing demands.
GROUP_LABELS: dict[str, str] = {'genre': '장르', 'sound': '사운드', 'style': '스타일',
                                'energy': '에너지', 'emotion': '감정', 'vocal': '가창', 'perform': '연주'}
TAGS: dict[str, tuple[str, str]] = {
    'anime': ('genre', '애니송'), 'jpop': ('genre', 'J-POP'), 'vocaloid': ('genre', '보카로'),
    # 해외 팝: Western pop; 그 외: K-POP, enka, children's songs and anything else (too few to split).
    'western': ('genre', '해외 팝'), 'other': ('genre', '그 외'),
    'vsinger-original': ('genre', 'VSinger 오리지널'),
    'band': ('sound', '밴드'), 'piano': ('sound', '피아노'), 'acoustic': ('sound', '어쿠스틱'),
    'orchestral': ('sound', '오케스트라'), 'electronic': ('sound', '전자음'),
    # Metal was folded into rock and jazz into funk (재즈·시티팝) on 2026-11-30: too few songs alone.
    'rock': ('style', '록'), 'ballad': ('style', '발라드'), 'funk': ('style', '재즈·시티팝'),
    'synth-pop': ('style', '신스팝'), 'dance-pop': ('style', '댄스팝'),
    'high_notes': ('vocal', '고음'), 'fast_lyrics': ('vocal', '빠른 가사'),
    'rap': ('vocal', '랩'), 'duet': ('vocal', '듀엣'),
    'calm': ('energy', '잔잔한'), 'upbeat': ('energy', '신나는'),
    'powerful': ('energy', '힘찬'), 'grand': ('energy', '웅장한'),
    'bright': ('emotion', '밝은'), 'warm': ('emotion', '따뜻한'), 'healing': ('emotion', '치유되는'),
    'melancholic': ('emotion', '애절한'), 'dreamy': ('emotion', '몽환적인'), 'dark': ('emotion', '어두운'),
}
PERFORM_TAGS: dict[str, tuple[str, str]] = {'hikigatari': ('perform', '히키가타리')}
ORIGINAL_STYLE_TAGS = {tag: ('style', label) for tag, label in ORIGINAL_STYLE_LABELS.items()}
ALL_TAGS = {**TAGS, **ORIGINAL_STYLE_TAGS, **PERFORM_TAGS}
TAG_LABELS = {value: label for value, (_, label) in ALL_TAGS.items()}


class UtawakuSongTagItem(BaseModel):
    model_config = ConfigDict(extra='forbid')
    song_id: int = Field(ge=1)
    title: str = Field(min_length=1)
    tags: list[UtawakuTag] = Field(max_length=26)


class UtawakuSongTagCatalog(BaseModel):
    """Unreviewed estimate list: ``source`` says how the tags were produced."""
    model_config = ConfigDict(extra='forbid')
    source: str = Field(min_length=1, max_length=300)
    generated_on: str
    items: list[UtawakuSongTagItem]


class CoverTitleTagItem(BaseModel):
    """One cover video identified and tagged from its title (no song_id link in the DB)."""
    model_config = ConfigDict(extra='forbid')
    video_id: str = Field(pattern=r'^[A-Za-z0-9_-]{11}$')
    title: str = Field(min_length=1, description='태깅 당시 영상 제목(참고용)')
    is_song: bool = Field(description='곡 커버인지. 앨범 예고·잡담 방송 등은 false')
    song: str | None = Field(default=None, max_length=300, description='모델이 알아본 원곡 제목')
    artist: str | None = Field(default=None, max_length=300, description='모델이 알아본 원곡 가수')
    tags: list[UtawakuTag] = Field(default_factory=list, max_length=26)


class CoverTitleTagCatalog(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source: str = Field(min_length=1, max_length=300)
    generated_on: str
    items: list[CoverTitleTagItem]


class OriginalRecommendTagCatalog(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source: str = Field(min_length=1, max_length=300)
    items: dict[Annotated[str, Field(pattern=r'^[A-Za-z0-9_-]{11}$')], list[SongTag]]


class RecommendTagOption(BaseModel):
    value: RecommendTag
    label: str
    group: TagGroup
    song_count: int = Field(description='태그가 붙은 곡 수. 히키가타리는 히키가타리 방송에서 불린 곡 수')


class RecommendTagGroup(BaseModel):
    value: TagGroup
    label: str


class RecommendSong(BaseModel):
    song_id: int
    title: str
    title_ko: str | None = None
    artist_name: str
    performance_count: int
    singer_count: int
    tags: list[SongTag]
    hikigatari_count: int = Field(default=0, description='제목에 弾き語り가 있는 방송에서 불린 횟수')


class RecommendSongPage(BaseModel):
    items: list[RecommendSong]
    total: int
    offset: int
    limit: int


class RecommendOptions(BaseModel):
    groups: list[RecommendTagGroup]
    tags: list[RecommendTagOption]
    tag_source: str
    tagged_song_count: int
    agencies: list[str]
    source: RecommendSource = 'utawaku'
    min_count: int = Field(description='추천 후보가 되는 최소 기록 수(우타와꾸 가창 또는 커버 영상)')
    candidate_count: int
    covers: int | None = Field(default=None, description='커버 기준: 공개 커버 영상 수')
    matched_covers: int | None = Field(default=None, description='커버 기준: 제목으로 곡을 찾은 커버 수')
    title_tagged_covers: int | None = Field(default=None, description='커버 기준: 곡 마스터에 없어 제목 단위 태그를 쓴 커버 수')


class RecommendedSongUse(BaseModel):
    song_id: int
    title: str
    title_ko: str | None = None
    artist_name: str
    count: int
    video_id: str | None = Field(default=None, description='커버 기준: 이 아티스트의 해당 곡 최신 커버 영상 YouTube ID. 우타와꾸 기준: 가장 최근 공개 우타와꾸 방송 영상 ID')
    archive_id: int | None = Field(default=None, description='우타와꾸 기준: 이 아티스트가 해당 곡을 가장 최근 부른 공개 방송 ID')
    start_seconds: int | None = Field(default=None, description='우타와꾸 기준: 그 방송에서 곡이 시작하는 초')


RecommendMode = Literal['specialist', 'versatile']


class FeatureTag(BaseModel):
    value: SongTag
    label: str
    share: float = Field(description='태그된 가창 중 이 태그 곡의 비율')
    lift: float = Field(description='추천 후보 전체 비율 대비 배수')


class ArtistUtawakuProfile(BaseModel):
    artist_id: int
    available: bool = Field(description='우타와꾸 가창(30회) 또는 커버(8개) 기록이 기준 이상인지')
    source: RecommendSource = Field(default='utawaku', description='특징 태그를 계산한 기록 종류')
    tagged_performances: int
    feature_tags: list[FeatureTag]
    balanced: bool = Field(description='특징 태그 없이 여러 장르를 고르게 부름')
    versatility: float | None = Field(default=None, description='0~1, 태그 분포가 고른 정도(표본 보정)')
    hikigatari: bool = Field(default=False, description='히키가타리 배지: 히키가타리 방송 가창 비율이 기준 이상')
    hikigatari_share: float = Field(default=0, description='곡이 식별된 기록 중 제목에 弾き語り가 있는 방송(커버는 영상)의 비율')
    hikigatari_performances: int = 0


class RecommendedArtist(BaseModel):
    artist_id: int
    name: str
    name_ko: str | None = None
    agency: str | None = None
    score: float = Field(description='0~1, 결과 안에서 상대 비교용')
    total_performances: int = Field(description='곡이 식별된 우타와꾸 가창 수')
    matched_performances: int
    match_share: float = Field(description='식별된 가창 중 선택 조건에 맞는 비율')
    matched_song_count: int
    top_songs: list[RecommendedSongUse]
    feature_tags: list[FeatureTag] = []
    balanced: bool = False
    versatility: float | None = None
    hikigatari: bool = Field(default=False, description='히키가타리 배지: 히키가타리 방송 가창 비율이 기준 이상')
    hikigatari_share: float = Field(default=0, description='곡이 식별된 기록 중 제목에 弾き語り가 있는 방송(커버는 영상)의 비율')
    hikigatari_performances: int = 0


class RecommendResult(BaseModel):
    items: list[RecommendedArtist]
    candidate_count: int
