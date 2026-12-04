# 커버·오리지널 곡 한국어 검색 (2026-12-04)

## 문제

커버 탭은 카드에 한국어 곡명(`song_title_ko`)을 보여 주지만 검색은 영상 제목과 부른 가수 이름만 대상으로 해서 `포니`·`츠미키`처럼 한국어 곡명이나 원곡 가수 이름으로 찾을 수 없었다. 커버에는 `song_id`가 없고 한국어 곡명은 응답 시 영상 제목을 곡 목록과 메모리에서 맞춰 붙인다.

## 변경

- `app/repositories/cover_song_search.py`: 전체 커버 제목·크레딧 가수, 곡별 검색 문자열(원어·영문·한국어 곡명, 원곡 가수 원어·한국어·영문 이름, 별칭)을 읽는다.
- `app/services/catalog_read.py` `matching_cover_keys`: 표시와 같은 `match_title`로 커버→곡을 맞추고 10분 캐시한다. 검색어를 `norm`(NFKC·소문자·공백/기호 제거)으로 비교해 2자 이상일 때 맞는 곡의 커버 키를 돌려준다.
- `app/repositories/song_explore.py` `explore(song_keys=...)`: 기존 ILIKE 검색과 OR로 합쳐 페이지·total 전에 적용한다.
- 저장·외부 호출 없음.

## 검증

- fixture: `tests/test_song_explore.py`의 `test_matching_cover_keys_uses_matched_song_names_without_db` 통과. PostgreSQL fixture 테스트 `test_cover_search_finds_korean_song_title_and_original_artist_names`는 로컬 PostgreSQL 바이너리가 없어 건너뜀(미실행). `tests/test_song_explore.py`·`test_cover_song_match.py`·`test_new_catalog_read.py` 8 passed, 31 skipped.
- 실데이터(로컬 API, 신규 DB 읽기): 커버 전체 4,808건. 커버 4,873행 매칭 0.6초.

| 검색어 | 결과 수 |
| --- | --- |
| 포니 | 23 |
| 츠미키 | 21 |
| 요네즈 | 92 |
| 아이돌 | 16 |
| Ado | 73 |
| phony | 21 |

- 응답 시간: 캐시가 있을 때 검색어 유무와 관계없이 약 1.5~1.9초로 변경 전과 같다. 서버 시작 뒤 첫 검색(또는 10분마다 캐시 갱신)은 약 5초 더 걸린다.

## 오리지널 한국어 곡명 (FR-005, T008)

- 확인: 오리지널 검색은 아티스트 한국어 이름(`호시마치` 119건, `카후` 332건)은 찾았지만 `recordings.title_ko`가 비어 있어 카드의 한국어 번역·독음(`스텔라`, `식충식물`, `비비데바`)은 0건이었다. 카드의 한국어 표기는 곡 제목 퀴즈 정답(파일 855곡과 수정 내역)에서 응답 시 붙인다.
- 변경: `matching_title_answer_recordings`가 정답의 번역·독음·한자 독음·별칭을 `norm`으로 비교해 recording ID를 찾고, `explore(recording_ids=...)`가 `recording_id`·`lyrics_recording_id`로 결과에 포함한다. 정답이 없는 오리지널은 기존처럼 원어 제목·가수 이름으로만 찾는다.
- fixture: `test_original_search_matches_korean_title_answers_without_db` 통과, PostgreSQL fixture `test_original_search_includes_answer_recordings`는 로컬 PostgreSQL 없음으로 건너뜀(미실행). 관련 4개 모듈 33 passed, 32 skipped.
- 실데이터(로컬 API): `스텔라` 2, `식충식물` 1, `쇼쿠추` 1, `혜성` 5, `비비데바` 1, `달을 향해` 1. 부분 일치라 `포니`는 오리지널에서 `심포니`가 든 곡 1건을 찾는다.
