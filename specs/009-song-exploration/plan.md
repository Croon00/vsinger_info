# 구현 계획 — 곡 탐색·세트리스트 검색과 조회 최적화

정리일 2026-11-18 · [요구사항](spec.md) · 기존 구현 구조와 후속 검증 이관

## 개요

기존 계약·실행 경로를 보존하고 FR-001~003과 SC-001~003을 검증 근거에 연결한다.

## 기술 구성

백엔드는 Python·FastAPI·Pydantic·SQLAlchemy·PostgreSQL, 관련 조회 웹은 Vue 3·TypeScript·Vite를 사용한다. 검증은 pytest·Vitest·Playwright를 사용한다. 실제 버전과 실행 환경은 검증 시 기록한다.

## 프로젝트 원칙 준수 점검

AGENTS.md와 [프로젝트 원칙](../../.specify/memory/constitution.md)을 따른다. 신규 DB 단일 설정·기존 DB 읽기 전용·출처와 수동 교정 보존·조회 중 수집 금지·외부 동작 범위를 점검한다. 원본의 legacy 경로는 현재 정상 실행 경로와 대조한다.

## 문서와 코드 구조

이 디렉터리의 spec.md·plan.md·tasks.md에서 요구사항·설계·작업을 연결한다. 상세 계약과 날짜별 원본은 docs에서 관리한다.

- `app/api/routers/read_api.py`
- `app/repositories/song_explore.py`
- `app/schemas/song_explore.py`
- `web/src/components/SongExplore.vue`
- `web/src/pages/ExplorePage.vue`

## 조사와 설계

GET /api/explore/songs는 기본 24개 Page 응답이다. 가창자 조회와 /api/search는 같은 song_key·소속사·아티스트 범위를 사용한다. 조회수·Shorts는 명시적 갱신 도구로 확인한다. 라이브·통계 SQL은 archive ID 합집합으로 후보 범위를 먼저 제한한다. 커버 한국어 검색(FR-004)은 `app/services/catalog_read.py`의 `matching_cover_keys`가 커버 제목→곡 매칭과 곡 검색 문자열(`app/repositories/cover_song_search.py`)을 10분 캐시하고, 검색어에 맞는 곡의 커버 키를 `song_explore.explore(song_keys=...)`에 넘겨 SQL 검색 조건과 OR로 합친다. 오리지널 한국어 곡명 검색(FR-005)은 `matching_title_answer_recordings`가 `quiz_room_pool.title_answers()`에서 맞는 recording ID를 찾아 `explore(recording_ids=...)`로 넘기고, 표시와 같이 `recording_id`·`lyrics_recording_id`로 비교한다. 한 명만 부른 곡(FR-006)은 우타와꾸에서 `single_artist_utawaku_keys`가 범위 없이 곡 키별 가창자를 읽어(`song_explore.utawaku_key_singers`) `base_title`로 묶은 뒤 가창자 1명인 키를 `explore(only_keys=...)`로 넘기고, 커버에서 `single_artist_cover_keys`가 커버→곡 매칭 캐시와 크레딧 가수로 곡별 커버 아티스트 수를 세어 `explore(only_keys=...)`로 제한한다. 화면은 URL `song_single=1`로 보존한다.

원본 계약과 근거는 다음 문서를 따른다.

- [song-exploration](../../docs/song-exploration.md)
- [read-api](../../docs/read-api.md)
- [backend-read-performance-2026-10-11](../../docs/records/backend/backend-read-performance-2026-10-11.md)
- [shared-youtube-channels](../../docs/shared-youtube-channels.md)

## 검증과 운영 적용

- `tests/test_song_explore.py`
- `tests/test_new_catalog_read.py`
- `web/tests/integration/song-explore.spec.ts`

US1의 FR-001·FR-002·FR-003은 각각 SC-001·SC-002·SC-003과 대조한다. 기존 테스트의 실제 적용 범위를 확인한 뒤 관련 fixture를 실행한다. PostgreSQL 의존 건너뜀·mock provider·실데이터 읽기·실제 수집·배포 확인은 날짜와 환경을 구분해 기록한다. 이번 정리는 문서·참조 경로·식별자 검증에 한정한다.

## 복잡성 검토

기존 코드 경로와 계약을 이관했다. 향후 schema·인터페이스 변경 시 변경 근거와 마이그레이션·복구 계획을 기록한다.
