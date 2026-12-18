"""Spec 024: concert dates from official X announcements. No real X, LLM or site calls."""
import asyncio
from datetime import date, datetime, timedelta, timezone

import pytest

from app.agents import concert_announcement_monitor as monitor
from app.integrations import concert_announcements as ca
from app.integrations.concert_announcements import (
    AnnouncementOut, build_prompt, expand_text, normalize, official_url, read_linked_pages,
    relevant_page_text, rule_candidate,
)
from app.services.x_collection import post_links

JST = timezone(timedelta(hours=9))
POSTED = datetime(2026, 12, 8, 12, 0, tzinfo=JST)

TWO_MAN = """来週12/19(土)開催 📢
#RK_Music 所属アーティストのツーマンライブ
『OVER//LINK Vol.01 - 瀬戸乃とと×深影 -』
🎫 チケット購入URL
https://t.co/Rd7l2viq8j
🗓️ 日程：2026/12/19(土)
    ☀️ 昼公演：開場[14:00] / 開演[14:30]
    🌙 夜公演：開場[18:30] / 開演[19:00]
📍 会場：W:IKE329
🎙️ 出演：瀬戸乃とと, 深影
🌐 公演詳細： https://t.co/XPNfQmXDIa"""

GOODS = """『るりとなぎ -冬のうたまつり-』事後通販のお知らせ 🛒
当日会場にて販売しておりましたイベントグッズの事後通販を本日18:00より開始いたしました！
⏰販売期間 12/5(土) 18:00 ～ 12/26(土) 23:59"""

LINKS = [("https://t.co/Rd7l2viq8j", "https://www.zan-live.com/live/detail/11043"),
         ("https://t.co/XPNfQmXDIa", "https://rkmusic.jp/info/1071")]


def test_rule_filter_keeps_show_posts_and_drops_goods_and_chatter():
    assert rule_candidate(TWO_MAN)
    assert not rule_candidate(GOODS)
    assert not rule_candidate("新曲MV公開！ぜひ聴いてください https://t.co/abc")
    assert not rule_candidate("")


def test_provider_links_are_kept_without_crawling_short_links():
    api_post = {"entities": {"urls": [
        {"url": "https://t.co/Rd7l2viq8j", "expanded_url": "https://www.zan-live.com/live/detail/11043"},
        {"url": "https://t.co/dup", "expanded_url": "https://www.zan-live.com/live/detail/11043"},
        {"url": "https://t.co/bad", "expanded_url": "javascript:alert(1)"},
        {"url": "https://t.co/XPNfQmXDIa", "expanded_url": "https://rkmusic.jp/info/1071",
         "unwound_url": "https://rkmusic.jp/info/1071/"},
    ]}}
    assert post_links(api_post) == (
        ("https://t.co/Rd7l2viq8j", "https://www.zan-live.com/live/detail/11043"),
        ("https://t.co/XPNfQmXDIa", "https://rkmusic.jp/info/1071/"),
    )
    assert post_links({"text": "no entities"}) == ()
    assert "https://rkmusic.jp/info/1071" in expand_text(TWO_MAN, LINKS)
    assert "t.co/Rd7l2viq8j" not in expand_text(TWO_MAN, LINKS)


def test_only_official_https_hosts_are_read():
    assert official_url("https://rkmusic.jp/info/1051/")
    assert official_url("https://riotmusic-live.zaiko.io/e/abc")
    assert not official_url("https://t.co/Rd7l2viq8j")
    assert not official_url("http://rkmusic.jp/info/1051/")
    assert not official_url("https://rkmusic.jp.example.com/info")


def test_linked_page_text_keeps_price_lines_only():
    html = """<html><head><meta property="og:title" content="PRIMA ROSE"><script>var x='8,000円'</script>
    </head><body><nav>メニュー</nav><p>関連記事 その他</p><h2>チケット</h2>
    <p>【昼公演】スタンダードチケット</p><p>8,000円(税込)</p><p>ご入場時ドリンク代700円</p>
    <footer>© RK Music</footer></body></html>"""
    text = relevant_page_text(html)
    assert text.startswith("PRIMA ROSE")
    assert "8,000円(税込)" in text and "ドリンク代700円" in text
    assert "var x" not in text


def test_linked_pages_are_read_once_and_failures_skipped():
    calls = []

    class Reader:
        async def get(self, url):
            calls.append(url)
            if "zan-live" in url:
                raise PermissionError("robots")
            return '<meta property="og:image" content="https://rkmusic.jp/visual.png"><p>チケット 8,000円</p>'

    cache = {}
    links = [expanded for _, expanded in LINKS] + ["https://example.com/other"]
    pages = asyncio.run(read_linked_pages(Reader(), links, cache))
    assert list(pages) == ["https://rkmusic.jp/info/1071"]
    asyncio.run(read_linked_pages(Reader(), links, cache))
    assert len(calls) == 2  # cached, and the non-official host is never requested


def extraction(**concert):
    base = {
        "title_ko": None, "venue_ko": None, "stream_url": None, "key_visual_url": None,
        "title": "OVER//LINK Vol.01 - 瀬戸乃とと×深影 -", "event_date": "2026-12-19",
        "timezone": "Asia/Tokyo",
        "shows": [{"label": "昼公演", "doors_open": "14:00", "starts": "14:30"},
                  {"label": "夜公演", "doors_open": "18:30", "starts": "19:00"}],
        "venue": "W:IKE329", "city": "東京", "event_format": "onsite",
        "performers": ["瀬戸乃とと", "深影"], "price_text": "スタンダード 8,000円(税込)",
        "ticket_windows": [{"label": "一般販売", "opens_at": "2026-12-04T18:00",
                            "closes_at": "2026-12-19T14:30",
                            "url": "https://www.zan-live.com/live/detail/11043"}],
        "ticket_url": "https://www.zan-live.com/live/detail/11043",
    }
    return AnnouncementOut.model_validate({"kind": "live_event", "concerts": [base | concert]})


def test_normalize_splits_shows_and_keeps_jst_times():
    shows = normalize(extraction(), POSTED, {u for _, u in LINKS})
    assert [s.title for s in shows] == ["OVER//LINK Vol.01 - 瀬戸乃とと×深影 - [昼公演]",
                                        "OVER//LINK Vol.01 - 瀬戸乃とと×深影 - [夜公演]"]
    assert shows[0].starts_at == datetime(2026, 12, 19, 14, 30, tzinfo=JST)
    assert shows[1].starts_at.astimezone(JST).hour == 19
    assert shows[0].ticket_windows[0].opens_at == datetime(2026, 12, 4, 18, 0, tzinfo=JST)
    assert shows[0].ticket_url == "https://www.zan-live.com/live/detail/11043"


def test_normalize_drops_invented_links_online_only_and_implausible_dates():
    shows = normalize(extraction(ticket_url="https://evil.example/ticket", shows=[]), POSTED, set())
    assert len(shows) == 1 and shows[0].starts_at is None and shows[0].ticket_url is None
    assert shows[0].ticket_windows[0].url is None
    assert normalize(extraction(event_format="online"), POSTED, set()) == []
    assert normalize(extraction(event_date="2019-01-01"), POSTED, set()) == []
    assert normalize(extraction(event_date="2026-13-01"), POSTED, set()) == []
    merch = AnnouncementOut.model_validate({"kind": "merch", "concerts": extraction().model_dump()["concerts"]})
    assert normalize(merch, POSTED, set()) == []


def test_normalize_keeps_date_only_when_show_times_are_ambiguous():
    shows = normalize(extraction(shows=[{"label": "昼公演", "doors_open": None, "starts": None},
                                        {"label": "夜公演", "doors_open": None, "starts": "19:00"}]),
                      POSTED, set())
    assert len(shows) == 1 and shows[0].starts_at is None
    assert shows[0].title == "OVER//LINK Vol.01 - 瀬戸乃とと×深影 -"


def test_prompt_has_post_date_links_and_pages():
    prompt = build_prompt(expand_text(TWO_MAN, LINKS), POSTED, ["https://rkmusic.jp/info/1071"],
                          {"https://rkmusic.jp/info/1071": "8,000円"})
    assert "Post date (JST): 2026-12-08" in prompt
    assert "Linked page https://rkmusic.jp/info/1071:\n8,000円" in prompt


ARTISTS = [
    {"id": 1, "name_native": "瀬戸乃とと", "name_ko": "세토노 토토", "name_latin": "Setono Toto", "aliases": []},
    {"id": 2, "name_native": "深影", "name_ko": "미카게", "name_latin": "Mikage", "aliases": []},
    {"id": 3, "name_native": "RK Music", "name_ko": None, "name_latin": "RK Music", "aliases": []},
    {"id": 4, "name_native": "影", "name_ko": None, "name_latin": None, "aliases": []},
]


def test_performers_match_catalog_artists_exactly_before_partial_names():
    show = normalize(extraction(), POSTED, set())[0]
    assert monitor.artist_ids_for_show(ARTISTS, show) == [1, 2]
    year_end = normalize(extraction(title="RK Music 年末SPイベント", performers=[]), POSTED, set())[0]
    assert monitor.artist_ids_for_show(ARTISTS, year_end) == [3]
    unknown = normalize(extraction(title="Unknown fes", performers=["誰か"]), POSTED, set())[0]
    assert monitor.artist_ids_for_show(ARTISTS, unknown) == []


def test_monitor_skips_without_key_database_or_handles(monkeypatch):
    monkeypatch.setattr(monitor, "catalog_url", lambda: None)
    result = asyncio.run(monitor.process_announcements_once())
    assert result["claimed"] == 0


def test_retry_backoff_grows():
    first, third = monitor._retry_at(1), monitor._retry_at(3)
    assert third - first > timedelta(minutes=80)


def test_schema_is_strict_and_uses_allowed_types():
    schema = ca.ANNOUNCEMENT_SCHEMA["schema"]
    assert ca.ANNOUNCEMENT_SCHEMA["strict"] is True
    assert set(schema["properties"]["kind"]["enum"]) == {
        "notice", "release", "live_event", "ticket", "merch", "irrelevant"}
    concert = schema["$defs"]["ConcertOut"]
    assert concert["additionalProperties"] is False
    assert set(concert["required"]) == set(concert["properties"])


def test_x_scheduler_and_delivery_do_not_run_the_extraction():
    from test_phase4_boundaries import imported_modules
    for path in ("app/agents/scheduler.py", "app/services/x_collection.py", "app/bots/discord_bot.py"):
        modules = imported_modules(path)
        assert not any("concert" in name or name == "openai" for name in modules), path


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    async def blocked(*args, **kwargs):
        raise AssertionError("network call in test")
    monkeypatch.setattr(ca, "extract_announcement", blocked)


# ---- PostgreSQL fixture flow (skipped without local PostgreSQL binaries) ----

from test_catalog_migration import apply, database, local_server, row  # noqa: E402,F401


def test_announcement_flow_creates_complements_and_never_duplicates(database, monkeypatch, request):
    from app.db.catalog_session import catalog_engine
    from app.core.config import settings
    from app.integrations.live_site_pages import PublicLive
    from app.repositories.public_lives import save_public_live
    from app.services.catalog_read import CatalogRead
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    apply(database)
    info = database.info
    monkeypatch.setattr(settings, "database_url", f"postgresql://catalog_test@127.0.0.1:{info.port}/{info.dbname}")
    request.addfinalizer(catalog_engine(settings.database_url).dispose)
    monkeypatch.setattr(settings, "new_database_instance_id", None)
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr(settings, "concert_announcement_x_handles", "RKMusic_inc")
    toto = row(database, "artists", entity_kind="solo", slug="toto", name_native="瀬戸乃とと", show_in_catalog=True)
    mikage = row(database, "artists", entity_kind="solo", slug="mikage", name_native="深影", show_in_catalog=True)
    account = row(database, "external_accounts", platform="x", platform_id="1", handle="@RKMusic_inc",
                  url="https://x.com/RKMusic_inc", collection_enabled=True)
    posted = datetime.now(JST) - timedelta(days=1)
    day = (posted + timedelta(days=11)).date()

    def post(external_id, text, links=()):
        item = database.execute("""
            INSERT INTO source_items (external_account_id,external_id,source_url,raw_text,published_at)
            VALUES (%s,%s,%s,%s,%s) RETURNING id
        """, (account, external_id, f"https://x.com/RKMusic_inc/status/{external_id}", text, posted)).fetchone()[0]
        for position, (short, expanded) in enumerate(links):
            database.execute("""INSERT INTO source_item_links (source_item_id,position,short_url,expanded_url)
                                VALUES (%s,%s,%s,%s)""", (item, position, short, expanded))
        database.commit()
        return item

    announcement = TWO_MAN.replace("2026/12/19", day.isoformat())
    announced = post("100", announcement, LINKS)
    goods = post("101", GOODS)
    prices = iter(["スタンダード 8,000円(税込)", "スタンダード 8,500円(税込)"])

    async def fake_extract(prompt):
        assert "https://rkmusic.jp/info/1071" in prompt and "t.co" not in prompt
        return extraction(event_date=day.isoformat(), price_text=next(prices),
                          title_ko="오버링크", event_format="hybrid", stream_url=LINKS[0][1],
                          key_visual_url="https://rkmusic.jp/visual.png",
                          ticket_windows=[{"label": "一般販売", "opens_at": None, "closes_at": None,
                                           "url": "https://www.zan-live.com/live/detail/11043"}])

    class Reader:
        async def get(self, url):
            return '<meta property="og:image" content="https://rkmusic.jp/visual.png"><p>チケット 8,000円</p>'

    first = asyncio.run(monitor.process_announcements_once(extract=fake_extract, reader=Reader()))
    assert first["claimed"] == 2 and first["skipped_rule"] == 1 and first["llm_calls"] == 1
    assert first["saved_posts"] == 1 and first["concerts_created"] == 2
    states = dict(database.execute(
        "SELECT source_item_id,status FROM concert_announcement_extractions").fetchall())
    assert states == {announced: "saved", goods: "skipped_rule"}
    concerts = database.execute("SELECT id,title,venue FROM concerts ORDER BY starts_at").fetchall()
    assert [c[1][-5:] for c in concerts] == ["[昼公演]", "[夜公演]"] and concerts[0][2] == "W:IKE329"

    # Re-running claims nothing; a later ticket post updates the same two entries.
    assert asyncio.run(monitor.process_announcements_once(extract=fake_extract, reader=Reader()))["claimed"] == 0
    post("102", announcement, LINKS)
    second = asyncio.run(monitor.process_announcements_once(extract=fake_extract, reader=Reader()))
    assert second["concerts_created"] == 0 and second["concerts_updated"] == 2
    assert database.execute("SELECT count(*) FROM concerts").fetchone()[0] == 2
    assert {r[0] for r in database.execute(
        "SELECT DISTINCT price_text FROM concert_ticket_windows WHERE label='一般販売'")} == {"スタンダード 8,500円(税込)"}

    # The official-page collector complements the announced entry instead of adding one.
    page = PublicLive("https://www.zan-live.com/live/detail/11043", "OVER//LINK Vol.01", day,
                      datetime.combine(day, datetime.min.time().replace(hour=14, minute=30), JST),
                      "hybrid", "W:IKE329", "excerpt", None)
    assert save_public_live(page, [toto]) is False
    from dataclasses import replace
    evening = replace(page, starts_at=page.starts_at.replace(hour=19, minute=0), price_text="evening only")
    assert save_public_live(evening, [toto]) is False
    assert database.execute("SELECT concert_id FROM concert_presentation WHERE price_text='evening only'").fetchall() == [(concerts[1][0],)]
    assert database.execute("SELECT count(*) FROM concerts").fetchone()[0] == 2

    engine = create_engine(f"postgresql+psycopg://catalog_test@127.0.0.1:{info.port}/{info.dbname}")
    try:
        with Session(engine) as session:
            detail = CatalogRead(session).concert(concerts[0][0])
            from app.repositories.concert_presentation import missing_translations, save_translations
            from sqlalchemy import text
            session.execute(text("UPDATE concerts SET venue='東京劇場' WHERE id=:id"), {"id": detail["id"]})
            pending = missing_translations(session)
            assert [r["id"] for r in pending] == [detail["id"]]
            save_translations(session, pending, {f"{detail['id']}:venue": "도쿄 극장"})
            assert not missing_translations(session)
            assert CatalogRead(session).concert(detail["id"])["venue_ko"] == "도쿄 극장"
        assert detail["source_kind"] == "announcement"
        assert detail["title_ko"] == "오버링크"
        assert detail["key_visual_url"] == "https://rkmusic.jp/visual.png"
        assert detail["stream_url"] == LINKS[0][1]
        assert detail["price_text"] == "スタンダード 8,500円(税込)"
        assert detail["ticket_url"] == "https://www.zan-live.com/live/detail/11043"
        assert {w["label"] for w in detail["ticket_windows"]} >= {"一般販売"}
        assert set(detail["artist_ids"]) == {toto, mikage}
    finally:
        engine.dispose()


def test_provider_quota_pauses_the_cycle_without_spending_attempts(monkeypatch):
    import httpx as _httpx
    import openai

    finished = []
    posts = [monitor.repo.ClaimedPost(i, f"https://x.com/a/status/{i}", str(i), TWO_MAN, POSTED, [], 0)
             for i in (1, 2, 3)]
    claims = iter([posts, []])

    class FakeSession:
        def __enter__(self): return self
        def __exit__(self, *exc): return False

    monkeypatch.setattr(monitor, "catalog_url", lambda: "postgresql://fixture")
    monkeypatch.setattr(monitor.settings, "openai_api_key", "test-key")
    monkeypatch.setattr(monitor, "catalog_runtime_session", lambda: FakeSession())
    monkeypatch.setattr(monitor, "catalog_artist_rows", lambda: ARTISTS)
    monkeypatch.setattr(monitor.repo, "tables_ready", lambda session: True)
    monkeypatch.setattr(monitor.repo, "claim_posts", lambda session, **kw: next(claims))
    monkeypatch.setattr(monitor.repo, "finish_post",
                        lambda session, item_id, **kw: finished.append((item_id, kw)))
    calls = []

    async def no_credit(prompt):
        calls.append(prompt)
        response = _httpx.Response(429, request=_httpx.Request("POST", "https://api.openai.com/v1/chat"))
        raise openai.RateLimitError("insufficient_quota", response=response, body=None)

    result = asyncio.run(monitor.process_announcements_once(extract=no_credit, reader=object()))
    assert result["provider_paused"] == 1 and result["failed"] == 0 and len(calls) == 1
    assert [item for item, _ in finished] == [1, 2, 3]
    assert all(kw["status"] == "retry" and not kw.get("attempted") for _, kw in finished)


def test_sale_phase_labels_written_differently_share_one_row():
    from app.repositories.concert_announcements import window_key
    assert window_key("先行(抽選)申し込み") == window_key("先行(抽選)申し込み受付") == window_key("先行（抽選） 受付")
    assert window_key("一般販売(先着)") != window_key("先行(抽選)申し込み")
    assert window_key("公演情報") == window_key("公演情報")
    assert window_key("受付") == "受付"  # never reduced to an empty key


def test_older_backfilled_post_does_not_overwrite_newer_facts():
    from app.repositories.concert_announcements import ClaimedPost, _not_older
    old = ClaimedPost(1, "u", "1", "", POSTED - timedelta(days=30), [], 0)
    new = ClaimedPost(2, "u", "2", "", POSTED, [], 0)
    assert not _not_older(old, POSTED.isoformat())
    assert _not_older(new, POSTED.isoformat()) and _not_older(old, None)


def test_date_stated_accepts_written_dates_and_ranges():
    from datetime import date
    from app.integrations.concert_announcements import date_stated

    assert date_stated(date(2027, 1, 24), "公演日：1/24(日) 開場17:00")
    assert date_stated(date(2027, 1, 24), "2027.01.24 SUN")
    assert date_stated(date(2027, 3, 6), "3月6日(金) 東京")
    assert date_stated(date(2026, 12, 12), "12.11(金)-13(日) 後楽園ホール")
    assert date_stated(date(2026, 12, 13), "12/11〜13")
    assert not date_stated(date(2026, 12, 19), "一般販売中 1/24 各公演開始まで")
    assert not date_stated(date(2026, 12, 1), "12/11 開催")
    assert not date_stated(date(2027, 1, 2), "11/24 開催")


def test_unverified_media_not_published():
    result = extraction(event_format="hybrid", key_visual_url="https://unknown.example/1.jpg",
                        stream_url="javascript:alert(1)")
    show = normalize(result, POSTED, {"javascript:alert(1)"})[0]
    assert show.stream_url is None and show.key_visual_url is None


def test_translation_only_uses_requested_japanese_labels(monkeypatch):
    from app.integrations import concert_translation as translation
    from types import SimpleNamespace

    class Client:
        def __init__(self, **kwargs):
            self.chat = self.completions = self

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def create(self, **kwargs):
            assert "1:venue" in kwargs["messages"][1]["content"]
            assert "1:title" not in kwargs["messages"][1]["content"]
            result = '{"labels":[{"id":"1:venue","korean":"도쿄 극장"},{"id":"2:venue","korean":"다른 극장"}]}'
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=result))])

    monkeypatch.setattr(translation, "AsyncOpenAI", Client)
    monkeypatch.setattr(translation.settings, "openai_api_key", "test-only")
    rows = [{"id": 1, "title": "Summer Live", "venue": "東京劇場"}]
    assert asyncio.run(translation.translate_labels(rows)) == {"1:venue": "도쿄 극장"}
