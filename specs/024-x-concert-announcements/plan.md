# 공식 X 공지 기반 오프라인 공연 일정 설계

- DB: `migrations/catalog/011_concert_announcements.sql`, 계약 `concert-announcement-columns.json`. `app/db/catalog_session.py`의 `SUPPORTED_REVISIONS`에 001~011을 추가했다. 배포 순서는 코드 먼저, 011 나중이다.
  - `source_item_links`: X provider가 준 (단축, 확장) 링크를 원문별 순서대로 보존. `t.co`를 크롤링하지 않기 위함.
  - `concert_announcement_extractions`: 원문당 1행의 처리 상태(선점·재시도·결과 JSON·저장한 공연 ID). 원문은 `source_items`에 그대로 둔다.
  - 공연·티켓 표는 바꾸지 않는다. 가격은 `concert_ticket_windows.price_text`, 접수 기간은 같은 표의 `opens_at`/`closes_at`에 넣는다. 접수 기간 없이 가격만 있으면 `공연 정보` 행 하나를 만든다.
- X 수집: `app/services/x_collection.py`의 `post_links`가 `entities.urls`에서 확장 주소를 고르고, `app/repositories/runtime_delivery.py`의 `store_x_posts`가 새 원문과 함께 저장한다. 코드를 먼저 배포하므로 011 적용 전에는 표 존재를 확인하고 링크 저장만 건너뛴다(X 수집은 계속된다).
- 추출: `app/integrations/concert_announcements.py`(규칙 필터, 허용 도메인, 페이지 발췌, 엄격한 JSON schema, 출력 정규화). 모델은 기존 `OPENAI_MODEL`을 쓴다. 낮·밤 공연은 시각이 모두 있으면 공연마다 일정 하나(`제목 [昼公演]`), 하나라도 없으면 날짜만 있는 일정 하나.
- 저장: `app/repositories/concert_announcements.py`. 날짜별 advisory lock 후 같은 날짜·출연자 일정을 찾고 수집기(`source_documents.source_metadata.collector`)에 따라 갱신·보완·보존한다. X 공지 근거는 `source_kind='announcement'`, collector `x-announcement` 문서로 남긴다.
- 실행: `app/agents/concert_announcement_monitor.py`의 독립 loop(`CONCERT_ANNOUNCEMENT_ENABLED`, 기본 30분 주기, 한 주기 최대 100건). `python -m app.agents.concert_announcement_monitor`로 한 번 실행할 수 있다(DB에 저장하므로 범위 확인). DB URL·OpenAI 키·011이 없으면 아무것도 하지 않는다.
- 공식 사이트 수집기: `save_public_live`가 URL로 기존 일정을 못 찾으면 `announcement_concert_for`로 X 공지 일정을 찾아 티켓 링크만 붙인다.
- 조회: `catalog_read.concerts`가 `doc.source_kind`, URL 있는 첫 티켓 행, 가격 있는 첫 티켓 행을 따로 고른다. 상세는 `concert_ticket_windows` 전체를 `ticket_windows`로 준다.
- 웹: `ContentOverlay.vue` 공연 상세에 배지·접수 기간·원문 링크·확인 안내.
- 설정값(`CONCERT_ANNOUNCEMENT_*`)은 코드 기본값이며 운영 주기·대상 계정은 게시량과 비용을 보고 정한다.

## FR-009 공연 정보 저장

012의 concert_presentation에 공연 ID별로 이미지·스트리밍·공식 페이지 가격 및 번역 원문 쌍을 저장한다. X 공지의 기존 추출 요청에서 링크 후보와 번역을 처리한다. 공식 페이지 수집기는 구조화된 Event와 페이지 메타데이터를 읽는다. 공개 공연 loop에서 누락 번역을 최대 20개 공연씩 처리한다. 조회는 원문이 일치하는 번역만 반환한다.
