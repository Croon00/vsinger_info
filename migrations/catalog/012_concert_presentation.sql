SET LOCAL search_path = public, pg_catalog;

CREATE TABLE public.concert_presentation (
  concert_id INTEGER PRIMARY KEY REFERENCES public.concerts(id) ON DELETE CASCADE,
  title_original TEXT,
  title_ko TEXT,
  venue_original TEXT,
  venue_ko TEXT,
  key_visual_url TEXT CHECK (key_visual_url ~ '^https://[^[:space:]]+$'),
  stream_url TEXT CHECK (stream_url ~ '^https://[^[:space:]]+$'),
  price_text TEXT
);

COMMENT ON TABLE public.concert_presentation IS '공연별 공식 이미지·스트리밍·가격과 원문에 대응하는 한국어 번역';
COMMENT ON COLUMN public.concert_presentation.concert_id IS '공연 ID';
COMMENT ON COLUMN public.concert_presentation.title_original IS '번역 대상 제목';
COMMENT ON COLUMN public.concert_presentation.title_ko IS '한국어 제목';
COMMENT ON COLUMN public.concert_presentation.venue_original IS '번역 대상 공연장';
COMMENT ON COLUMN public.concert_presentation.venue_ko IS '한국어 공연장';
COMMENT ON COLUMN public.concert_presentation.key_visual_url IS '공식 공연 이미지';
COMMENT ON COLUMN public.concert_presentation.stream_url IS '공식 온라인 시청 안내';
COMMENT ON COLUMN public.concert_presentation.price_text IS '공식 페이지 가격';
