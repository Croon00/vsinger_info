# 히키가타리·아카펠라 우타와꾸 방송 탭 (2026-12-04)

spec 009 FR-009, T012. 계약은 [곡 탐색](../../song-exploration.md#히키가타리아카펠라-방송-2026-12-04).

## 판정 기준

- 기존 추천·퀴즈의 히키가타리 규칙(방송 제목 정규식 `HIKIGATARI_PATTERN`)을 그대로 쓰고, 같은 방식의 `ACAPELLA_PATTERN`(アカペラ|a ?cappella|acappella|acapella)을 `app/repositories/utawaku_recommend.py`에 추가했다. 제목 기준이라 제목에 적지 않은 방송은 빠지고 일부만 그렇게 부른 방송도 포함된다.
- 신규 DB 조회(읽기 전용): 공개 우타와꾸 방송 25,047개 중 히키가타리 3,010개(세트리스트 있음 2,804), 아카펠라 127개(123). 탭 전체 3,136개(카탈로그 아티스트·공개 조건 적용 후).

## 변경

- API `GET /api/explore/songs?kind=acoustic&style=all|hikigatari|acapella`(`app/repositories/song_explore.py` acoustic 분기, `app/api/routers/read_api.py` 검증, `SongExploreRead.hikigatari/acapella`, 아티스트 한국어 이름).
- 웹: `SongExplore.vue` 탭 `히키가타리·아카펠라`, 구분 선택(URL `song_style`), 곡 수·방송일·배지 카드, 방송 기간 필터, `LiveSetlistPanel.vue`(플레이어 + 세트리스트, 곡 선택 시 시작 시각부터 재생, 현재 곡 강조), 크게 보기/옆에 작게 보기, 방송 페이지 링크.

## 검증

- fixture: `test_acoustic_stream_contract` 통과, PostgreSQL fixture `test_acoustic_streams_by_title_with_setlist_search`는 로컬 PostgreSQL 바이너리가 없어 건너뜀(미실행). `test_song_explore.py` 12 passed, 21 skipped. `vue-tsc -b` 통과, `vitest` 97 passed.
- 실데이터(로컬 API, 서비스 직접 호출): 전체 최근순 3,136개 0.75초, 아카펠라 곡 많은 순 127개(1위 ミナミイズミ 122곡), 검색 `ドライフラワー` 247개.
- 브라우저(로컬 API + Vite): 탭 전환 3,136개 → 아카펠라·곡 많은 순 127개, 첫 카드 썸네일 클릭 시 옆 패널과 세트리스트 122곡, 4번째 곡 클릭 시 `start=1713`으로 다시 재생, 크게 보기 → 옆에 작게 보기 복귀, 콘솔 오류 없음.

## 수면 도입 구분 추가 (같은 날)

- 요청: 수면 도입 방송도 따로 볼 수 있게. 같은 제목 기준으로 `SLEEP_PATTERN`(睡眠|安眠|寝落ち|寝かしつけ|子守[歌唄]|眠れ|眠りたい|眠るまで|眠くなるまで|眠たくなるまで|おやすみ前)을 추가하고 탭 이름을 `히키가타리·아카펠라·수면`으로 바꿨다. 맨 `眠`(1,433개)은 "眠い" 잡담·冬眠 등이 섞이고, 맨 `おやすみ`는 곡 제목(おやすみ世界 등)이 섞여 제외했다.
- 신규 DB 조회(읽기 전용): 공개 우타와꾸 방송 중 睡眠 1,076개, 安眠 213개, 寝落ち 112개. 탭 적용 후 수면 도입 1,559개, 탭 전체 4,285개(히키가타리 3,010, 아카펠라 127 그대로).
- 변경: API `style=sleep`, 응답 `sleep`, 웹 구분 선택 `수면 도입`·카드 배지. 탭 이름이 길어져 390px 화면에서 탭 줄이 페이지를 가로로 밀어 탭 줄에 `overflow-x-auto`를 넣었다.
- 검증: `test_acoustic_stream_contract`(sleep 포함)·`test_sleep_pattern_skips_chat_and_song_titles` 통과, PostgreSQL fixture는 건너뜀(미실행). `test_song_explore.py` 13 passed, 21 skipped. `vue-tsc` 통과, `vitest` 97 passed. 브라우저(1500px·390px): 수면 도입 선택 시 1,559개, 첫 카드 ミナミイズミ 122곡(아카펠라·수면 도입 배지), 페이지 가로 넘침 없음, 콘솔 오류 없음.

## 기본 정렬 최근 방송 순 (같은 날)

- 요청에 따라 탭 기본 정렬을 `latest`(최근 방송 순)로 바꿨다. 탭을 오갈 때 URL `song_order`를 지워 다른 탭의 정렬이 넘어오지 않는다.
- 검증: `vue-tsc` 통과. 브라우저: 우타와꾸 → 이 탭에서 `최근 방송 순`, 첫 카드 2026-12-02 방송. 다시 우타와꾸로 돌아가면 `부른 횟수 높은 순`.
