# 우타와꾸·커버 한 명만 부른 곡 필터 (2026-12-04)

## 요구

곡 탐색의 우타와꾸 곡·커버 곡에서 한 아티스트만 부른 곡을 따로 볼 수 있게 한다(spec 009 FR-006, T009).

## 기준

- 소속사·아티스트 필터와 관계없이 공개 카탈로그 아티스트 전체에서 센다. 아티스트를 고르면 "그 아티스트만 부른 곡"이 된다.
- 우타와꾸: 공개 영상의 가창 아티스트(듀엣 참가자 포함)를 기본 제목 단위로 세어 1명인 곡. 아래 "기본 제목 묶기" 참고.
- 커버: 커버에는 `song_id`가 없어 `song_title_ko`와 같은 메모리 매칭으로 영상 제목을 곡에 맞추고, 커버 탭 표시 조건(공개·Shorts 제외·커버 표식 제목)을 통과한 커버의 크레딧 아티스트를 곡별로 센다. 곡이 확인되지 않은 커버는 다른 커버와 같은 곡인지 알 수 없어 제외한다. 크레딧이 채널 소유자만인 합작 커버는 한 명으로 센다.

## 변경

- API: `GET /api/explore/songs?single_artist=true`(우타와꾸·커버, 오리지널 422).
- `app/repositories/song_explore.py`: `utawaku_key_singers`(곡 키별 제목·가창자), `only_keys` 제한. 우타와꾸 키·FROM·공개 조건을 상수로 묶어 탐색과 같은 기준을 쓴다.
- `app/services/catalog_read.py`: `single_artist_cover_keys`, 커버 매칭 캐시(`_cover_song_index`)에 크레딧 가수를 함께 보관.
- `app/repositories/cover_song_search.py`: 커버 목록에 커버 탭 표시 조건 적용(한국어 검색 매칭에도 같이 적용).
- 웹: `SongExplore.vue`에 `부른 아티스트 전체 / 한 명만 부른 곡(커버: 한 명만 커버한 곡)` 선택, URL `song_single=1`, 기준 안내 문구.

## 검증

- fixture: `test_single_artist_filter_contract`, `test_single_artist_cover_keys_skip_shared_and_unmatched_songs_without_db` 통과. PostgreSQL fixture `test_utawaku_single_artist_counts_every_catalog_singer_before_scope`는 로컬 PostgreSQL 바이너리가 없어 건너뜀(미실행). 관련 3개 모듈 11 passed, 33 skipped. `vue-tsc -b` 통과, `vitest` 97 passed.
- 실데이터(로컬 API, 신규 DB 읽기):

| 탭 | 전체 | 한 명만 |
| --- | --- | --- |
| 우타와꾸 | 31,043 | 24,755 |
| 우타와꾸, 星街すいせい 선택 | 445 | 255 |
| 커버 | 4,808 | 319 |

- 응답 시간: 우타와꾸 3.0초 → 3.6초, 커버 2.4초 → 3.2초(로컬, 캐시 생성 후).
- 브라우저(로컬 API + Vite): 우타와꾸·커버에서 선택 시 URL `song_single=1`과 건수 표시, 오리지널 탭에는 선택이 나오지 않음. 콘솔 오류 없음.

## 기본 제목 묶기 (같은 날 보완)

- 문제: 처음 구현은 곡 키별로 셌다. `song_id`가 없는 세트리스트는 원문 곡명+원곡자 키라서 `おジャ魔女カーニバル!!`·`〜 おジャ魔女カーニバル`·`少年時代 [Shonen Jidai]`·`Time goes by / Every Little Thing`처럼 표기만 다른 같은 곡이 각각 "한 명만 부른 곡"으로 잡혔다. 당시 한 명 키 51,557개 중 18,822개는 정규화 제목만 같아도, 부제를 빼면 23,987개가 다른 가창자가 있는 제목과 겹쳤다.
- 변경: `app/services/catalog_read.py`의 `base_title`로 제목을 정리해 같은 기본 제목의 모든 키 가창자를 합쳐 센다(`single_artist_utawaku_keys`, 10분 캐시). 표시·저장 데이터는 바꾸지 않는다. 제목이 같은 다른 곡(예: 여러 `ヒロイン`)도 합쳐지므로 필터는 제외 쪽으로 기운다.
- 남는 한계: 로마자 표기(`Yoru no Pierrot`, `Aliens`)와 오타(`おジャ魔女カーにバール`)는 일본어 제목과 묶이지 않는다. 곡 마스터의 `title_latin`은 565곡뿐이라 로마자 연결은 적용하지 않았다. 같은 가창자의 여러 표기는 목록에 각각 남는다.
- 검증: `test_base_title_groups_setlist_spellings_of_one_title`, `test_single_artist_utawaku_keys_count_singers_per_base_title_without_db` 통과(관련 3개 모듈 13 passed, 33 skipped). 실데이터: 키 60,168개 읽기 2.7초, 묶기 0.1초 미만. 우타와꾸 한 명만 부른 곡 24,755 → 8,167곡, 星街すいせい 선택 255 → 94곡. 첫 요청 약 4.7초, 캐시 후 약 2.1초.

## 카드 표시 보완 (같은 날)

- 곡 카드 제목은 원어 곡명을 위에, 한국어 곡명(`title_ko`)을 아래에 표시한다(세 탭 공통).
- 우타와꾸 원곡 아티스트 옆에 한국어 이름(`artist_name_ko`, 기존 커버·오리지널과 같은 이름 조회)을 표시한다.
- 우타와꾸에서 현재 범위의 부른 아티스트가 한 명이면 응답 `singer_name`·`singer_name_ko`(SQL `singer_id` → 이름 조회)로 "1명의 아티스트" 아래에 그 이름을 표시한다.
- 확인: 관련 테스트 26 passed, 33 skipped, `vue-tsc -b` 통과. 로컬 화면에서 `少女レイ / 소녀 레이 / みきとP (미키토P)`, 한 명만 부른 곡 카드에 `ネモ・テルミナス (네모)` 등 표시, 콘솔 오류 없음.

## 오리지널 500 오류 수정 (같은 날)

- 증상: 필터 추가 후 `kind=original` 요청이 모두 500(`explore() got an unexpected keyword argument 'single_artist'`). 라우터는 항상 `single_artist`를 넘기는데 서비스가 오리지널 경로에서 이를 빼지 않았다.
- 수정: `CatalogRead.explore_songs`가 종류와 관계없이 먼저 `single_artist`를 꺼낸다. 회귀 테스트 `test_service_drops_single_artist_flag_for_every_kind` 추가(`test_song_explore.py` 11 passed, 20 skipped). 로컬 API에서 오리지널 200, 오리지널+`single_artist=true` 422 확인.
- 오리지널 탭에는 한 명만 부른 곡 선택을 표시하지 않는다(`SongExplore.vue` `v-if="kind !== 'original'"`).
