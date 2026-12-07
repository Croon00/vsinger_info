# 같은 곡 커버 월드컵 설계

- 서비스: `app/services/worldcup_cover_song.py`. 커버 탐색 결과와 제목 매칭 결과를 곡별로 묶고(`group_covers`) 곡 목록과 곡별 대진을 프로세스 메모리에 10분 캐시한다. 곡 정보는 `app/repositories/quiz.py`의 `songs`를 재사용한다.
- SQL: `app/repositories/worldcup_cover_song.py`의 `singer_profiles`(크레딧 이름 → 한국어 이름·프로필 이미지·소속사, 카탈로그 표시 아티스트 우선). 프로필 이미지는 혼자 부른 커버에만 붙인다.
- API: `GET /api/worldcup/cover-songs`, `GET /api/worldcup/cover-songs/{song_id}`(읽기 전용). 계약은 [월드컵 문서](../../docs/worldcup.md).
- 웹: `WorldcupKind`에 `cover_song`, `isOneSongKind`, `toCoverSongCandidates`를 추가했다. `WorldcupPage.vue`는 커버일 때 `방식` 토글을 보여 주고, 우타와꾸의 곡 선택·규모·참가자 뽑기 화면을 두 종류가 함께 쓴다.
- 저장·마이그레이션 없음. 제출 API의 `song_kind`·`scope_kind`는 바꾸지 않았다.
