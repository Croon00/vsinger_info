# 우타와꾸 기반 아티스트 추천 설계

- 집계: `app/repositories/utawaku_recommend.py`의 `SINGER_SONG_COUNTS_SQL`(아티스트×곡 가창 수)과 `SONGS_SQL`(곡명·원곡 가수). 서비스가 프로세스 메모리에 10분 캐시하며, 태그 파일이 바뀌면(수정 시각) 다시 만든다.
- 점수: `app/services/utawaku_recommend.py` 순수 함수(`build_index`, `recommend`, `song_page`, `options`). 그룹 선택은 `_selected_groups`, 곡 가중치는 `_tag_weight`.
- 계약: `app/schemas/utawaku_recommend.py`의 `TAGS`(값 → 그룹·표시명)와 응답 모델. 라우트는 `app/api/routers/read_api.py`(기존 API 키 의존성 공유).
- 태그 자료: `app/resources/classification/utawaku_song_tags.json` — `{source, generated_on, items:[{song_id,title,tags}]}`. Pydantic으로 검증한다.
- 태깅 파이프라인:
  1. `scripts/export_utawaku_tag_batches.py` — 태그가 없는 곡을 가창 수 순으로 `outputs/utawaku-tagging/batch_NN.jsonl`에 나눈다(DB 읽기 전용).
  2. 에이전트가 [태깅 지침](tagging-guide.md)대로 `batch_NN.result.jsonl`을 쓴다.
  3. `scripts/merge_utawaku_tag_batches.py` — 순서·값·개수·충돌을 검증하고 목록에 합친다(`--dry-run`, `--fix`, `--replace`).
- 미분류 이어하기 · `--include-empty --exclude-originals`로 이전에 태그를 비워 두었거나 태깅 목록에 없는 비오리지널 곡을 뽑는다. `--fill-empty`로 결과를 병합하면 이미 태그가 있는 곡은 보존한다. [실행 명령](../../docs/records/backend/original-audio-handoff-2026-12-07.md#우타와꾸-미분류-곡을-기존-llm-방식으로-태깅하기)
- 화면은 `web/src/pages/RecommendPage.vue`에서 기록·소속사·추천 방식과 결과를 배치하고 `web/src/components/RecommendTagPicker.vue`에서 API 그룹별 선택지를 표시한다. 추천 근거와 분류 출처는 기본 접힘 상태의 `details`로 제공한다. 라우트는 `/recommend`, 주 메뉴는 "추천"이다. [화면 설계](../../web/docs/design-plan.md#아티스트-추천)
- 테스트: `tests/test_utawaku_recommend.py`(fixture, 실제 DB 없음).
- FR-020·SC-006 · `TAGS`와 프론트 태그 타입에 두 스타일을 추가하고 기존 선택·집계 경로를 쓴다. 곡 마스터 ID·원제 대조 후 시범 곡을 추가하며, 그룹 조합은 fixture, 소스별 선택지 건수는 실제 카탈로그 읽기 전용 조회로 검증한다.
- 추천 화면의 색상과 조작 반응은 `web/src/style.css`의 `.recommend-page` 범위에서 적용한다. 선택 색상은 기존 `aria-pressed`·`aria-selected` 상태를 사용한다.
- 우타와꾸 카드의 곡 링크는 기존 `/search`에 원제 `q`, 정확한 곡 식별자 `song_key=song:<id>`, 초기 가창자 필터 `artist_ids`를 전달한다.
- FR-021·SC-007 · 오리지널 탐색이 반환하는 녹음·영상·표시 크레딧으로 발매 음원과 아티스트를 집계한다. `original_recommend_tags.json`은 오디오 분석 결과를 영상 ID로 대응하는 추천 추정 태그다. 분류 모델은 조회와 분리 실행하며, 녹음 ID를 곡 선택 식별자로 쓰고 카드에서 원본 영상을 재생한다.
- FR-022·SC-008 · 추천 저장소에서만 `exclude_instrumentals`를 전달한다. 녹음·영상 제목과 버전명에 대소문자를 무시한 단어 경계를 적용하고, 영상 단위 묶음과 페이지 계산 전에 반주를 거른다.
- FR-023 · 오리지널곡 추천에만 Discogs400 상세 스타일을 스타일 그룹의 옵션으로 노출한다. 장르로 추천과 곡으로 추천이 공유하는 `RecommendTagPicker.vue`에서 스타일 ID의 계열과 한국어 표기·영어 스타일명으로 선택지를 좁힌다. 표시 범위 밖의 선택도 같은 그룹의 추천 조건에 유지한다.
- FR-024 · 저장된 Discogs400 상위 후보로 재즈·펑크·디스코·시티팝을 직접 매핑하고 검수 태그를 우선한다. 기존 오리지널 `funk` 필터 요청은 재즈·펑크·디스코 계열의 합집합으로 처리한다.
