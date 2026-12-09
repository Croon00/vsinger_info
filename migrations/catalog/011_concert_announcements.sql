-- Processing state for concert announcements read from stored X posts (spec 024).
-- One row per source_items row of a target account: the rule filter, the LLM extraction
-- and the concerts it saved or updated. The post itself stays unchanged in source_items.
-- source_item_links keeps the expanded links the X provider returns with each post, because
-- t.co short links must not be resolved by crawling (its robots.txt disallows other agents).
SET LOCAL search_path = public, pg_catalog;

CREATE TABLE public.source_item_links (
  source_item_id BIGINT NOT NULL REFERENCES public.source_items(id) ON DELETE RESTRICT,
  position INTEGER NOT NULL CHECK (position >= 0),
  short_url TEXT CHECK (short_url IS NULL OR short_url ~ '^https?://[^[:space:]]+$'),
  expanded_url TEXT NOT NULL CHECK (expanded_url ~ '^https?://[^[:space:]]+$'),
  created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY (source_item_id, position)
);

COMMENT ON TABLE public.source_item_links IS 'X 원문과 함께 provider가 돌려준 링크. 단축 링크를 크롤링하지 않고 원래 주소를 보존';
COMMENT ON COLUMN public.source_item_links.source_item_id IS 'source_items.id';
COMMENT ON COLUMN public.source_item_links.position IS '원문 안의 링크 순서(0부터)';
COMMENT ON COLUMN public.source_item_links.short_url IS '원문 본문에 적힌 단축 링크(t.co). 없으면 NULL';
COMMENT ON COLUMN public.source_item_links.expanded_url IS 'provider가 알려준 원래 주소';
COMMENT ON COLUMN public.source_item_links.created_at IS '새 DB에 저장된 시각';

CREATE TABLE public.concert_announcement_extractions (
  source_item_id BIGINT PRIMARY KEY REFERENCES public.source_items(id) ON DELETE RESTRICT,
  status TEXT NOT NULL CHECK (status IN (
    'processing','retry','failed','skipped_rule','not_concert','no_event','no_artist','saved'
  )),
  attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
  next_attempt_at TIMESTAMPTZ,
  lease_owner TEXT,
  lease_expires_at TIMESTAMPTZ,
  extractor_version TEXT CHECK (extractor_version IS NULL OR length(btrim(extractor_version)) > 0),
  model TEXT CHECK (model IS NULL OR length(btrim(model)) > 0),
  linked_urls JSONB NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(linked_urls) = 'array'),
  result JSONB CHECK (result IS NULL OR jsonb_typeof(result) = 'object'),
  concert_ids JSONB NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(concert_ids) = 'array'),
  last_error TEXT,
  processed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
  CHECK ((lease_owner IS NULL) = (lease_expires_at IS NULL)),
  CHECK (status <> 'processing' OR lease_owner IS NOT NULL)
);
CREATE INDEX concert_announcement_extractions_due_idx
  ON public.concert_announcement_extractions (next_attempt_at)
  WHERE status IN ('retry','processing');
CREATE TRIGGER concert_announcement_extractions_touch BEFORE UPDATE ON public.concert_announcement_extractions
  FOR EACH ROW EXECUTE FUNCTION public.catalog_touch_version();

COMMENT ON TABLE public.concert_announcement_extractions IS '공식 X 공지(source_items)에서 공연 일정을 추출한 처리 상태. 원문은 source_items에 그대로 둔다';
COMMENT ON COLUMN public.concert_announcement_extractions.source_item_id IS '처리한 X 원문. source_items.id';
COMMENT ON COLUMN public.concert_announcement_extractions.status IS 'processing(처리 중), retry(재시도 대기), failed(재시도 소진), skipped_rule(규칙 제외), not_concert(모델이 공연 공지가 아니라고 판단), no_event(유효한 일정 없음), no_artist(카탈로그 아티스트 없음), saved(공연 저장·갱신)';
COMMENT ON COLUMN public.concert_announcement_extractions.attempt_count IS '모델 추출 시도 횟수';
COMMENT ON COLUMN public.concert_announcement_extractions.next_attempt_at IS 'retry 상태의 다음 시도 시각';
COMMENT ON COLUMN public.concert_announcement_extractions.lease_owner IS '처리 중인 worker 식별자';
COMMENT ON COLUMN public.concert_announcement_extractions.lease_expires_at IS '처리 선점 만료 시각. 지나면 다른 worker가 다시 처리';
COMMENT ON COLUMN public.concert_announcement_extractions.extractor_version IS '규칙·프롬프트 버전';
COMMENT ON COLUMN public.concert_announcement_extractions.model IS '추출에 쓴 모델 이름';
COMMENT ON COLUMN public.concert_announcement_extractions.linked_urls IS '본문 단축 링크를 푼 공식 링크 목록(원문 순서)';
COMMENT ON COLUMN public.concert_announcement_extractions.result IS 'schema 검증을 통과한 모델 출력';
COMMENT ON COLUMN public.concert_announcement_extractions.concert_ids IS '저장하거나 보완한 concerts.id 목록';
COMMENT ON COLUMN public.concert_announcement_extractions.last_error IS '마지막 실패 요약. 키·URL 비밀값을 넣지 않는다';
COMMENT ON COLUMN public.concert_announcement_extractions.processed_at IS '최종 상태가 된 시각';
COMMENT ON COLUMN public.concert_announcement_extractions.version IS '행 수정마다 1 증가';
