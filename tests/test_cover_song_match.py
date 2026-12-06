from app.services.cover_song_match import build_title_index, match_title
from app.services import utawaku_recommend as svc

SONGS = [
    dict(id=1, title_native='ヴァンパイア', title_latin=None, artists=['DECO*27']),
    dict(id=2, title_native='花に亡霊', title_latin=None, artists=['ヨルシカ']),
    dict(id=3, title_native='粉雪', title_latin='konayuki', artists=['レミオロメン']),
    dict(id=4, title_native='嘘', title_latin=None, artists=['シド']),
    dict(id=5, title_native='嘘', title_latin=None, artists=['西野カナ']),
]
INDEX = build_title_index(SONGS)


def test_segment_and_artist_matches():
    assert match_title('花に亡霊 Covered by nayuta 歌ってみた', INDEX) == 2
    assert match_title('粉雪（konayuki） - レミオロメン // covered by 松永依織', INDEX) == 3
    assert match_title('【歌ってみた】ヴァンパイア / DECO*27 covered by X', INDEX) == 1
    assert match_title('嘘 / シド (Cover)', INDEX) == 4  # same title, artist decides


def test_no_guessing():
    # title only inside a longer word, no artist name: not the shorter song
    assert match_title('きゅんっ！ヴァンパイアガール covered by 夢川かなう', INDEX) is None
    assert match_title('嘘 (Cover)', INDEX) is None  # two songs share the title
    assert match_title('【NEW COVER】12月6日予定', INDEX) is None


def test_cover_rows_count_per_singer_and_song():
    rows = [dict(cover_id=10, title='花に亡霊 / ヨルシカ cover', artist_id=7, name='A', name_ko=None, agency=None),
            dict(cover_id=11, title='花に亡霊 (cover)', artist_id=7, name='A', name_ko=None, agency=None),
            dict(cover_id=12, title='unknown song cover', artist_id=7, name='A', name_ko=None, agency=None)]
    counts, pseudo, stats = svc.cover_count_rows(rows, SONGS, song_tags={2: ['jpop']})
    assert counts == [dict(artist_id=7, name='A', name_ko=None, agency=None, song_id=2, n=2, hiki=0)]
    assert pseudo == {} and stats == dict(covers=3, matched_covers=2, title_tagged_covers=0)


def test_title_tags_cover_songs_outside_the_master():
    rows = [dict(cover_id=1, video_id='aaaaaaaaaaa', title='Shape of You - Ed Sheeran Covered by A',
                 artist_id=7, name='A', name_ko=None, agency=None),
            dict(cover_id=2, video_id='bbbbbbbbbbb', title='Shape of You / B (cover)',
                 artist_id=8, name='B', name_ko=None, agency=None),
            dict(cover_id=3, video_id='ccccccccccc', title='Cover Album XFD', artist_id=8, name='B',
                 name_ko=None, agency=None)]
    item = dict(is_song=True, song='Shape of You', artist='Ed Sheeran', tags=['western', 'upbeat'])
    title_tags = {'aaaaaaaaaaa': dict(item, video_id='aaaaaaaaaaa'), 'bbbbbbbbbbb': dict(item, video_id='bbbbbbbbbbb'),
                  'ccccccccccc': dict(video_id='ccccccccccc', is_song=False, song=None, artist=None, tags=[])}
    counts, pseudo, stats = svc.cover_count_rows(rows, SONGS, title_tags=title_tags)
    assert list(pseudo) == [-1] and pseudo[-1]['tags'] == ['western', 'upbeat']
    assert sorted((r['artist_id'], r['song_id']) for r in counts) == [(7, -1), (8, -1)]  # one shared pseudo song
    assert stats['title_tagged_covers'] == 2


def test_singer_name_containing_a_song_title_is_ignored():
    index = build_title_index(SONGS + [dict(id=6, title_native='セレナーデ', title_latin=None, artists=['なとり'])])
    singer = ['セレナーデ・オックスブラッド']
    assert match_title('【歌ってみた】1000年生きてる / いよわ - セレナーデ・オックスブラッド(cover)', index, singer) is None
    assert match_title('【歌ってみた】セレナーデ / なとり - セレナーデ・オックスブラッド(cover)', index, singer) == 6


def test_titles_with_inner_separators_match():
    index = build_title_index(SONGS + [
        dict(id=7, title_native='LA・LA・LA LOVE SONG', title_latin=None, artists=['久保田利伸']),
        dict(id=8, title_native='渡月橋 〜君 想ふ〜', title_latin=None, artists=['倉木麻衣']),
        dict(id=9, title_native='Butter-Fly', title_latin=None, artists=['和田光司']),
        dict(id=10, title_native='秘密', title_latin=None, artists=['Aki']),
    ])
    assert match_title('【歌ってみた】「LA・LA・LA LOVE SONG / 久保田利伸」 covered by 春猿火', index, ['春猿火']) == 7
    assert match_title('渡月橋〜君想ふ〜 / 久遠たま (Cover)', index, ['久遠たま']) == 8
    assert match_title('【歌ってみた】Butter-Fly / 和田光司【水瓶ミア/VTuber】', index, ['水瓶ミア']) == 9
    # The retry is only for titles that contain ・ ~ -; a shorter title inside a longer one still does not match.
    assert match_title('【歌ってみた】鼓動の秘密 covered by 花譜', index, ['花譜']) is None
    assert match_title('きゅんっ！ヴァンパイアガール covered by 夢川かなう', index) is None
