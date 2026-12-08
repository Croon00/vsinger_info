"""Canonical unified-DB read API mounted at ``/api``."""
from datetime import date
from typing import Literal
from app.schemas.song_explore import CoverSiblingsRead, SongExploreRead, SongPerformerRead
from app.schemas.music_tags import GenreTag, MoodTag, MusicTagOptions
from app.services.music_tags import MusicTagCatalogUnavailable, options as music_tag_options
from typing import Annotated
from pydantic import Field
from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.orm import Session
from app.core.security import require_api_key
from app.db.catalog_session import get_catalog_session
from app.services.catalog_read import CatalogRead
from app.schemas.read_models import ArtistRead, LiveRead, SearchRead, Page, StatisticsRead, ConcertRead
from app.schemas.read_models import CatalogAlbumRead, CatalogLyricsRead, CoverRead, LiveStreamRead, StreamGroupRead
from app.schemas.utawaku_recommend import (ArtistUtawakuProfile, RecommendMode, RecommendOptions, RecommendResult,
                                           RecommendSongPage, RecommendSource, RecommendTag, ORIGINAL_STYLE_TAGS)
from app.services import utawaku_recommend

router = APIRouter(tags=['frontend-read'],dependencies=[Depends(require_api_key)])
def catalog(response: Response, session: Annotated[Session, Depends(get_catalog_session)]):
    service = CatalogRead(session)
    yield service
    # Headers assigned before return in finish(); yield teardown is too late.

Catalog = Annotated[CatalogRead, Depends(catalog)]
Offset = Annotated[int, Query(ge=0,le=100000)]
Limit = Annotated[int, Query(ge=1,le=100)]

@router.get('/explore/songs', response_model=Page[SongExploreRead])
def explore_songs(service:Catalog,response:Response,
                  kind:Literal['utawaku','cover','original','acoustic']='utawaku',
                  style:Literal['all','hikigatari','acapella','sleep','anisong','vocaloid','piano','unplugged']='all',
                  agency:Annotated[str,Query(min_length=1,max_length=200)]='all',
                  agency_names:Annotated[list[Annotated[str,Field(min_length=1,max_length=200)]]|None,Query(max_length=100)]=None,
                  q:Annotated[str,Query(max_length=200)]='',
                  order:Literal['high','low','name','latest','artists_high','artists_low']='high',offset:Offset=0,limit:Limit=24,
                  artist_ids:Annotated[list[Annotated[int,Field(ge=1)]]|None,Query(max_length=100)]=None,
                  genres:Annotated[list[GenreTag]|None,Query(max_length=16)]=None,
                  moods:Annotated[list[MoodTag]|None,Query(max_length=10)]=None,
                  start:date|None=None,end:date|None=None,published_only:bool=False,mv_only:bool=False,
                  single_artist:bool=False):
    if start and end and start>end:
        raise HTTPException(422,'시작일은 종료일보다 늦을 수 없습니다.')
    if kind != 'original' and (genres or moods):
        raise HTTPException(422,'장르·분위기 필터는 오리지널 곡에서 사용합니다.')
    if kind=='utawaku' and (start or end):
        raise HTTPException(422,'영상 등록일 범위는 커버·오리지널 탐색에서 사용합니다.')
    if style != 'all' and kind != 'acoustic':
        raise HTTPException(422,'테마 방송 구분은 해당 방송 목록에서 사용합니다.')
    if kind=='acoustic' and (published_only or single_artist):
        raise HTTPException(422,'테마 방송 목록에서 쓰지 않는 필터입니다.')
    if kind=='utawaku' and published_only:
        raise HTTPException(422,'게시된 영상 필터는 커버·오리지널 탐색에서 사용합니다.')
    if agency_names and agency != 'all':
        raise HTTPException(422,'복수 소속사와 단일 소속사 필터는 함께 사용할 수 없습니다.')
    if mv_only and kind != 'original':
        raise HTTPException(422,'MV 필터는 오리지널 곡에서 사용합니다.')
    if order.startswith('artists_') and kind != 'utawaku':
        raise HTTPException(422,'부른 아티스트 수 정렬은 우타와꾸 곡에서 사용합니다.')
    if single_artist and kind == 'original':
        raise HTTPException(422,'한 명만 부른 곡 필터는 우타와꾸·커버 곡에서 사용합니다.')
    try:
        result = service.explore_songs(kind=kind,agency=agency,agency_names=sorted(set(agency_names or [])),q=q.strip(),order=order,offset=offset,limit=limit,artist_ids=sorted(set(artist_ids or [])),start=start,end=end,genres=sorted(set(genres or [])),moods=sorted(set(moods or [])),published_only=published_only,mv_only=mv_only,single_artist=single_artist,style=style)
    except MusicTagCatalogUnavailable:
        raise HTTPException(503, '음악 분류 자료를 사용할 수 없습니다. 장르·분위기 필터를 해제하거나 잠시 후 다시 시도하세요.') from None
    return finish(response,service,result)

@router.get('/explore/cover-siblings', response_model=CoverSiblingsRead)
def cover_siblings(service: Catalog, response: Response,
                   key: Annotated[str, Query(pattern=r'^cover:[1-9][0-9]{0,17}$')]):
    """Covers of the same song as ``key`` (titles matched in memory), for the cover player's side list."""
    return finish(response, service, service.cover_siblings(key))

@router.get('/explore/music-tags', response_model=MusicTagOptions)
def music_tags(response: Response):
    response.headers['Cache-Control'] = 'private, no-store'
    return music_tag_options()

@router.get('/explore/song-performers',response_model=list[SongPerformerRead])
def song_performers(service:Catalog,response:Response,
    song_key:Annotated[str,Query(pattern=r'^(song:[1-9][0-9]*|raw:[a-f0-9]{32})$')],
    agency:Annotated[str,Query(min_length=1,max_length=200)]='all'):
    return finish(response,service,service.song_performers(song_key,agency))

def finish(response, service, value):
    response.headers['Server-Timing'] = f'db;dur={service.query_ms:.1f}, queries;desc="{service.query_count}"'
    response.headers['Cache-Control'] = 'private, no-store'
    return value

def require_artist(service, artist_id):
    if not service.artist(artist_id):
        raise HTTPException(404,'Artist not found')

@router.get('/streams', response_model=Page[LiveStreamRead])
def streams(service:Catalog,response:Response,offset:Offset=0,limit:Limit=100,include_upcoming:bool=False):
    return finish(response,service,service.live_streams(offset,limit,include_upcoming))

@router.get('/stream-groups', response_model=list[StreamGroupRead])
def stream_groups(service:Catalog,response:Response):
    return finish(response,service,service.stream_groups())

@router.get('/artists',response_model=list[ArtistRead])
def artists(service: Catalog,response: Response):
    return finish(response,service,service.artists())

@router.get('/artists/{artist_id}',response_model=ArtistRead)
def artist(artist_id:int,service:Catalog,response:Response):
    require_artist(service,artist_id)
    return finish(response,service,service.artist(artist_id))

@router.get('/artists/{artist_id}/lives',response_model=Page[LiveRead])
def lives(artist_id:int,service:Catalog,response:Response,offset:Offset=0,limit:Limit=12):
    require_artist(service,artist_id)
    return finish(response,service,service.lives(artist_id,offset,limit))

@router.get('/artists/{artist_id}/covers', response_model=Page[CoverRead])
def covers(artist_id:int,service:Catalog,response:Response,offset:Offset=0,limit:Limit=12,
           order:Literal['latest','oldest','views']='latest'):
    require_artist(service,artist_id)
    return finish(response,service,service.covers(artist_id,offset,limit,order))

@router.get('/lives/{archive_id}',response_model=LiveRead)
def live(archive_id:int,service:Catalog,response:Response):
    value=service.live(archive_id)
    if value is None:
        raise HTTPException(404,'Archive not found')
    return finish(response,service,value)

@router.get('/artists/{artist_id}/statistics',response_model=StatisticsRead)
def statistics(artist_id:int,service:Catalog,response:Response):
    require_artist(service,artist_id)
    return finish(response,service,service.statistics(artist_id))

@router.get('/search',response_model=Page[SearchRead])
def search(service:Catalog,response:Response,q:Annotated[str,Query(min_length=1,max_length=200)],offset:Offset=0,limit:Limit=50,
           artist_id:Annotated[int|None,Query(ge=1)]=None,
           song_key:Annotated[str|None,Query(pattern=r'^(song:[1-9][0-9]*|raw:[a-f0-9]{32})$')]=None,
           agency:Annotated[str|None,Query(min_length=1,max_length=200)]=None,
           artist_ids:Annotated[list[Annotated[int,Field(ge=1)]]|None,Query(max_length=100)]=None,
           start:date|None=None,end:date|None=None):
    if start and end and start>end:
        raise HTTPException(422,'시작일은 종료일보다 늦을 수 없습니다.')
    return finish(response,service,service.search(q.strip(),offset,limit,artist_id,song_key,agency,
        artist_ids=sorted(set(artist_ids or [])),start=start,end=end) if q.strip() else {'items':[],'total':0,'offset':offset,'limit':limit})

@router.get('/search/performers',response_model=list[SongPerformerRead])
def search_performers(service:Catalog,response:Response,q:Annotated[str,Query(min_length=1,max_length=200)],
                      agency:Annotated[str,Query(min_length=1,max_length=200)]='all',
                      artist_id:Annotated[int|None,Query(ge=1)]=None):
    return finish(response,service,service.search_performers(q.strip(),agency,artist_id))

@router.get('/concerts',response_model=Page[ConcertRead])
def concerts(service:Catalog,response:Response,offset:Offset=0,limit:Limit=100,artist_id:int|None=None,start:date|None=None,end:date|None=None):
    if start and end and start>=end:
        raise HTTPException(422,'end must be after start')
    if artist_id is not None:
        require_artist(service,artist_id)
    return finish(response,service,service.concerts(offset,limit,artist_id,start,end))

@router.get('/artists/{artist_id}/albums',response_model=list[CatalogAlbumRead])
def discography(artist_id:int,service:Catalog,response:Response):
    require_artist(service,artist_id)
    return finish(response,service,service.albums(artist_id))

@router.get('/albums/{album_id}',response_model=CatalogAlbumRead)
def album(album_id:int,service:Catalog,response:Response):
    value=service.album(album_id)
    if value is None:
        raise HTTPException(404,'Album not found')
    return finish(response,service,value)

@router.get('/recordings/{recording_id}/lyrics',response_model=CatalogLyricsRead)
def lyrics(recording_id:int,service:Catalog,response:Response):
    value=service.lyrics(recording_id)
    if value is None:
        raise HTTPException(404,'Lyrics not found')
    return finish(response,service,value)

@router.get('/concerts/{event_id}',response_model=ConcertRead)
def concert(event_id:int,service:Catalog,response:Response):
    value=service.concert(event_id)
    if value is None:
        raise HTTPException(404,'Concert not found')
    return finish(response,service,value)


# Test stage: utawaku-based artist recommendation (read-only; tags are an unreviewed estimate list).
def recommend_index(session, source='utawaku'):
    try:
        return utawaku_recommend.load_index(session, source)
    except utawaku_recommend.TagCatalogUnavailable:
        raise HTTPException(503, '추천 곡 분류 자료를 사용할 수 없습니다.') from None


@router.get('/recommend/utawaku/options', response_model=RecommendOptions)
def recommend_options(response: Response, session: Annotated[Session, Depends(get_catalog_session)],
                      source: RecommendSource = 'utawaku'):
    response.headers['Cache-Control'] = 'private, no-store'
    return utawaku_recommend.options(recommend_index(session, source))


@router.get('/recommend/utawaku/songs', response_model=RecommendSongPage)
def recommend_songs(response: Response, session: Annotated[Session, Depends(get_catalog_session)],
                    q: Annotated[str, Query(max_length=200)] = '',
                    tags: Annotated[list[RecommendTag] | None, Query(max_length=256)] = None,
                    offset: Offset = 0, limit: Limit = 24, source: RecommendSource = 'utawaku'):
    if source != 'original' and (ORIGINAL_STYLE_TAGS.keys() & set(tags or ()) or len(tags or ()) > 27):
        raise HTTPException(422, '이 추천 종류에서 사용할 수 없는 태그 선택입니다.')
    response.headers['Cache-Control'] = 'private, no-store'
    return utawaku_recommend.song_page(recommend_index(session, source), q=q, tags=sorted(set(tags or [])),
                                       offset=offset, limit=limit)


@router.get('/recommend/utawaku/artists', response_model=RecommendResult)
def recommend_artists(response: Response, session: Annotated[Session, Depends(get_catalog_session)],
                      song_ids: Annotated[list[Annotated[int, Field(ge=1)]] | None, Query(max_length=30)] = None,
                      tags: Annotated[list[RecommendTag] | None, Query(max_length=256)] = None,
                      agency: Annotated[str, Query(min_length=1, max_length=200)] = 'all',
                      mode: RecommendMode = 'specialist', source: RecommendSource = 'utawaku',
                      limit: Annotated[int, Query(ge=1, le=50)] = 12):
    if not song_ids and not tags and mode != 'versatile':
        raise HTTPException(422, '곡 또는 장르를 하나 이상 선택하세요.')
    if source != 'original' and (ORIGINAL_STYLE_TAGS.keys() & set(tags or ()) or len(tags or ()) > 27):
        raise HTTPException(422, '이 추천 종류에서 사용할 수 없는 태그 선택입니다.')
    response.headers['Cache-Control'] = 'private, no-store'
    result = utawaku_recommend.recommend(recommend_index(session, source), song_ids=sorted(set(song_ids or [])),
                                         tags=sorted(set(tags or [])), agency=agency, limit=limit, mode=mode)
    if source == 'utawaku':
        # Each listed song links to the singer's most recent public stream of it, opened in place.
        from app.repositories.quiz import latest_clips
        clips = latest_clips(session, [(item['artist_id'], song['song_id'])
                                       for item in result['items'] for song in item['top_songs']])
        for item in result['items']:
            for song in item['top_songs']:
                clip = clips.get((item['artist_id'], song['song_id']))
                if clip:
                    song.update(video_id=clip['video_id'], archive_id=clip['archive_id'],
                                start_seconds=clip['start_seconds'])
    return result


@router.get('/recommend/utawaku/artists/{artist_id}/profile', response_model=ArtistUtawakuProfile)
def recommend_artist_profile(artist_id: Annotated[int, Path(ge=1)], response: Response,
                             session: Annotated[Session, Depends(get_catalog_session)]):
    """Feature tags from utawaku history, falling back to cover videos; ``available=false`` when both are small."""
    response.headers['Cache-Control'] = 'private, no-store'
    try:
        return utawaku_recommend.artist_profile(session, artist_id)
    except utawaku_recommend.TagCatalogUnavailable:
        raise HTTPException(503, '우타와꾸 곡 장르 자료를 사용할 수 없습니다.') from None
