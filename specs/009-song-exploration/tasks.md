# 작업 목록 — 곡 탐색·세트리스트 검색과 조회 최적화

정리일 2026-11-18 · [요구사항](spec.md) · [설계](plan.md)

## 과거 작업 근거

완료 표시는 원본 날짜별 수행 결과의 이관이다. 이번 세션의 테스트·배포·운영 재검증 결과를 뜻하지 않는다.

- [x] T001 [US1] 2026-10-11 라이브·통계 범위 SQL의 실데이터 동일성·로컬 성능 측정과 미실행 DB fixture 기록을 이관했다. 운영 전체 성능 보증으로 확대하지 않는다. FR-001~003, SC-001~003의 과거 근거는 spec.md의 원본을 참조한다.
- [x] T002 [US1] 2026-11-01 곡 탐색·복수 선택·날짜 범위·모달 fixture 및 실제 읽기 검증을 이관했다. HACHI 620곡·理芽 24곡 합집합 638곡은 당시 수치다. FR-001~003, SC-001~003의 과거 근거는 spec.md의 원본을 참조한다.

## 남은 작업

- [x] T007 FR-004 커버 탭 한국어 곡명·원곡 가수 검색, DB 없는 단위 테스트와 PostgreSQL fixture 테스트 추가, 로컬 실데이터 확인. [2026-12-04 기록](../../docs/records/backend/cover-korean-search-2026-12-04.md)
- [x] T008 FR-005 오리지널 탭 한국어 번역·독음 검색과 테스트, 로컬 실데이터 확인. [2026-12-04 기록](../../docs/records/backend/cover-korean-search-2026-12-04.md)
- [x] T009 FR-006 우타와꾸·커버 한 명만 부른 곡 필터(API `single_artist`, 화면 선택), 테스트와 로컬 실데이터·브라우저 확인. [2026-12-04 기록](../../docs/records/backend/song-single-artist-2026-12-04.md)
- [x] T010 FR-007~008 커버 모달 같은 곡 커버 목록(`GET /api/explore/cover-siblings`)과 우타와꾸 부른 아티스트 수 정렬, 테스트와 로컬 화면 확인. [2026-12-04 기록](../../docs/records/backend/cover-siblings-artist-sort-2026-12-04.md)
- [x] T011 FR-007 커버 옆 패널(`CoverSiblingsPanel`)·공용 목록(`CoverSiblingsList`)과 썸네일·연속 재생을 오리지널과 같은 흐름으로 변경, 로컬 화면 확인. [2026-12-04 기록](../../docs/records/backend/cover-siblings-artist-sort-2026-12-04.md)
- [x] T013 FR-010 우타와꾸 카드 이미지(`image_url`·`image_source`, `with_artwork`), 테스트와 로컬 화면 확인. [2026-12-04 기록](../../docs/records/backend/utawaku-artwork-2026-12-04.md)
- [x] T012 FR-009 `kind=acoustic`·`style` API, 히키가타리·아카펠라 탭과 세트리스트 패널, 수면 도입 구분(`style=sleep`), 애니송·보카로 시바리 구분(`style=anisong|vocaloid`), 피아노·어쿠스틱 구분(`style=piano|unplugged`, 2026-12-05), 테스트와 로컬 화면 확인. [2026-12-04 기록](../../docs/records/backend/acoustic-streams-2026-12-04.md)
- [ ] T003 [US1] 최적화 배포 후 API Server-Timing과 PostgreSQL fixture를 확인한다. 관련 코드·원본 경로는 plan.md를 따른다. FR-001~003, SC-001~003.
- [ ] T004 [US1] 미확정 원곡·Shorts·업로더 미연결 자료를 검수하고 조회수 갱신 주기·예산을 확정한다. 관련 코드·원본 경로는 plan.md를 따른다. FR-001~003, SC-001~003.
- [ ] T005 [US1] 대규모 통계 서버 페이지·검색·정렬과 곡 상세·월별 통계는 별도 요구로 구체화한다. 관련 코드·원본 경로는 plan.md를 따른다. FR-001~003, SC-001~003.
- [ ] T006 [US1] 관련 검증·실데이터·배포 확인의 날짜·환경·revision·범위를 이 디렉터리와 docs/backend-roadmap.md에 기록한다. FR-001~003, SC-001~003.

## 의존성과 실행 순서

T003에서 원본 근거와 현재 상태를 대조한 뒤 T004~T005의 구체적인 실행 범위를 정한다. 관련 검증과 적용 결과를 확보한 뒤 T006을 수행한다. 과거 재수집·등록 목록은 최신 중복·소유권·진행 작업을 확인한 뒤 사용한다.
