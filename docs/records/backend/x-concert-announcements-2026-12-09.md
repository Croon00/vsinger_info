# 공식 X 공연 공지 일정 구현·검증 기록 (2026-12-09)

[024](../../../specs/024-x-concert-announcements/spec.md) · 계약: [공식 X 공연 공지](../../concert-announcements.md)

## 배경과 결정

- 사용자 요청: RK Music·KAMITSUBAKI·RIOT MUSIC 공식 X의 오프라인 라이브 공지를 그날짜 일정으로 장소·가격 등과 함께 작성. 기존 수집기는 Z-aN·ZAIKO 판매 페이지 기준이라 일정이 늦게 올라온다.
- 같은 날 사용자 결정: 공연 공지에 한정해 X 분류를 다시 도입, `공식 X 공지 기반` 표시로 바로 노출, 본문과 공식 링크 페이지까지 읽어 보완. AGENTS·constitution·`app/agents/AGENTS.md`·구조 문서를 이에 맞게 고쳤다.

## 사전 조사 (운영 DB 읽기 전용)

- X 계정 83개 중 수집 대상 64개. `@RKMusic_inc`(원문 883건, 2026-03-23~), `@kamitsubaki_jp`(71건, 2026-08-22~)는 수집 중. RIOT MUSIC 소속사 계정은 등록돼 있지 않다(소속 아티스트 계정만 있음).
- RK Music 공지는 날짜·회장·출연·판매 기간을 본문에 쓰고 가격은 링크한 `rkmusic.jp/info/…` 상세 페이지에만 있다(예: 스탠다드 8,000円·프리미엄 25,000円). 링크는 Z-aN 티켓 페이지와 공식 상세 페이지였다.
- `t.co` robots.txt는 일반 크롤러를 모두 막는다. 그래서 단축 링크를 직접 풀지 않고 X provider가 주는 확장 주소를 저장하도록 했다(migration 011 `source_item_links`). 이미 저장된 원문에는 확장 링크가 없다.
- `rkmusic.jp`, `kamitsubaki.jp`, `riot-music.com` robots.txt는 해당 경로를 허용한다.
- 최근 30일 두 계정 원문 127건 중 규칙 필터 통과 70건(모델 호출 후보).

## 검증

| 범위 | 결과 |
| --- | --- |
| `tests/test_concert_announcements.py` 단위·경계 | 16개 통과, PostgreSQL fixture 흐름 1개 건너뜀(로컬 PostgreSQL 없음) |
| `tests/test_runtime_cutover.py` | 새 loop를 막도록 fixture 보완 후 통과 |
| Python 전체 | 781개 통과, 283개 건너뜀(PostgreSQL fixture 등), 1개 실패. 실패한 `test_song_catalogs.py::test_vocadb_parses_originals_and_credit_roles`는 변경 전 코드에서도 실패하는 기존 실패 |
| 웹 `vue-tsc --noEmit`, `vitest run` | 오류 없음, 16파일 99개 통과 |

실데이터 시험 추출(DB 쓰기 없음)은 OpenAI가 `insufficient_quota`(크레딧 소진)를 반환해 수행하지 못했다. 같은 키를 쓰는 세트리스트 모델 추출도 영향을 받는다. 이 결과로 할당량·인증·연결 오류는 시도 횟수를 쓰지 않고 1시간 뒤로 미루며 해당 주기를 멈추도록 했다(크레딧 충전 후 자동 재개).

## migration 011 적용과 되돌림

- 사용자 요청으로 운영 DB에 011을 적용했다(`migrate_catalog.py --apply`, `verified: true`, 기존 행 수 변화 없음).
- 직후 앱의 `verify_catalog_identity` 확인에서 `Unified DB migration revision mismatch`가 났다. 배포된 코드의 `SUPPORTED_REVISIONS`가 001~010까지만 허용하므로 적용 중에는 운영 API·worker의 DB 연결이 거부됐을 수 있다(적용부터 되돌림까지 수 분).
- 새 표 두 개가 모두 0행인 것을 같은 트랜잭션에서 확인한 뒤 두 표를 지우고 `catalog_schema_migrations`의 011 행을 지웠다. 이후 revision 001~010, 앱 식별 확인 통과.
- 코드에 001~011 허용을 추가했다. 배포 순서: 011 허용 코드 배포 → 011 적용.

## 남은 일

- 백엔드·웹 배포(011 허용 코드) → 운영 DB에 migration 011 적용 → 첫 처리 집계와 일정 대조.
- OpenAI 크레딧 충전 후 실데이터 추출 품질 확인.
- PostgreSQL이 있는 환경에서 fixture 흐름 테스트 실행.
- RIOT MUSIC 소속사 X 계정 등록 여부 결정.

## 첫 운영 처리와 보완 (2026-12-10)

- 2026-12-09 배포 확인(운영 `/api/concerts` 응답에 `source_kind`·`ticket_windows`) 후 migration 011을 적용했다(`verified: true`, 적용 직후 API 200 3회).
- OpenAI 크레딧 충전이 반영되기 전에는 공지 391건이 `retry`(provider paused)로 대기했고 실패로 바뀌지 않았다. 반영 후 첫 주기(06:57 UTC)에 5건 처리: HACHI 4th ONE-MAN 선행 마감 공지 2건이 공식 사이트 일정(공연 3)에 합쳐졌고, 입금 마감 안내는 `no_event`, 출연자 미기재 안내는 `no_artist`, 종연 인사는 `not_concert`였다.
- 보완: 최신 원문부터 처리, 더 오래된 공지가 새 정보를 덮어쓰지 않게 함, 같은 접수 단계 이름 변형을 한 행으로 합침, 처리 기록의 공연 ID 중복 제거. 공연 3의 중복 접수 행(`先行(抽選)申し込み受付`, 내용 동일) 1개를 지웠다.
- 검증: `tests/test_concert_announcements.py` 17개 통과·PostgreSQL fixture 1개 건너뜀. 바꾼 선점·조회 SQL은 운영 DB 읽기 전용 transaction에서 EXPLAIN으로 문법만 확인했다.
