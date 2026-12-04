# Holodex 전체 조회 주기 10분으로 단축 (2026-12-05)

## 배경

2026-12-04 16:15 UTC 기준 深影(미카게, 계정 32)의 예정 시각 없는 생방송 `ZoEuMjaxA6Q`(15:59:25 UTC 시작)가 멀티뷰에 없었다.

- 신규 DB 조회(읽기 전용): 마지막 Holodex 전체 조회 15:49 UTC, 다음 전체 조회 16:49 UTC. snapshot에는 예정 방송 `QN22dVNL_a4`만 있었다. 전체 채널의 3분 상태 확인은 16:13 UTC에도 실행됐고 생방송 10개를 표시 중이었다(수집기 정상).
- Holodex 조회(읽기 전용): `GET /api/v2/videos/ZoEuMjaxA6Q`는 `status=live`, `start_scheduled=null`, `start_actual=2026-12-04T15:59:25Z`, 채널 `UC2daHxnuJJBM5NWci1RRkeA`.
- 원인: 3분 상태 확인은 저장된 생방송과 예정 시각이 된 방송만 갱신하고 미등록 방송을 추가하지 않는다. 전체 조회 사이에 예고 없이 시작한 방송은 다음 전체 조회(최대 `HOLODEX_POLL_SECONDS`)까지 나오지 않는다. Railway에 변수가 없어도 코드 기본값이 3600이라 동작은 같았다.

## 변경

- 사용자가 Railway에 `HOLODEX_POLL_SECONDS=600`을 넣었고, 로컬 `.env`도 600으로 맞췄다. 코드 변경은 없다.
- 요청량: 활성 YouTube 채널 151개(snapshot 보유 기준)를 50개씩 묶어 전체 조회 1회에 약 4요청, 10분 주기면 시간당 약 24요청.
- 전환: 이미 저장된 `holodex_live_monitor.next_check_at`(3600 기준)이 지날 때까지는 전체 조회를 하지 않으므로, 재배포 후 첫 전체 조회는 저장된 기한(최대 1시간 뒤)이고 그 다음부터 10분 주기다. DB 기한은 수정하지 않았다.

## 즉시 반영 (사용자 요청)

- 2026-12-04 16:24:25 UTC, 계정 32 한 건만 `holodex_live_monitor.next_check_at`을 현재 시각으로, `youtube_live_snapshot.checked_at`을 1시간 전으로 당겼다(lease가 없을 때만, 다른 계정·방송 목록은 그대로).
- 16:24:30 UTC 수집기가 전체 조회해 `ZoEuMjaxA6Q`를 `streams`에 저장했다. 예정 방송 `QN22dVNL_a4`도 유지됐다.

## 검증

- 즉시 반영 직후 저장된 다음 전체 조회가 17:24:30 UTC(+3600초)였다. 이 시점의 Railway worker에는 600이 아직 적용되지 않았다. worker 서비스 변수와 재배포를 확인해야 한다.
- 미실행: 600 적용 후 전체 조회 간격(`youtube_live_snapshot.checked_at`)이 10분인지는 아직 확인하지 않았다.
