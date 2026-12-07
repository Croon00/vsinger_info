# 같이 맞추기 작업 목록

- [x] T001 FR-001~003 출제(MV 오리지널, 보기·듣기 구간)와 fixture 테스트(`tests/test_quiz_rooms.py`). 2026-12-01
- [x] T002 FR-004~008 방 상태·점수·재접속·방장 이전과 테스트. 2026-12-01
- [x] T003 FR-009 WebSocket 라우터·API 키 검사, `server.mjs` 업그레이드 전달·Vite 프록시와 테스트(`web/tests/unit/server.test.ts`, `web/tests/unit/quiz-room.test.ts`). 2026-12-01
- [x] T004 화면(입장·로비·문제·공개·결과)과 로컬 실데이터·브라우저 2개 진행 확인. [기록](../../docs/records/backend/quiz-rooms-2026-12-01.md)
- [ ] T005 배포 후 운영 프록시를 거친 WebSocket 연결, 휴대폰 자동 재생·동기화 확인.
- [ ] T006 베타 피드백 반영: 우타와꾸 구간 출제, 방 상태 공유 저장소(여러 인스턴스 시). (제목 직접 입력은 T009~T012로 완료)

- [x] T013 FR-011 4지선다 방식 추가(방장 선택, 시간 종료 후 맞힌 사람 모두 100점, 정답 채팅 차단)와 참가자 이름 색. 2026-12-01 [기록](../../docs/records/backend/quiz-rooms-chat-2026-12-01.md)
- [x] T014 FR-012 채팅 방식 초성 힌트(남은 5초, 아무도 못 맞혔을 때). 2026-12-01 [기록](../../docs/records/backend/quiz-rooms-chat-2026-12-01.md)
- [x] T015 FR-013 채팅 방식 부분 점수(가수 이름 200점, MV 공개 연도 300점)와 한자 제목의 한국 한자음 정답. 2026-12-01 [기록](../../docs/records/backend/quiz-rooms-chat-2026-12-01.md)
- [x] T017 FR-015 정답 편집: migration 010 `quiz_title_answers`, `GET/PUT /api/recordings/{id}/title-answers`, 출제 시 파일 자료 + 편집본 병합, 가사 패널 "맞추기 정답" 편집 화면과 테스트(`tests/test_quiz_title_answers.py`). 2026-12-02 로컬 구현 [기록](../../docs/records/backend/quiz-title-answers-edit-2026-12-02.md)
- [ ] T018 010을 지원하는 코드 배포 후 운영 DB에 migration 010 적용(2026-12-02 완료, 배포 API 조회 200 확인), 배포 웹 프록시의 정답 저장 허용(같은 날 수정), 배포 환경에서 실제 편집·출제 반영 확인.
- [x] T016 FR-014 문제 종류(오리지널 MV·커버·우타와꾸)와 FR-004 문제 수 10~100 선택 상자. 2026-12-01 [기록](../../docs/records/backend/quiz-rooms-chat-2026-12-01.md)

## 채팅 정답 방식 전환 (2026-12-01 요청, 같은 날 완료)

사용자 결정(2026-12-01): 4지선다 대신 채팅으로 제목을 쳐서 **가장 먼저 맞힌 사람**이 점수를 얻는다. 정답은 원제·번역·독음(띄어쓰기 무관), 영어 제목은 영어 그대로·영어 발음 한글·번역 한국어 모두 인정. 번역과 독음은 나중에도 쓸 데이터라 둘 다 만든다. 진행 방식은 아래 제안대로 하기로 했다.

- 노래가 시작되면(`play_at` 이후) 채팅이 열리고 모두의 입력이 실시간으로 보인다. 틀린 답은 채팅에 남는다(힌트 역할).
- 처음 맞힌 사람이 500점 + 빠르기 보너스(최대 500점)를 얻고 그 즉시 정답 공개. 시간 안에 아무도 못 맞히면 정답만 공개.
- 정답 입력 자체는 다른 사람에게 보이지 않게 "OO님 정답!"으로 바꿔 보낸다.

### 데이터 (진행 상태는 `data/quiz/title-answers/`를 보면 된다)

- 입력: `data/quiz/title-answers/batches/batch-01~09.json` — 출제 대상 MV 오리지널 855곡(`recording_id`, `video_id`, 원제, 아티스트). 2026-12-01 운영 DB에서 `quiz_room_pool.load`로 뽑았다. 한국어 제목은 0곡, 라틴 문자 아닌 제목 552곡.
- 작성 지침: `data/quiz/title-answers/brief.md` (`clean_title`·`ko_translation`·`ko_reading`·`aliases`·`note`).
- 출력: `data/quiz/title-answers/out/batch-NN.json` (입력과 같은 순서·개수). 2026-12-01 Sonnet 하위 에이전트 3개가 01~03, 04~06, 07~09를 작성 중이었다. **없는 묶음 파일만** 지침대로 새로 만들면 된다(Claude Code에서 "data/quiz/title-answers/brief.md 지침대로 batches/batch-NN.json을 out/에 작성해줘").
- 2026-12-01 출력 9개 작성 완료(855곡, `recording_id` 중복 없음). 자동 확인: 입력과 순서·`recording_id`·원제 일치, `clean_title`·`ko_reading` 빈 값 0. 번역 없음(`null`) 41곡(뜻이 없는 고유명사·숫자 등), `note` 있는 항목 93곡. 표본 34곡 눈으로 확인했고 전체 검수는 하지 않았다.
- [x] T007 출력 9개 확인: 개수·`recording_id` 일치, `ko_reading` 비어 있지 않음, 원제와 `clean_title` 차이 45건(모두 꼬리표·feat. 제거로 맞음), `note` 93건 검토(애매한 읽기는 별칭으로 들어가 판정에 충분). 2026-12-01 [기록](../../docs/records/backend/quiz-rooms-chat-2026-12-01.md)
- [x] T008 합치기(`scripts/build_quiz_title_answers.py`, 2026-12-01 855곡): `app/resources/quiz/original_title_answers.json`(키 `recording_id`, 값 `clean_title`·`ko_translation`·`ko_reading`·`aliases`, 출처 `quiz-title-answers-v1`, 검수 전 추정 자료라고 명시). 사이트 `title_ko`에는 넣지 않는다(출처 있는 값만 넣는 곡 마스터 규칙, [song-master-plan](../../docs/plans/song-master-plan.md)). 나중에 검수 후 `recordings.title_ko`·한국어 별칭 반영을 따로 결정한다.

### 코드

- [x] T009 `app/services/quiz_room_pool.py`(2026-12-01, 괄호 부제는 모든 답 형태에서 뺀 것도 인정): `Song.recording_id`는 이미 추가했다. 답 목록 로더(`original_title_answers.json`)와 `normalize_answer`(NFKC, casefold, 공백·문장부호·기호 제거, 가타카나→히라가나)를 추가하고, `draw`는 보기 대신 문항마다 `answers`(정규화한 원제·clean_title·괄호 부분을 뺀 제목·번역·독음·aliases)를 만든다. 답 데이터가 없는 곡은 라틴 문자 제목만 출제하거나 제외한다. 판정: 정규화 후 완전 일치, 5글자 이상이면 편집 거리 1까지 허용.
- [x] T010 `app/services/quiz_rooms.py`(2026-12-01, 재생 전 정답은 본인에게만 `too_early`): `answer` 대신 `chat` 메시지(`{type:'chat', text}`, 50자, 참가자당 2초에 5개). 모든 상태에서 채팅 허용, `question` 상태이고 `play_at` 이후일 때만 판정. 처음 정답이면 점수·즉시 공개, 정답 텍스트는 가려서 방송. 스냅샷에 최근 채팅 30개(재접속용), `reveal`에 정답 제목·번역·독음·맞힌 사람·걸린 시간. 보기(`options`)·`correct` 제거. `tests/test_quiz_rooms.py`를 새 흐름으로 갱신.
- [x] T011 `web/src/components/QuizRoom.vue`·`web/src/api/quiz-room.ts`: 보기 버튼 대신 채팅 목록과 입력창(엔터 전송, 휴대폰에서 화면 아래 고정), 정답 공개 시 원제·번역·독음 표시. `web/tests/unit/quiz-room.test.ts` 갱신.
- [x] T012 문서: 이 spec의 FR-002·FR-006을 채팅 방식으로 고치고, `docs/quiz.md`·`docs/read-api.md` 메시지 계약 갱신, 검증 기록 추가.
- [x] T013 아티스트별 출제 범위(FR-016, 2026-12-02): `quiz_room_pool.GROUPS`·`Song.groups`·`scoped(songs, agencies, artists)`, `/quiz/rooms/pool`에 `artists[{id,name,name_ko,group,agency,count}]`와 `others` 그룹 곡 수, `settings.artists` 검증(양의 정수, 500명 이하), WebSocket 메시지 상한 8KB. 웹은 `web/src/lib/quiz-room-scope.ts`(그룹↔개별 전환)와 `QuizRoom.vue`의 "아티스트별로 고르기"(그룹 탭·이름 검색). [기록](../../docs/records/backend/quiz-rooms-artist-scope-2026-12-02.md)
- [x] T014 맞힌 답 즉시 공개·효과음(FR-017, 2026-12-02): 스냅샷 `question.kinds`·`question.found[{kind,player,name,points,value,ko_translation?,ko_reading?}]`(채팅 방식), 제목·가수·연도 정답 시 `chat` 대신 `room` 스냅샷 방송. 웹 `QuizRoom.vue` 정답 칸·효과음 켜기/끄기, `web/src/lib/room-sounds.ts`(Web Audio 합성). [기록](../../docs/records/backend/quiz-rooms-artist-scope-2026-12-02.md)

- [x] T015 베타 해제·운영 공개(FR-010 변경, 2026-12-02): `quiz_rooms_enabled` 기본 `True`, `web/server.mjs`는 `QUIZ_ROOMS_ENABLED=false`가 아니면 WebSocket 전달, 웹 라우터·게임 목록·게임 화면의 `import.meta.env.DEV` 조건과 베타 표시 제거. [기록](../../docs/records/backend/quiz-rooms-artist-scope-2026-12-02.md)
- [x] T016 재생 맞추기·재생 실패 복구(FR-018, 2026-12-02): `web/src/components/RoomClipPlayer.vue`(플레이어 재사용·미리 불러 두기·위치 보정·멈춤/음소거 감지), `useQuizRoom.ts` 접속 직후 ping 5회. [기록](../../docs/records/backend/quiz-rooms-artist-scope-2026-12-02.md)
- [x] T017 재생 불가 영상 출제 제외(FR-019, 2026-12-02): `scripts/check_quiz_room_playback.py`, `quiz_room_pool.load`의 `unplayable_videos()` 필터(`include_unplayable=True`는 검사용), 2026-12-02 검사 결과 9개. [기록](../../docs/records/backend/quiz-rooms-artist-scope-2026-12-02.md)
- [x] T018 4지선다 확정·전원 확정 시 공개·10초·보기 한국어 표시(FR-020, 2026-12-02): `quiz_rooms.LISTEN`·`CHOICE_ONLY_LISTEN`·`_everyone_picked`(답·퇴장 때 확인), 보기 `artist_ko`·`ko_translation`·`ko_reading`, 웹 선택/확정 버튼·확정 인원. [기록](../../docs/records/backend/quiz-rooms-artist-scope-2026-12-02.md)
- [x] T019 맞힐 것(곡 제목/부른 사람)·보기의 원곡 가수(FR-021, 2026-12-02): `quiz_room_pool.TARGETS`·`singer_distractors`·`draw(target=)`, 방 설정 `target`, 문제 `target`·`prompt`, 보기 `original_artist`, 웹 설정·문제 화면. 부른 사람 보기의 프로필 이미지 `avatar_url`(같은 날 추가). [기록](../../docs/records/backend/quiz-rooms-artist-scope-2026-12-02.md)
- [x] T020 4지선다 빠르기 점수(FR-022, 2026-12-02): `Hub._choice_points`, 웹 설명 문구. [기록](../../docs/records/backend/quiz-rooms-artist-scope-2026-12-02.md)
- [x] T021 점수 카드·확정 표시·5초 카운트다운 소리·시작 팡파르(FR-023, 2026-12-02): `quiz_rooms.LEAD_MS` 5000, `QuizRoom.vue` 점수 카드, `RoomClipPlayer.vue` 카운트다운 숫자, `room-sounds.ts` `tick`·`go`·`start`. [기록](../../docs/records/backend/quiz-rooms-artist-scope-2026-12-02.md)
- [x] T022 끝난 방을 대기실로 되돌려 설정을 바꾸고 다시 시작(FR-024, 2026-12-04): `Hub.to_lobby`, WebSocket `lobby`, 결과 화면 버튼, `tests/test_quiz_rooms.py::test_finished_room_returns_to_lobby_for_new_settings`.
- [x] T023 부른 사람 맞히기 보기에 가수 프로필 이미지(2026-12-04 요청): `quiz_room_pool.Song.avatar_url`, 보기 `avatar_url`, `QuizRoom.vue` 보기 왼쪽 아바타("누가 불렀게?"와 같은 모양). 실데이터 커버·우타와꾸 각 10문제 보기 40개 모두 이미지 있음.

로컬 실행: 백엔드 `.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`, 웹 `cd web && npm run dev` → http://localhost:5174/games/room . 두 참가자 진행 확인 스크립트는 `websockets`로 `/api/quiz/rooms/ws`에 `create`·`join`·`settings`·`start` 순서로 보내면 된다([검증 기록](../../docs/records/backend/quiz-rooms-2026-12-01.md)).
- [x] T024 난이도 설정(FR-025, 2026-12-07): `quiz_room_pool.Song.singers`·`DIFFICULTY_SINGERS`·`by_difficulty`·`difficulty_counts`, `quiz_repository.song_singer_counts`, 방 설정 `difficulty`, `GET /api/quiz/rooms/pool?difficulty=`와 `difficulties`, `QuizRoom.vue` 난이도 토글. `tests/test_quiz_rooms.py::test_difficulty_by_singer_count`. [기록](../../docs/records/backend/quiz-rooms-difficulty-2026-12-07.md)
