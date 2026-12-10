# 공식 X 공연 공지

소속사 공식 X가 알린 오프라인 공연을 판매 페이지가 열리기 전에 캘린더에 올린다. 2026-12-09 도입([024](../specs/024-x-concert-announcements/spec.md)). 이 문서는 코드 기준 동작이며, migration 011 적용과 운영 처리 결과는 아직 확인하지 않았다.

## 실행

| 방법 | 동작 |
| --- | --- |
| `python -m app.runtime` | `CONCERT_ANNOUNCEMENT_ENABLED=true`(코드 기본값)이면 시작 직후와 이후 `CONCERT_ANNOUNCEMENT_POLL_SECONDS`(기본 1800초)마다 실행 |
| `python -m app.agents.concert_announcement_monitor` | 한 번만 처리하고 집계를 출력. DB에 저장하고 모델을 호출하므로 실행 범위를 확인한다 |

`DATABASE_URL`, `OPENAI_API_KEY`, migration 011 중 하나라도 없으면 아무것도 하지 않는다. 011은 이를 허용하는 코드(`SUPPORTED_REVISIONS`)를 배포한 뒤 적용한다. X scheduler와 Discord 전송과는 별개 loop이며 X를 직접 조회하지 않는다.

## 대상과 처리 순서

- 대상: `CONCERT_ANNOUNCEMENT_X_HANDLES`(기본 `*` = X 수집 중인 모든 계정, 소속사·아티스트 본인 계정 포함. 쉼표로 계정을 지정하면 그 계정만) 계정이 이미 저장한 `source_items` 중 최근 `CONCERT_ANNOUNCEMENT_LOOKBACK_DAYS`(기본 120일) 원문. 계정이 X 수집 대상(`collection_enabled`)이어야 원문이 쌓인다.
- 원문당 `concert_announcement_extractions` 1행으로 중복 처리를 막는다(선점 10분, 만료 시 재처리). 새 원문과 재시도 모두 **최신 원문부터** 처리해 다가오는 공연이 먼저 올라온다(2026-12-10).
- 규칙 필터: 장소·공연 단서(会場·開場·開演·📍 등)와 날짜가 모두 있어야 하고, 사후 통판·물판만 알리는 글은 제외한다(`skipped_rule`).
- 공식 링크: X provider가 원문과 함께 준 확장 주소(`source_item_links`)만 쓴다. `t.co`는 robots.txt가 막으므로 열지 않는다. 허용 도메인(rkmusic.jp, kamitsubaki.jp, riot-music.com, zan-live.com, zaiko.io, eplus.jp, t.pia.jp, l-tike.com, livepocket.jp)의 https 페이지만 robots.txt를 지켜 원문당 최대 2쪽 읽고, 가격·일정·접수 줄 주변만 3,500자 이내로 발췌한다.
- 모델: `OPENAI_MODEL`로 1회 호출, 엄격한 JSON schema. 분류는 notice·release·live_event·ticket·merch·irrelevant이며 live_event·ticket만 저장 후보다(`not_concert`).
- 검증: 공연 날짜가 원문·읽은 공식 페이지에 적혀 있어야 함(`1/24`, `2027.01.24`, `3月6日`, `12.11-13` 범위 포함. 프롬프트의 공지일 줄은 근거가 아님), 날짜·시각·URL 형식, 공지일 기준 60일 전~3년 후, 온라인 전용 제외, 원문 링크에 없는 URL 제거. 남는 일정이 없으면 `no_event`, 카탈로그 아티스트와 맞는 출연자가 없으면 `no_artist`.
- 실패는 `retry`로 30분부터 간격을 두 배로 늘려 최대 4회 시도하고 `failed`로 끝낸다.

## 저장과 병합

- 일정은 날짜 기준이다. 낮·밤 공연의 시작 시각이 모두 있으면 공연마다 하나(`제목 [昼公演]`), 아니면 날짜만 있는 하나를 만든다.
- 같은 날짜·같은 출연 아티스트의 일정이 있으면 새로 만들지 않는다(시작 시각이 서로 다르면 별개).
  - X 공지로 만든 일정(collector `x-announcement`): 반영된 공지보다 새롭거나 같은 시각의 공지면 제목·장소·시각·가격·접수 기간을 갱신하고, 더 오래된 공지면 빈 칸만 채운다.
  - 공식 사이트 일정(collector `public-live-sites`): 빈 장소·도시와 새 티켓 행만 보완한다.
  - 그 밖의 일정: 바꾸지 않는다.
- 근거 문서는 `source_documents(source_kind='announcement')`에 원문 그대로 남긴다.
- 가격은 `concert_ticket_windows.price_text`, 접수 기간은 같은 표의 `opens_at`/`closes_at`이다. 같은 접수 단계를 공지마다 다르게 쓴 이름(`先行(抽選)申し込み`·`先行(抽選)申し込み受付`)은 공백·괄호·`受付`/`申し込み` 같은 꼬리를 뗀 키로 한 행에 합친다. 접수 기간 없이 가격만 있으면 `공연 정보` 행 하나를 둔다.
- 공식 사이트 수집기([공개 라이브 일정](live-site-monitor.md))는 같은 날짜·출연자의 X 공지 일정이 있으면 새 일정 대신 티켓 페이지 링크를 붙인다.

## 표시

조회 API는 `source_kind='announcement'`와 상세의 `ticket_windows`를 준다([조회 API](read-api.md)). 웹 공연 상세는 `공식 X 공지 기반` 배지, 접수 기간, 공지 원문 링크, 구매 전 공식 안내 확인 문구를 보여 준다. 구매·응모는 자동화하지 않는다.

## 제한

- 2026-12-09 기준 RIOT MUSIC 소속사 공식 X 계정은 등록돼 있지 않다.
- 배포 전에 저장된 원문은 확장 링크가 없어 본문 정보만 쓴다. 본문에 가격이 없으면 가격은 비고, 판매 페이지 수집이나 이후 공지로 채워진다.
- 같은 날 같은 출연자의 서로 다른 공연이 시각 없이 공지되면 하나로 합쳐질 수 있다.
- 모델 출력은 자동 정리 결과다. 검토 화면은 없다.

## 테스트

`tests/test_concert_announcements.py`: 실제 공지 형식의 단위 테스트와 PostgreSQL fixture 흐름 테스트. 실제 X·모델·사이트를 호출하지 않는다.
