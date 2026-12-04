# 세트리스트 앞머리(번호·공연 표시) 붙은 가창의 곡 연결 (2026-12-04)

## 요청과 범위

`(弾き語り)곡명`, `05.곡명 / 원곡자`처럼 앞머리가 붙어 수집된 우타와꾸 가창을 원래 곡에 연결한다. 원문(`raw_title`)은 바꾸지 않고, 이미 검수로 확정된 곡 키(`song_match_keys.status='confirmed'`)에 일치할 때만 `performances.song_id`를 채운다.

## 조사 (신규 DB 읽기 전용)

- 활성 가창 340,451건 중 미연결 176,844건.
- 앞머리 후보: 목록 번호 1,181건(`8.`, `10.`, `01.` 등), 괄호 앞머리 227건(`【初】` 24, `[A]` 22, `(弾き語り)` 19, `[Short Ver.]` 17 등), 서수 10건.
- 앞머리처럼 보이지만 곡 제목인 예: `0th (zeroth)`(CYBILL), `[A]ddiction`, `(please) forgive`, `8.32`, `8.8`. 그래서 괄호는 검수한 공연 표시 단어만, 번호는 문장부호가 있고 뒤가 숫자가 아닐 때만 뗀다. 서수(`0th`·`1st song`)는 떼지 않는다.

## 변경

- `app/core/song_keys.py`: `strip_setlist_prefix`(목록 번호 `05.`·`10)`·`3:`, 공연 표시 `(弾き語り)`·`(ギター/ピアノ弾き語り)`·`(アカペラ)`·`【初】`·`(初披露)`·`(初歌唱)`·`(新曲)`·`<<声入り>`·`(リクエスト)`·`[Short/Full Ver.]`·`[TV size]`·`(TAKE n)`; 반복 적용, 남는 제목 2자 미만·숫자만이면 미적용). `lookup_keys`의 조회 전용 변형으로만 쓰며 키는 저장하지 않는다(`KEY_VERSION` 유지). 정확 키가 항상 우선한다. YouTube 수집 경로도 같은 규칙을 쓴다.
- `scripts/link_performances_from_match_keys.py`: 정책 v3, 변경 이력 `match`에 `prefix` 추가, 요약에 `by_match`.

## 미리보기 (dry-run, 2026-12-04)

- 확정 키 3,486개, 연결 예정 319건(`prefix` 77, `split` 242), 사용 키 248개, 17 bucket. (정정: 이때 `split`으로 분류된 242건은 실제로는 모두 앞머리 번호를 뗀 뒤 `곡명 / 원곡자`로 나눠야 찾아지는 건이었다. 기존 v2 규칙으로는 연결되지 않는다. 아래 "분류 정정" 참고.)
- `prefix` 77건 무작위 40건 확인: 모두 같은 곡(예: `(弾き語り)丸の内サディスティック` → 丸の内サディスティック, `13. 花に亡霊／ヨルシカ` → 花に亡霊, `[Short Ver.] 都落ち (Miyakoochi)` → 都落ち).
- 확정 키가 없는 나머지(예: `(弾き語り)大人になったら`)는 연결되지 않는다. 이런 곡은 키 확정(`confirm_match_keys_from_songs.py`) 단계가 먼저 필요하다.

## 검증

- fixture: `tests/test_song_keys.py` 8 passed(`test_lookup_keys_drop_list_numbers_and_performance_notes` 추가). `test_performance_song_links.py`·`test_youtube_catalog_collection.py` 포함 34 passed, 42 skipped(로컬 PostgreSQL 없음).

## 적용 (2026-12-04)

- 사용자 요청 범위: 앞머리를 뗐을 때 연결되는 가창만. `--only-match prefix` 옵션을 추가해 `split` 242건은 제외했다(미적용으로 남음).
- `python scripts/link_performances_from_match_keys.py --only-match prefix --apply`: 77건 연결, 키 63개, 17 bucket 모두 committed. 정책 `performance-song-link-from-match-keys-v3`, `catalog_changes` 77행(`match=prefix`, 이전 `song_id=null`), `catalog_imports` 17건(`correction`).
- 확인: 같은 명령 dry-run 재실행 시 연결 0건, 미연결 176,846 → 176,769. 예: `(TAKE2) 天ノ弱 [Piano ver.]` → 天ノ弱, `03. カブトムシ／aiko` → カブトムシ, `[Short Ver.] 都落ち (Miyakoochi)` → 都落ち.
- 되돌리기는 위 `catalog_changes`의 `before_data`로 가능하다.
- 같은 날 사용자 요청으로 나머지 `split` 242건도 반영: `--only-match split --apply`, 키 189개, 14 bucket committed. 전체 dry-run 재실행 시 연결 0건, 미연결 176,527건.

## 분류 정정

- 적용 후 확인: `match=split`으로 기록된 242건 모두 `strip_setlist_prefix` 대상(예: `09.人として / SUPER BEAVER`, `01.夜明けと蛍 / n-buna`)이었다. 처음 분류 조건(`resolved[0].startswith(...)`)이 "앞머리 제거 + 분리"를 `split`으로 잘못 나눴다. 연결 결과(곡)는 맞다.
- 결과적으로 앞머리 규칙으로 연결된 가창은 319건(기록상 `prefix` 77, `split` 242)이다. 감사 기록(`catalog_changes`)의 `match` 값은 수정하지 않고 이 문서로 정정한다.
- 스크립트 분류 수정: 원문 전체의 키 후보 중 앞머리를 뗀 제목에서 나오지 않는 키로 찾았을 때만 `split`, 앞머리를 뗀 제목의 키(단독·분리)로 찾았으면 `prefix`.
