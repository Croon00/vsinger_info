from datetime import date, datetime, timedelta, timezone

from app.integrations.live_site_pages import archive_page_links, event_links, parse_live_detail
from app.repositories.public_lives import artist_ids_for_event


def test_channel_links_ignore_global_recommendations_and_duplicates():
    html = """
    <a href="/ko/live/detail/1">site recommendation</a>
    <h2>최신 이벤트</h2>
    <a href="/ko/live/detail/10960">VIIIHIVE</a>
    <h2>기타 이벤트</h2>
    <a href="/ja/live/detail/10960?ref=channel">VIIIHIVE again</a>
    <a href="https://other.example/ko/live/detail/2">outside host</a>
    """
    assert event_links("https://www.zan-live.com/ko/channel/rkmusic", html) == [
        "https://www.zan-live.com/ko/live/detail/10960"
    ]


def test_channel_links_include_history_beyond_first_24():
    html = '<h2>최신 이벤트</h2>' + ''.join(
        f'<a href="/ko/live/detail/{number}">past live</a>' for number in range(1, 41)
    )
    links = event_links("https://www.zan-live.com/ko/channel/rkmusic", html)
    assert len(links) == 40
    assert links[-1].endswith("/40")


def test_riot_archive_pages_stay_within_official_section():
    html = """
      <a href="/info/page/2/">2</a>
      <a href="https://riot-music.com/info/page/3/">3</a>
      <a href="/mugensho-record/info/page/4/">other section</a>
      <a href="https://example.org/info/page/5/">other host</a>
    """
    assert archive_page_links("https://riot-music.com/info/", html) == [
        "https://riot-music.com/info/page/2/",
        "https://riot-music.com/info/page/3/",
    ]


def test_zan_detail_preserves_midnight_jst_date_and_source_url():
    url = "https://www.zan-live.com/ko/live/detail/10960"
    html = """
    <meta property="og:title" content="VIIIHIVE Showcase - Z-aN">
    <h1>VIIIHIVE Showcase</h1>
    <p>개최일： 2026년 10월 11일(일) 공연 시작 시간(00:30)개장 00:00(JST)</p>
    <section>出演者 HACHI / 水槽</section><section>会場 代官山UNIT</section>
    """
    event = parse_live_detail(url, html)
    assert event is not None
    assert event.source_url == url
    assert event.title == "VIIIHIVE Showcase"
    assert event.event_date == date(2026, 10, 11)
    assert event.starts_at == datetime(2026, 10, 11, 0, 30, tzinfo=timezone(timedelta(hours=9)))


def test_structured_online_event_is_calendar_ready():
    html = """
    <script type="application/ld+json">{"@type":"Event","name":"RIM LIVE",
      "startDate":"2026-11-02T19:00:00+09:00"}</script>
    <p>Streaming online</p>
    """
    event = parse_live_detail("https://riotmusic-live.zaiko.io/e/rim-live", html)
    assert event is not None
    assert event.event_date == date(2026, 11, 2)
    assert event.event_format == "online"


def test_riot_official_article_falls_back_when_zaiko_listing_is_blocked():
    index = '<a href="/mugensho-record/info/223/">festival</a>'
    assert event_links("https://riot-music.com/mugensho-record/info/", index) == [
        "https://riot-music.com/mugensho-record/info/223/"
    ]
    article = """
    <meta property="og:title" content="無原唱レコードフェス2026 RE;GAIN">
    <h1>無原唱レコードフェス2026 RE;GAIN</h1>
    <p>公演日時：2026.11.26(木) 開場 17:00 / 開演 18:00</p>
    <p>出演者 松永依織 朝倉杏子</p>
    <a href="https://riotmusic-live.zaiko.io/e/regain">チケット</a>
    """
    event = parse_live_detail("https://riot-music.com/mugensho-record/info/223/", article)
    assert event is not None
    assert event.event_date == date(2026, 11, 26)
    assert event.ticket_url == "https://riotmusic-live.zaiko.io/e/regain"


def test_channel_owner_and_explicit_guest_match_without_unrelated_artist():
    rows = [
        {"id": 1, "name_native": "花譜", "name_ko": None, "name_latin": "KAF", "aliases": []},
        {"id": 2, "name_native": "理芽", "name_ko": None, "name_latin": "RIM", "aliases": []},
        {"id": 3, "name_native": "HACHI", "name_ko": None, "name_latin": None, "aliases": []},
    ]
    event = parse_live_detail("https://www.zan-live.com/ko/live/detail/1", """
      <meta property="og:title" content="KAF and RIM LIVE - Z-aN">
      <p>개최일 2026년 11월 2일(월) 공연 시작 시간(19:00)</p>
    """)
    assert event is not None
    assert artist_ids_for_event(rows, "virtual_kaf", event) == [1, 2]


def test_detail_recommendations_do_not_create_false_participants():
    rows = [
        {"id": 1, "name_native": "HACHI", "name_ko": None, "name_latin": None, "aliases": []},
        {"id": 2, "name_native": "水瀬凪", "name_ko": None, "name_latin": None, "aliases": []},
    ]
    event = parse_live_detail("https://www.zan-live.com/ko/live/detail/10950", """
      <meta property="og:title" content="るりとなぎ - 冬のうたまつり -">
      <p>るりとなぎ - 冬のうたまつり - - Z-aN おすすめイベント HACHI 4th LIVE</p>
      <p>るりとなぎ - 冬のうたまつり - RK Music 開催日 2026年11月29日</p>
      <p>■出演者 焔魔るり / 水瀬凪</p>
    """)
    assert event is not None
    assert "HACHI" not in event.excerpt
    assert artist_ids_for_event(rows, "rkmusic", event) == [2]


def test_hybrid_concert_presentation_uses_event_sources():
    event = parse_live_detail("https://www.zan-live.com/ko/live/detail/42", """
      <script type="application/ld+json">{"@type":"MusicEvent","name":"公演",
        "startDate":"2027-02-13","image":[{"url":"/art/42.jpg"}],
        "location":[{"@type":"Place","name":"東京劇場"},
                    {"@type":"VirtualLocation","url":"https://example.org/watch/42"}],
        "offers":[{"name":"一般","price":6000,"priceCurrency":"JPY"}]}</script>""")
    assert event.event_format == "hybrid"
    assert event.key_visual_url == "https://www.zan-live.com/art/42.jpg"
    assert event.stream_url == "https://example.org/watch/42"
    assert event.price_text == "一般 6000 JPY"
    assert event.venue == "東京劇場"


def test_onsite_concert_does_not_use_logo_or_invent_stream():
    event = parse_live_detail("https://www.zan-live.com/ko/live/detail/43", """
        <meta property="og:image" content="/logo.png">
        <meta property="og:title" content="公演">
        <p>開催日：2027年2月13日 会場 東京 配信なし チケット：8,000円</p>""")
    assert event.key_visual_url is None and event.stream_url is None
    assert event.price_text == "チケット：8,000円"
