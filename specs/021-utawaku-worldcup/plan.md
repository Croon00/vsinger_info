# 우타와꾸 곡 월드컵 설계

- SQL: `app/repositories/worldcup_utawaku.py`. 곡별 가수 수(`song_singer_counts`)와 곡 하나의 가수별 최신 가창(`latest_takes`, `DISTINCT ON (artist_id) ORDER BY broadcast_at DESC`). 퀴즈의 `SINGLE_SINGER`·`PLAYABLE` 조건을 재사용한다.
- 서비스: `app/services/worldcup_utawaku.py`. 곡 목록은 프로세스 메모리 10분 캐시, 곡별 대진은 요청마다 조회한다. 곡 정보·가수 정보는 `app/repositories/quiz.py`의 `songs`·`artists`를 재사용한다.
- API: `GET /api/worldcup/utawaku/songs`, `GET /api/worldcup/utawaku/songs/{song_id}`(읽기 전용). 계약은 [월드컵 문서](../../docs/worldcup.md).
- 웹: `web/src/lib/worldcup.ts`에 `WorldcupKind`(`utawaku` 포함), 부전승 진행, `utawakuSizes`, `toUtawakuCandidates`를 추가했다. 오리지널·커버는 2의 거듭제곱 대진이라 기존 동작이 바뀌지 않는다. `WorldcupPage.vue`의 곡 종류 토글에 `우타와꾸`를 추가하고 곡 검색·무작위 곡·규모·참가자 뽑기를 보여 준다. 임베드에 `start`·`end`를 붙인다.
- 저장·마이그레이션 없음. 기존 제출 API의 `song_kind`는 바꾸지 않았다.
