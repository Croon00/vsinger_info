"""Quizzes built from setlist data: taste-type test and "who sang it". Read-only, nothing stored."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.core.security import require_api_key
from app.db.catalog_session import get_catalog_session
from app.schemas.quiz import SingerPool, SingerRound, TasteResult, TasteStyle
from app.services import quiz as service

router = APIRouter(prefix='/quiz', tags=['quiz'], dependencies=[Depends(require_api_key)])
Score = Annotated[float, Query(ge=-1, le=1)]
Source = Annotated[Literal['utawaku', 'cover'], Query(description='utawaku: 우타와꾸 세트리스트, cover: 커버 영상')]


@router.get('/taste/result', response_model=TasteResult)
def taste_result(session: Annotated[Session, Depends(get_catalog_session)], response: Response,
                 energy: Score, mood: Score, origin: Score, sound: Score, hikigatari: Score = 0,
                 style: Annotated[list[TasteStyle] | None, Query(max_length=2)] = None):
    """Type code, matching singers and setlist songs, and original releases for the given scores.

    ``hikigatari`` (optional): preference for 弾き語り streams; it reweights the singer ranking only."""
    response.headers['Cache-Control'] = 'private, max-age=300'
    return service.taste_result(session, [energy, mood, origin, sound], hikigatari, style or ())


@router.get('/singer/pool', response_model=SingerPool)
def singer_pool(session: Annotated[Session, Depends(get_catalog_session)], response: Response,
                source: Source = 'utawaku'):
    response.headers['Cache-Control'] = 'private, max-age=300'
    return service.pool_summary(session, source)


@router.get('/singer/round', response_model=SingerRound)
def singer_round(session: Annotated[Session, Depends(get_catalog_session)], response: Response,
                 difficulty: Literal['easy', 'normal', 'hard'] = 'normal',
                 count: Annotated[int, Query(ge=1, le=30)] = 10,
                 agency: Annotated[list[str] | None, Query(max_length=20)] = None,
                 source: Source = 'utawaku'):
    response.headers['Cache-Control'] = 'no-store'
    try:
        return service.singer_round(session, difficulty=difficulty, count=count, agencies=agency or (),
                                     source=source)
    except service.QuizUnavailable as exc:
        raise HTTPException(422, str(exc)) from None
