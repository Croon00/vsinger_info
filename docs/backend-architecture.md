# 백엔드 구조와 운영

최종 확인 2026-11-23(저장소 코드 기준). 실제 계정 연결·프로세스 가동 여부는 실행 환경에 따라 다르다. 설치는 [루트 README](../README.md), 조회 계약은 [조회 API](read-api.md), 미완료 사항은 [후속 작업](backend-roadmap.md)을 따른다.

> 조회 API와 runtime의 모든 실행 코드(X/Discord·YouTube·등록된 Spotify 계정·생방송·공개 라이브 일정·프로필 이미지)는 신규 DB 전용이다. [보완 5단계](records/backend/backend-service-step-5-migration.md)에서 선택 이전·설정 통합, [보완 6단계](records/backend/backend-service-step-6-validation.md)에서 격리 DB→가짜 provider→실제 API와 로컬 브라우저를 검증했다. 실제 상태 이전·활성화와 운영 검증은 [운영 전환](records/backend/backend-phase-5-cutover.md)을 따른다.

## 구성과 데이터 경로

생방송 멀티뷰는 `youtube_live_monitor`의 독립 loop에서 `HOLODEX_API_KEY`가 있으면 Holodex에 등록 채널을 50개씩 묶어 1시간마다 전체 조회하고, 생방송 또는 예정 시각이 된 저장 영상의 채널을 3분마다 확인한다. 상태 확인은 기존 생방송 ID와 예정 시각이 된 ID의 상태 전환을 반영하며 미래 예정 목록과 전체 검색 기한을 보존한다. 키가 없으면 YouTube에서 30분마다 최근 방송 후보를 찾고 예정·진행 후보를 1분마다 묶음 확인한다. 두 provider는 별도 lease·재시도 상태를 사용하고 같은 `collection_states.provider_state.youtube_live_snapshot`에 저장한다. 일일 아카이브 수집과 분리하며, `music_worker_loop` 또는 전용 모듈로 실행한다. `GET /api/streams`는 Holodex 예정 방송은 전체 조회 후 75분, 생방송은 마지막 상태 확인 후 15분 이내 자료를 읽기만 하고 `/api/stream-groups`는 등록 소속사·그룹별 채널 묶음을 조회한다. 상세 설정과 제한은 [멀티뷰 계약](read-api.md#생방송-멀티뷰)을 따른다.

```text
프론트 → /api → CatalogRead → CatalogReadRepository → 신규 통합 DB (읽기 전용)
기존 API router → 정상 app에서 미마운트, legacy 코드로 보존
python -m app.runtime
  ├─ API (항상)
  ├─ 공개 라이브 일정 감시 (LIVE_SITE_MONITOR_ENABLED, 기본 true)
  └─ RUNTIME_CUTOVER_ENABLED=true일 때
       ├─ Discord 봇
       └─ AGENT_ENABLED=true일 때
            ├─ X/Discord scheduler
            ├─ 음악 worker (YouTube·Spotify 작업 + 생방송 monitor)
            └─ 프로필 이미지 worker (AVATAR_WORKER_ENABLED, 기본 true)
```

| 위치 | 책임 |
| --- | --- |
| `app/api/main.py`, `app/api/routers/read_api.py` | 앱 수명주기, `/api`(·숨김 `/api/v2`) 조회 라우터, `/health`·`/ready`. 나머지 `routers/`는 미마운트 보존 코드 |
| `app/schemas/` | Pydantic 요청·응답 모델 |
| `app/services/` | 조회·업무 처리. 조회는 `catalog_read.py`, 이전 `read_catalog.py`·`read_spotify.py`는 레거시 구현 |
| `app/repositories/` | 신규 DB의 조회(`catalog_read.py`)·수집 저장·작업 상태 SQL |
| `app/db/catalog_session.py` | 신규 통합 DB 전용 공유 풀·요청별 READ ONLY Session과 worker용 쓰기 Session, migration revision(001~007 조합)·`catalog-v2`·선택적 instance ID guard |
| `app/db/session.py` | 보존된 구 SQL 연결 진입점. 호출 즉시 차단 |
| `app/core/db.py` | 보존된 구 스키마·시드 코드. 연결 진입점 차단으로 정상 실행 불가 |
| `app/integrations/` | YouTube·Holodex·Spotify·X·OpenAI·공식 사이트 adapter. Google Calendar·노래방은 보존 전용([영역 지침](../app/integrations/AGENTS.md)) |
| `app/agents/scheduler.py` | 신규 DB X poller와 Discord delivery 실행. 다른 수집기·Google 호출 없음 |
| `app/agents/live_site_monitor.py` | 공개 라이브 일정 24시간 주기 수집. [공개 라이브 일정](live-site-monitor.md) |
| `app/services/youtube_live_monitor.py` | 생방송 멀티뷰 snapshot 갱신(Holodex 또는 YouTube) |
| `app/bots/discord_bot.py` | command 없는 Discord 연결과 X 원문 URL 전송 adapter |
| `app/repositories/runtime_delivery.py` | X account/state lease, 원문·delivery 원자 저장, 전송 상태 SQL |
| `app/services/x_collection.py` | external_accounts 기반 pagination과 계정별 실패 격리 |
| `app/services/music_jobs.py`, `app/repositories/worker_jobs.py` | 독립 음악 작업 계약·선점·재시도·heartbeat·원자 결과 저장. YouTube·Spotify handler 연결 |
| `app/services/avatar_jobs.py`, `app/repositories/avatar_jobs.py` | revision 007의 등록 후 초기 이미지 큐·독립 worker. YouTube → X 조회 후 검증된 저장소 URL 반영 |
| `scripts/music_jobs.py`, `/ready` | 로컬 작업 실행 경계와 읽기 전용 준비 상태. 관리 앱·관리 HTTP API 없음 |
| `app/services/notification_delivery.py` | offline·retry·failed·unknown을 포함한 durable 전송 상태 전이 |
| `app/core/config.py` | 루트 `.env`/환경변수의 단일 신규 DB 설정. 이전 변수명 충돌 시 거부 |

정상 API/worker는 하나의 guard가 적용된 SQLAlchemy 연결 풀을 공유한다. 레거시 SQL은 코드로 보존하지만 연결 진입점을 차단했다. 이전 원본 DB는 `LEGACY_DATABASE_URL`을 받는 명시적 읽기 전용 도구만 사용한다.

신규 DB 스키마는 [migrations/catalog](../migrations/catalog/README.md)의 버전 고정 SQL로 관리하며 필드 설명은 [카탈로그 테이블·필드](catalog-schema.md)에 있다. `app/db/models/`의 ORM 매핑과 `app/core/db.py`의 초기화 SQL은 기존 DB 구조(Google 연결/동기화 등 포함)로, 보존 전용이다.

## 현재 수집 흐름

현재 scheduler는 X와 Discord를 독립 loop로 실행한다. X는 계정별 next_poll_at으로 주기를 지키며 due 작업을 최대 10초 간격으로 확인한다. Discord는 5초 간격으로 대기열을 확인한다. 각 작업은 한 건씩 선점하고 X 외부 조회는 240초, Discord 조회·전송은 90초 내로 제한한다. 처리 흐름은 다음과 같다.

```text
신규 DB의 활성 external_accounts(platform=x) lease
→ since_id 이후 X pagination 전체 확보
→ source_items 중복 제거 + 활성 route별 pending delivery 생성 + cursor 갱신
→ Discord가 준비된 경우 pending/retry 원문 URL 전송
→ sent/message ID 또는 retry/failed/unknown 상태 기록
```

원문·delivery·cursor는 계정별 transaction으로 함께 반영한다. pagination 제한 초과나 provider 오류가 나면 cursor를 전진시키지 않는다. 봇이 offline이면 pending을 claim하지 않으며 만료된 sending lease는 unknown으로 바꾼다. 첫 성공 조회는 원문을 저장하되 알림 없이 기준선을 기록한다. 계정은 마지막 조회 순서로 순환하며 신규 계정의 활성 필드를 기준으로 재개한다. 전송 후 DB 기록 실패는 기록만 재시도하고 불명확한 결과는 unknown으로 격리한다. [보완 1단계 결과](records/backend/backend-service-step-1-runtime.md)에 검증 범위를 기록한다.

X 분류 workflow와 `music_graph.py`는 제거했다. X scheduler는 본문의 링크를 열거나 YouTube archive를 등록하거나 Google Calendar를 호출하지 않는다. X 본문에 YouTube URL이 있어도 원문 문자열로만 보존한다. 2026-12-09부터 원문과 함께 provider가 준 확장 링크를 `source_item_links`에 보존한다(migration 011 적용 후).

공식 X 공연 공지는 `concert_announcement_monitor`의 별도 loop가 저장된 원문을 읽어 규칙 필터 → 공식 링크 발췌 → 모델 분류·추출(schema 검증) → `concerts` 저장·병합으로 처리한다. X scheduler와 Discord 전송은 이 처리를 기다리지 않는다. 대상·제한은 [공식 X 공연 공지](concert-announcements.md)에 둔다.

독립 YouTube 수집은 `music_jobs` → `services/youtube_collection.py` → `integrations/youtube_catalog.py` → `repositories/youtube_collection.py`로 실행한다. 신규 활성 계정의 채널 감시, 완료 라이브의 종료 후 24시간 대기, 세트리스트 원문/가창과 커버 저장을 지원한다. X scheduler와 공개 API는 이를 실행하지 않는다. [보완 2단계](records/backend/backend-service-step-2-jobs.md)에서 worker_jobs 실행기와 로컬 명령·/ready를 구현했다. YouTube handler 2개와 등록 Spotify 계정 handler 1개를 연결했다. 첫 채널 조회는 과거 자동 수집을 막는 기준선을 만든다. 댓글 대기와 기존 빈 아카이브의 재개는 [보완 5단계](records/backend/backend-service-step-5-migration.md)에서 이전 작업으로 연결했다. 기존 가창은 덮어쓰지 않고 변경 후보를 보존한다. Spotify 수집은 `services/spotify_collection.py` → `integrations/spotify_catalog.py` → `repositories/spotify_collection.py`로 처리하며 [보완 4단계 결과](records/backend/backend-service-step-4-spotify.md)에 등록 계정·크레딧·보존 규칙을 기록한다. 관리 앱에 의존하지 않으며 노래방·가사·번역·독음은 후속 TODO다.

미연결 Spotify 계정의 이름 일치 조사는 사용자가 명시적으로 실행하는 도구다. `scripts/discover_spotify_accounts.py` → `services/spotify_discovery.py` → `integrations/spotify_catalog.py.search_artists`가 후보를 조사하고, `--apply`에서만 신규 external_accounts·owner 연결·감사 이력과 기존 spotify_collect 작업을 한 트랜잭션으로 생성한다. 공개 조회·worker는 이름 검색을 시작하지 않는다. 기준과 검증은 [Spotify 이름 일치 연결](spotify-exact-name-discovery.md)에 기록한다.

아티스트 초기 이미지는 DB `owner` 관계 저장 → `avatar_jobs` → 이미지 worker → YouTube/X 프로필 조회 → 저장소 업로드/공개 검증 → `artists.avatar_url`과 감사 이력 반영으로 처리한다. 수집 활성화와 별개이며 기존 이미지를 교체하지 않는다. 조회 API·X 게시글 처리에서는 시작하지 않는다. 실행·실패·재시도 계약은 [프로필 이미지 저장](avatar-storage.md)에 둔다.

## Discord 사용

Discord 봇에는 slash command, interaction, command tree가 없다. 아티스트·source·route·YouTube·Spotify·가사·Google 관리를 제공하지 않는다. 이미 신규 DB에 설정된 활성 route의 channel로 X `source_url` 한 줄만 보낸다. route가 없으면 원문만 저장하고 delivery를 만들지 않는다. 원격 Discord 애플리케이션에 과거 command가 남아 있다면 6단계 배포 검증에서 제거한다.

## 설정과 실행 경계

| 설정 | 용도 / 코드 기본값 |
| --- | --- |
| `DATABASE_URL` | 조회 API·X/Discord·YouTube·Spotify의 신규 통합 DB. schema/instance guard 적용 |
| `LEGACY_DATABASE_URL` | 명시적 이전/조사 도구의 읽기 전용 원본. 정상 runtime은 로딩하지 않음 |
| `NEW_DATABASE_INSTANCE_ID` | 선택적 신규 DB UUID 고정 검사 |
| `API_KEY` | `/api`(·`/api/v2`)의 선택적 X-API-Key 인증 |
| `RUNTIME_CUTOVER_ENABLED` | 운영 DB 전환 승인이 끝난 뒤 Discord/수집 runtime 활성화, 코드 기본 false |
| `AGENT_ENABLED` / `AGENT_RUN_ON_START` | runtime 수집 / 시작 직후 실행, 코드 기본 false / false |
| `WORKER_IDLE_SECONDS` | 기본 900초(1~86400). 빈 큐·오류 후 DB 재확인을 공통 시간 경계에 맞춤 |
| `AGENT_INTERVAL_SECONDS` | 코드 기본 86400초. 수집량과 제공자 제한을 보고 운영 환경에서 조정 |
| `LIVE_SITE_MONITOR_ENABLED` | 기본 true. cutover와 무관하게 공개 라이브 일정 감시 실행 |
| `HOLODEX_API_KEY`, `HOLODEX_POLL_SECONDS`, `HOLODEX_LIVE_CHECK_SECONDS` | 생방송 Holodex 모드와 주기(기본 3600·180초). 키가 없으면 YouTube 모드(`YOUTUBE_LIVE_DISCOVERY_SECONDS` 1800, `YOUTUBE_LIVE_CHECK_SECONDS` 60). [조회 API](read-api.md#생방송-멀티뷰) |
| `YOUTUBE_POLL_INTERVAL_SECONDS` | 일일 아카이브 수집 주기, 기본 86400초 |
| `DISCORD_BOT_TOKEN` | URL 전송 전용 봇 인증. 구 관리 명령의 guild 설정은 사용하지 않음 |
| `X_PROVIDER` | auto / twscrape / x_api; 필요한 인증은 선택한 provider에 설정 |
| `YOUTUBE_API_KEY` | YouTube 수집 |
| `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET` | Spotify 조회·매칭 |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | YouTube 세트리스트의 규칙 미확정 후보 비교·추출. 명시적 목록이 규칙 검증을 통과하면 모델 호출 없이 저장하며, 그 외 키가 없으면 원문 보존·등록 보류. `/ready`는 여전히 활성 YouTube 계정의 키 누락을 표시. [판정 계약](youtube-setlist-selection.md) |
| `AWS_ENDPOINT_URL_S3`, `AVATAR_BUCKET` | 이미지 URL 생성. access key는 이미지 worker·업로드 도구만 사용 |
| `AVATAR_WORKER_ENABLED` | 기본 true. cutover와 agent 활성 시 독립 초기 이미지 worker 실행. 007 미적용 시 대기 |
| `PORT` | runtime API 포트, 기본 8000 |

`.env.example`은 운영 전환 전 실수로 외부 작업을 시작하지 않도록 `RUNTIME_CUTOVER_ENABLED=false`, `AGENT_ENABLED=false`다. 첫 값이 false이면 `python -m app.runtime`은 API와 공개 라이브 일정 감시만 실행하며 Discord에 연결하거나 X·YouTube·Spotify를 수집하지 않는다. 외부 연동 설정이 존재하는 것과 그 기능이 현재 실행 경로에 연결되어 있는 것은 별개다.

## API 호환성과 접근 제어

표준 namespace는 `/api`이며 새 프론트도 이를 사용한다. `/api/v2`는 배포 소비자 확인 기간의 숨은 조회 alias로만 남아 있고 OpenAPI에는 노출하지 않는다. prefix 없는 구 경로와 Google·Spotify·YouTube·곡/아티스트 관리 router는 정상 app에서 마운트하지 않는다. 구 SQL 연결과 Google 설정도 분리했다. alias 제거는 소비자 확인 이후다.

`/api` GET은 새 DB에 저장된 정보만 조회하며 외부 서비스를 호출하지 않는다. 미마운트 구 라우터의 일부 GET에는 번역·보완 쓰기가 남아 있으므로 다시 마운트하기 전에 검토한다.

프론트 프록시는 설정된 서버 전용 API 키를 넣으며 GET/HEAD와 지정된 월드컵 결과 제출 및 가사 저장만 전달한다. 오리지널 곡의 가사 저장은 별도 `LYRICS_EDITOR_KEY`를 요구하며 버전·출처·변경 이력을 한 트랜잭션에서 처리한다. 토큰·DB URL은 로그나 프론트 번들에 넣지 않는다. [가사 편집](original-lyrics.md)

구매·결제·응모 제출·CAPTCHA 우회는 구현 범위 밖이다. 공식 소스의 이용 조건과 rate limit을 지키며 테스트의 외부 전송은 mock 처리한다.


## DB 유휴 대기

2026-10-09 도입. X·Discord·YouTube·Spotify·아바타 루프는 처리할 작업이 없으면 `WORKER_IDLE_SECONDS`의 공통 시간 경계까지 DB를 조회하지 않는다. 기본 900초이며 신규 외부 등록 작업, 예약 수집 및 재시도 발견은 최대 약 15분 늦어질 수 있다(처리 시간 별도). 실행 중인 작업의 lease heartbeat·중복 방지·전송 직전 권한 확인은 유지한다. X 제공자 Retry-After 대기도 유지한다.

작업 처리 중에는 기존 5초 간격(X는 최대 10초)으로 다음 작업을 확인한다. YouTube 예약 스캔은 작업마다 반복하지 않고 공통 유휴 간격마다 실행한다. X 수집 사이클에서 delivery를 생성하면 같은 runtime의 전송 루프를 메모리 Event로 깨운다. 다른 프로세스에서 등록한 작업은 다음 확인 시 발견한다. 시작 시에는 기존 초기 실행 규칙을 따른다.

음악 worker는 긴 대기 중에도 30초마다 메모리 heartbeat만 갱신하므로 readiness의 60초 판정을 유지한다. 오류 상태는 heartbeat 갱신만으로 정상 처리하지 않는다. `/health`는 DB 없는 생존 확인이고 `/ready`는 DB를 조회하므로 빈번한 외부 감시는 `/health`를 사용한다.

Neon 절전은 웹 요청·다른 클라이언트·실행 중 작업이 없어야 가능하다. `WORKER_IDLE_SECONDS`를 300초 이하로 줄이면 기본 5분 절전 시간을 확보하기 어렵다. 운영 적용 후 Active 시간과 CU-hours를 확인해야 하며 코드 수정만으로 절감량을 확정하지 않는다. 조회 API의 아티스트 단건 확인은 전체 목록 대신 ID로 제한하고 요청 안에서만 재사용한다.
