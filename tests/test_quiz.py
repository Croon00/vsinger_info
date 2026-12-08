import random

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routers import quiz as router_module
from app.db.catalog_session import get_catalog_session
from app.services import quiz


def test_song_vector_from_recommend_tags():
    assert quiz.song_vector(['jpop', 'calm', 'melancholic', 'acoustic', 'band', 'ballad']) == [-1, 1, 1, -1]
    # Anime tie-ins count as anime even when also tagged J-POP; mixed sides balance out.
    assert quiz.song_vector(['anime', 'jpop', 'upbeat', 'bright', 'melancholic', 'band', 'electronic']) == [1, 0, -1, 0]
    assert quiz.song_vector(['high_notes']) == [None, None, None, None]
    assert quiz.song_code([1, 0, -1, None]) == 'U-A-'


def test_original_taste_ranking_uses_audio_axes_and_excludes_blocked_videos(monkeypatch):
    from app.services import quiz_room_pool

    def song(song_id, tags, credits):
        return dict(song_id=song_id, title=str(song_id), title_ko=None, artist_name='Singer',
                    video_id=f'Video{song_id:06}', credited_artist_ids=credits, tags=list(tags))

    matching = ['calm', 'bright', 'piano']
    candidates = {
        1: song(1, matching, [10]), 2: song(2, matching, [10]), 3: song(3, matching, [10, 20]),
        4: song(4, ['bright', 'piano'], [20]), 5: song(5, ['vocaloid'], [30]),
        6: song(6, ['upbeat', 'electronic'], [40]), 7: song(7, matching, [50]),
        8: song(8, ['upbeat', 'electronic'], [20]), 9: song(9, ['upbeat', 'electronic'], [20]),
    }
    candidates[2]['tags'].append('style-jazz-jazz')
    monkeypatch.setattr(quiz.utawaku_recommend, 'load_index', lambda _, source: {'songs': candidates})
    monkeypatch.setattr(quiz_room_pool, 'unplayable_videos', lambda: {'Video000007'})
    monkeypatch.setattr(quiz.repository, 'artists', lambda _, ids: {
        artist_id: dict(id=artist_id, name=str(artist_id)) for artist_id in ids
    })
    artists, matched = quiz.taste_original_matches(None, [-1, -1, 1, -1])
    assert (artists, matched) == quiz.taste_original_matches(None, [-1, -1, -1, -1])
    assert [artist['id'] for artist in artists] == [10, 20]
    assert artists[0]['similarity'] > artists[1]['similarity']
    assert [song['recording_id'] for song in artists[0]['songs']] == [1, 2, 3]
    assert [row['recording_id'] for row in matched] == [1, 2, 4]
    assert matched[0]['matched_axes'] == ['energy', 'mood', 'sound']
    assert matched[2]['matched_axes'] == ['mood', 'sound']
    _, preferred = quiz.taste_original_matches(None, [-1, -1, 1, -1], ['style-jazz-jazz'] * 2)
    assert [song['recording_id'] for song in preferred] == [2, 1, 4]
    assert preferred[0]['styles'] == ['재즈']
    assert quiz._style_preferences(['style-jazz-jazz'], {'style-jazz-jazz'}) == {'style-jazz-jazz': .5}
    assert all(not row['matched_axes'] for row in quiz.taste_original_matches(None, [0, 0, 1, 0])[1])

    def unavailable(*_):
        raise quiz.utawaku_recommend.TagCatalogUnavailable

    monkeypatch.setattr(quiz.utawaku_recommend, 'load_index', unavailable)
    assert quiz.taste_original_matches(None, [-1, -1, 1, -1]) == ([], [])


def test_type_code():
    assert quiz.type_code([-0.2, 0.5, 0.0, -1]) == 'CMJR'
    assert quiz.type_code([1, -1, -1, 1]) == 'UBAE'


def test_profiles_are_relative_to_other_artists():
    vectors = {1: [-1, 1, 1, -1], 2: [1, -1, -1, 1], 3: [None] * 4}
    counts = [(10, 1, 40), (10, 2, 10),   # mostly calm ballads
              (11, 1, 10), (11, 2, 40),   # mostly upbeat
              (12, 1, 25), (12, 2, 25), (12, 3, 99),  # untagged-axis songs are ignored
              (13, 2, 5)]                 # too few performances to profile
    profiles, totals = quiz.build_profiles(counts, vectors, min_labeled=30)
    assert set(profiles) == {10, 11, 12} and totals[13] == 5 and totals[12] == 50
    assert profiles[10][0] < 0 < profiles[11][0] and abs(profiles[12][0]) < 1e-9
    assert all(-1 <= value <= 1 for profile in profiles.values() for value in profile)


def test_similarity_bounds():
    assert quiz.similarity([1, 1, 1, 1], [0.5, 0.5, 0.5, 0.5]) == 1
    assert quiz.similarity([1, 1, 1, 1], [-1, -1, -1, -1]) == 0
    assert quiz.similarity([1, 0, 0, 0], [0, 0, 0, 0]) == 0.5


def test_hikigatari_preference_reweights_matches():
    user, close, far = [1, 1, 1, 1], [0.5, 0.5, 0.5, 0.5], [0.4, 0.5, 0.5, 0.5]
    # No preference: only the four axes count
    assert quiz.match_score(user, close, 0, share=0.9) == quiz.similarity(user, close)
    # Liking 弾き語り lifts a mostly-弾き語り singer above a slightly closer one who never does it
    assert quiz.match_score(user, far, 1, share=0.9) > quiz.match_score(user, close, 1, share=0)
    # Preferring backing tracks does the opposite
    assert quiz.match_score(user, far, -1, share=0.9) < quiz.match_score(user, close, -1, share=0)
    assert 0 <= quiz.match_score(user, [-1, -1, -1, -1], -1, share=1) <= 1


def test_hard_distractors_prefer_same_song_then_agency():
    pool = [dict(id=i, agency='A' if i < 5 else 'B') for i in range(1, 10)]
    answer = pool[0]
    hard = quiz.choose_distractors(answer, pool, 'hard', {7, 8}, random.Random(1))
    assert len(hard) == 3 and {7, 8} <= {a['id'] for a in hard} and answer not in hard
    normal = quiz.choose_distractors(answer, pool, 'normal', {7, 8}, random.Random(1))
    assert all(a['agency'] == 'A' for a in normal)
    easy = quiz.choose_distractors(answer, pool, 'easy', set(), random.Random(1))
    assert len({a['id'] for a in easy}) == 3


def test_collab_streams_are_detected():
    names = [(1, 'ヨミ'), (2, 'HACHI'), (3, 'VESPERBELL'), (4, 'えん'), (5, 'shin'), (6, '水瀬 凪'), (7, 'MOCO'), (8, 'HONK THE HORN')]
    patterns = quiz.name_patterns(names)
    groups = {(3, 1), (8, 7)}
    collab = lambda title, singer, hosts=(): quiz.is_collab(title, [singer], list(hosts), patterns, groups)
    assert collab('【歌枠】ヨミと歌うぞ～～！！【HACHI 】', 2)
    assert collab('【3D歌枠】#よみなせ【VESPERBELLヨミ,水瀬 凪/RK Music】', 6)
    assert collab('【コラボ歌枠】SPECIAL COLLABO', 9)
    assert collab('【歌枠】花占いとか信じるタイプです【#ヨミネロ】', 1)  # pair hashtag
    assert collab('【歌枠】', 9, hosts=[9, 2])
    assert not collab('【歌枠】ゴリラ【VESPERBELL ヨミ】', 1)  # own group name
    assert not collab('【歌枠】HONK THE HORN', 7, hosts=[8, 7])  # unit stream
    assert not collab('【歌枠】おうえんソング', 9)  # short hiragana name skipped
    assert not collab('Brave Shine 歌枠', 9)  # latin names match whole words only
    assert not collab('【#色づく夜の歌枠リレー】', 9)  # relays are solo streams


def test_singer_round_mixes_sections_and_bounds_clips(monkeypatch):
    artists = [dict(id=i, name=str(i), name_ko=None, avatar_url=None, agency=None) for i in range(1, 8)]
    monkeypatch.setattr(quiz, 'singer_pool', lambda _: artists)
    monkeypatch.setattr(quiz, 'collab_archives', lambda _: [])
    base = dict(archive_id=1, song_id=1, video_id='abcdefghijk', broadcast_at=None,
                start_seconds=100, end_seconds=280)
    rows = [dict(base, performance_id=i, artist_id=i) for i in range(1, 4)]
    rows.extend([
        dict(base, performance_id=4, artist_id=4, next_start_seconds=112),
        dict(base, performance_id=5, artist_id=5, end_seconds=None),
        dict(base, performance_id=6, artist_id=6, video_duration_seconds=113),
        dict(base, performance_id=7, artist_id=7, end_seconds=None, next_start_seconds=600),
    ])
    rows8 = dict(base, performance_id=8, artist_id=8, end_seconds=None, next_start_seconds=600, song_seconds=250)
    monkeypatch.setattr(quiz.repository, 'random_performances', lambda *_: rows)
    monkeypatch.setattr(quiz.repository, 'song_singers', lambda *_: {})
    monkeypatch.setattr(quiz.repository, 'songs', lambda *_: {
        1: dict(id=1, title='Song', title_ko=None, original_artist=None),
    })

    # normal: 60 s windows; a 180 s song leaves 120 s to place the start (beginning, middle, near the end)
    questions = quiz.singer_round(None, count=7, rng=random.Random(7))['questions']
    by_id = {q['performance_id']: q for q in questions}
    qualified = [q for q in questions if q['playback_end_seconds'] - q['start_seconds'] >= 60 + 15]
    assert sorted(q['clip_start_seconds'] for q in qualified[:3]) == [100, 160, 208]
    assert all(q['start_seconds'] == 100 for q in questions)
    assert all(q['listen_seconds'] == 60 for q in qualified)
    assert all(q['clip_start_seconds'] + q['listen_seconds'] <= q['playback_end_seconds'] for q in questions)
    assert by_id[4]['end_seconds'] == 280
    assert [(by_id[i]['clip_start_seconds'], by_id[i]['playback_end_seconds'], by_id[i]['listen_seconds'])
            for i in (4, 5, 6)] == [(100, 112, 12), (100, 160, 60), (100, 113, 13)]
    assert by_id[7]['playback_end_seconds'] == 280
    # A known recording length replaces the 180 s guess
    assert quiz._singer_playback_end(rows8) == 350

    # hard: 30 s windows reach further toward the end; easy: 2 min windows
    hard = quiz.singer_round(None, difficulty='hard', count=7, rng=random.Random(7))['questions']
    hard = [q for q in hard if q['performance_id'] <= 3]
    assert sorted(q['clip_start_seconds'] for q in hard) == [100, 175, 235]
    assert all(q['listen_seconds'] == 30 for q in hard)
    easy = quiz.singer_round(None, difficulty='easy', count=7, rng=random.Random(7))['questions']
    easy = [q for q in easy if q['performance_id'] <= 3]
    assert sorted(q['clip_start_seconds'] for q in easy) == [100, 130, 154]
    assert all(q['listen_seconds'] == 120 for q in easy)


def client(monkeypatch, **fakes):
    for name, fake in fakes.items():
        monkeypatch.setattr(router_module.service, name, fake)
    app = FastAPI()
    app.include_router(router_module.router, prefix='/api')
    app.dependency_overrides[get_catalog_session] = lambda: None
    return TestClient(app)


def test_routes_validate_scores_and_report_small_pools(monkeypatch):
    def fail(*args, **kwargs):
        raise quiz.QuizUnavailable('not_enough_artists')

    api = client(monkeypatch, singer_round=fail)
    assert api.get('/api/quiz/taste/result', params=dict(energy=2, mood=0, origin=0, sound=0)).status_code == 422
    assert api.get('/api/quiz/taste/result',
                   params=dict(energy=0, mood=0, origin=0, sound=0, hikigatari=1.5)).status_code == 422
    assert api.get('/api/quiz/taste/result',
                   params=dict(energy=0, mood=0, origin=0, sound=0, style='unrecognized')).status_code == 422
    assert api.get('/api/quiz/singer/round', params=dict(difficulty='extreme')).status_code == 422
    assert api.get('/api/quiz/singer/round', params=dict(count=31)).status_code == 422
    response = api.get('/api/quiz/singer/round', params=dict(agency='Tiny'))
    assert response.status_code == 422 and response.json()['detail'] == 'not_enough_artists'


def test_taste_result_exposes_original_songs_alongside_existing_result(monkeypatch):
    original = dict(recording_id=1, title='Release', artist_name='Singer', video_id='Video000001',
                    matched_axes=['sound'])
    scores = dict(energy=0, mood=0, origin=0, sound=1)
    api = client(monkeypatch, taste_result=lambda *_: dict(
        type_code='UMJE', scores=scores, artists=[], songs=[], analyzed_artists=0,
        analyzed_songs=0, original_songs=[original],
        original_artists=[dict(id=2, name='Singer', similarity=.8, songs=[original])],
    ))
    body = api.get('/api/quiz/taste/result', params=scores).json()
    assert body['original_songs'] == [{**original, 'title_ko': None, 'styles': []}]
    assert body['original_artists'][0]['songs'] == body['original_songs']
    assert body['songs'] == []


def test_round_route_returns_questions(monkeypatch):
    artist = dict(id=1, name='A', name_ko=None, avatar_url=None, agency=None)
    question = dict(performance_id=5, archive_id=6, video_id='abcdefghijk', start_seconds=60, end_seconds=None,
                    clip_start_seconds=120, playback_end_seconds=160,
                    broadcast_at=None, song=dict(id=3, title='Song'), choices=[artist, {**artist, 'id': 2}],
                    answer_id=1)
    seen = {}

    def fake(session, **kwargs):
        seen.update(kwargs)
        return dict(difficulty=kwargs['difficulty'], questions=[question])

    response = client(monkeypatch, singer_round=fake).get(
        '/api/quiz/singer/round', params=[('difficulty', 'hard'), ('agency', 'X'), ('agency', 'Y')])
    assert response.status_code == 200 and response.json()['questions'][0]['answer_id'] == 1
    assert response.json()['questions'][0]['start_seconds'] == 60
    assert response.json()['questions'][0]['clip_start_seconds'] == 120
    assert response.json()['questions'][0]['playback_end_seconds'] == 160
    assert seen == dict(difficulty='hard', count=10, agencies=['X', 'Y'], source='utawaku')


def test_cover_route_passes_source_and_allows_unmatched_songs(monkeypatch):
    artist = dict(id=1, name='A', name_ko=None, avatar_url=None, agency=None)
    question = dict(source='cover', cover_id=9, video_id='abcdefghijk', video_title='Song / A cover', start_seconds=0,
                    end_seconds=200, clip_start_seconds=15, playback_end_seconds=195, listen_seconds=30,
                    song=None, choices=[artist, {**artist, 'id': 2}], answer_id=1)
    seen = {}

    def fake(session, **kwargs):
        seen.update(kwargs)
        return dict(difficulty=kwargs['difficulty'], source=kwargs['source'], questions=[question])

    api = client(monkeypatch, singer_round=fake)
    response = api.get('/api/quiz/singer/round', params=dict(source='cover'))
    body = response.json()
    assert response.status_code == 200 and body['source'] == 'cover' and seen['source'] == 'cover'
    assert body['questions'][0]['song'] is None and body['questions'][0]['performance_id'] is None
    assert api.get('/api/quiz/singer/round', params=dict(source='live')).status_code == 422


def test_cover_clip_skips_intro_and_outro():
    rng = random.Random(1)
    positions = []
    starts = [quiz.cover_clip(240, 30, rng, positions) for _ in range(3)]
    assert {end for _, end in starts} == {235}
    assert sorted(start for start, _ in starts) == [15, 15 + int(190 * 0.5), 15 + int(190 * 0.9)]
    # Short video: the intro skip shrinks so the full listening time still fits.
    assert quiz.cover_clip(100, 120, random.Random(1), []) == (0, 95)
    assert quiz.cover_clip(140, 120, random.Random(1), []) == (15, 135)


def test_cover_round_uses_cover_pool(monkeypatch):
    artists = [dict(id=i, name=str(i), name_ko=None, avatar_url=None, agency=None) for i in range(1, 6)]
    covers = {i: [dict(cover_id=i * 10, video_id='abcdefghijk', title=f'Song / {i}', published_at=None,
                       duration=200, song_id=7 if i < 3 else None)] for i in range(1, 6)}
    monkeypatch.setattr(quiz, 'cover_singer_pool', lambda _: artists)
    monkeypatch.setattr(quiz, 'cover_data', lambda _: covers)
    monkeypatch.setattr(quiz.repository, 'songs', lambda *_: {7: dict(id=7, title='Song', title_ko=None, original_artist=None)})
    result = quiz.singer_round(None, difficulty='hard', count=5, source='cover', rng=random.Random(3))
    assert result['source'] == 'cover' and len(result['questions']) == 5
    for question in result['questions']:
        assert question['source'] == 'cover' and question['listen_seconds'] == 30
        assert (question['song'] is not None) == (question['answer_id'] < 3)
        if question['answer_id'] < 3:  # hard: the other singer of the same song is a choice
            assert {c['id'] for c in question['choices']} >= {1, 2}


def test_song_genres_prefer_anime_and_vocaloid_over_jpop(monkeypatch):
    assert quiz.song_genres(['jpop', 'upbeat']) == {'jpop'}
    assert quiz.song_genres(['anime', 'jpop']) == {'anime'}
    assert quiz.song_genres(['vocaloid', 'anime', 'jpop']) == {'anime', 'vocaloid'}
    assert quiz.song_genres(['western']) == set()
    monkeypatch.setattr(quiz.utawaku_recommend, 'tag_catalog', lambda: ('test', {
        1: ('Anime', ['anime', 'jpop']), 2: ('Pop', ['jpop']), 3: ('Other', ['western'])}))
    assert quiz.song_genre_map() == {1: frozenset({'anime'}), 2: frozenset({'jpop'})}
