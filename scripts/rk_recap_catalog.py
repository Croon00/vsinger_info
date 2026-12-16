"""Reviewed 2026 program credits and release corrections for the local recap."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone
import json
import re
from pathlib import Path
import unicodedata

from sqlalchemy import text

from app.integrations.youtube_catalog import SINGING
from app.repositories.released_cover_rules import RELEASED_COVER_PARAMS, RELEASED_COVER_SQL

KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
MEMBERS = {13: [14, 15, 16], 17: [18, 19], 24: [42, 43], 39: [40, 41]}
UNION = [12, 36, 37, 38]
DEBUTS = [(28, 312), (35, 310), (39, 249), (24, 298)]
ALIASES = {
    14: r"LITA|リタ", 15: r"TINA|ティナ", 16: r"NERO|ネロ",
    18: r"YOMI|ヨミ", 19: r"KASUKA|カスカ", 40: r"MOCO|モコ", 41: r"BAMBI|バンビ",
    42: r"SAKUYA|サクヤ", 43: r"KAGURA|カグラ",
}
# In-person shows: day, program, RK Music credits, format and venue, public source.
# A numeric source refers to a reviewed concerts.source_document_id via concerts.id.
SHOWS = [
    ("01-12", "GOIN’UP", [13], "단독 · Zepp Shinjuku · 현장+중계", 20),
    ("02-14", "TWILIGHT ZONE", [17], "단독 밴드 라이브 · SUPERNOVA KAWASAKI · 현장+중계", 19),
    ("03-05", "Unlockture · 타이베이", [12], "투어 · Legacy TERA · 현장+중계", 18),
    ("03-08", "Fused · OUT OF FRAME", [23,32,28,35], "레이블 합동 · SUPERNOVA KAWASAKI", "https://hd.gree.net/jp/ja/news/press/2026/0208-02.html"),
    ("03-22", "春、月白揺蕩う水縹", [27], "단독 · 아키하바라 ENTAS · 14:30 현장+중계", 17),
    ("03-22", "葬華夜譚", [26], "첫 단독 · 아키하바라 ENTAS · 19:00 현장+중계", 16),
    ("03-28", "BIRTH OF COLOR", [33], "어쿠스틱 · W:IKE329 · 2회 현장+중계", 15),
    ("04-18", "BORN FROM aXIs", [34], "생일 공연 · W:IKE329 · 2회 현장+중계", 14),
    ("04-25", "LIVE UNION · The Awakening ①", UNION, "타이베이 · Legacy Taipei · 현장+중계", 10),
    ("04-26", "LIVE UNION · The Awakening ②", UNION, "타이베이 · Legacy Taipei · 현장+중계", 10),
    ("05-07", "LIVE UNION · The Awakening", UNION, "도쿄 · Spotify O-EAST · 현장+중계", 10),
    ("05-15", "VRF 2026", [17], "록 페스티벌 · Spotify O-EAST", "https://panora.tokyo/archives/138612"),
    ("05-17", "Figment", [30], "첫 단독 · W:IKE329 · 14:30 현장+중계", 12),
    ("05-17", "SOULNOVA", [25], "단독 · W:IKE329 · 19:00 현장+중계", 13),
    ("05-30", "るりとなぎ · 봄의 노래 축제 1부", [36,38,16,30], "게스트 NERO·LEWNE · CREAM LIVE ASAKUSA · 14:30", 11),
    ("05-30", "るりとなぎ · 봄의 노래 축제 2부", [36,38,18,25], "게스트 ヨミ·MEDA · CREAM LIVE ASAKUSA · 19:30", 11),
    ("05-31", "INVISIBLE STATE", [23,28], "합동 · SHIBUYA FOWS · 현장 2회", 9),
    ("06-06", "HOOLIGANS", [39,24,13,17], "투맨 · 게스트 KMNZ·VESPERBELL · SUPERNOVA KAWASAKI · 현장+중계", 8),
    ("06-21", "RK Music Fes. 2026 · 낮", [12,13,17,36,37,38,23,32,28,35,39,24], "13:30 · 타치카와 스테이지 가든 · 현장+중계", "https://rkmusic.jp/info/30/"),
    ("06-21", "RK Music Fes. 2026 · 밤", [12,13,17,25,22,29,34,33,30,26,27,20], "18:00 · 타치카와 스테이지 가든 · 현장+중계", "https://rkmusic.jp/info/30/"),
    ("07-18", "KMNPARTY 0718", [13], "KMNZ 주최 행사", "https://x.com/KMNSTREET/status/2103650771388563830"),
    ("08-02", "minaTONE LIVE Vol.002", [20], "외부 합동 · 낮 공연", "https://eventerlog.com/en/events/9e9700e7-9a9d-47df-97f3-76526b5f889a"),
    ("08-22", "VSinger UTAMATSURI LIVE", [12,36,13,17,25,22], "합동 · Toyosu PIT · 현장+중계", "https://rkmusic.jp/info/843/"),
    ("09-13", "KMNPARTY 0913", [13,24], "KMNZ 주최 · NUROJUNK 출연", "https://x.com/NUROJUNK/status/2099103781699129532"),
    ("09-23", "Vack-ON!! 2026 AUTUMN", [20,24], "페스티벌 · 오사카 · 현장+중계", "https://www.zan-live.com/ja/live/detail/10887"),
    ("09-22", "DUALCORE", [25,22], "투맨 · W:IKE329 · 2회 현장+중계", 6),
    ("09-23", "WAYPOINT", [23], "첫 단독 · SHIBUYA FOWS · 현장 2회", 5),
    ("09-26", "Revealia", [12], "단독 · SELENE b2 · 2회 현장+중계", 3),
    ("09-27", "泡沫花", [32,35], "투맨 · SHIBUYA FOWS · 현장 2회", 4),
    ("09-27", "ARAWAZA GALAXIVE Vol.2", [34,27], "외부 합동 · CHIC HALL SHIBUYA · 현장+중계", "https://static.zan-live.com/ja/live/detail/10974"),
    ("09-29", "ぶいちゅっ Vol.14", [30], "외부 합동 · 아키하바라 ENTAS", 126),
    ("10-17", "深海フェス · DAY 1", [38], "페스티벌 · 시부야 스트림 홀 · 현장+중계", "https://x.com/minase_nagi7/status/2111416101594931488"),
    ("10-10", "VIIIHIVE Showcase", [12], "클럽 이벤트 · 다이칸야마 UNIT", 124),
    ("10-11", "ENTAS 8th anniversary", [29], "기념 이벤트 · DAY 2", 123),
    ("10-11", "劇場版パノライブ！vol.10", [26], "외부 합동 · 아키하바라", 135),
    ("10-18", "深海フェス · DAY 2", [29,20], "외부 합동 · 프라임 스테이지", 133),
    ("11-03", "HACHI MEETS YOU!!", [12], "팬미팅 · harevutai · 현장+중계", 60),
    ("11-14", "UMA Chaos Fes. vol.4", [26], "페스티벌 · 오사카 신사이바시", 134),
    ("11-22", "NUROJUNK 1st ONE-MAN LIVE", [24], "첫 단독 · W:IKE329 · 현장 2회", "https://rkmusic.jp/info/959/"),
    ("11-28", "Heart-Filling", [20], "첫 단독 · W:IKE329 · 2회 현장+중계", 58),
    ("11-29", "るりとなぎ · 겨울 노래 축제 낮", [36,38,41], "게스트 BAMBI 외 · W:IKE329 · 14:30 현장+중계", 2),
    ("11-29", "るりとなぎ · 겨울 노래 축제 밤", [36,38,19], "게스트 カスカ 외 · W:IKE329 · 19:00 현장+중계", 2),
    ("12-12", "Vivid One", [25], "외부 합동 · 기치조지 SHUFFLE", 116),
    ("12-13", "ARAWAZA GALAXIVE Vol.3", [22,26,25], "합동 · LIVE HOUSE Bloom · 현장+중계", "https://www.zan-live.com/ja/live/detail/11075"),
    ("12-13", "Rock on V", [29,35,30], "밴드 페스티벌 · 도쿄 미나토구 · 현장+중계", "https://www.zan-live.com/ja/live/detail/11002"),
    ("12-19", "OVER//LINK Vol.01", [37,27], "투맨 · W:IKE329 · 2회 현장+중계", 63),
    ("12-20", "KMNPARTY Vol.9", [13,20,23], "클럽 이벤트 · duo MUSIC EXCHANGE", "https://tribalcon.zaiko.io/ja/e/kmnparty-vol9"),
    ("12-26", "ECLIPSE", [34], "단독 · W:IKE329 · 현장 2회", 59),
    ("12-27", "RK Music 연말 스페셜", [25,22,34,30], "합동 이벤트 · W:IKE329 · 현장 2회", 61),
    ("12-29", "PRIMAL", [39], "첫 단독 · 오츠카 FUTURE · 현장 2회", "https://rkmusic.jp/info/999/"),
]

# Official key visuals from each show's ticket or announcement page (og:image or body KV).
# Shows announced only on X have no image: X pages are not fetched.
Z = "https://storage.zan-live.com/image/"
RK = "https://rkmusic.jp/wp/wp-content/uploads/2026/"
IMAGES = {
    "GOIN’UP": Z+"459_mjwarplb.png", "TWILIGHT ZONE": Z+"459_mkglc6yx.png",
    "Unlockture · 타이베이": Z+"459_mkz4varu.png",
    "Fused · OUT OF FRAME": "https://hd.gree.net/jp/ja/news/press/assets_c/2026/02/OUTOFFRAME_Release-thumb-600xauto-13700.gif",
    "春、月白揺蕩う水縹": Z+"459_mlm1uok7.png", "葬華夜譚": Z+"459_mmdk0no4.png",
    "BIRTH OF COLOR": Z+"459_mlovt66f.png", "BORN FROM aXIs": Z+"459_mmkbgsgv.png",
    "LIVE UNION · The Awakening ①": Z+"459_mnxdw9ru.png",
    "LIVE UNION · The Awakening ②": Z+"459_mnxdw9ru.png",
    "LIVE UNION · The Awakening": Z+"459_mnxdw9ru.png",
    "Figment": Z+"459_moihwh99.png", "SOULNOVA": Z+"459_moh4n75u.png",
    "るりとなぎ · 봄의 노래 축제 1부": Z+"459_mnmy4t0d.png",
    "るりとなぎ · 봄의 노래 축제 2부": Z+"459_mnmy4t0d.png",
    "INVISIBLE STATE": Z+"459_moh0no4n.png", "HOOLIGANS": Z+"459_mpasrutv.png",
    "RK Music Fes. 2026 · 낮": RK+"03/RK_MusicFes26_KV-1440x810.png",
    "RK Music Fes. 2026 · 밤": RK+"03/RK_MusicFes26_KV-1440x810.png",
    "VSinger UTAMATSURI LIVE": RK+"08/VSingerUTAMATSURI_KV-1440x810.png",
    "DUALCORE": Z+"459_mtbmdt5g.png", "Vack-ON!! 2026 AUTUMN": Z+"459_mrljy267.png",
    "WAYPOINT": Z+"459_mtgur3ze.png", "Revealia": Z+"459_msifmnmc.png",
    "泡沫花": Z+"459_mt8fk2f4.png", "ARAWAZA GALAXIVE Vol.2": Z+"459_mtyi7tyr.png",
    "HACHI MEETS YOU!!": Z+"459_mv631uru.jpg",
    "NUROJUNK 1st ONE-MAN LIVE": RK+"09/GZ_KV_ロゴあり_16_9-1440x810.png",
    "Heart-Filling": Z+"459_mvxmvet7.png",
    "るりとなぎ · 겨울 노래 축제 낮": Z+"459_mw4jp0n0.jpg",
    "るりとなぎ · 겨울 노래 축제 밤": Z+"459_mw4jp0n0.jpg",
    "ARAWAZA GALAXIVE Vol.3": Z+"459_mwnrolee.png", "Rock on V": Z+"124744_mvhw5vy7.png",
    "OVER//LINK Vol.01": Z+"459_mx1cuu2j.jpg", "ECLIPSE": Z+"459_mwhtb6xr.jpg",
    "RK Music 연말 스페셜": Z+"459_mvtnemmm.jpg", "PRIMAL": RK+"09/HTH_Primal_KV-1440x810.png",
}

# Manually reviewed YouTube-only 3D lives. They are not counted as singing streams and,
# being online-only, are left out of the in-person show list.
ONLINE = {
    "S4iDKzADQnI": ([38], "6주년 3D 미니 라이브"),
    "lswgrLe12RI": ([25], "선구자의 날 기념 3D 라이브"),
    "xyhPPe3fI9o": ([33], "TOMAFES 2026"),
    "kL9pza8dvzw": ([12], "Birthday LIVE"),
    "wRuvaDjDEs0": ([29], "생일 3D 라이브"),
    "6PehqLYSdgQ": ([14], "생일 3D 라이브"),
    "Ql0A6SyzAYE": (UNION, "LIVE UNION · 게릴라 3D 라이브"),
    "wtUMMnNVuuc": ([22], "Birthday LIVE"),
    "ANan9uWBLAo": ([38], "생일 3D 라이브"),
    "ckxeJWcM7pc": ([20], "첫 생일 3D 라이브"),
    "X5qb5WNofOk": ([18], "생일 3D 라이브"),
    "Et3LLKInYqA": ([40], "생일 3D 라이브"),
    "XCR0bV5dwKc": ([12], "Summer LIVE"),
    "EzJ1PcdVZY4": ([16], "생일 3D 라이브"),
    "QYRNulXpD5o": ([36], "생일 3D 라이브 · 黄昏と揺らめいて"),
    "pP6I2rQDNkg": ([19], "생일 3D 라이브"),
    "0I1EZfAoMAY": ([27], "생일 3D 라이브"),
    "FZyI_gcoN_o": ([34], "첫 3D 미니 라이브"),
    "vUhYq7Ureic": ([39], "3D 미니 라이브"),
    "Ey8KBXuG0xc": ([13], "3D 라이브 · 幻のステージ"),
    "o5gKgkTYuBw": ([37], "생일 3D 라이브"),
    "2XCqSnQxBtQ": ([36], "8주년 3D 미니 라이브"),
    "67KPVRdCH5k": ([37], "8주년 3D 미니 라이브"),
    "71TIIKiSkn4": ([43], "생일 3D 라이브"),
    "voWJ96pQMzg": ([25], "생일 3D 라이브"),
    "NG6YF84YPmU": ([34], "3D 미니 라이브"),
    "ELUGl2v7EuQ": ([15], "생일 3D 라이브"),
    "o1EFxTW5KMs": ([30,14], "생일 3D 라이브 · 게스트 LITA"),
}


def uploads():
    videos = {}
    for path in sorted((ROOT / ".tmp/rk-uploads").glob("*.json")):
        channel = json.loads(path.read_text(encoding="utf-8"))
        for row in channel["items"]:
            if row["snippet"]["channelId"] != path.stem:
                continue
            videos[row["id"]] = dict(**row, owner=channel["owner"], captured=channel["asOf"][:10])
    if not videos:
        raise ValueError("Run scripts/fetch_rk_recap.py first")
    return videos


def local_date(time):
    return datetime.fromisoformat(time).astimezone(KST).date().isoformat()


def program(session):
    ids = [source for *_, source in SHOWS if isinstance(source, int)]
    sources = dict(session.execute(text("""
        SELECT c.id,d.source_url FROM concerts c
        JOIN source_documents d ON d.id=c.source_document_id WHERE c.id=ANY(:ids)
    """), {"ids": ids}).all())
    shows = []
    for date, title, artists, detail, source in SHOWS:
        url = sources[source] if isinstance(source, int) else source
        show = dict(date="2026-"+date, title=title, artists=artists, detail=detail, url=url)
        if title in IMAGES:
            show["image"] = IMAGES[title]
        if date == "06-21":
            show["digest"] = "DBvUwC41tgM" if "낮" in title else "KKTCT_L7CKo"
        if source == 133:
            show["note"] = "https://x.com/wouca_rkm/status/2111705925866398188"
        if title == "ARAWAZA GALAXIVE Vol.2":
            show["note"] = "https://x.com/RKMusic_inc/status/2103318596948517253"
        shows.append(show)
    return sorted(shows, key=lambda show: show["date"])


def stream_hosts(owner, title, credits):
    if owner not in MEMBERS:
        return [owner]
    named = [i for i in MEMBERS[owner] if re.search(ALIASES[i], title, re.I)]
    return named or sorted(set(credits).intersection(MEMBERS[owner])) or [owner]


# Shared channels often use the same social links for every member. Only assign
# hosts confirmed by the specific episode, thumbnail or linked series opener.
REVIEWED_HOSTS = {
    "euaz_2u4Khk": [16],  # NERO's RK Music Fes. series
    "BNmzwXLCPdQ": [16],
    "eeeqjPYsAfM": [16],
    "meGBIl5rSgE": [16],
    "hw3hPiSHU7M": [16],
    "w42Vwgzjo10": [18],
    "Pjqd7CL23Io": [18],  # YOMIBD2026
    "rFZGH7VmfS4": [40],  # Among Us: MOCO POV
    "7OpOdEDhhWI": [41],  # R.E.P.O.: BAMBI
    "aCLenZXs7dI": [14, 15, 16],  # Overcooked 2
    "BBbWNVtiXyA": [14, 15, 16],
    "FuG5q3FFRSw": [14, 15, 16],
    "wmiQ-SmNTUw": [15],
    "J3AQmq5oNjU": [15],
    "pHs8Cd03z4E": [15],
    "sauMz9dbVbw": [15],
    "IS1UCHWUVq8": [15],
    "d2XRyGfsKbE": [15],
    # 牧場物語 episodes 2–9 link to LITA's uDvVIRppzoI.
    **{key: [14] for key in (
        "EA3BcwSst-I", "_X68IXAGKmc", "_RBIFwX0nwU", "Fjbt-eJ440c",
        "5RKPShjC17w", "l9rkIDI315s", "bRW_usWziE0", "aDTibUtZsZ0",
    )},
}


def stream_rows(session, videos, cutoff):
    credits = dict(session.execute(text("""
        SELECT v.platform_video_id,array_agg(DISTINCT coalesce(pa.artist_id,l.primary_artist_id))
        FROM live_archives l JOIN videos v ON v.id=l.video_id
        LEFT JOIN performances p ON p.archive_id=l.id AND p.archived_at IS NULL
        LEFT JOIN performance_artists pa ON pa.performance_id=p.id
        WHERE l.archived_at IS NULL AND v.platform_video_id=ANY(:ids)
        GROUP BY v.platform_video_id
    """), {"ids": list(videos)}).all())
    return public_streams(videos, cutoff, credits)


def public_streams(videos, cutoff, credits):
    result = []
    for key, v in videos.items():
        live = v.get("liveStreamingDetails", {})
        if not live.get("actualEndTime") or not live.get("actualStartTime"):
            continue
        start = datetime.fromisoformat(live["actualStartTime"]).astimezone(KST)
        if start.year != 2026 or datetime.fromisoformat(live["actualEndTime"]) > cutoff:
            continue
        title = unicodedata.normalize("NFKC", v["snippet"]["title"])
        duration = datetime.fromisoformat(live["actualEndTime"]) - start
        if (duration < timedelta(minutes=10) and "歌枠" not in title) or re.search(
            r"ダイジェスト|digest movie|YouTube Music Weekend|切り抜き|まとめ動画|クロスフェード", title, re.I
        ):
            continue
        singing = any(w in title.lower() for w in SINGING) or bool(re.search(
            r"歌練|歌わく|歌いたい|歌う枠|歌います|歌う配信|朝歌|歌耐久|Honeycomb Station|歌回|歌雑|歌\s*&\s*雑談|アカペラ|弾語り", title, re.I))
        if (key in ONLINE and "歌枠" not in title) or ("同時視聴" in title and "歌枠" not in title) or re.search(r"冒頭無料|ライブ本編|予定だったのだが", title):
            singing = False
        hosts = REVIEWED_HOSTS.get(key) or stream_hosts(v["owner"], title, credits.get(key, []))
        if v["owner"] == 13 and "てぃなの冒険" in title:
            hosts = [15]
        result.append(dict(date=start.date().isoformat(), video=key, artists=hosts,
                           durationSeconds=int(duration.total_seconds()), singing=singing, title=v["snippet"]["title"]))
    return sorted(result, key=lambda s: s["date"], reverse=True)


# Reviewed against the official uploads and their vocal credits. Keep publication
# separate from release (e.g. To Be Alive was distributed in 2025).
ORIGINAL_VIDEOS = {
    "FoKcuP4YrGM": ("^_−", [15]),
    "0jNRwkn-VyA": ("透明軌道", [12]),
    "kfDHCH0o8MA": ("∞", [12]),
    "zPxuJLwDCJw": ("To Be Alive", [12]),
    "5EwYD9Q3VeY": ("無色夏", [32]),
    "UA7IN60dOyo": ("Chu lu Chu!", [25]),
    "17ZiZ6uXzew": ("道化讃歌", [26]),
    "7L_pCWfK--s": ("(Re)BONE!!!", [37]),
    "RgB6LBRClTA": ("Figalescape", [20]),
    "2eGhG0Fw1mI": ("Rdy U", [34]),
    "nmhQK5FR5ns": ("UNTAKEN", [34]),
}
COVER_VIDEOS = {
    "FAQFkhbt_mc": ("ハビタブル", [13, 15]),
    "M0ENoub4VNI": ("スターダストメドレー", [13, 15]),
    "bl-oprJVBQY": ("イガク", [13, 15]),
    "mgIqn9JTm78": ("再会", [13, 15]),
    "4iN_wRUlFWw": ("虚虚(UROBORO)", [38]),
    "C3RrabGMweQ": ("CURTSY", [36]),
    "LDVWRM2UpyI": ("君が夜の海に還るまで", [27]),
    "cy1Fb2aq7OE": ("BPM", [13,16]),
    "N9AMS-_Dk_Y": ("BRAIN", [13,15]),
    "EKJVmhPb9FI": ("獣謳無尽", [13,14,15,16]),
    "-QlSKI8tMoU": ("Happy Halloween", [36,22,34,26,41,42]),
    "5s-VcdJ5NZw": ("青と夏", [37,38,25,29,33,20,28,35]),
    "9E5QwYXvcMk": ("サマータイムレコード", [36,37,38,12,14,16,15,18,19,25,23,22,32,
                                      29,34,33,30,26,27,20,28,35,40,41,43,42]),
}


def releases(session, cutoff, videos):
    rows = session.execute(text(f"""
      SELECT r.id, r.song_id, r.title_native, a.id singer, al.spotify_album_id, al.cover_image_url,
             make_date(al.release_year,al.release_month,al.release_day) released,
             v.platform_video_id video
      FROM recordings r JOIN recording_artists ra ON ra.recording_id=r.id
      JOIN artists a ON a.id=ra.artist_id JOIN agencies ag ON ag.id=a.agency_id
      JOIN album_tracks t ON t.recording_id=r.id JOIN albums al ON al.id=t.album_id
      LEFT JOIN videos v ON v.id=r.official_video_id AND v.platform='youtube'
        AND v.archived_at IS NULL AND v.availability IN ('public','unknown','unlisted')
      WHERE ag.name_native='RK Music' AND al.release_year=2026
        AND a.archived_at IS NULL AND r.archived_at IS NULL AND al.archived_at IS NULL
        AND NOT {RELEASED_COVER_SQL}
        AND r.title_native !~* '(instrumental|off vocal|remix)' AND r.id NOT IN (10562,10566)
        AND NOT EXISTS (
          SELECT 1 FROM recordings old JOIN album_tracks ot ON ot.recording_id=old.id
          JOIN albums oa ON oa.id=ot.album_id AND oa.archived_at IS NULL
          WHERE old.archived_at IS NULL AND oa.release_year<2026
            AND (old.id=r.id OR old.song_id=r.song_id))
      ORDER BY released, al.id, r.id, ra.position, ra.id
    """), RELEASED_COVER_PARAMS)
    # Official MV evidence reviewed against recording IDs, including group channels.
    mv = {9713:"0jNRwkn-VyA",8713:"kfDHCH0o8MA",7909:"5EwYD9Q3VeY",7910:"5EwYD9Q3VeY",
          9953:"QRscoNqSCRg",9955:"ajk1-WYk_Ls",10089:"2iYMxZphYR4",10090:"NHmKgTm2t64",
          10091:"sl9-fFuNfRg",10092:"nJYWAnZYMiM",10093:"7kTUgS414QE",10094:"fb-IXSjVSFQ",
          10095:"DzG1lIzdGy4",10096:"R4NQ8j5cyRY",10522:"UCs1CQ59uoE",10523:"ZEhcGNJgc6Q",
          10524:"sZ7UM-_zgRI",10525:"I5ldJc-T7vE",10526:"BhgelQ0WLHQ",10527:"TsILoCA8Mm4",
          10528:"pVn8V2kEvmQ",10529:"2QWD8NbEGac",10530:"G_Le1WrMu0g",10531:"SJcnSAK-pak",
          10532:"o5NxNNLT-q4",10533:"0_BmqKhNtF8"}
    tracks = {}
    # Published dates from RK Music supersede conflicting provider dates.
    corrections = {7917: ("01-31", 734), 9953: ("04-30", 668), 9954: ("04-30", 668)}
    for r in rows:
        if not r.released or r.released > cutoff.date():
            continue
        date = r.released.isoformat()
        url = "https://open.spotify.com/album/"+r.spotify_album_id if r.spotify_album_id else None
        if r.id in corrections:
            mmdd, source = corrections[r.id]
            date, url = "2026-"+mmdd, f"https://rkmusic.jp/release/{source}/"
        video = mv.get(r.id, r.video)
        if not url and not video:
            continue
        identity = ("song", r.song_id) if r.song_id else ("recording", r.id)
        track = tracks.setdefault(identity, dict(title=r.title_native, date=date, artists=[],
                                                url=url, video=video, image=r.cover_image_url))
        if r.singer not in track["artists"]:
            track["artists"].append(r.singer)
    extras = [
        ("03-25", "The Awakening", UNION, 271, "sjUtwDPvG-8"),
        ("05-08", "UNION DRIVE", UNION, 272, "YSrtTbu63Lw"),
        ("11-28", "WELCOME TO THE WILD PACK", [39], 1097, "kUIYVjoLQSw"),
        ("11-30", "同じ夜にいよう", [23], 1138, "8nv2z9xC2CM"),
        ("12-01", "PRESS PLAY", [39], 1108, "64z6jJLkk7c"),
        ("12-03", "ラメントメモリー", [27], 1122, None),
        *(("12-05", title, [13], "https://linkco.re/M6G0sTdu", None)
          for title in ("Here we go!!!", "Offbeat", "LOCKDOWN")),
        ("12-05", "MEMS", [24], "https://x.com/NUROJUNK/status/2128821632341094908", "sSMet08HbfQ"),
    ]
    for date, title, artists, source, video in extras:
        url = f"https://rkmusic.jp/release/{source}/" if isinstance(source,int) else source
        if video and any(t["video"] == video for t in tracks.values()):
            continue
        image = {1122: "/rk-mikage-lament-memory.png",
                 "https://linkco.re/M6G0sTdu": "/rk-kmnz-here-we-go.webp"}.get(source)
        tracks[url, title] = dict(date="2026-"+date, title=title, artists=artists, video=video,
                                  url=url, image=image, mvOnly=video=="sSMet08HbfQ")
    for key in ("UA7IN60dOyo", "17ZiZ6uXzew", "7L_pCWfK--s", "RgB6LBRClTA", "2eGhG0Fw1mI", "nmhQK5FR5ns", "FoKcuP4YrGM"):
        title, artists = ORIGINAL_VIDEOS[key]
        published = datetime.fromisoformat(videos[key]["snippet"]["publishedAt"])
        if published <= cutoff and not any(t["video"] == key for t in tracks.values()):
            tracks[key] = dict(date=local_date(published.isoformat()), title=title, artists=artists,
                               url=None, image=None, video=key, mvOnly=True)
    return sorted(tracks.values(), key=lambda r:r["date"], reverse=True)


# Streams that are shows, guest spots or watch-alongs rather than a collab between members.
NOT_COLLAB = re.compile(
    r"GUEST|ゲスト|3D\s*LIVE|BD\s*3D|ONE-MAN|TWO-MAN|ワンマン|ツーマン|生誕祭|冒頭無料|全編無料|"
    r"同時視聴|ミラー|watch\s*along|凸待ち|リレー", re.I)
# Words that merely contain a member alias (ネロ, モコ).
ALIAS_NOISE = re.compile(r"ハバネロ|トモコレ")


def name_patterns(session, ids):
    """Title patterns per artist: native, Korean and Latin names, aliases and unit-member aliases."""
    names = defaultdict(list)
    for r in session.execute(text("""
        SELECT id, unnest(ARRAY[name_native, name_ko, name_latin]) n FROM artists WHERE id=ANY(:ids)
        UNION ALL SELECT artist_id, alias FROM artist_aliases WHERE artist_id=ANY(:ids)
    """), {"ids": list(ids)}):
        n = unicodedata.normalize("NFKC", r.n or "").strip()
        if len(n) >= 2:
            # Latin names need word boundaries: IMI must not match LIMIT.
            names[r.id].append(rf"(?<![A-Za-z]){re.escape(n)}(?![A-Za-z])" if n.isascii() else re.escape(n))
    for i, pattern in ALIASES.items():
        names[i].append(pattern)
    return {i: re.compile("|".join(p), re.I) for i, p in names.items() if p}


# Tokens two simultaneous streams may share without being one collab: formats, debut days,
# and large external server or festival events where RK members only happen to take part.
SHARED_NOISE = re.compile(
    r"^#?(縦型歌枠|初配信|歌枠|karaoke|雑談|chat|作業用bgm|ゲーム配信|コラボ|shorts|歌雑|vtuber|vsinger|"
    r"rk ?music.*|ライブユニオン|すぺしゃりてサーバー.*|surgecity|koko芸夢祭|ガチグラ.*|minafes.*|アコースティックに溺れる.*)$", re.I)


# Confirmed viewpoints and additional participants from episode descriptions.
# A common Minecraft server or tournament hashtag alone is insufficient.
REVIEWED_COLLABS = [
    (["euaz_2u4Khk"], [32, 33, 26, 20]),
    (["BNmzwXLCPdQ"], [38, 29, 30, 40, 41]),
    (["eeeqjPYsAfM"], [12, 23, 27]),
    (["meGBIl5rSgE"], [14, 36, 19, 25, 35]),
    (["hw3hPiSHU7M"], [37, 18, 15, 34, 28]),
    (["6Sfqr53b8jM"], [18, 19, 42, 43]),  # HOOLIGANS
    (["6RF3J5s0rjg", "0x6XifhWJvo", "UnT5oYNxUW0", "PV__mHRvC8Y"], [38]),
    (["cBwOEs-Khsc", "w8p3tKKQ8Bc", "GT9yJIHhPwQ", "NVaCZ-BJ4fc"], [38]),
    (["BNQ8YK-0fw4", "6GFvzOmurAg", "qU_kPRgLVIQ", "y_ask2wl1Wk"], [18]),
    (["66LLKYWFUB8", "W2e06d440hA", "1pxQajZxXSQ", "g6Wb-mATjFE",
      "Yo094iCwWz8", "wmiQ-SmNTUw", "xLj5oPjhlpk"], [28, 35]),
    (["SgmhHQCygjI", "QpgAGJxY07I", "-ExKiz8a-vQ", "YnR7gNp8tZQ"], []),
    (["IxlVxabeXG4", "_2Y0SSSMGMs", "P7TEModoBUw", "Gk6yqoRdamE"], []),
    (["UhKP8yooIkw", "KhlylnT0F8w", "A7TD6ZCwo7c", "9KNVDifcRCI", "rFZGH7VmfS4",
      "I8DPog-cNYM", "Nc7wN-QwmNY", "4IgRh4zWg6Y", "Na4E6nS6D-8", "Npf-Y6ay_aE",
      "xlad7vgk-wc"], [41]),
    (["FtGjwDHKkOA", "Q7Y1H7qllac", "oKmGQoxlgTo", "_fdrAuHQBy0", "7OpOdEDhhWI",
      "7wlCIDErA-c", "pgMv9WrZEXI", "bxYMCoXEGng"], []),
    (["BBbWNVtiXyA", "R1NbmptFufo"], [40]),
    (["txwJQKFD9ro", "UcsKqhpklHg", "mruT-TT277g", "BZi5CCtZEk8", "rpLLsj2ybKw"], [12]),
    (["ftam-8DeYCI", "O7-QNRp_fzQ", "JTzsSTqSKPk"], [29]),
    (["1f8_2BVxsGQ", "42ti1LdtGHo", "qw5Kx4NO6C4"], [29]),
    (["FuG5q3FFRSw", "jF6pepfr_xw"], [40]),
    (["8-wFUPUPJRI", "lGy8ScBj9sE", "I5uCJLIVwmU", "KZj1iIi_jjM"], [18]),
]


def reviewed_collabs(streams):
    by_id = {s["video"]: s for s in streams}
    events = []
    for keys, guests in REVIEWED_COLLABS:
        rows = [by_id[key] for key in keys if key in by_id]
        if not rows:
            continue
        people = set(guests).union(*(row["artists"] for row in rows))
        for unit, members in MEMBERS.items():
            if people.intersection(members):
                people.discard(unit)
        if len(people) < 2 or any(people.issubset(members) for members in MEMBERS.values()):
            continue
        events.append(dict(date=rows[0]["date"], artists=sorted(people), singing=False,
                           streams=[{k: row[k] for k in ("video", "title", "artists")} for row in rows]))
    return events


def shared_tokens(title):
    """Hashtags and bracketed game or event names, e.g. #RKVRC部 or VRChat."""
    tags = {t.lower() for t in re.findall(r"#[^\s#【】《》()（）]+", title)}
    parts = {p.strip().lower() for seg in re.findall(r"[【《\[]([^】》\]]+)[】》\]]", title)
             for p in re.split(r"[/／|｜]", seg)}
    parts = {p for p in parts if len(p) >= 4 and not re.search(r"視点|rk ?music", p)}
    return {t for t in tags | parts if not SHARED_NOISE.match(t)}


def collabs(session, videos, streams, ids):
    """Group public streams where members of different RK Music acts appear together.

    A stream joins a collab when its title names a member outside the host's own act, or when
    a stream of another act starts within 45 minutes and shares a hashtag or game name (each
    point of view of #RKVRC部 often names only its own host). Streams of one collab on several
    channels become one event: they start within three hours and each host is named in the
    other's title, or they are linked by such a shared token.
    """
    unit = {m: g for g, members in MEMBERS.items() for m in members} | {g: g for g in MEMBERS}
    act = lambda i: unit.get(i, i)
    acts = lambda people: {act(i) for i in people}
    patterns = name_patterns(session, ids)
    events = reviewed_collabs(streams)
    reviewed = {s["video"] for event in events for s in event["streams"]}
    items = []
    for stream in streams:
        if stream["video"] in reviewed:
            continue
        title = unicodedata.normalize("NFKC", stream["title"])
        if NOT_COLLAB.search(title) or stream["video"] in ONLINE:
            continue
        tokens = shared_tokens(title)
        title = ALIAS_NOISE.sub(" ", title)
        # Japanese names are often spaced (水瀬 凪); Latin names keep their spaces for boundaries.
        packed = re.sub(r"(?<=[^ -~])\s+(?=[^ -~])", "", title)
        named = {i for i, p in patterns.items() if p.search(title) or p.search(packed)}
        # Prefer a named member over their unit name.
        named -= {act(i) for i in named if act(i) != i}
        hosts = set(stream["artists"])
        people = hosts | {i for i in named if act(i) not in acts(hosts) or i not in MEMBERS}
        people -= {act(i) for i in people if act(i) != i}
        start = datetime.fromisoformat(videos[stream["video"]]["liveStreamingDetails"]["actualStartTime"])
        items.append(dict(start=start, people=people, hosts=hosts, tokens=tokens, stream=stream,
                          named=bool(acts(named) - acts(hosts))))
    items.sort(key=lambda f: f["start"])
    parent = list(range(len(items)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(items):
        for j in range(i + 1, len(items)):
            b = items[j]
            gap = b["start"] - a["start"]
            if gap > timedelta(hours=3):
                break
            if acts(a["hosts"]) & acts(b["hosts"]):
                continue
            mutual = (a["named"] and b["named"] and acts(a["hosts"]) <= acts(b["people"])
                      and acts(b["hosts"]) <= acts(a["people"]))
            if mutual or (gap <= timedelta(minutes=45) and a["tokens"] & b["tokens"]):
                parent[root(j)] = root(i)
    groups = defaultdict(list)
    for i, item in enumerate(items):
        groups[root(i)].append(item)
    for group in groups.values():
        people = set().union(*(g["people"] for g in group))
        people -= {act(i) for i in people if act(i) != i}
        if len(acts(people)) < 2 or not (len(group) > 1 or group[0]["named"]):
            continue
        events.append(dict(date=group[0]["stream"]["date"], artists=sorted(people),
                           singing=any(g["stream"]["singing"] for g in group),
                           streams=[dict(video=g["stream"]["video"], title=g["stream"]["title"],
                                         artists=g["stream"]["artists"]) for g in group]))
    return sorted(events, key=lambda e: e["date"], reverse=True)


def build_catalog(session, videos, cutoff):
    people = {r.id:r for r in session.execute(text("""
        SELECT a.id,a.name_native,a.name_ko,a.debut_date FROM artists a
        JOIN agencies g ON a.agency_id=g.id WHERE g.name_native='RK Music'
        AND a.archived_at IS NULL AND (a.show_in_catalog OR a.id=ANY(:groups))
        ORDER BY a.name_native
    """), {"groups": [11,*MEMBERS]})}
    debuts = [dict(date=people[i].debut_date.isoformat(), id=i, members=MEMBERS.get(i, [i]),
                   url=f"https://rkmusic.jp/artist/{page}/") for i,page in DEBUTS]
    streams = [s for s in stream_rows(session, videos, cutoff) if s["artists"] != [11]]
    totals = defaultdict(lambda: [0]*12)
    singing = defaultdict(lambda: [0]*12)
    for stream in streams:
        month = int(stream["date"][5:7])-1
        for artist in stream["artists"]:
            totals[artist][month] += 1
            singing[artist][month] += int(stream["singing"])
    artists = [dict(id=i,name=r.name_native,ko=r.name_ko,group=next(
        (g for g, members in MEMBERS.items() if i in members),None),
        all=totals[i],singing=singing[i]) for i,r in people.items() if i not in (21,31,11)]
    catalog = dict(artists=artists, shows=program(session), debuts=debuts,
                   collabs=collabs(session, videos, streams, [a["id"] for a in artists]),
                   releases=releases(session,cutoff,videos), streams=len(streams),
                   singing=sum(s["singing"] for s in streams))
    return catalog, streams

