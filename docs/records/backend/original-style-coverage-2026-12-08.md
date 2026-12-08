# 오리지널 스타일 보완과 龍ヶ崎リン 영상 누락 조사

2026-12-08 KST. 공개 YouTube 영상이 연결된 오리지널 음원 1,930개의 기존 Discogs400 후보를 URL 결과와 완료된 배치 보고서에서 대조했다. R&B·소울·힙합·포크·라틴·클래식·사운드트랙 매핑과 기준 점수를 추가했다. 추정 태그 카탈로그의 142개 항목이 갱신됐고, 완전히 비어 있던 38개 중 음악 19개를 보완했다. 나머지 19개는 제목과 모델 후보로 확인한 라이브 MC 구간이다. 세부 스타일을 가진 항목은 1,529개다. 같은 명령의 두 번째 실행에서 변경은 0개였다. 영상 미연결 공개 조회 항목은 1,048개였다.

```powershell
$report = 'db-migration/reports/original-audio-2026-12-07'
$tags = 'app/resources/classification/original_recommend_tags.json'
.venv/Scripts/python.exe scripts/original_audio/export_recommend.py --url-results "$report/url-results" --fallback-report "$report/results/full-review.json" --base $tags --output $tags
```

## 龍ヶ崎リン

통합 DB 읽기 전용 확인에서 공식 채널 소유 관계와 활성 수집 설정을 확인했다. 등록된 오리지널 음원 버전은 30개이고 영상이 연결된 항목은 3개였다. 공식 채널의 〈Twilight Stream〉, 〈ギヴミー〉, 〈Moonshine〉, 〈飾り窓〉, 〈tremolo〉 MV는 모두 `videos`와 해당 채널의 영상 수집 작업에 없었다. 공식 채널의 정기 수집 기준일은 2026-10-05 KST이며, 일반 폴링은 그보다 오래된 게시물을 수집 작업에 넣지 않는다. 별도 과거 수집에서 이 영상들이 누락돼 있다. 음원 목록의 《Stairs》 항목은 유통사가 표기한 `Stairs Mastering` 버전이다. [공식 채널](https://www.youtube.com/channel/UC2hc-00y-MSR6eYA4eQ4tjQ) · [유통사 트랙 목록](https://linkco.re/0UDVVU09?lang=ja)

아티스트별 조회와 곡명 전체 조회에서 〈Don't Make It Harder〉의 컨템퍼러리 R&B, R&B·스윙, 팝 랩 태그가 동일하게 반환됐고, 오리지널 추천의 팝 랩 필터에서도 이 곡을 확인했다. 영상 미연결 〈Twilight Stream〉, 〈ギヴミー〉, 〈do it〉의 마스터링 버전에는 곡별 발매 설명으로 확인한 R&B, 어두운, 시티팝 태그를 각각 연결했다. 시티팝 장르 필터에서 〈do it〉을 확인했고 아티스트 목록의 태그가 있는 항목은 6개였다. [Twilight Stream 발매 자료](https://www.tunecore.co.jp/the-magazine/newreleases/274162) · [ギヴミー 발매 자료](https://magazine.tunecore.co.jp/news/301171/) · [do it 발매 자료](https://magazine.tunecore.co.jp/news/391966/)

## 검증

추천·음악 태그·곡 탐색·퀴즈 Python fixture 55개 통과, 로컬 PostgreSQL fixture 23개 건너뜀. 웹 TypeScript와 Vite 프로덕션 빌드 통과. 로컬 개발 API를 재시작한 뒤 웹 프록시에서 새 스타일 태그와 시티팝·팝 랩 필터를 확인했다. 통합 카탈로그 검증은 읽기 전용으로 진행했다. 과거 영상 연결은 조사 범위였으며 영상 수집·DB 변경·배포는 실행하지 않았다.
