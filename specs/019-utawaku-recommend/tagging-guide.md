# 우타와꾸 곡 태깅 지침

Claude·Codex 등 어떤 에이전트가 태깅하든 이 지침 하나를 기준으로 한다. 결과는 `scripts/merge_utawaku_tag_batches.py`가 검증해 `app/resources/classification/utawaku_song_tags.json`에 합친다.

## 작업 방법

1. 입력: `outputs/utawaku-tagging/batch_NN.jsonl` (Git 제외 폴더). 한 줄에 `{"song_id","title","artist"}`. `artist`는 원곡 가수다.
2. 출력: 같은 폴더의 `batch_NN.result.jsonl`. 입력과 **같은 순서로 한 줄씩**, 줄 수와 `song_id`가 정확히 같아야 한다.
3. 판단 근거는 원곡(오리지널 음원)에 대한 모델의 지식이다. 웹 검색·음원 다운로드는 하지 않는다. 다른 파일·DB·코드는 수정하지 않는다.
4. 모르는 곡은 추측하지 않고 해당 그룹을 빈 배열로 둔다. 많이 붙이기보다 정확하게 붙인다.

출력 한 줄 예시:

```json
{"song_id": 13, "genre": ["vocaloid"], "sound": ["electronic"], "style": [], "energy": ["upbeat"], "emotion": ["melancholic", "dark"], "vocal": ["fast_lyrics"]}
```

여섯 키(`genre`, `sound`, `style`, `energy`, `emotion`, `vocal`)를 모두 쓰고, 아래 값 외에는 쓰지 않는다.

## 태그

### genre (장르) — 알면 1~2개

| 값 | 기준 |
| --- | --- |
| `anime` | 애니메이션·애니 영화·게임·특촬 주제가, 삽입곡, 캐릭터송. 지브리 포함. 일본 애니가 아닌 디즈니 일본어판은 제외 |
| `jpop` | 일반 J-POP/J-ROCK 아티스트의 발표곡(밴드·아이돌·싱어송라이터). `anime`와 함께 붙을 수 있다(예: Aimer 残響散歌). 엔카는 제외 |
| `vocaloid` | 보카로P가 VOCALOID/UTAU 등 합성음성으로 발표한 곡(みきとP 少女レイ, DECO*27). ヨルシカ·YOASOBI·ずとまよ처럼 사람 보컬이면 `jpop` |
| `western` | 해외(영미권 등) 팝·록·R&B 등 일본·한국 이외의 곡 (예: Billie Eilish, Ariana Grande) |
| `other` | 위 어디에도 속하지 않는 곡: K-POP, 엔카, 동요, 민요 등 (2026-11-30 기준 수가 적어 하나로 묶음) |

### sound (사운드) — 1~2개, 편곡의 중심 악기

| 값 | 기준 |
| --- | --- |
| `band` | 기타·베이스·드럼 밴드 편곡이 중심 |
| `piano` | 피아노가 편곡을 이끈다(피아노 발라드 등) |
| `acoustic` | 어쿠스틱 기타·언플러그드 느낌이 중심 |
| `orchestral` | 오케스트라·현악이 두드러진다 |
| `electronic` | 신시사이저·프로그래밍 비트·EDM·일렉트로팝이 중심 |

### style (스타일) — 분명할 때만 0~2개

| 값 | 기준 |
| --- | --- |
| `rock` | 록(J-ROCK, 애니 록, 얼터너티브). 메탈·하드 록도 여기에 포함 |
| `ballad` | 느리거나 천천히 고조되는, 멜로디와 감정 표현 중심의 곡(J-POP·애니 발라드, 피아노·현악 발라드). 록 발라드는 `rock`과 함께 붙인다 |
| `funk` | 재즈·시티팝·펑크·디스코 그루브(재즈풍 포함) |
| `synth-pop` | 신시사이저의 멜로디나 화성이 곡 전반의 팝 편곡을 이끈다 |
| `dance-pop` | 춤추기 쉬운 일정한 비트와 팝 구성이 함께 두드러진다 |

일반 미디엄·업템포 팝은 빈 배열이다. 2026-11-30 메탈(2곡)은 `rock`, 재즈(10곡)는 `funk`(재즈·시티팝)로 합쳤다.

### energy (에너지) — 0~2개, 원곡의 빠르기·강도

| 값 | 기준 |
| --- | --- |
| `calm` | 느리고 조용한, 발라드풍 (잔잔한) |
| `upbeat` | 빠르고 신나는, 춤출 수 있는 (신나는) |
| `powerful` | 강하고 밀어붙이는 보컬·밴드 (힘찬) |
| `grand` | 스케일이 크고 장엄한 (웅장한) |

`calm`은 `upbeat`·`powerful`과 함께 쓰지 않는다. 특징 없는 미디엄 템포는 빈 배열이어도 된다.

### emotion (감정) — 1~2개, 멜로디와 가사의 주된 정서

| 값 | 기준 |
| --- | --- |
| `bright` | 밝은, 행복한, 긍정적인 |
| `warm` | 따뜻한, 다정한, 사랑·그리움의 온기 |
| `healing` | 치유되는, 위로하는, 잔잔한 희망 |
| `melancholic` | 애절한, 슬픈, 이별·그리움, 씁쓸한 |
| `dreamy` | 몽환적인, 떠다니는, 초현실적 |
| `dark` | 어두운, 섬뜩한, 긴장된, 공격적·절망적 |

에너지와 감정은 독립이다. 빠르지만 슬픈 곡이 많다(예: 少女レイ는 `upbeat` + `melancholic`/`dark`). `bright`는 `dark`·`melancholic`과 거의 같이 쓰지 않는다.

### vocal (가창) — 곡의 대표 특징일 때만 0~2개

| 값 | 기준 |
| --- | --- |
| `high_notes` | 상당한 고음역을 요구 (예: 紅蓮華, 残響散歌 후렴) |
| `fast_lyrics` | 빠르고 촘촘한 가사(早口)가 곡의 특징 (예: ロウワー, 命に嫌われている。) |
| `rap` | 랩 파트가 있다 |
| `duet` | 원곡이 두 명 이상의 가수가 주고받는 듀엣 (예: May'n·中島愛 ライオン). 그룹 곡은 멤버가 파트를 나눠 주고받는 것이 곡의 특징일 때만 |

## 끝낸 뒤

- 줄 수·`song_id` 순서가 입력과 같은지 확인한다.
- 모르는 곡(모든 배열이 빈 곡)과 확신이 낮은 태그를 곡 ID와 함께 따로 보고한다.
- 병합 검증: `.venv\Scripts\python.exe scripts/merge_utawaku_tag_batches.py outputs/utawaku-tagging --dry-run`
