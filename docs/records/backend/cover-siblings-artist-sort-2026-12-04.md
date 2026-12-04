# 커버 모달 같은 곡 커버 목록·우타와꾸 부른 아티스트 수 정렬 (2026-12-04)

spec 009 FR-007~008, T010.

## 커버 모달 같은 곡 커버

- API `GET /api/explore/cover-siblings?key=cover:<id>`: `CatalogRead.cover_siblings`가 커버→곡 매칭 캐시(`_cover_song_index`)에서 같은 곡의 커버 키를 모아 `song_explore.explore(kind='cover', only_keys=...)`로 커버 탭과 같은 표시 조건·조회수 순으로 최대 100개를 돌려준다. 곡을 맞추지 못한 커버는 빈 목록.
- 웹: `SongVideoDialog`의 `coverSiblings` prop(곡 탐색 커버 탭에서만 사용). 같은 곡 커버가 2개 이상이면 가사 칸 자리에 오른쪽 목록(썸네일·가수 한국어 이름·영상 제목·조회수·등록일)을 띄우고 따로 스크롤한다. 현재 영상은 강조되고, 다른 커버를 누르면 `select`로 그 영상을 처음부터 재생한다.

## 우타와꾸 부른 아티스트 수 정렬

- `order=artists_high|artists_low`(우타와꾸 전용, 커버·오리지널 422). 현재 범위의 `artist_count` 기준, 같으면 부른 횟수 많은 순.
- 카드의 "N명의 아티스트"와 같은 키 단위 숫자라 표기만 다른 같은 곡은 나뉘어 센다. 표기 차이를 합쳐 세는 "한 명만 부른 곡" 필터(`single_artist`)는 그대로 둔다.

## 검증

- fixture: `test_artist_count_order_is_utawaku_only`, `test_cover_siblings_lists_covers_of_the_matched_song` 통과(`test_song_explore.py`·`test_new_catalog_read.py` 10 passed, 33 skipped). `vue-tsc -b` 통과.
- 로컬 API + Vite 실데이터 브라우저: 커버 1위 `フォニイ / 星街すいせい(Cover)` 모달에 같은 곡 커버 21개(フォニイ · 포니), 町田ちま 커버 선택 시 제목·강조 전환. 우타와꾸 `artists_high` 94·92·89·85명, `artists_low` 1명(가수 이름 표시). 콘솔 오류 없음. 서버 첫 요청은 커버 매칭 캐시 생성으로 약 3초.

## 커버 옆 패널 (같은 날 보완, T011)

- 커버 곡도 오리지널과 같은 흐름: 썸네일 일반 클릭과 제목 클릭은 목록 옆 패널(`CoverSiblingsPanel`, 오리지널 가사 패널과 같은 배치)에서 재생하고, 보조 키·가운데 클릭은 YouTube를 연다. 크게 보기는 모달, 모달의 "옆에 작게 보기"는 같은 초에서 패널로 돌아온다. 연속 재생도 패널에서 시작한다.
- 가사 자리는 같은 곡 커버 목록(`CoverSiblingsList`, 모달과 공용). 같은 곡 커버가 없으면 패널에 "같은 곡의 다른 커버가 없어요"를 표시한다.
- 확인: `vue-tsc -b` 통과, `vitest` 통과. 로컬 화면에서 썸네일 클릭 시 YouTube 새 창 없음, 패널 `フォニイ / 星街すいせい(Cover)`·같은 곡 21개, 町田ちま 선택 → 크게 보기(모달 목록 21개) → 옆에 작게 보기로 같은 곡 복귀, 다른 커버 없는 곡의 빈 상태 표시, 콘솔 오류 없음.
