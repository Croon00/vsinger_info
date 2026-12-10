# 공식 X 공지 기반 오프라인 공연 일정 작업 목록

- [x] T001 FR-001·FR-003 · migration 011(`source_item_links`, `concert_announcement_extractions`)과 X 수집의 확장 링크 저장. 011 미적용 환경에서는 링크 저장을 건너뛴다.
- [x] T002 FR-002~FR-004 · 규칙 필터, 공식 링크 발췌, schema 추출, 출력 검증.
- [x] T003 FR-005·FR-006·FR-008 · 공연 저장·병합, 공식 사이트 수집기 병합, 재시도·집계, runtime 연결.
- [x] T004 FR-007 · 조회 API `source_kind`·`ticket_windows`, 웹 상세 표시.
- [x] T005 SC-001 · 단위·경계 테스트 16개 통과(2026-12-09, `tests/test_concert_announcements.py`). [기록](../../docs/records/backend/x-concert-announcements-2026-12-09.md)
- [ ] T006 SC-002 · PostgreSQL fixture 흐름 테스트(`test_announcement_flow_creates_complements_and_never_duplicates`)를 PostgreSQL이 있는 환경에서 실행한다. 로컬에는 PostgreSQL이 없어 건너뛰었다.
- [ ] T007 SC-003 · 백엔드·웹 배포(011 허용 코드) → 운영 DB에 migration 011 적용 → 첫 처리 로그의 집계와 만들어진 일정을 원문과 대조한다. 기존 원문 120일치의 첫 처리량과 모델 비용을 확인한다.
- [ ] T008 · RIOT MUSIC 소속사 공식 X 계정을 X 수집 대상으로 등록할지 사용자와 정한다(대상 기본값이 `*`라 등록하면 자동 포함).
- [x] T009 · 대상을 수집 중인 모든 X 계정으로 넓히고 공연 날짜의 원문 근거 검증을 추가했다(2026-12-10, [기록](../../docs/records/backend/x-concert-announcements-2026-12-10.md)).
