# 龍ヶ崎リン 추가 오리지널 음원 분석

2026-12-08 KST. [공식 영상 추가 기록](../data/youtube-original-ryugasaki-rene-2026-12-08.md)의 13개 영상 URL을 `C:\git\essentia\analyze_song.py`로 분석했다. Discogs400 스타일과 MTG-Jamendo 분위기 모델을 사용했다. 곡별 후보와 점수는 `db-migration/reports/original-audio-2026-12-08-ryugasaki-rene/`에 저장했다. 영상 13개에서 결과를 받았으며 전부 기준을 넘는 스타일이 하나 이상 있었다.

〈Moonshine〉에 하우스·UK 개러지, 〈Roots〉에 팝 랩·트랩, 〈VIRTUAL ANTHEM〉에 클라우드 랩·트랩, 〈tremolo〉에 신스팝·다운템포 등을 반영했다. 분위기 추정 기준을 충족한 〈tremolo〉와 〈do it〉에 ‘밝은’을 연결했다. 〈Twilight Stream〉의 R&B, 〈ギヴミー〉의 ‘어두운’, 〈do it〉의 시티팝은 검수 출처와 함께 유지했다.

```powershell
$results = 'db-migration/reports/original-audio-2026-12-08-ryugasaki-rene'
$catalog = 'app/resources/classification/original_recommend_tags.json'
.venv/Scripts/python.exe scripts/original_audio/export_recommend.py --url-results $results --base $catalog --include-new
```

기존 1,930항목은 동일하고 13개를 추가해 총 1,943항목이다. 같은 명령을 다시 실행했을 때 변경은 0개였다. 로컬 웹 프록시를 통해 아티스트별 오리지널 13개에 태그가 반환되는 것과 곡 탐색 및 오리지널 추천의 UK 개러지 필터에서 〈Moonshine〉을 확인했다. 추천·음악 태그·곡 탐색 테스트 40개가 통과했고 PostgreSQL fixture 23개는 건너뛰었다.
