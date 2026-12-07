# 우타모와 오리지널 음원 분류 작업일지

2026-12-07 · 다른 PC에서 오리지널 음원 분석과 우타와꾸 미분류 곡의 기존 LLM 태깅을 이어가기 위한 기록이다. 코드·설치 스크립트·LLM 입력 배치는 `essentia-handoff-2026-12-07.zip`에 넣었다.

## 현재까지 한 작업

- 공식 YouTube 영상의 오디오를 내려받아 Essentia로 장르·분위기·악기·템포·조성을 분석했다. 추가 감정 모델과 20초 구간별 분석을 시범 곡에 적용했다.
- `신스팝`과 `댄스팝`을 오리지널 탐색과 우타와꾸 추천에 추가했다. 〈ゆーえふおー〉는 신스팝, 〈羽化〉는 댄스팝으로 연결했다. 두 필터가 실제 카탈로그에서 각각 한 곡씩 반환하는 것을 읽기 전용으로 확인했다. [시범 적용 기록](original-pop-styles-2026-12-07.md)
- 자동으로 처리할 범위는 음원 분석과 태그 후보 생성이다. 모델 입력은 오디오이며 곡 소개·가사·크레딧으로 분류를 보정하지 않는다. 공식 영상 ID와 카탈로그 식별자는 곡 연결에 사용한다. 모델이 `K-pop` 같은 시장 라벨을 반환하면 원본 점수에 남기고 공개 태그는 편곡·사운드 기준으로 검토한다.
- 전곡용 카탈로그 내보내기, 자동 공개 기준 검증, 검수 후보 병합이 남아 있다. 이전 코드 변경은 로컬 작업 트리에 있다. [태그 계약](../../original-music-tags.md) · [추천 기준](../../../specs/019-utawaku-recommend/tagging-guide.md)

2026-12-07 읽기 전용 집계에는 전체 **2,978곡**, 공개일이 확인된 YouTube 연결 **1,930곡**, 그중 공식 채널 MV **857곡**이 있었다. 나머지 **1,048곡**은 이 처리 대상에 들지 않았다. 곡당 약 25~45초라는 시범 실행 기준으로 1,930곡의 직렬 분석은 약 **13~24시간**이다. 먼저 30곡에서 실제 처리 시간과 실패율을 재면 전체 소요 시간을 다시 산정할 수 있다.

## 다른 PC에서 설치하고 한 곡 확인하기

Windows x86-64의 WSL Ubuntu 24.04 기준이다. Ubuntu가 준비되어 있으면 첫 설치 명령은 건너뛴다. 처음 설치할 때는 관리자 PowerShell을 사용하고, Ubuntu 첫 실행에서 Linux 계정을 만든다. [Microsoft WSL 설치 안내](https://learn.microsoft.com/windows/wsl/install)

```powershell
wsl.exe --install -d Ubuntu-24.04
wsl.exe --list --verbose
```

ZIP을 새 PC의 다운로드 폴더에 옮긴 다음 일반 PowerShell에서 압축을 풀고 설치한다. 기존 설치가 있으면 별도 폴더에 풀고 아래 명령의 경로도 맞춘다. 설치 스크립트는 Python 3.11 가상환경, Deno, FFmpeg가 포함된 패키지, 모델을 준비한다. [Essentia Python 배포 파일](https://pypi.org/project/essentia-tensorflow/2.1b6.dev1389/)

```powershell
$bundle = Join-Path $env:USERPROFILE 'Downloads\essentia-handoff-2026-12-07.zip'
Expand-Archive -LiteralPath $bundle -DestinationPath 'C:\git\essentia'
wsl.exe -d Ubuntu-24.04 --exec bash /mnt/c/git/essentia/setup.sh
```

샘플 URL로 장르·악기·분위기와 구간 분석까지 확인한다.

```powershell
wsl.exe -d Ubuntu-24.04 --cd /mnt/c/git/essentia --exec .venv/bin/python analyze_full.py 'https://www.youtube.com/watch?v=NPdgPZ0u3zQ'
```

자기 곡은 URL만 바꾸면 된다. 상세 결과는 `C:\git\essentia\results-full\<youtube_id>.json`에 저장된다. 이전 방식처럼 장르·분위기 상위 5개와 BPM·조성만 필요하면 아래 명령을 실행한다. 기본 결과는 `results\<youtube_id>.json`에 저장된다.

```powershell
wsl.exe -d Ubuntu-24.04 --exec bash /mnt/c/git/essentia/analyze.sh 'https://www.youtube.com/watch?v=NPdgPZ0u3zQ'
```

## 여러 곡 실행하기

`C:\git\essentia\pilot-urls.txt`에 YouTube URL을 한 줄에 하나씩 넣는다. 자동 전체 목록은 우타모와 카탈로그에서 읽기 전용으로 내보내며, 영상 ID로 중복을 제거한다. DB 접속은 목록을 내보내는 PC에서만 필요하다. 분석 PC에는 URL 목록을 옮기면 된다.

아래는 **WSL Ubuntu 터미널**에서 실행한다.

```bash
cd /mnt/c/git/essentia
while IFS= read -r url || [[ -n "$url" ]]; do
  url=${url%$'\r'}
  [[ -z "$url" ]] && continue
  if ! .venv/bin/python analyze_full.py "$url" --skip-existing; then
    printf '%s\n' "$url" >> failed-urls.txt
  fi
done < pilot-urls.txt
```

중간에 멈췄다면 같은 명령을 다시 실행한다. 영상 ID와 분석 버전이 맞는 완료 JSON은 재사용한다. 여러 PC에서 돌릴 때는 URL 파일을 서로 겹치지 않게 나누고, 완료 후 `results-full/`을 영상 ID 기준으로 합친다. 실패 URL은 `failed-urls.txt`에 남으므로 원인을 확인한 뒤 다시 시도할 수 있다.

## 우타모와 코드 변경 옮기기

시범 구현과 LLM 배치 옵션이 새 PC의 저장소에 이미 있으면 패치 적용은 건너뛴다. ZIP의 `utamowa-local-changes.patch`는 기존 추적 파일에 대한 로컬 변경이다. 새 PC에서는 `utamowa-base-commit.txt`와 같은 기준 커밋의 별도 작업 브랜치에서 적용한다. 기록 파일 두 개는 해당 위치에 복사한다.

```powershell
Set-Location 'C:\git\schedule_music'
git rev-parse HEAD
Get-Content 'C:\git\essentia\utamowa-base-commit.txt'
git apply --check 'C:\git\essentia\utamowa-local-changes.patch'
if ($LASTEXITCODE -ne 0) { throw '기준 커밋이나 대상 파일 차이를 확인하세요.' }
git apply 'C:\git\essentia\utamowa-local-changes.patch'
if ($LASTEXITCODE -ne 0) { throw '패치 적용 결과를 확인하세요.' }
Copy-Item -LiteralPath 'C:\git\essentia\original-pop-styles-2026-12-07.md','C:\git\essentia\original-audio-handoff-2026-12-07.md' -Destination 'docs\records\backend'
```

이전 ZIP의 오디오 시범 패치를 이미 적용했다면, 같은 패치에서 아래 세 파일만 선택해서 새 LLM 배치 옵션을 가져온다. 위의 기록 파일 복사 명령도 실행한다.

```powershell
$llmPatch = 'C:\git\essentia\utamowa-local-changes.patch'
$llmFiles = @('--include=app/repositories/song_explore.py','--include=scripts/export_utawaku_tag_batches.py','--include=scripts/merge_utawaku_tag_batches.py')
git apply --check @llmFiles $llmPatch
if ($LASTEXITCODE -ne 0) { throw 'LLM 배치 옵션의 적용 상태를 확인하세요.' }
git apply @llmFiles $llmPatch
```

## 새 PC에서 Codex에 붙여넣을 요청

```text
우타모와 오리지널 음원 분류를 이어서 진행해줘.
docs/records/backend/original-audio-handoff-2026-12-07.md와
original-pop-styles-2026-12-07.md를 읽고, C:\git\essentia의
analyze_full.py로 공개 샘플 한 곡을 검증해줘.

현재 오리지널 조회에 연결된 YouTube 영상 ID를 통합 카탈로그에서
읽기 전용으로 내보내고 ID 중복을 제거해줘. 우선 30곡을 오디오만으로
분석해서 신스팝·댄스팝·전자음·에너지·감정 후보와 근거를 제시해줘.
가사·크레딧·곡 소개는 쓰지 말고, 모델이 낸 시장 라벨은 원본 점수에 남겨줘.
애매한 태그는 보류하고 공개 태그 파일에 자동으로 병합하지 마.

영상 ID별 JSON을 저장하고 재실행 때 완료곡은 건너뛰도록 해줘.
성공·실패 수, 곡당 처리 시간, 보류 사례와 그 속도로 계산한
전체 예상 시간을 알려줘. DB에는 쓰지 마.
```

30곡 결과를 확인한 뒤 전체 분석까지 이어가려면 `검증한 실행 방식으로 전체 YouTube 연결 곡을 분석해줘. 완료곡은 건너뛰고, 실패 재시도와 태그 후보 목록을 정리해줘.`라고 요청하면 된다.

## 우타와꾸 미분류 곡을 기존 LLM 방식으로 태깅하기

이 작업의 입력은 `song_id`, 원제, 원곡 가수다. 기존 태깅 지침대로 곡에 대한 LLM의 지식을 사용하고, 모르는 곡이나 확신이 약한 분류는 빈 배열로 둔다. 분석용 WSL 설치나 YouTube URL은 필요 없다. [기존 태깅 지침](../../../specs/019-utawaku-recommend/tagging-guide.md)

2026-12-07 기준으로 오리지널 탐색에 등록된 곡과 이미 추천 태그가 있는 곡을 제외했다. 태그가 비어 있는 **1,467곡**을 가창 수 순으로 내보내 200곡씩 7개, 67곡짜리 1개로 나눴다. ZIP의 `llm-batches/`에 바로 사용할 입력이 있고, 해당 목록을 사용할 PC에는 DB 접속 설정이 필요 없다. 결과는 배치당 `batch_NN.result.jsonl`로 입력 파일 옆에 만든다.

### 입력 배치 준비

ZIP을 앞의 예시 경로 `C:\git\essentia`에 푼 경우, 우타모와 저장소에서 다음과 같이 준비한다.

```powershell
Set-Location 'C:\git\schedule_music'
$batchDir = 'outputs\utawaku-llm-tagging-2026-12-07'
New-Item -ItemType Directory -Force -Path $batchDir | Out-Null
Copy-Item -Path 'C:\git\essentia\llm-batches\batch_*.jsonl' -Destination $batchDir
```

더 최근의 목록이 필요하면 통합 카탈로그에 접속할 수 있는 PC에서 아래 명령을 사용한다. `--include-empty`는 기존 목록에 있으나 태그가 빈 곡도 포함한다. 이전 결과와 섞이지 않도록 새 출력 폴더를 사용한다.

```powershell
.\.venv\Scripts\python.exe scripts/export_utawaku_tag_batches.py --out outputs/utawaku-llm-tagging-new --size 200 --include-empty --exclude-originals
```

### Codex에 붙여넣을 요청

```text
오리지널 탐색에 등록된 곡을 제외한 우타와꾸 미분류 곡을 기존 LLM 방식으로 태깅해줘.
specs/019-utawaku-recommend/tagging-guide.md를 읽고 outputs/utawaku-llm-tagging-2026-12-07의 batch_00.jsonl부터 batch_07.jsonl까지 처리해줘.
입력의 곡명과 원곡 가수만 사용해. 웹 검색·음원 다운로드·Essentia 분석은 하지 말고, 모르는 곡이나 확신이 약한 그룹은 빈 배열로 남겨줘.
입력의 song_id와 순서를 유지하고, 배치마다 같은 폴더에 batch_NN.result.jsonl을 작성해줘.
완료한 배치는 건너뛰고, 결과를 --fill-empty --dry-run으로 검증한 뒤 분류된 곡 수와 여전히 빈 곡 수를 알려줘. 공개 태그 파일에 병합하거나 DB에 쓰지 마.
```

### 검증과 병합

결과 JSONL을 한 PC에 모은 뒤 검증한다. 출력에서 입력과 결과의 ID·순서, 각 태그 그룹, 병합할 곡 수를 확인한다. 검토를 마쳤을 때 두 번째 명령으로 반영한다. `--fill-empty`는 새 곡과 태그가 비어 있던 곡을 반영하면서 이미 있는 태그를 보존한다.

```powershell
.\.venv\Scripts\python.exe scripts/merge_utawaku_tag_batches.py outputs/utawaku-llm-tagging-2026-12-07 --fill-empty --dry-run
.\.venv\Scripts\python.exe scripts/merge_utawaku_tag_batches.py outputs/utawaku-llm-tagging-2026-12-07 --fill-empty
```

## 검증 기록

2026-12-07 현재 PC의 Ubuntu 24.04에서 기존 Python 가상환경과 기본 모델을 재사용해 설치 경로를 확인했다. 추가 모델을 내려받은 뒤 공개 샘플의 상세 JSON을 생성했고, `--skip-existing`으로 완료 파일을 재사용했다. 새 PC의 첫 설치는 위 샘플 명령으로 확인한다.

같은 날 통합 카탈로그를 읽기 전용으로 조회해 LLM 입력 1,467곡을 8개 파일로 내보냈다. ZIP의 LLM 배치는 입력만 담고 있다. Python 검증은 16개 통과했고 로컬 PostgreSQL fixture 1개를 건너뛰었다. 임시 결과로 `--fill-empty`가 기존 태그를 보존하는 것과 `--dry-run`이 파일에 쓰지 않는 것을 확인했다.
