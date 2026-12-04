# 우타와꾸 곡 카드 이미지 (2026-12-04)

spec 009 FR-010, T013. 계약은 [곡 탐색](../../song-exploration.md#우타와꾸-곡-카드-이미지-2026-12-04).

## 조사 (신규 DB, 읽기 전용)

- 이미지 컬럼은 `albums.cover_image_url`(Spotify, 앨범 1,511개 중 1,510개)과 녹음의 공식 MV(`recordings.official_video_id`)뿐이다. 곡·녹음 자체 이미지는 없다.
- 우타와꾸에서 곡 마스터와 연결된 곡 1,464개 중 MV나 앨범 커버가 있는 곡은 405개(MV 226개)다. 대부분 카탈로그 VTuber·Spotify를 수집한 아티스트(ヨルシカ, Aimer, milet 등)의 곡이고, 원곡 대부분과 곡 마스터와 연결되지 않은 원문 곡은 원곡 이미지가 없다.
- 처음에는 녹음 기준으로만 찾아 少女レイ에 KAF의 라이브 앨범 커버가 붙었다. 그래서 MV·앨범을 원곡 아티스트(`song_artists`)가 참여한 녹음·앨범으로 제한했다.

## 변경

- `song_explore.explore` 우타와꾸 분기에 `stream_video_id`(최근 부른 방송 영상)를 추가했다.
- `catalog_read.with_artwork`는 페이지 항목의 곡 마스터만 한 번에 조회해 `image_url`·`image_source`(`mv`·`album`·`stream`)를 채운다.
- 웹 `SongExplore.vue`: 우타와꾸 카드 썸네일 자리에 이미지를 보여 준다(클릭 동작 없음, `title`로 출처 표시). 정사각형 앨범 커버는 `object-fit: contain`으로 보여 준다.

## 검증

- fixture: `test_utawaku_artwork_prefers_mv_then_album_then_stream` 통과. `test_song_explore.py` 14 passed, 21 skipped(PostgreSQL fixture는 로컬 바이너리가 없어 미실행). `vue-tsc` 통과.
- 실데이터(로컬 API):
  - 부른 횟수 순 상위 48곡 중 앨범 커버 8곡, 나머지는 방송 썸네일이다.
  - 최근순 48곡 중 MV 1곡, 앨범 11곡이다.
  - 이미지 조회 추가 시간은 페이지당 약 0.09초다. 우타와꾸 목록 쿼리 자체는 원래 약 2초가 걸린다.
- 브라우저(로컬 API + Vite, 1500px): 카드에 이미지가 나오고 少女レイ는 방송 썸네일로 바뀌었다. 콘솔 오류는 없었다.

## 방송 썸네일 대체 제거 (같은 날)

- 처음 구현은 원곡 이미지가 없으면 최근 부른 방송 썸네일을 보여 줬다. 사용자 요청으로 이 대체를 없애고, 원곡 이미지가 없으면 기존 음표 배경을 보여 준다.
- `stream_video_id`와 `image_source='stream'`을 제거했다. 테스트는 `test_utawaku_artwork_prefers_mv_then_album_else_none`으로 바꿨다.
- 위 `## 변경`과 `## 검증`은 처음 구현 당시 기준이다.
