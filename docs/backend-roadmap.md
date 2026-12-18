# 후속 작업

최종 확인 2026-11-23. 남은 작업만 우선순위별로 둔다. 완료 기록과 2026-11-23 정리 전 날짜별 경과는 [정리 전 전문](records/backend/roadmap-2026-11-23.md)과 각 기록 문서에 있다. 기능별 세부 작업은 각 스펙의 tasks.md(T 번호)에서 추적하고, 끝난 항목은 이 문서에서 지우고 해당 tasks.md·기록 문서에 날짜와 근거를 남긴다.

현재 상태 요약: 2026-09-23 신규 DB로 필수 상태를 이전했다([전환 기록](records/backend/backend-cutover-2026-09-23.md)). 조회 `/api`와 프론트는 신규 DB를 사용한다. X·Discord·YouTube·Spotify·이미지·생방송 수집 코드는 로컬에서 검증했지만 **운영 활성화와 실제 관찰은 끝나지 않았다.** 범위 결정은 [통합 최종 계획](plans/backend-consolidation-plan.md)과 [서비스 보완 계획](plans/backend-service-readiness-plan.md)을 따른다.

## 1. 운영 전환과 배포

- [ ] 캘린더 필터와 [공연 정보](records/backend/calendar-presentation-2026-12-18.md) 배포. API·worker 등 모든 DB 클라이언트에 012 호환 코드를 먼저 배포한 뒤 미적용 migration을 순서대로 적용한다. 복수 출연 공연·소속사별 생일, 공식 이미지와 시청 링크, 번역 품질·비용을 실데이터로 확인한다.

로컬 검증은 끝났으나 배포·실제 관찰이 남은 항목이다. 배포 전후에 `/ready`와 각 수집 결과를 확인한다.

- [ ] **오리지널 곡 조회 복구 배포**: 운영 분류 파일 누락으로 기본 오리지널 API가 500을 반환한다(2026-11-21 확인). 새 백엔드와 `app/resources/classification/original_music_tags.json`을 배포한 뒤 운영 목록·분류 필터를 확인한다. [원인·계약](original-music-tags.md), [014-original-song-availability](../specs/014-original-song-availability/tasks.md)
- [ ] runtime 운영 활성화: 신규 DB runtime의 실제 수집, Discord 활성화와 장애 확인. [전환 순서](records/backend/backend-phase-5-cutover.md). [001](../specs/001-service-readiness/tasks.md) T007~T010
- [ ] X provider `NoAccountError` 재현 여부·원인 조사와 수정. 001 T003
- [ ] Discord 실제 URL 전송·route·중복 방지 확인. 001 T009
- [ ] 생방송 멀티뷰 운영 반영: Railway에 `HOLODEX_API_KEY`, `HOLODEX_POLL_SECONDS=3600`, `HOLODEX_LIVE_CHECK_SECONDS=180`을 설정하고 API·monitor를 함께 배포한다. 이전 운영 API는 `live_checked_at`을 모르므로 조회 코드도 같이 배포해야 한다. 배포 웹에서 재생·채팅·자동재생 제한을 확인하고, YouTube 모드를 쓸 경우 채널 수에 따른 할당량을 점검한다. [002](../specs/002-live-multiview/tasks.md) T006~T009
- [ ] VESPERBELL MEMBERSHIP·KMNCLUB 멀티뷰 전용 등록과 운영 수집 확인. [등록 기록](records/data/multiview-membership-channels-2026-11-24.md) · [002](../specs/002-live-multiview/tasks.md) T012
- [ ] 프로필 이미지 worker의 서버 저장소 환경변수 갱신·재시작·실제 처리 확인. 배포 환경의 `AVATAR_BUCKET`과 기존 저장 URL 버킷 일치 여부도 확인한다(다르면 `avatar_variants`가 비어 대표 URL만 쓰임). [004](../specs/004-avatar-storage/tasks.md) T003
- [ ] 로컬 검증 후 배포하지 않은 코드의 배포와 확인:
  - 세트리스트 규칙 우선 추출·후보 비교(배포 후 실제 모델 품질 평가 포함), 작업 선점 반복 스캔 제거·보관 가창 재생성 방지. [008](../specs/008-setlist-quality/tasks.md) T005
  - 단일 채널 owner의 새 가창 자동 연결 worker. [005](../specs/005-catalog-registration/tasks.md) T005
  - 디스코그래피 YouTube 링크 조회·웹 버튼. [006](../specs/006-discography-links/tasks.md) T005
  - 라이브·통계 아티스트 범위 SQL 최적화. [009](../specs/009-song-exploration/tasks.md) T003
  - 커버 한국어 곡명·원곡 가수 검색과 한 명만 부른 곡 필터: PostgreSQL fixture 테스트를 PostgreSQL이 있는 환경에서 실행하고 배포 후 첫 검색 지연(캐시 생성 약 5초)을 확인한다. [2026-12-04 기록](records/backend/cover-korean-search-2026-12-04.md)
  - 오리지널 장르·분위기 필터. [010](../specs/010-original-music-tags/tasks.md) T004
  - 세트리스트 규칙 `setlist-rules-2`(모델 호출 없는 번호 타임스탬프 등). 장기 worker 적용 후 신규 수집 확인. [008](../specs/008-setlist-quality/tasks.md)
  - YouTube 오리지널 일일 수집: poll·collect worker 모두 새 코드 적용 후 일일 수집·실제 조회 검증. [012](../specs/012-youtube-original-daily/tasks.md), [계약](youtube-original-collection.md)
  - HONK THE HORN·NUROJUNK 멤버별 수집·일일 재대조 worker/API. [013](../specs/013-shared-member-catalog/tasks.md)
  - 홈 최근 곡·즐겨찾기 캐러셀(PC·모바일 화면 검수 포함). [011](../specs/011-home-recent-songs/tasks.md)
  - 곡 월드컵 공개 랭킹 및 8강: 2026-11-29 운영 DB에 migration 009를 적용하고 오리지널·커버 랭킹 조회를 확인했다. 첫 실제 8강 완료 판의 저장과 집계 반영을 확인한다. [8강 운영 적용 기록](records/backend/worldcup-eight-2026-11-29.md)
  - 우타와꾸 곡 월드컵: 새 읽기 API(`/api/worldcup/utawaku/...`)를 포함한 백엔드를 먼저 배포한 뒤 웹을 배포하고 실제 재생·모바일 사용성을 확인한다. [2026-12-04 기록](records/backend/worldcup-utawaku-2026-12-04.md)
  - 같은 곡 커버 월드컵: 새 읽기 API(`/api/worldcup/cover-songs...`)를 포함한 백엔드를 먼저 배포한 뒤 웹을 배포하고 실제 재생·모바일 사용성을 확인한다. [2026-12-07 기록](records/backend/worldcup-cover-song-2026-12-07.md)
  - 월드컵 소속사 복수 선택: 새 백엔드에 반복 `agency_names` 필터를 먼저 반영한 뒤 웹을 배포한다. [복수 선택 검증](records/backend/worldcup-agencies-2026-11-26.md)
  - 퀴즈(취향 유형 테스트·누가 불렀게?): 로컬 검증만 완료. 추천 곡 태그 검수(019와 공동), 답하는 동안 플레이어를 가리는 방식의 YouTube 약관 확인 후 배포한다. 배포 환경에서 초반·중반·후반 듣기 구간의 실제 재생을 확인한다. [퀴즈](quiz.md)
  - 취향 유형 테스트의 우타와꾸·오리지널 전환을 배포한 뒤 저장된 결과 열기, 오리지널 VTuber 추천과 영상 재생을 확인한다. [023](../specs/023-taste-original-songs/tasks.md)
  - 같이 맞추기(베타, 2026-12-01 로컬 검증, 같은 날 채팅 정답 방식으로 전환): 배포 후 운영 프록시를 거친 WebSocket·휴대폰 자동 재생 확인. 정답 자료(번역·독음) 전체 검수, 곡 기준 정답 자료(2026-12-06 993곡, [기록](records/data/match-key-relink-2026-12-06.md))의 검수와 정답 편집 화면 지원, 여러 API 인스턴스용 공유 저장소는 후속. 정답 편집(FR-015, 2026-12-02): 운영 DB에 migration 010 적용 완료. 배포 사이트에서 실제 편집·출제 반영 확인 남음. [020](../specs/020-quiz-rooms/tasks.md)
  - 아티스트 추천은 태그 검수와 배포 범위 결정을 기능 작업 목록에서 추적한다. 비오리지널 미분류 1,467곡의 LLM 태깅 입력 8묶음을 준비했다. 오리지널곡 추천의 추정 태그는 청취 표본에서 검수한다. [019](../specs/019-utawaku-recommend/tasks.md) T007·T010·T022·T023 · [오리지널곡 추천](records/backend/original-recommend-2026-12-07.md)
  - 오리지널 곡 목록의 발매 커버 제외(실데이터 2,471→2,141). [017](../specs/017-released-cover-exclusion/tasks.md)
  - 오리지널 곡 태그 표시를 배포한 뒤 아티스트 상세와 곡 탐색에서 검수 태그와 음원 분석 태그를 확인한다. [2026-12-08 기록](records/backend/original-song-tags-2026-12-08.md)
  - 오리지널곡 추천의 반주 제외를 배포한 뒤 추천 곡 목록과 카드에서 확인한다. [2026-12-08 기록](records/backend/original-recommend-instrumentals-2026-12-08.md)
  - 오리지널곡 오디오 카탈로그에서 142개 항목의 스타일을 보완했다. 영상 미연결 음원과 세부 스타일 근거가 부족한 음원 조사, 표본 청취 및 배포 확인이 남았다. [2026-12-08 기록](records/backend/original-style-coverage-2026-12-08.md)
  - 오리지널 곡 가사 등록·수정. FastAPI에 `LYRICS_EDITOR_KEY`를 설정하고 새 웹·API를 배포한 뒤 저장 경로를 확인한다. [가사 등록](original-lyrics.md#웹에서-등록수정), [016](../specs/016-original-lyrics-review/tasks.md)
  - 아티스트 상세 Spotify 장르(실데이터 저장 완료, 화면 검수 포함). [015](../specs/015-artist-spotify-genres/tasks.md)
  - 공식 X 공연 공지 일정: 011을 허용하는 백엔드(`SUPPORTED_REVISIONS`)·웹을 먼저 배포한 뒤 운영 DB에 migration 011을 적용하고(반대 순서면 기존 코드의 DB 연결이 모두 거부됨, 2026-12-09 확인), 첫 처리 집계와 만들어진 일정을 원문과 대조한다. 기존 원문 120일치 첫 처리의 모델 비용 확인, RIOT MUSIC 소속사 X 계정 등록 여부 결정 포함. [024](../specs/024-x-concert-announcements/tasks.md)
- [ ] 로컬 PostgreSQL이 없어 건너뛴 DB fixture 테스트를 CI 또는 PostgreSQL이 있는 환경에서 실행한다. 여러 스펙의 검증에서 반복해서 남은 항목이다(011·012·013 포함).
- [ ] 운영 동일 출처 `/api` 프록시 구성.
- [ ] Neon 사용량 확인: 빈 큐 확인을 15분 경계로 바꾼 뒤(`WORKER_IDLE_SECONDS=900`) worker 활성 설정·중복 runtime·`/ready` 감시 주기와 Neon Active 시간·CU-hours를 비교한다. 실제 절감량은 미검증이다.

## 2. 데이터 검수와 보완

자동 수집이 만든 후보를 사람이 확인하거나 근거를 찾아 연결하는 작업이다. 원문·외부 ID·출처·수동 교정을 보존하고 이름만으로 병합하지 않는다.

- [ ] 세트리스트 잔여(2026-11-21 규칙 복구 후): 추가 형식/충돌 검토 1,613개·저장 댓글 없음 466개·보관 가창 보호 62개, 총 2,141개. 오토노세 라코 133개는 미해결이다. [복구 기록](records/data/setlist-rules-recovery-2026-11-21.md), [008](../specs/008-setlist-quality/tasks.md)
- [ ] 세트리스트: 2026-10-31 모델 재처리의 원문 검증 실패 108개·판단 불확실 1개 수동 검토, 댓글 없는 261개는 새 근거가 생기면 재검토(보관 가창 33개는 자동 재생성하지 않음). 10월 초 보류·복구 3단계 범위(빈 아카이브 44개+정정 1개)와 중복 없이 대조해 현재 잔여를 확정한다. `transient_error` 원인 조사와 재시도 소진 작업 복구 포함. 2026-12-01 재시도 소진 등으로 미처리였던 1,148개는 직접 판정해 857개를 저장했고 일시 오류 재시도를 6회·최대 24시간 간격으로 늘렸다. 시각이 둘인 줄 형식 15개도 같은 날 반영했다([기록](records/data/manual-setlist-selection-2026-12-01.md)). [008](../specs/008-setlist-quality/tasks.md) T003~T004
- [ ] 요청 아티스트(2026-10-02) 후속: 미란 대상 확인, 기존 보류 15,825행과 미연결 행의 반영·오파싱 교정, 미연결 곡·한국어 제목·작품·Spotify 자료. [005](../specs/005-catalog-registration/tasks.md) T003~T005
- [ ] Spotify 미연결 잔여: 2026-11-25 미연결 54명 중 28명(그룹 멤버 4명 포함)을 연결·수집했다([기록](records/data/spotify-recollect-2026-11-25.md)). くろくも·NoiR·shin·宮島ルシェル·INARI·揺蕩 등 검토 미결과 후보 없음 19명이 남았다. Spotify 정기 재수집 방식 결정. [006](../specs/006-discography-links/tasks.md) T003
- [ ] 세트리스트 미연결 가창 133,375건(2026-12-06 기준): 상위 pending 키 500개를 외부 DB와 대조해 auto 306개(새 곡 298·새 아티스트 103)를 등록하고 기존 곡 확정 키 481개와 함께 가창 19,136건을 연결했다. 이어서 10회 이상 불린 pending 키 3,358개를 대조해 auto 1,221개(새 곡 1,173·새 아티스트 313)와 표기 차이 키 279개로 가창 23,720건을 더 연결했다. 곡 마스터에 없던 오리지널 퀴즈 음원 391개를 곡에 연결·등록(새 곡 359)하고 가창 626건을 연결했다. 남은 일은 검수 대상 393개, 원곡자 없음 895개·미발견 847개, 10회 미만 pending 키, 원문 키 backfill 정기 실행, NFC가 아닌 곡 제목 6곡 정리다. [기록](records/data/match-key-relink-2026-12-06.md)
- [ ] 미연결 녹음 2,564개(Topic/레이블·미등록 가창 명의·Instrumental·라이브 버전 등)의 공식 근거 확인과 연결. 006 T004
- [ ] 오염된 곡·중복 영상·미확정 가창자 연결 검수와 남은 음악 데이터 반영. 덤프 집계와 조회 최적화가 데이터를 정제한 것은 아니다. [이관 결과](records/backend/setlist-migration-report.md)
- [ ] 발매 음원의 오리지널/커버 여부 검수 확대, source 계정이 없는 발매 영상의 업로더 근거·소유권 검수. [009](../specs/009-song-exploration/tasks.md) T004
- [ ] 오리지널 음악 분류: 미분류 음원 조사, 공식 영상 연결 보완, 분위기 근거 확대, 신스팝·댄스팝 시범 적용 후 검증 표본과 적용 곡 확대. [010](../specs/010-original-music-tags/tasks.md) T003, T005 · [시범 기록](records/backend/original-pop-styles-2026-12-07.md)
- [ ] 오리지널 30곡 장르 후보의 청취·근거를 검수한다. [작업일지](records/data/original-audio-2026-12-07.md), [010](../specs/010-original-music-tags/tasks.md) T010
- [ ] 오리지널 곡 가사: 일괄 등록한 후보 608개 원문 검수, 직접 입력 파일 작성, 공개 권리 확인. 기존 가사 594개(녹음 647건)에 한글 독음·한국어 번역을 반영했고, 보류 원문 14개(녹음 15건)의 출처 확인과 음원 대조 검수가 남았다. [가사 반영 기록](records/data/original-lyrics-annotations-2026-11-26.md), [016](../specs/016-original-lyrics-review/tasks.md)
- [ ] Spotify 아티스트 장르가 빈 계정(표시 대상 75개 중 67개) 보완 방법 결정. [015](../specs/015-artist-spotify-genres/tasks.md) T007
- [ ] YouTube 오리지널: 미확정 발매 버전 및 미등록 외부 게시 채널 확인. 2026-11-29 등록 채널 144개 조사 후 기존 음원 95건에 영상을 연결하고 새 녹음 6곡을 등록했다. [전 범위 검증 기록](records/data/youtube-original-catalog-audit-2026-11-29.md). 같은 날 Topic 배급 음원 1,071건을 연결했고, 미연결 곡이 적은 Topic 채널 열거와 佳鏡院 등 약 16명의 Topic 채널 검색이 남았다(`search.list` 한도 필요). [Topic 연결 기록](records/data/youtube-original-topic-2026-11-29.md), [012](../specs/012-youtube-original-daily/tasks.md)
- [ ] HONK THE HORN·NUROJUNK 진행자 미확정 방송 3개 검토. [013](../specs/013-shared-member-catalog/tasks.md)
- [ ] YouTube 커버 과거 수집의 전체 채널 순회 완료 여부 확인. [007](../specs/007-youtube-covers/tasks.md) T003
- [ ] 실제 콘텐츠의 영상 재생 가능 여부와 이미지 품질 검수. fixture 성공은 외부 플랫폼 실재생 보증이 아니다.

## 3. 기능 후속

범위가 정해지면 새 스펙으로 구체화한다.

| 영역 | 작업 |
| --- | --- |
| 관리 | 수집 설정·route·작업/전송 상태를 관리할 도구를 새로 설계한다(기존 `admin-web`·`web.bak`은 2026-11-23 삭제). 세트리스트 후보 검토·정정 UI/API 포함 |
| 인증 | 공개 읽기 인증과 관리 권한 분리. 현재 선택적 `X-API-Key`는 완성된 사용자 권한 체계가 아니다 |
| 사용자 | 로그인 기반 즐겨찾기 동기화(현재 브라우저 로컬 저장) |
| 아티스트 | 그룹 프로필의 구성원 생일 DTO·UI([003](../specs/003-artist-catalog/tasks.md) T005), 캘린더 상징색 적용, 프로필 이미지 크롭 |
| 공연 | 여러 티켓 차수 표시 |
| 곡 | 공식 커버·노래방 번호·곡 상세 화면, 대규모 통계의 서버 페이지·검색·정렬([009](../specs/009-song-exploration/tasks.md) T005) |
| 수집 | YouTube 조회수 정기 갱신 주기·예산 확정(현재 명시적 CLI), 최근 10개 업로드 밖의 미발견 예약 방송 discovery, Holodex 미등록 채널 보완 |
| 이미지 | 이미지 큐의 `/ready` 통합, 수동 이미지를 보존하는 선택적 주기 갱신([004](../specs/004-avatar-storage/tasks.md) T004~T005) |
| 성능 | 인증 범위를 지키는 조회 응답 캐시. 곡 별칭 수·검색 부하가 늘면 부분 검색 인덱스를 실측 후 검토. 외부 작업 발견 지연(최대 약 15분)이 문제가 되면 DB 외부 깨우기 검토 |

## 4. 레거시 정리

- [ ] `/api/v2` 숨김 별칭·임시 호환 경로·중복 설정 제거.
- [ ] Google 연동과 마운트하지 않은 구 라우터의 legacy 격리 또는 삭제, 원격 봇 명령 정리. 기존 서비스 사용 종료를 확인한 뒤 단계적으로 진행한다.

구 라우터에만 있는 기능은 다음과 같다. 코드가 남아 있어도 호출 가능한 서비스로 간주하지 않으며, 필요하면 신규 service와 보호된 관리 작업 계약으로 다시 만든다.

| 구 기능 | 쓰였던 용도 |
| --- | --- |
| `GET /api/youtube-performance-stats` | 전체 상위 200개 집계. 현재 아티스트별 통계와 기준이 다름 |
| `GET /api/youtube-covers` | artist_id/collaborator_id 필터 커버 목록 |
| `GET /api/youtube-performance-filters` | 다중 조건 검색 UI의 후보 목록 |
| `GET /api/artist-agencies` | 소속사 필터 |
| 아티스트·소속사·소스 POST/PATCH/DELETE | 관리자 등록·수정 |
| `POST /api/event-candidates` | 공연 후보 등록 |
| `POST /api/youtube-lives`, `/api/youtube-lives/backfills` | 영상 등록·과거 수집(진행 조회 계약 없음) |
| `PATCH /api/youtube-performances/{id}` | 세트리스트 메타데이터 교정(타임스탬프 수정 미지원) |
| Spotify 아티스트 목록·후보·프로필, sync·youtube-auto-link·enable·exclude, relationships | Spotify 등록·매칭·노출 설정, 공동 발매 관계 |
| songs/from-youtube·spotify-track-youtube·credits 변경 | 가사 생성·곡 연결·크레딧 관리 |
| Google auth/start·callback | Google Calendar 계정 연동 |

## 5. 향후 버전: 곡 기준 탐색·통계

사용자 요청으로 남긴 다음 버전 범위다. 현재 화면 구현 범위에는 포함하지 않으며 구조는 [DB 구조 계획](plans/db-renewal-plan.md), 곡 마스터 구축과 `performances.song_id` 연결 순서는 [곡 마스터 구축 계획](plans/song-master-plan.md)을 따른다.

- 목표: 곡 목록·상세, 해당 곡을 많이 부른 아티스트, 월별 가창 추이, 곡 정보.
- 제목 문자열만으로 같은 곡을 집계하지 않는다. 원곡자는 세부 역할 없이 복수 명의로, 합동 가창은 실제 가창자 관계로 연결한다. 미매칭 가창은 nullable song_id와 원문을 보존한다.
- 집계 단위는 한 번의 가창이며 메들리·반복·부분 가창·합동 가창·재업로드·버전 합산 기준을 먼저 정한다.
- 월별 추이는 수집량 증가를 인기 상승으로 오인하지 않도록 전체 수집 가창 대비 비율 제공 여부를 검토한다.
- 구 DB의 곡·가사는 이전 대상이 아니며 기존 DB에 보존한다. 이전 즐겨찾기는 자동 승계하지 않는다.
- 노래방(song_id 구축 후)은 이 버전 이후의 TODO다. 가사는 2026-11-25 사용자 요청으로 검토 후 등록 도구를 만들었다([016](../specs/016-original-lyrics-review/spec.md)). 번역·독음 자동 생성은 TODO다.

## RK Music 연말 결산

배포 후 모바일 브라우저에서 자동재생 차단 시 음악 재생, 검색 새 탭에서 리캡 복귀, 가창자 수순 공유 주소를 확인한다. [025 작업 목록](../specs/025-rk-recap/tasks.md)

연말 재집계 때 [두 공유 채널](records/data/rk-recap-shared-channels-2026-12-16.md)의 신규 게임 방송과 참여자, 12월 16일 집계 시각에 시작 전이던 방송을 대조한다.

[025](../specs/025-rk-recap/spec.md)의 웹 빌드를 배포한 뒤 사이드바·모바일 하단 메뉴, 리캡 상단의 언어 설정과 `/recap` 공유 주소를 확인한다. 연말 최종본을 만들 때는 [조회수 수집일과 누락 범위](records/data/rk-recap-2026-12-16.md)를 다시 확인하고 집계 파일을 갱신한다.

2026-12-16 RK Music 리캡에 공개 방송 길이와 최장 기록을 반영했다. [검증 기록](records/data/rk-recap-duration-2026-12-16.md)

## KAMITSUBAKI 연말 결산

[026](../specs/026-kamitsubaki-recap/spec.md)은 로컬 개발 서버에서만 열린다. 공개를 결정하면 배포 경로·메뉴·다국어 범위를 정하고, 연말 최종 재집계 때 공연 형식·장소 데이터를 보정한다. [검증 기록](records/data/kamitsubaki-recap-2026-12-16.md)

[026 확장 검증](records/data/kamitsubaki-recap-2026-12-17.md) 이후 연말 재집계 시 비교 감상용 커버의 원곡자와 영상 ID 연결을 다시 검토한다.
