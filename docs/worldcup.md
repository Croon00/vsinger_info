# 곡 월드컵(오리지널·커버) 결과·통계

최종 확인 2026-11-29. 운영 웹과 백엔드가 8강을 지원하며 운영 DB에 migration 009를 적용했다. 오리지널·커버 공개 랭킹 조회를 확인했고, 실제 완료 판의 저장과 집계 반영은 첫 플레이로 확인할 항목이다. [8강 운영 적용 기록](records/backend/worldcup-eight-2026-11-29.md)

요구사항은 [018-original-worldcup](../specs/018-original-worldcup/spec.md), 복수 소속사 검증 결과는 [작업 기록](records/backend/worldcup-agencies-2026-11-26.md)에 있다.

월드컵 결과 저장 경로는 완료된 한 판의 경기 결과를 받는다. 설정과 랭킹 조회는 읽기 전용이다.

## 저장 (migration 008)

- `worldcup_runs`: 제출 ID(중복 방지), 익명 브라우저 ID(UUID, localStorage `utamowa-client-id`), 곡 종류(`original`·`cover`), 범위 종류·이름, 규모, 소요 시간, 우승 영상 ID, `is_local`.
- `worldcup_matches`: 판별 경기 순서·라운드·승자·패자 영상 ID.
- IP·계정·이름은 저장하지 않는다. 곡은 영상 ID로 식별한다(오리지널은 공식 MV, 커버는 커버 영상).

## 계약

`POST /api/worldcup/results` → 201 `{run_id, duplicate, winner}` (같은 `submission_id` 재전송은 200, `duplicate: true`)

- 본문: `submission_id`, `client_id`, `song_kind`(original 기본·cover), `scope_kind`(agency·artists·random), `scope_label`, `size`(8·16·32·64·128, 8은 migration 009 적용 후), `duration_seconds`, `matches[{round, winner, loser}]`(경기 순서).
- 거부(422 `invalid_bracket:<code>`): 경기 수가 규모−1이 아님(`match_count`), 라운드 순서(`round_order`), 1라운드 중복 곡(`duplicate_song`), 이전 라운드 승자끼리의 대결이 아님(`pairing`), 경기당 1초 미만(`too_fast`), 곡 종류에 맞지 않는 영상(`unknown_song`: 오리지널은 활성 녹음의 공식 MV, 커버는 저장된 커버).
- 429: 같은 브라우저 ID 1시간 20판 초과, 또는 같은 전달 주소 1시간 60판 초과(프로세스 메모리, 주소는 저장하지 않음).
- 503: 테이블이 아직 없음(migration 008 적용 전) 또는 DB 연결 불가.

`GET /api/worldcup/stats` → `{items, total, offset, limit, total_runs}`

- 파라미터: `song_kind`(original 기본·cover, 서로 섞지 않음), `agency`(오리지널은 녹음 명의, 커버는 채널 소유 아티스트의 소속사), `video_ids`(반복, 최대 128), `order`(`championships` 기본·`championship_rate`·`match_win_rate`), `min_appearances`(기본 1), `offset`, `limit`(최대 100).
- 항목: `video_id`, `title`, `title_ko`, `artist_name`, `appearances`(출전한 판), `championships`, `championship_rate`(우승÷출전), `match_wins`, `match_losses`, `match_win_rate`(승÷대결). 캐시하지 않는다.
- 화면은 비율 정렬에서 `min_appearances=3`을 쓴다.

`GET /api/worldcup/pool-summary?song_kind=&mv_only=` → `{song_kind,mv_only,total,agencies[{name,count}],artists[{id,count}]}`

- 설정 화면용. `/api/explore/songs?kind=…&published_only=true`와 같은 탐색 쿼리 결과를 명의별·소속사별로 센다(협업 곡은 각 명의에 1회). 오리지널은 승인된 그룹 명의, 커버는 멤버 명의다. `mv_only=true`(오리지널 전용, 커버는 422)는 탐색의 같은 파라미터로 아티스트 공식 채널 영상만 센다. 종류·`mv_only`별로 프로세스 메모리에 10분 캐시한다(2026-11-26 실측 첫 계산 오리지널 0.7초·747곡, 커버 2.1초·4,571곡).
- 오리지널 설정의 "영상 범위"는 `전체 (음원 포함)`(기본)과 `MV만` 중에서 고른다. `MV만`은 요약과 후보 조회에 `mv_only=true`를 보내고 판 이름에 `오리지널 MV`를 붙인다. 결과 제출과 랭킹은 범위를 구분하지 않고 같은 오리지널 집계에 합친다(저장 컬럼 없음). MV만 후보는 전체 오리지널 후보의 부분집합이라 기존 `unknown_song` 검증을 그대로 통과한다. 2026-11-29 운영 데이터 기준 전체 1,922곡, MV만 849곡이다.
- 소속사 모드에서 영상이 있는 소속사를 여러 곳 고를 수 있다. `GET /api/explore/songs`에 `agency_names`를 반복해 보내고, 선택 중 하나에 속하는 영상의 합집합으로 대진을 만든다. 여러 소속사가 참여한 영상은 한 번만 포함한다. 후보 8곡부터 시작할 수 있다.
- 화면은 2,000곡을 넘는 후보(무작위 커버 등)를 100곡 단위 페이지 20개를 무작위로 골라 표본으로 쓰고 "전체 N곡 중 무작위 표본"이라고 표시한다.

## 우타와꾸 월드컵 (2026-12-04, 로컬 구현)

요구사항은 [021-utawaku-worldcup](../specs/021-utawaku-worldcup/spec.md), 검증은 [작업 기록](records/backend/worldcup-utawaku-2026-12-04.md)에 있다. 저장하지 않는 읽기 전용 경로다.

`GET /api/worldcup/utawaku/songs?q=&offset=&limit=` → `{items[{song_id,title,title_ko,original_artist,singers}],total,offset,limit}`

- 공개 우타와꾸 단독 가창(세트리스트 시작 시각 있음, 재생 불가 목록 제외)을 2명 이상이 부른 곡. 부른 사람 수 내림차순 → 제목(한국어 제목 우선) → `song_id`. `q`는 제목·한국어 제목·원곡 가수의 부분 일치(NFKC·대소문자 무시). `limit` 최대 2,000(기본 100). 프로세스 메모리 10분 캐시(2026-12-04 1,286곡).

`GET /api/worldcup/utawaku/songs/{song_id}` → `{song_id,title,title_ko,original_artist,entries[...]}`

- 가수별 가장 최근 방송의 가창 하나: `artist_id`, `name`, `name_ko`, `avatar_url`, `agency`, `video_id`, `video_title`, `start_seconds`, `end_seconds`(곡 끝, 다음 곡 시작 전까지), `broadcast_at`. 방송일 최신 순. 곡이 없거나 가수가 2명 미만이면 404.
- 화면은 결과를 브라우저에만 저장하고 `POST /api/worldcup/results`로 보내지 않는다(방송 영상 하나에 여러 곡이 있어 영상 ID 집계에 맞지 않음). 규모는 `전체 N명`(홀수 라운드 부전승) 또는 N보다 작은 4~64강이다.

## 같은 곡 커버 월드컵 (2026-12-07, 로컬 구현)

요구사항은 [022-cover-song-worldcup](../specs/022-cover-song-worldcup/spec.md), 검증은 [작업 기록](records/backend/worldcup-cover-song-2026-12-07.md)에 있다. 화면의 곡 종류 `커버`에서 방식 `같은 곡 겨루기`를 고른다. 저장하지 않는 읽기 전용 경로다.

`GET /api/worldcup/cover-songs?q=&offset=&limit=` → `{items[{song_id,title,title_ko,original_artist,singers}],total,offset,limit}`

- 커버 월드컵 후보(커버 탐색, `published_only`)를 커버 탭 제목 매처로 곡에 연결하고, 부른 사람 조합이 2개 이상인 곡. `singers`는 조합 수. 정렬·검색·`limit`은 우타와꾸 곡 목록과 같다. 프로세스 메모리 10분 캐시(2026-12-07 629곡, 첫 계산 5.7초).

`GET /api/worldcup/cover-songs/{song_id}` → `{song_id,title,title_ko,original_artist,entries[...]}`

- 부른 사람 조합마다 조회수가 가장 높은 커버 하나: `cover_id`, `video_id`, `video_title`, `singers`, `singers_ko`, `avatar_url`(혼자 부른 커버만), `agency`, `view_count`, `published_at`. 조회수 내림차순. 곡이 없거나 조합이 2개 미만이면 404.
- 결과는 브라우저에만 저장하고 제출하지 않는다(저장된 범위 종류에 맞지 않음). 규모·부전승은 우타와꾸 월드컵과 같다.

## 로컬 판 구분

로컬 Vite 프록시는 모든 `/api` 요청에 `X-UtaMowa-Client: local-dev`를 붙인다. 이 헤더로 저장된 판은 `is_local=true`이며 공개 통계에서 빠지고, 같은 헤더가 있는 통계 요청(로컬 화면)에서만 포함된다. 로컬 백엔드도 운영 DB를 쓰므로 이 구분이 필요하다.

## 프록시

로컬 Vite와 운영 `web/server.mjs`는 `/api/worldcup/results`의 POST를 전달한다. 운영 프록시는 본문 64KB 초과를 413으로 막고 `X-Forwarded-For`를 붙이며, 그 밖의 POST는 405다.

## 배포 순서

대상 DB 마이그레이션 버전을 지원하는 백엔드를 먼저 배포한다. `scripts/migrate_catalog.py --apply`로 적용하고 `--verify`로 확인한다. 프론트의 결과 제출 프록시는 migration 008 적용 후 사용할 수 있으며, 8강 선택은 migration 009 적용을 확인한 뒤 공개한다.
