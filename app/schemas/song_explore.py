from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field
from app.schemas.music_tags import GenreTag, MoodTag, MusicTagOption, MusicTagSource


class SongPerformerRead(BaseModel):
    id: int
    name: str
    display_name: str | None = None


class SongExploreRead(BaseModel):
    genres: list[GenreTag] = Field(default_factory=list)
    moods: list[MoodTag] = Field(default_factory=list)
    music_tag_sources: list[MusicTagSource] = Field(default_factory=list)
    audio_tags: list[MusicTagOption] = Field(default_factory=list, description='오리지널 곡: YouTube 영상 ID로 연결한 음원 모델 추정 태그')
    key: str
    title: str
    title_ko: str | None = None
    artist_name: str
    youtube_video_id: str | None = None
    view_count: int | None = None
    views_updated_at: datetime | None = None
    performance_count: int | None = None
    artist_count: int | None = None
    archive_id: int | None = None
    start_seconds: int | None = None
    published_at: datetime | None = None
    recording_id: int | None = Field(default=None, description='오리지널 곡을 대표하는 녹음 ID')
    lyrics_recording_id: int | None = Field(default=None, description='오리지널 곡: 가사가 등록된 녹음 ID. 없으면 null')
    title_translation_ko: str | None = Field(default=None, description='오리지널 곡: 같이 맞추기 정답의 제목 한국어 번역(검수 전 자료 또는 편집본)')
    title_reading_ko: str | None = Field(default=None, description='오리지널 곡: 같이 맞추기 정답의 제목 한글 독음')
    artist_name_ko: str | None = Field(default=None, description='커버·오리지널: 가창 아티스트, 우타와꾸: 원곡 아티스트의 한국어 이름(없는 이름은 원어 그대로). 하나도 없으면 null')
    hikigatari: bool | None = Field(default=None, description='acoustic: 방송 제목에 弾き語り가 있음')
    acapella: bool | None = Field(default=None, description='acoustic: 방송 제목에 アカペラ가 있음')
    image_url: str | None = Field(default=None, description='우타와꾸: 카드 이미지. 원곡 공식 MV 썸네일, 없으면 앨범 커버(Spotify). 둘 다 없으면 null')
    image_source: Literal['mv', 'album'] | None = Field(default=None, description='우타와꾸: image_url의 출처')
    sleep: bool | None = Field(default=None, description='acoustic: 방송 제목에 수면 도입 표현(睡眠·安眠·寝落ち 등)이 있음')
    anisong: bool | None = Field(default=None, description='acoustic: 방송 제목에 애니송 시바리(アニソン縛り·アニメソング限定·アニソンONLY 등)나 애니송 歌枠(アニソン歌枠·Anime Song Karaoke 등) 표현이 있음')
    piano: bool | None = Field(default=None, description='acoustic: 방송 제목에 ピアノ·piano가 있음(피아노 반주·피아노 弾き語り)')
    unplugged: bool | None = Field(default=None, description='acoustic: 방송 제목에 어쿠스틱 악기 표현(アコースティック·アコギ·ギター·ウクレレ 등)이 있음')
    vocaloid: bool | None = Field(default=None, description='acoustic: 방송 제목에 보카로 시바리(ボカロ縛り·ボカロ限定·VOCALOID ONLY 등)나 보카로 歌枠(ボカロ歌枠 등) 표현이 있음')
    singer_name: str | None = Field(default=None, description='우타와꾸: 현재 범위에서 부른 아티스트가 한 명이면 그 아티스트의 원어 이름')
    singer_name_ko: str | None = Field(default=None, description='우타와꾸: singer_name의 한국어 이름. 없으면 null')
    song_title_ko: str | None = Field(default=None, description='커버: 영상 제목에서 찾은 원곡의 한국어 제목(곡 마스터 title_ko). 찾지 못하면 null')


class CoverSiblingsRead(BaseModel):
    """Covers of the same song as one cover (matched from video titles in memory), most viewed first."""
    song_id: int | None = Field(default=None, description='영상 제목에서 맞춘 곡 ID. 맞추지 못하면 null이고 items는 비어 있다')
    song_title: str | None = None
    song_title_ko: str | None = None
    items: list[SongExploreRead] = Field(default_factory=list)
