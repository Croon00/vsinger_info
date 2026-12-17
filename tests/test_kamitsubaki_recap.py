from datetime import datetime, timezone
from types import SimpleNamespace

from scripts.export_kamitsubaki_recap import (
    STUDIO, build, classify, name_pattern, releases, utawaku, video_credits,
)

ARTISTS = [dict(id=46, name="花譜", latin="KAF"), dict(id=47, name="理芽", latin="RIM"),
           dict(id=52, name="明透", latin="ASU"), dict(id=62, name="空爽", latin=None),
           dict(id=51, name="CIEL", latin=None), dict(id=53, name="Sooda", latin=None)]
UNITS = {62: [51, 53]}


def upload(vid, title, duration="PT4M", live=None, published="2026-03-01T03:00:00Z", owner=46, views="10"):
    item = dict(id=vid, owner=owner, captured="2026-12-16",
                snippet=dict(title=title, publishedAt=published, channelId="c"),
                contentDetails=dict(duration=duration), statistics=dict(viewCount=views))
    if live:
        item["liveStreamingDetails"] = live
    return item


def test_classify_separates_streams_premieres_shorts_and_works():
    stream = dict(actualStartTime="2026-03-01T10:00:00Z", actualEndTime="2026-03-01T12:00:00Z")
    assert classify(upload("a", "【歌枠】春の歌", "PT2H", stream)) == "live"
    # A premiered cover carries stream times but is still a cover.
    assert classify(upload("b", "【歌ってみた】曲 covered by 花譜", "PT4M", stream)) == "cover"
    assert classify(upload("c", "【歌ってみた】曲 covered by 花譜 #shorts", "PT2M")) == "short"
    assert classify(upload("d", "曲 covered by 花譜", "PT1M")) == "short"
    assert classify(upload("e", "【歌ってみた】TV size", "PT1M53S")) == "cover"
    assert classify(upload("f", "花譜「曲」【Official Music Video】")) == "mv"
    assert classify(upload("g", "理芽 - 曲 / RIM｜from 神椿"), official=True) == "mv"
    assert classify(upload("h", "MONTHLY KAMITSUBAKI 26/04")) == "other"


def test_cover_credits_only_read_names_after_covered_by():
    patterns = name_pattern(ARTISTS)
    item = upload("a", "【歌ってみた】私論理 / 花譜 covered by 明透")
    assert video_credits(item, "cover", 52, patterns, UNITS, {}) == [52]
    item = upload("b", "愛楽 Covered by 理芽×明透 / RIM×ASU｜from 神椿")
    assert video_credits(item, "cover", 47, patterns, UNITS, {}) == [47, 52]
    # A unit credit adds its members.
    item = upload("c", "【歌ってみた】曲 (Covered by 空爽 / CIEL & Sooda)")
    assert video_credits(item, "cover", 62, patterns, UNITS, {}) == [62, 51, 53]
    # Catalog recording credits win over the channel.
    assert video_credits(upload("d", "MV"), "mv", STUDIO, patterns, UNITS, {"d": [46, 47]}) == [46, 47]


def test_build_counts_channels_and_keeps_year_only():
    cutoff = datetime(2026, 12, 16, tzinfo=timezone.utc)
    stream = dict(actualStartTime="2026-03-01T10:00:00Z", actualEndTime="2026-03-01T12:00:00Z")
    uploads = {u["id"]: u for u in [
        upload("a", "【歌枠】", "PT2H", stream),
        upload("b", "【歌ってみた】曲 covered by 花譜", views="99"),
        upload("c", "#shorts", "PT30S"),
        upload("d", "【歌ってみた】old", published="2025-12-31T14:00:00Z"),
    ]}
    videos, channels = build(uploads, ARTISTS, UNITS, {}, set(), cutoff)
    assert [(v["video"], v["kind"], v["views"]) for v in videos] == [("b", "cover", 99)]
    assert channels == [dict(id=46, uploads=3, shorts=1, streams=1, streamSeconds=7200, videos=1,
                             months=[0, 0, 3] + [0] * 9)]


def test_releases_merge_duplicate_spotify_singles_and_skip_future():
    row = lambda i, title, m, d: SimpleNamespace(id=i, title=title, album_type="single", m=m, d=d,
                                                 cover_image_url=None, spotify_album_id=str(i),
                                                 artists=[49], tracks=1)
    cutoff = datetime(2026, 12, 16, tzinfo=timezone.utc)
    rows = releases([row(1, "ラケナリアの夢", 1, 4), row(2, "ラケナリアの夢", 1, 4), row(3, "Next", 12, 30)], cutoff)
    assert [(r["title"], r["url"]) for r in rows] == [("ラケナリアの夢", "https://open.spotify.com/album/1")]


def test_utawaku_counts_members_per_performance():
    aired = datetime(2026, 5, 1, tzinfo=timezone.utc)
    row = lambda pid, singer, song: SimpleNamespace(id=pid, archive_id=pid // 10, singer=singer, artist=str(singer),
                                                    song_id=song, title="t", video="v", start_seconds=1, aired=aired)
    data = utawaku([row(11, 60, 1), row(12, 60, 2), row(21, 59, 1), row(21, 60, 1)])
    assert data["performances"] == 3
    assert data["top"][0]["count"] == 2
    assert data["singers"] == [dict(id=60, performances=3, archives=2, songs=2),
                               dict(id=59, performances=1, archives=1, songs=1)]


def test_voices_require_distinct_solo_singers_same_song_and_timestamp():
    from scripts.export_kamitsubaki_recap import voices

    def take(pid, singer, song=1, start=30):
        return SimpleNamespace(id=pid, singer=singer, song_id=song, title="same title",
                               video=str(pid), start_seconds=start, aired=datetime(2026, 5, 1, tzinfo=timezone.utc))

    rows = [take(8, 1), take(7, 1), take(6, 2, 2), take(5, 3, start=None),
            take(4, 2), take(4, 3), take(3, 2, None)]
    assert voices(rows) == []
    assert [t["video"] for t in voices(rows + [take(2, 2)])[0]["takes"]] == ["8", "2"]
