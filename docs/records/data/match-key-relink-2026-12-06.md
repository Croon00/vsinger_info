# 원문 키 재집계, 곡 마스터 3차 등록과 같이 맞추기 곡 확대 (2026-12-06)

## 배경

"같이 맞추기" 우타와꾸 곡이 1,406곡밖에 나오지 않는 원인을 조사했다(읽기 전용). 퀴즈 필터가 원인이 아니었다. 세트리스트(`performances`)에서 곡에 연결된 고유 곡이 1,464곡뿐이었다.

- 가창 342,457건 중 177,717건(52%)이 `song_id` NULL이었다. 고유 원문 곡명은 45,458개였다.
- 원문 키 backfill은 2026-09-30 이후 실행되지 않았다. 그 뒤 수집된 미연결 가창이 154,757건이다(10월 9.8만, 11월 3만, 12월 2.6만).
- 그래서 키 빈도가 옛 값으로 남아 있었다. 예를 들어 `Shangri-La / angela`는 키에 1회로 기록돼 있었지만 실제로는 181회 불렸다. 상위 미연결 곡(`Shangri-La`, `世界の約束`, `月光花`, `Love so sweet` 등)은 곡 마스터에 곡이 없고 키도 pending이었다.
- 퀴즈에는 두 번째 관문이 있었다. 일본어 제목 곡은 한국어 정답 자료가 있어야 출제되는데, 이 자료가 녹음(`recording_id`) 기준이라 녹음이 없는 곡은 출제할 수 없었다.

사용자 요청: 확실히 연결할 수 있는 것만 연결하고, 상위 500개를 대조해 가능하면 바로 등록한다. 커버 같이 맞추기도 늘린다.

## 1. 원문 키 재집계와 기존 곡 확정 (적용)

1. `scripts/backfill_song_match_keys.py --apply`
   - 키 63,227개(신규 47,791, 갱신 6,557, 더 이상 보이지 않는 키 142)를 커밋했다. manifest `2d2121cb…`.
2. `scripts/confirm_match_keys_from_songs.py --round 3`
   - 필터 없이 기존 곡 2,153곡 전체를 후보로 비교했다.
   - 제목과 원곡자가 곡 제목·별칭·명의와 정확히 같은 키 336개(exact 274, split 62)를 247곡에 확정했다. 검수 대상(여러 곡과 일치)은 0개였다.
   - 336개를 모두 직접 확인했다. 모두 표기 차이(공백·물결표·로마자)이거나 등록된 별칭(柴咲コウ↔RUI, 久米小百合↔久保田早紀, 唐沢美帆↔TRUE 등)이다.
   - 결과: import 14503, 결정 파일 `migrations/catalog/match-key-confirmations-3.json`.
3. `scripts/link_performances_from_match_keys.py --apply`
   - 1,211건을 118단위로 커밋했다. 직후 dry-run의 links는 0이다.

## 2. 곡 마스터 3차 등록 (적용)

1. **외부 DB 대조:** `scripts/match_song_candidates.py --keys 500 --output-dir db-migration/reports/song-master-candidates/round-3`
   - 재집계한 빈도 기준 상위 pending 키 500개를 VocaDB·UtaiteDB·MusicBrainz와 대조했다.
   - 약 27분, 요청 VocaDB 473, UtaiteDB 423, MusicBrainz 1,122회.
   - 보고서는 Git 제외 `candidates-20261205T190615Z.json`이다.

   | 상태 | 키 | 가창 |
   | --- | --- | --- |
   | auto | 306 | 15,982 |
   | review | 57 | 3,022 |
   | none | 55 | 2,588 |
   | no_artist | 82 | 3,633 |

   - auto 306개를 모두 직접 확인했다. 같은 사람의 다른 명의(`紅蓮の弓矢`의 Linked Horizon↔Revo, `わたしのアール`의 くらげP↔和田たけあき)와 동명곡(`Realize`, `WILL`, `TOMORROW`)이 원곡자별로 맞게 나뉘었다.
   - 마지막 요약 출력에서 상대 경로 오류가 있어 `report_path.resolve()`로 고쳤다. 보고서 저장에는 영향이 없었다.
2. **새 아티스트 조사:** `scripts/seed_song_master.py --round 3 prepare`로 새 아티스트 105그룹을 뽑았다.
   - 서브에이전트 4개가 조사했다. 대부분 provider 자료와 모델 지식이고 웹 검증은 일부라서, 한국어 이름은 추정 표기가 섞여 있다.
   - 새 아티스트는 모두 `show_in_catalog=false`다.
   - 부모가 검토해 `migrations/catalog/song-master-manual-3.json`에 다음 결정을 남겼다.
     - `ryo`는 2차 결정대로 supercell(8)이다. `初めての恋が終わる時 / ryo` 키는 기존 곡 1677로 보냈다.
     - `バルーン`은 須田景凪(171)이다(조사 결과).
     - `小宮知子`는 읽기가 확인되지 않아 한국어·로마자 이름을 비웠다.
     - `欅坂46`의 별칭에서 후속 그룹 `櫻坂46`을 뺐다.
     - `吉田夜世`의 읽기를 よしだやせ(요시다 야세)로 고쳤다.
3. **적용:** `export` → `apply` → `apply --apply`
   - 새 아티스트 103명, 새 곡 298곡(외부 ID 298), 기존 곡 2곡에 외부 ID, 키 306개 확정(기존 곡 연결 7)을 기록했다.
   - review 57개는 등록하지 않고 pending으로 남겼다.
   - `粛聖!! ロリ神レクイエム☆`의 두 표기 키는 한 곡이 됐다.
4. **연결:** `link_performances_from_match_keys.py --apply`
   - dry-run 17,334건(exact 15,982, split 1,337, prefix 15)이었다. 사용된 키는 확정한 306개뿐이다.
   - split 표본 35건을 확인했고 오연결은 0이었다.
   - 169단위를 커밋했고 직후 links는 0이다.
   - 이어서 backfill `--apply`로 연결을 근거로 한 키 388개를 갱신했다.
5. **새 곡 기준 추가 확정:** `confirm_match_keys_from_songs.py --round 4`
   - 표기 차이 키 145개(exact 125, split 20)를 확정했다. 모두 직접 확인했다(예: 千綿偉功는 千綿ヒデノリ의 본명 표기).
   - 가창 591건을 연결했다. 직후 dry-run의 links는 0이고 backfill은 `no_changes`였다.

## 3. 커버 제목 매칭 보완 (코드)

- `app/services/cover_song_match.py`가 커버 영상 제목을 `・ ~ -`에서도 잘랐다. 그래서 `LA・LA・LA LOVE SONG`, `Butter-Fly`, `マーシャル・マキシマイザー`처럼 제목에 이 문자가 든 곡은 곡 마스터에 있어도 매칭되지 않았다.
- 첫 매칭이 실패하면 이 문자를 자르지 않고 다시 비교한다. 재시도는 제목에 이 문자가 든 곡에만 허용한다. 모든 곡에 허용하면 `鼓動の秘密 → 秘密`, `いますぐ輪廻 → 輪廻` 같은 오매칭이 생기는 것을 측정으로 확인했다.
- 새로 매칭된 커버 77건(22곡)을 모두 확인했고 오매칭은 0이었다.
- 같은 함수를 쓰는 커버 탭, 우타와꾸 추천, 곡 탐색에도 같이 적용된다.

## 4. 곡 기준 정답 자료 (코드·자료)

- `app/services/quiz_room_pool.py`
  - `Song.song_id`를 추가했다.
  - `answer_entry`는 녹음 답 자료가 없을 때 `app/resources/quiz/song_title_answers.json`(song_id 기준)을 쓴다. 녹음 답 자료가 있으면 그쪽이 우선한다.
- `scripts/build_quiz_title_answers.py`가 `data/quiz/title-answers/song-batches/`와 `song-out/`을 같은 검증으로 병합한다. 기존 `original_title_answers.json`은 바이트 그대로다.
- 답 자료가 없던 커버·우타와꾸 곡 235곡을 서브에이전트 3개가 `brief.md` 지침대로 작성했다.
  - 기존 자료처럼 모델 지식으로 쓴 검수 전 추정 자료다.
  - 부모가 `往け`(LiSA)의 주 독음을 이케로 고쳤다.
  - 정답 편집 화면(녹음 기준)은 이 자료를 다루지 않는다.

## 5. 10회 이상 불린 키 대조와 곡 마스터 4차 등록 (적용)

사용자 요청: 10회 이상 불린(모든 가수 합계, 원문 표기별) pending 키를 대조하고 auto를 연결한다.

1. **외부 DB 대조:** `scripts/match_song_candidates.py --keys 3358 --output-dir db-migration/reports/song-master-candidates/round-4`
   - 대상은 빈도 10회 이상 pending 키 3,358개(가창 60,124건)다. 1~3차에서 등록하지 않은 키도 다시 대조했다.
   - 약 2시간, 요청 VocaDB 3,176, UtaiteDB 3,004, MusicBrainz 4,491회. 보고서는 Git 제외 `candidates-20261206T061429Z.json`이다.

   | 상태 | 키 | 가창 |
   | --- | --- | --- |
   | auto | 1,222 | 20,863 |
   | review | 393 | 8,435 |
   | none | 847 | 14,453 |
   | no_artist | 895 | 16,353 |
   | error(MusicBrainz 요청 제한) | 1 | 20 |

2. **auto 확인:** 제목·원곡자가 표기만 다른 40개, 1~2글자·버전 표기가 있는 제목, 같은 작품에 묶인 키, 같은 제목의 다른 작품을 직접 확인했다. 나머지는 제목·원곡자가 정확히 같은 단일 후보다. `song-master-manual-4.json`에 다음 결정을 남겼다.
   - `Separation / angela`(키 40395)는 정확히 맞는 작품이 피아노 편곡 항목 `Separation [pf]`뿐이라 보류했다.
     - `hold_keys`가 export(`plan`)에서 무시되던 문제를 고쳐 보류 키를 건너뛰게 했다(`scripts/seed_song_master.py`).
     - 테스트 `test_plan_leaves_held_auto_keys_pending`를 추가했다.
   - `Bad Apple!!`의 nomico판(MusicBrainz)과 上海アリス幻樂団판(UtaiteDB)은 같은 곡이라 `merge_keys`로 한 곡으로 합쳤다(nomico 먼저).
   - `ryo`(D096)는 1~3차 결정대로 supercell(8)이다. 그래서 `ODDS&ENDS`의 두 표기가 supercell 한 곡이 됐다.
   - `バレンタイン・キッス / 渡り廊下走り隊`는 "한 작품은 한 곡" 정책(2026-09-27)에 따라 国生さゆり 곡에 함께 크레디트됐다.
3. **새 아티스트 조사:** `seed_song_master.py --round 4 prepare --chunks 8`로 324그룹을 뽑았다.
   - 에이전트 8개가 조사했다. low 0, medium 약 30이다. 한국어 이름은 기존 팬 표기 관례를 따른 추정이 섞여 있다.
   - 기존 아티스트로 보낸 그룹은 10개다(松田聖子, 須田景凪, シェリル・ノーム, sasakure.UK, ランカ・リー, supercell 2, 水樹奈々, 黒うさP, ラクス・クライン, 坂本真綾).
4. **적용:** export → apply → `apply --apply`. import 14932.
   - 새 아티스트 313명, 새 곡 1,173곡(외부 ID 1,175), 기존 곡 10곡에 외부 ID, 키 1,221개 확정(기존 곡 연결 36)을 기록했다.
   - review 393개는 등록하지 않았다.
5. **연결:** `link_performances_from_match_keys.py --apply`로 22,960건(exact 20,843, split 2,101, prefix 16)을 171단위로 커밋했다.
   - split 표본 40건과 prefix 16건 전체를 확인했고 오연결은 0이었다.
   - 직후 links는 0이고 backfill은 키 959개를 갱신했다.
6. **새 곡 기준 추가 확정:** `confirm_match_keys_from_songs.py --round 5`
   - 표기 차이 키 279개(exact 237, split 42)를 모두 확인했다. 공백, 물결표, 로마자 명의(Ayumi Hamasaki), 등록된 별칭(電ポルP→koyori, 鄧麗君→テレサ・テン)이다.
   - import 15105로 가창 760건을 연결했다. 직후 links는 0이고 backfill은 `no_changes`였다.

## 6. 오리지널 퀴즈 곡의 곡 마스터 등록 (적용)

사용자 질문: 오리지널 곡의 정답(편집 포함)이 우타와꾸 퀴즈에도 쓰이는지.

- 우타와꾸 곡은 같은 곡(`recordings.song_id`)의 가장 작은 정답 음원 ID를 찾아 그 정답을 쓴다(`quiz_repository.recording_songs`).
- 정답 편집도 같은 규칙으로 고른 음원(`quiz_title_answers.answer_recording`)에 저장되므로 그대로 적용된다.
- 저장된 편집은 1건(음원 7171, 2026-12-02)이다. 그 곡은 세트리스트에서 불린 기록이 없다.

막힌 곳은 오리지널 퀴즈 855곡 중 391곡의 음원이 곡 마스터에 없던 것이다. 세트리스트에서 불려도 곡에 연결되지 않았다. 사용자 요청에 따라 391곡을 등록하고 연결했다.

1. **대상만 처리하도록 옵션 추가:** `scripts/link_recordings_to_songs.py export`에 `--recordings`(음원 ID 목록)를 추가해 대상만 계획하게 했다.
   - 목록의 음원 명의는 카탈로그 숨김 그룹(KMNZ, VESPERBELL, HONK THE HORN, NUROJUNK)이어도 새 곡을 만들 수 있게 했다. 메모리에서만 그렇게 보고 `artists`는 바꾸지 않는다.
   - 결정 파일 `migrations/catalog/recording-song-links-2.json`에 `only_recordings`로 대상을 남긴다.
2. **계획:** 기존 곡 연결 30(MusicBrainz work 28, 제목+명의 2), 새 곡 333, 검수 26이 나왔다.
   - 검수 26개 중 25개는 같은 제목의 다른 가수 곡(`糸`/中島みゆき, `光`/宇多田ヒカル 등)이었다. 1개(`秘密の言葉`/花譜×ズーカラデル)는 MusicBrainz가 커버로 표시했다.
   - 26개 모두 영상 제목이 해당 가수의 오리지널 MV라서 `new`로 정했다(`review-2.md`).
   - 새 곡 명의는 1차와 같이 MusicBrainz 작곡·작사가 중 우리 아티스트를 먼저 둔다(예: `ナイトループ` DECO*27, 大神ミオ).
3. **적용:** import 15248. 30곡 연결, 새 곡 359곡(음원 361, work 124)을 기록했다.
4. **세트리스트 연결:** `confirm_match_keys_from_songs.py --round 6`
   - 키 178개(exact 146, split 32)를 모두 확인했다(`未来証明 / 白玖ウタノ` 37회, `yayamugi`→稍麦, `RIM`→理芽 등).
   - import 15249로 가창 626건을 연결했다. 직후 links는 0이다.
5. **결과:**
   - 오리지널 퀴즈 음원 855개 중 854개가 곡에 연결됐다. 그중 우타와꾸에서 불린 곡은 384곡이고, 우타와꾸 퀴즈에 나오는 곡은 362곡이다(전: 211곡 중 208곡).
   - 나머지는 구간이 짧거나 1~2회만 불린 곡이다.
6. **`シュガーラッシュ`(음원 9142):** MusicBrainz work(DECO*27·TAKU INOUE)를 따라 5절에서 만든 miComet 곡 4218에 연결됐다.
   - 오리지널 탐색은 이 음원을 miComet 곡의 다른 가수 음원으로 본다. 그래서 오리지널 퀴즈 고유 제목이 849곡에서 848곡이 됐다.
   - 세트리스트 표기도 모두 `シュガーラッシュ / miComet`이라 연결은 유지했다.

## 7. 새 곡의 곡 기준 정답 자료 (자료)

- 5·6절 뒤 커버·우타와꾸에 들어왔지만 정답 자료가 없던 758곡을 `data/quiz/title-answers/song-batches/batch-04`~`11`로 뽑았다.
- 에이전트 8개가 `brief.md` 지침대로 `song-out/`에 작성했다. 모델 지식으로 쓴 검수 전 추정 자료다.
  - 독음이 갈리는 제목은 다른 읽기를 별칭으로 넣었다(`白銀` 시로가네/하쿠긴, `愛し` いとし/かなし, `最後の花弁` かべん/はなびら).
  - 뜻이 불분명한 조어·고유명사는 번역을 비우고 `note`를 남겼다(`ハオ`, `アンサイズニア`, `ルル` 등).
- `scripts/build_quiz_title_answers.py`로 `song_title_answers.json`을 993곡으로 다시 만들었다. `original_title_answers.json`은 바뀌지 않았다.
- 결과: 커버·우타와꾸 퀴즈에서 정답 자료가 없어 빠지는 곡이 0곡이 됐다.

## 결과 (읽기 전용 확인)

| 항목 | 작업 전 | 1~3절 후 | 5절 후 | 6절 후 | 7절 후 |
| --- | --- | --- | --- | --- | --- |
| 연결된 가창 | 164,740 / 342,457 | 183,876 / 342,457 | 207,656 / 342,542 | 208,292 | 208,292 |
| 곡 마스터 | 2,153곡 | 2,451곡 | 3,624곡 | 3,983곡 | 3,983곡 |
| 세트리스트에 연결된 고유 곡 | 1,464 | 1,792 | 2,968 | - | - |
| 같이 맞추기 우타와꾸 | 1,407 | 1,758 | 2,146 | 2,273 | 2,997 |
| 같이 맞추기 커버 | 767 | 926 | 1,007 | 1,013 | 1,222 |
| 같이 맞추기 오리지널 | 849 | 849 | 849 | 848 | 848 |

- 5절 뒤 정답 자료가 없어 빠지던 곡(우타와꾸 766곡, 커버 210곡)은 7절에서 채웠다.
- 보관·병합된 곡을 가리키는 가창은 0건이고, 명의 없는 곡도 0곡이다.
- 실행 중인 서버에는 퀴즈 목록 캐시(10분)가 만료되거나 재시작한 뒤 반영된다.

## 테스트

로컬 fixture 테스트이고 실 DB는 사용하지 않았다.

- 새 테스트: `tests/test_cover_song_match.py`(구분자 문자가 든 제목, 오매칭 방지), `tests/test_quiz_rooms.py`(곡 기준 정답, 녹음 정답 우선).
- 전체 `python -m pytest -q -p no:cacheprovider`: 749 passed, 280 skipped, 4 failed.
- 실패 4건(`test_holodex.py` 3, `test_song_catalogs.py` 1)은 변경을 stash한 상태에서도 똑같이 실패하는 기존 실패다. Holodex 주기 10분 설정 변경 뒤 테스트가 갱신되지 않은 것과 VocaDB 파서 테스트다.

## 남은 일

- review 393개(1~3차의 57개 포함), no_artist 895개, none 847개 검수와 10회 미만 pending 키 대조. 미연결 가창은 133,375건이다.
- 원문 키 backfill 정기 실행. 9월 이후 멈춰 있던 것이 이번 문제의 원인이었다.
- NFC가 아닌 곡 제목 6곡(`たぶん`, `阿吽のビーツ`, `みずいろの雨`, `エゴロック`, `強風オールバック`, `パメラ`)의 표기 정리. 매칭은 NFKC로 비교해 영향이 없다.
- 새 아티스트 한국어 이름과 곡 기준 정답 자료의 검수.
- 제목만 같은 연결은 하지 않는다. 예를 들어 `虹`은 원곡자가 6명 이상이고, `you`는 癒月과 倖田來未의 곡이 서로 다르다.
