import re
from datetime import datetime, timezone
from types import SimpleNamespace

from scripts.export_rk_recap import live_stats


def test_rk_recap_counts_duets_once_and_separates_song_ids():
    def row(pid, artist, song):
        return SimpleNamespace(id=pid, archive_id=10, singer=artist, artist=str(artist),
                               song_id=song, title="Song", video="abcdefghijk",
                               start_seconds=pid * 30, aired=datetime(2026, 1, 31, 16, tzinfo=timezone.utc))

    data = live_stats([row(4, 1, None), row(3, 1, 8), row(2, 2, 7), row(2, 1, 7), row(1, 1, 7)])
    overall = data["overall"]
    assert overall["performances"] == 4
    assert overall["archives"] == 1
    assert overall["songs"] == 2
    assert [song["count"] for song in overall["top"]] == [2, 1]
    assert overall["top"][0]["seconds"] == 60
    assert [s["performances"] for s in data["singers"]] == [4, 1]
    assert data["months"][0]["performances"] == 0
    assert data["months"][1]["performances"] == 4
    assert data["months"][1]["top"][0]["date"] == "2026-02-01"


def test_shared_channel_credits_do_not_spread_unknown_streams_to_all_members():
    from scripts.rk_recap_catalog import stream_hosts

    assert stream_hosts(24, "歌枠", []) == [24]
    assert stream_hosts(24, "歌枠", [24, 43]) == [43]
    assert stream_hosts(24, "歌枠 SAKUYA", [43]) == [42]
    assert stream_hosts(14, "NERO", []) == [14]


def test_recap_drilldowns_match_every_month_and_annual_total():
    import json
    from collections import Counter
    from scripts.rk_recap_catalog import ROOT

    def load(kind):
        path = ROOT / "web/src/data" / f"rk-{kind}-2026.json"
        return json.loads(path.read_text(encoding="utf8"))

    data, streams = load("catalog"), load("streams")
    assert data["streams"] == len({s["video"] for s in streams}) == len(streams)
    assert all(isinstance(s["durationSeconds"], int) and s["durationSeconds"] > 0 for s in streams)
    assert data["singing"] == sum(s["singing"] for s in streams)
    for key in ("all", "singing"):
        counts = Counter((artist, int(s["date"][5:7])) for s in streams
                         if key == "all" or s["singing"] for artist in s["artists"])
        for person in data["artists"]:
            assert person[key] == [counts[person["id"], m] for m in range(1, 13)]
    ids = {person["id"] for person in data["artists"]}
    for item in data["releases"] + data["shows"]:
        assert set(item["artists"]) <= ids
        assert item["date"].startswith("2026-")
        assert (item["url"] or "").startswith("https://") or item.get("video")
    festival = [s for s in data["shows"] if s.get("digest")]
    assert len(festival) == 2 and len(set(festival[0]["artists"] + festival[1]["artists"])) == 21
    assert next(s for s in data["shows"] if s["title"] == "ARAWAZA GALAXIVE Vol.2")["artists"] == [34, 27]
    assert not any("온라인" in s["detail"] or "youtube.com" in s["url"] for s in data["shows"])
    assert all(s["image"].startswith("https://") for s in data["shows"] if "image" in s)
    assert next(s for s in data["shows"] if s["title"] == "VSinger UTAMATSURI LIVE")["image"]
    group = {a["id"]: a["group"] or a["id"] for a in data["artists"]}
    videos = [s["video"] for c in data["collabs"] for s in c["streams"]]
    assert len(videos) == len(set(videos)) and set(videos) <= {s["video"] for s in streams}
    for c in data["collabs"]:
        assert set(c["artists"]) <= ids and len({group[i] for i in c["artists"]}) >= 2
        assert not any(re.search(r"GUEST|ゲスト|3D\s*LIVE|リレー|同時視聴", s["title"], re.I) for s in c["streams"])
    # Both points of view of one LIVE UNION collab are one event.
    assert any(len(c["streams"]) >= 2 and {12, 36, 37, 38} <= set(c["artists"]) for c in data["collabs"])
    # Points of view naming only their own host join by time and a shared hashtag (#RKVRC部).
    vrc = [c for c in data["collabs"] if any("#RKVRC部" in s["title"] for s in c["streams"])]
    assert len(vrc) == 1 and len(vrc[0]["streams"]) == 4 and {12, 18, 36} <= set(vrc[0]["artists"])
    assert not any(r["title"] == "CHEMISTREAM" for r in data["releases"])


def test_shared_game_streams_and_collab_views():
    import json
    from scripts.export_rk_recap import DEST
    from scripts.rk_recap_catalog import reviewed_collabs

    streams = json.loads(DEST.with_name("rk-streams-2026.json").read_text(encoding="utf8"))
    hosts = {row["video"]: row["artists"] for row in streams}
    assert hosts["EA3BcwSst-I"] == [14]
    assert hosts["IS1UCHWUVq8"] == [15]
    assert hosts["Ycj_LNltgK4"] == [16]
    assert hosts["KZj1iIi_jjM"] == [18]
    assert hosts["iX4MAHHLs9U"] == [17]
    assert hosts["aCLenZXs7dI"] == [14, 15, 16]
    reviewed = reviewed_collabs(streams)
    events = {row["video"]: event for event in reviewed for row in event["streams"]}
    assert {14, 16, 19} <= set(events["meGBIl5rSgE"]["artists"])
    assert {15, 16, 18} <= set(events["hw3hPiSHU7M"]["artists"])
    assert events["6RF3J5s0rjg"] is events["0x6XifhWJvo"]
    assert events["6RF3J5s0rjg"]["artists"] == [15, 18, 29, 37, 38]
    assert events["BBbWNVtiXyA"]["artists"] == [14, 15, 16, 40, 41]
    assert events["BBbWNVtiXyA"] is not events["FuG5q3FFRSw"]
    assert "aCLenZXs7dI" not in events


def test_all_ranks_credits_and_release_artwork():
    import json
    from scripts.export_rk_recap import DEST, ROOT, filter_ids

    def read(name):
        return json.loads(DEST.with_name(f"rk-{name}-2026.json").read_text(encoding="utf8"))

    data, charts, catalog = read("recap"), read("live"), read("catalog")
    for group in [data["overall"], *data["singers"]]:
        rows = charts[str(group.get("id", 0))]
        assert group["songs"] == len(rows) == len({row["songId"] for row in rows})
        assert rows[:5] == group["top"]
        assert rows == sorted(rows, key=lambda r: (-r["count"], r["songId"]))
    for kind in ["original", "cover"]:
        chart = data[kind]
        rows = chart["top"]
        assert chart["measured"] == chart["total"] == len(rows) == len({r["video"] for r in rows})
        assert rows == sorted(rows, key=lambda r: -r["views"])
        for artist in chart["artists"]:
            assert artist["total"] == sum(artist["id"] in r["artists"] for r in rows)
    assert 14 not in filter_ids([13, 16], "cover")
    assert 14 in filter_ids([13], "original")
    hachi = {r["video"] for r in data["original"]["top"] if 12 in r["artists"]}
    assert {"0jNRwkn-VyA", "kfDHCH0o8MA", "zPxuJLwDCJw"} <= hachi
    assert not hachi.intersection({"1Rtn5xeGIUg", "ALa7jM9XyN0", "9axvIF59ADo"})
    for song in catalog["releases"]:
        assert song["video"] != "zPxuJLwDCJw"
        assert song["image"] or song["video"]
        if (song["image"] or "").startswith("/"):
            assert (ROOT / "web/public" / song["image"][1:]).is_file()
