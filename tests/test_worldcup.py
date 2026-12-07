from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routers import worldcup as router_module
from app.core.config import settings
from app.db.catalog_session import get_catalog_session
from app.schemas.worldcup import WorldcupSubmission
from app.services.worldcup import AddressLimiter, SubmissionRejected, check_pace, validate_bracket


def video(n):
    return f'vid{n:08d}'


def bracket(size=16, seconds=600, **extra):
    """A complete bracket where the left song always wins."""
    matches, alive, remaining = [], [video(n) for n in range(size)], size
    while remaining >= 2:
        winners = []
        for i in range(0, remaining, 2):
            matches.append(dict(round=remaining, winner=alive[i], loser=alive[i + 1]))
            winners.append(alive[i])
        alive, remaining = winners, remaining // 2
    return dict(submission_id=str(uuid4()), client_id=str(uuid4()), scope_kind='agency', scope_label='Label',
                size=size, duration_seconds=seconds, matches=matches, **extra)


@pytest.mark.parametrize('size', [8, 16, 32, 64, 128])
def test_complete_brackets_validate(size):
    first, champion = validate_bracket(WorldcupSubmission(**bracket(size)))
    assert len(first) == size and champion == video(0)


@pytest.mark.parametrize('tamper, reason', [
    (lambda b: b['matches'].append(dict(b['matches'][0])), 'match_count'),
    (lambda b: b['matches'].reverse(), 'round_order'),
    (lambda b: b['matches'][1].update(loser=video(0)), 'duplicate_song'),
    (lambda b: b['matches'][8].update(winner=video(3)), 'pairing'),  # round two must pair round-one winners
    (lambda b: b['matches'][-1].update(winner=video(15), loser=video(14)), 'pairing'),
])
def test_tampered_brackets_are_rejected(tamper, reason):
    data = bracket(16)
    tamper(data)
    with pytest.raises(SubmissionRejected, match=reason):
        validate_bracket(WorldcupSubmission(**data))


def test_pace_and_address_window():
    with pytest.raises(SubmissionRejected, match='too_fast'):
        check_pace(WorldcupSubmission(**bracket(16, seconds=14)))
    check_pace(WorldcupSubmission(**bracket(16, seconds=15)))
    limiter = AddressLimiter(limit=2, window=10)
    assert limiter.allow('a', 0) and limiter.allow('a', 1) and not limiter.allow('a', 2)
    assert limiter.allow('b', 2) and limiter.allow('a', 11.5)


@pytest.fixture
def api(monkeypatch):
    app = FastAPI()
    app.include_router(router_module.router, prefix='/api')
    state = SimpleNamespace(ready=True, runs={}, stats_calls=[], official=None, recent=0, commits=0, kinds=[])

    class FakeSession:
        def commit(self):
            state.commits += 1

    app.dependency_overrides[router_module.write_session] = lambda: FakeSession()
    app.dependency_overrides[get_catalog_session] = lambda: FakeSession()
    repo = router_module.repository
    monkeypatch.setattr(repo, 'ready', lambda session: state.ready)
    monkeypatch.setattr(repo, 'submission_run', lambda session, sid: state.runs.get(sid))

    def insert(session, submission, champion, is_local):
        run = SimpleNamespace(id=len(state.runs) + 1, is_local=is_local, champion=champion,
                              song_kind=submission.song_kind)
        state.runs[submission.submission_id] = run
        return run.id
    monkeypatch.setattr(repo, 'insert_run', insert)
    def playable(session, ids, kind):
        state.kinds.append(kind)
        return state.official if state.official is not None else set(ids)
    monkeypatch.setattr(repo, 'playable_videos', playable)
    monkeypatch.setattr(repo, 'recent_client_runs', lambda session, client: state.recent)

    def stats(session, **kwargs):
        state.stats_calls.append(kwargs)
        item = dict(video_id=video(0), title='Song', appearances=1, championships=1, championship_rate=1.0,
                    match_wins=4, match_losses=0, match_win_rate=1.0)
        return dict(items=[item], total=1, offset=kwargs.get('offset', 0), limit=kwargs.get('limit', 50), total_runs=1)
    monkeypatch.setattr(repo, 'stats', stats)
    monkeypatch.setattr(router_module, 'address_limiter', AddressLimiter(limit=1000))
    monkeypatch.setattr(settings, 'api_key', 'fixture')
    with TestClient(app, headers={'X-API-Key': 'fixture'}) as client:
        yield client, state


def test_submit_stores_once_and_flags_local_runs(api):
    client, state = api
    data = bracket(16)
    response = client.post('/api/worldcup/results', json=data, headers={'X-UtaMowa-Client': 'local-dev'})
    assert response.status_code == 201, response.text
    assert response.json()['winner']['championships'] == 1 and state.commits == 1
    run = next(iter(state.runs.values()))
    assert run.is_local is True and run.champion == video(0)
    assert state.stats_calls[-1]['include_local'] is True
    again = client.post('/api/worldcup/results', json=data)
    assert again.status_code == 200 and again.json()['duplicate'] is True and len(state.runs) == 1
    public = client.post('/api/worldcup/results', json=bracket(8, seconds=7))
    assert public.status_code == 201 and list(state.runs.values())[-1].is_local is False
    assert state.kinds[-1] == 'original' and state.stats_calls[-1]['song_kind'] == 'original'
    cover = client.post('/api/worldcup/results', json=bracket(8, seconds=7, song_kind='cover'))
    assert cover.status_code == 201 and list(state.runs.values())[-1].song_kind == 'cover'
    assert state.kinds[-1] == 'cover' and state.stats_calls[-1]['song_kind'] == 'cover'
    assert client.post('/api/worldcup/results', json=bracket(16, song_kind='live')).status_code == 422


def test_submit_rejections(api):
    client, state = api
    assert client.post('/api/worldcup/results', json=bracket(16, seconds=3)).json()['detail'] == 'invalid_bracket:too_fast'
    state.official = {video(n) for n in range(15)}
    assert client.post('/api/worldcup/results', json=bracket(16)).json()['detail'] == 'invalid_bracket:unknown_song'
    state.official, state.recent = None, 20
    assert client.post('/api/worldcup/results', json=bracket(16)).status_code == 429
    state.recent = 0
    assert client.post('/api/worldcup/results', json={**bracket(16), 'size': 12}).status_code == 422
    assert client.post('/api/worldcup/results', json={**bracket(16), 'extra': 1}).status_code == 422
    state.ready = False
    assert client.post('/api/worldcup/results', json=bracket(16)).status_code == 503
    assert not state.runs


def test_stats_parameters_and_local_visibility(api):
    client, state = api
    response = client.get('/api/worldcup/stats', params=[('agency', 'Label'), ('order', 'match_win_rate'),
                                                         ('video_ids', video(2)), ('video_ids', video(1)),
                                                         ('min_appearances', '3'), ('limit', '10')])
    assert response.status_code == 200, response.text
    assert response.headers['cache-control'] == 'private, no-store'
    assert state.stats_calls[-1] == dict(include_local=False, song_kind='original', agency='Label',
                                         video_ids=[video(1), video(2)], order='match_win_rate',
                                         min_appearances=3, offset=0, limit=10)
    client.get('/api/worldcup/stats?song_kind=cover')
    assert state.stats_calls[-1]['song_kind'] == 'cover'
    assert client.get('/api/worldcup/stats?song_kind=live').status_code == 422
    client.get('/api/worldcup/stats', headers={'X-UtaMowa-Client': 'local-dev'})
    assert state.stats_calls[-1]['include_local'] is True
    for query in ['order=bad', 'video_ids=short', 'limit=0', 'min_appearances=0']:
        assert client.get('/api/worldcup/stats?' + query).status_code == 422
    state.ready = False
    assert client.get('/api/worldcup/stats').status_code == 503


def test_pool_summary_counts_each_song_once_per_artist_and_agency():
    from app.services.worldcup_pool import summarize
    artists = [(1, 'A', 'Label'), (2, 'B', 'Label'), (3, 'C', 'Other'), (4, 'Group', 'Label')]
    entries = [dict(artist_name='A'), dict(artist_name='A · B'), dict(artist_name='C · A'),
               dict(artist_name='Group'), dict(artist_name='Unknown'), dict(artist_name='')]
    result = summarize(entries, artists)
    assert result['total'] == 6
    assert result['artists'] == [dict(id=1, count=3), dict(id=2, count=1), dict(id=3, count=1), dict(id=4, count=1)]
    assert result['agencies'] == [dict(name='Label', count=4), dict(name='Other', count=1)]


def test_pool_summary_endpoint_caches_per_kind(api, monkeypatch):
    client, _ = api
    from app.services import worldcup_pool
    calls = []
    monkeypatch.setattr(worldcup_pool, '_cache', {})
    monkeypatch.setattr(worldcup_pool, '_entries', lambda session, kind, mv_only=False:
                        calls.append(kind + (':mv' if mv_only else '')) or [dict(artist_name='A')])
    class Session:
        def execute(self, *_):
            return SimpleNamespace(all=lambda: [(1, 'A', 'Label')])
    from app.api.routers import worldcup as module
    module_app = client.app
    module_app.dependency_overrides[get_catalog_session] = lambda: Session()
    first = client.get('/api/worldcup/pool-summary?song_kind=cover')
    assert first.status_code == 200, first.text
    assert first.json() == dict(song_kind='cover', mv_only=False, total=1, agencies=[dict(name='Label', count=1)],
                                artists=[dict(id=1, count=1)])
    client.get('/api/worldcup/pool-summary?song_kind=cover')
    client.get('/api/worldcup/pool-summary')
    mv = client.get('/api/worldcup/pool-summary?mv_only=true')
    assert mv.status_code == 200 and mv.json()['mv_only'] is True
    client.get('/api/worldcup/pool-summary?song_kind=original&mv_only=true')
    assert calls == ['cover', 'original', 'original:mv']
    assert client.get('/api/worldcup/pool-summary?song_kind=live').status_code == 422
    assert client.get('/api/worldcup/pool-summary?song_kind=cover&mv_only=true').status_code == 422


def test_utawaku_songs_filter_order_and_cache(api, monkeypatch):
    client, _ = api
    from app.services import worldcup_utawaku as service
    calls = []
    monkeypatch.setattr(service, '_cache', None)
    monkeypatch.setattr(service, 'unplayable_videos', lambda: frozenset({'blockedvid1'}))

    def counts(session, min_singers, blocked):
        calls.append((min_singers, blocked))
        return {1: 3, 2: 9, 3: 3}
    monkeypatch.setattr(service.repository, 'song_singer_counts', counts)
    monkeypatch.setattr(service.quiz_repository, 'songs', lambda session, ids: {
        1: dict(title='B曲', title_ko=None, original_artist='X'),
        2: dict(title='アイドル', title_ko='아이돌', original_artist='YOASOBI'),
        3: dict(title='A曲', title_ko=None, original_artist=None)})
    response = client.get('/api/worldcup/utawaku/songs')
    assert response.status_code == 200, response.text
    assert [item['song_id'] for item in response.json()['items']] == [2, 3, 1]
    assert response.json()['items'][0] == dict(song_id=2, title='アイドル', title_ko='아이돌',
                                               original_artist='YOASOBI', singers=9)
    assert client.get('/api/worldcup/utawaku/songs?q=yoasobi').json()['total'] == 1
    assert client.get('/api/worldcup/utawaku/songs?q=아이돌').json()['items'][0]['song_id'] == 2
    page = client.get('/api/worldcup/utawaku/songs?offset=1&limit=1').json()
    assert page['total'] == 3 and [item['song_id'] for item in page['items']] == [3]
    assert calls == [(2, ['blockedvid1'])]  # cached after the first read
    assert client.get('/api/worldcup/utawaku/songs?limit=0').status_code == 422


def test_utawaku_bracket_uses_each_singers_latest_take(api, monkeypatch):
    client, _ = api
    from datetime import datetime, timezone
    from app.services import worldcup_utawaku as service
    monkeypatch.setattr(service, 'unplayable_videos', frozenset)
    monkeypatch.setattr(service.quiz_repository, 'songs', lambda session, ids: {
        7: dict(title='Song', title_ko='곡', original_artist='Orig')} if 7 in list(ids) else {})
    take = lambda artist, video_id, start, **extra: dict(dict(
        artist_id=artist, performance_id=artist, archive_id=artist, start_seconds=start, end_seconds=None,
        video_id=video_id, video_title=f'Stream {artist}', video_duration_seconds=None,
        broadcast_at=datetime(2026, 12, artist, tzinfo=timezone.utc), next_start_seconds=None,
        song_seconds=None), **extra)
    takes = {7: [take(2, 'video2video2', 600, next_start_seconds=700, song_seconds=240),
                 take(1, 'video1video1', 100, song_seconds=200),
                 take(3, 'video3video3', 50)]}
    monkeypatch.setattr(service.repository, 'latest_takes', lambda session, song_id, blocked: takes.get(song_id, []))
    monkeypatch.setattr(service.quiz_repository, 'artists', lambda session, ids: {
        1: dict(name='One', name_ko='원', avatar_url=None, agency='L'),
        2: dict(name='Two', name_ko=None, avatar_url='a.webp', agency=None)})
    response = client.get('/api/worldcup/utawaku/songs/7')
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['title_ko'] == '곡' and [e['artist_id'] for e in body['entries']] == [2, 1]  # unknown singer 3 dropped
    assert body['entries'][0]['end_seconds'] == 700  # cut at the next setlist song
    assert body['entries'][1]['end_seconds'] == 300  # start + song length
    takes[7] = takes[7][:1]
    assert client.get('/api/worldcup/utawaku/songs/7').status_code == 404  # one singer is not a world cup
    assert client.get('/api/worldcup/utawaku/songs/8').status_code == 404


def test_cover_song_groups_one_cover_per_singer_set():
    from app.services.worldcup_cover_song import group_covers
    entry = lambda cover, names, views, video=True: dict(
        key=f'cover:{cover}', artist_name=names, view_count=views,
        youtube_video_id=f'video{cover:06d}' if video else None)
    entries = [entry(1, 'A', 100), entry(2, 'A', 500), entry(3, 'B', None), entry(4, 'A · B', 50),
               entry(5, 'C', 900), entry(6, 'D', 10, video=False), entry(7, 'E', 10)]
    matched = {1: 10, 2: 10, 3: 10, 4: 10, 5: 20, 6: 20, 7: None}
    groups = group_covers(entries, matched)
    # A's most viewed cover only; the duet is its own entry; song 20 has one usable singer and is dropped.
    assert list(groups) == [10]
    assert [item['key'] for item in groups[10]] == ['cover:2', 'cover:4', 'cover:3']


def test_cover_song_endpoints(api, monkeypatch):
    client, _ = api
    from datetime import datetime, timezone
    from app.services import worldcup_cover_song as service
    monkeypatch.setattr(service, '_cache', None)
    published = datetime(2026, 12, 1, tzinfo=timezone.utc)
    entry = lambda cover, names, views: dict(key=f'cover:{cover}', title=f'Song cover {cover}', artist_name=names,
                                             view_count=views, youtube_video_id=f'video{cover:06d}',
                                             published_at=published)
    entries = [entry(1, 'A', 100), entry(2, 'B · C', 300), entry(3, 'D', 5), entry(4, 'E', 6), entry(5, 'F', 7)]
    loads = []

    class Read:
        def __init__(self, session):
            pass

        def explore_songs(self, **kwargs):
            loads.append(kwargs)
            return dict(items=entries)
    monkeypatch.setattr(service.catalog_read, 'CatalogRead', Read)
    monkeypatch.setattr(service.catalog_read, '_cover_song_index',
                        lambda session: ({1: 7, 2: 7, 3: 8, 4: 8, 5: 8}, {}, {}))
    monkeypatch.setattr(service.quiz_repository, 'songs', lambda session, ids: {
        song_id: dict(title=f'曲{song_id}', title_ko='곡' if song_id == 7 else None, original_artist='Orig')
        for song_id in ids if song_id in (7, 8)})
    monkeypatch.setattr(service.repository, 'singer_profiles', lambda session, names: {
        'A': dict(name_ko='에이', avatar_url='a.webp', agency='L'), 'B': dict(name_ko=None, agency='M'),
        'C': dict(name_ko='씨', agency='M')})
    page = client.get('/api/worldcup/cover-songs').json()
    assert [item['song_id'] for item in page['items']] == [8, 7] and page['items'][0]['singers'] == 3
    assert client.get('/api/worldcup/cover-songs?q=곡').json()['items'][0]['song_id'] == 7
    body = client.get('/api/worldcup/cover-songs/7').json()
    assert [e['cover_id'] for e in body['entries']] == [2, 1]  # most viewed first
    assert body['entries'][0]['singers_ko'] == ['B', '씨']
    assert body['entries'][0]['agency'] == 'M' and body['entries'][0]['avatar_url'] is None  # no avatar for duets
    assert body['entries'][1]['avatar_url'] == 'a.webp'
    assert loads[0]['kind'] == 'cover' and loads[0]['published_only'] and len(loads) == 1  # cached
    assert client.get('/api/worldcup/cover-songs/9').status_code == 404
