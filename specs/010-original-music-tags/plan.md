# 구현 계획 — 오리지널 음원의 근거 기반 장르·분위기 필터

정리일 2026-11-18 · [요구사항](spec.md) · 기존 구현 구조와 후속 검증 이관

## 개요

기존 계약·실행 경로를 보존하고 FR-001~003과 SC-001~003을 검증 근거에 연결한다.

## 기술 구성

백엔드는 Python·FastAPI·Pydantic·SQLAlchemy·PostgreSQL, 관련 조회 웹은 Vue 3·TypeScript·Vite를 사용한다. 검증은 pytest·Vitest·Playwright를 사용한다. 실제 버전과 실행 환경은 검증 시 기록한다.

## 프로젝트 원칙 준수 점검

AGENTS.md와 [프로젝트 원칙](../../.specify/memory/constitution.md)을 따른다. 신규 DB 단일 설정·기존 DB 읽기 전용·출처와 수동 교정 보존·조회 중 수집 금지·외부 동작 범위를 점검한다. 원본의 legacy 경로는 현재 정상 실행 경로와 대조한다.

## 문서와 코드 구조

이 디렉터리의 spec.md·plan.md·tasks.md에서 요구사항·설계·작업을 연결한다. 상세 계약과 날짜별 원본은 docs에서 관리한다.

- `app/services/music_tags.py`
- `app/schemas/music_tags.py`
- `app/repositories/song_explore.py`
- `scripts/collect_original_music_tags.py`
- `scripts/original_audio/`의 Docker 환경과 오프라인 분석 명령
- `app/resources/classification/original_music_tags.json`
- `web/src/components/SongExplore.vue`

## 조사와 설계

Pydantic으로 검수 파일을 검증하고 변경 시각별 캐시를 사용한다. jsonb_to_recordset으로 오리지널 집계에 연결하며 /api/explore/music-tags와 곡 응답에 선택지·태그·출처를 제공한다. 배포에 app/resources/classification을 포함한다. --review 제안은 공개 검수 목록 반영 전에 검토한다.

FR-005·FR-006은 별도 오프라인 명령에서 처리한다. Essentia의 Discogs-EffNet 임베딩과 Discogs400 장르 모델로 오디오를 분석한다. SQLite에 모델과 영상 ID별 성공 결과를 보존하고 실행별 JSON에 후보와 통계를 기록한다. SC-005는 합성 오디오의 정상·손상·누락·재실행 사례와 승인된 실음원 30개 배치를 각각 확인한다. [오디오 분석 계약](../../docs/original-music-tags.md#오디오-장르-후보-배치)

FR-007은 `analyze_full.py`에서 URL의 영상 ID를 정규화하거나 통합 카탈로그의 읽기 전용 내보내기를 읽는다. `yt-dlp` 수집 뒤 작은 묶음씩 Docker 오프라인 분석을 사용하고 SC-006 검증에 필요한 곡별 JSON과 전체 진행 상태를 갱신한다.

원본 계약과 근거는 다음 문서를 따른다.

- [original-music-tags](../../docs/original-music-tags.md)

## 검증과 운영 적용

- FR-004 · 기존 `genres`에 두 값을 추가한다. 공식 영상 ID로 시범 곡을 연결하고 근거에 `basis=audio_analysis`를 둔다. SC-004는 필터 API fixture와 실제 카탈로그 읽기 전용 조회로 검증한다.

- `tests/test_song_explore.py`

US1의 FR-001·FR-002·FR-003은 각각 SC-001·SC-002·SC-003과 대조한다. 기존 테스트의 실제 적용 범위를 확인한 뒤 관련 fixture를 실행한다. PostgreSQL 의존 건너뜀·mock provider·실데이터 읽기·실제 수집·배포 확인은 날짜와 환경을 구분해 기록한다. 이번 정리는 문서·참조 경로·식별자 검증에 한정한다.

## 복잡성 검토

기존 코드 경로와 계약을 이관했다. 향후 schema·인터페이스 변경 시 변경 근거와 마이그레이션·복구 계획을 기록한다.
