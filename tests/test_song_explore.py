import asyncio
import json
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from app.api.routers.read_api import router, catalog
from app.core.config import settings
from app.integrations.youtube_video_statistics import fetch_statistics
from app.integrations.youtube_video_statistics import VideoStatistics
from app.repositories.youtube_video_statistics import persist
from test_catalog_migration import local_server, database, row
from test_new_catalog_read import store, seed
from sqlalchemy.orm import Session
from sqlalchemy import text
from app.repositories.song_explore import explore, performers
from app.repositories.catalog_read import CatalogReadRepository


def credit_singer(db, recording, artist):
    """Real originals credit the song to its singer; the shared seed song credits another artist."""
    song=db.execute('SELECT song_id FROM recordings WHERE id=%s',(recording,)).fetchone()[0]
    row(db,'song_artists',song_id=song,artist_id=artist)


def test_view_counts_preserve_unknown_zero_and_validate_identity():
    provider = AsyncMock()
    provider.get.return_value = {'items': [
        dict(id='abcdefghijk', snippet={'channelId': 'UC'+'a'*22}, statistics={'viewCount': '121000'}),
        dict(id='abcdefghij0', snippet={'channelId': 'UC'+'a'*22}, statistics={'viewCount': '0'}),
        dict(id='abcdefghij1', snippet={'channelId': 'UC'+'a'*22}, statistics={}),
    ]}
    rows = asyncio.run(fetch_statistics(provider, ['abcdefghijk','abcdefghij0','abcdefghij1'], datetime.now(UTC)))
    assert [r.view_count for r in rows] == [121000, 0, None]
    with pytest.raises(ValueError):
        asyncio.run(fetch_statistics(provider, ['abcdefghij2'], datetime.now(UTC)))


def test_song_endpoint_contract_auth_and_input_validation(monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix='/api')
    calls = []
    def explore(**kwargs):
        calls.append(kwargs)
        return dict(items=[],total=0,offset=kwargs['offset'],limit=kwargs['limit'])
    app.dependency_overrides[catalog] = lambda: SimpleNamespace(query_ms=0,query_count=0,explore_songs=explore,
        song_performers=lambda key,agency: [dict(id=1,name='Singer',display_name=None)])
    monkeypatch.setattr(settings, 'api_key', 'fixture')
    with TestClient(app) as client:
        assert client.get('/api/explore/songs').status_code == 401
        client.headers['X-API-Key'] = 'fixture'
        assert client.get('/api/explore/song-performers?song_key=song:1').json()[0]['id']==1
        assert client.get('/api/explore/song-performers?song_key=bad').status_code==422
        for kind in ['utawaku','cover','original']:
            response = client.get('/api/explore/songs',params=dict(kind=kind,agency='Group',q=' Song ',order='low',offset=24,limit=24))
            assert response.status_code == 200, response.text
            assert response.json()['offset'] == 24
            assert calls[-1]['q'] == 'Song' and calls[-1]['agency'] == 'Group'
        assert client.get('/api/explore/songs?kind=original&published_only=true&order=latest&limit=10').status_code == 200
        assert calls[-1]['published_only'] is True and calls[-1]['limit'] == 10 and calls[-1]['mv_only'] is False
        assert client.get('/api/explore/songs?kind=original&published_only=true&mv_only=true').status_code == 200
        assert calls[-1]['mv_only'] is True
        for query in ['kind=cover&mv_only=true','kind=utawaku&mv_only=true','kind=original&mv_only=bad']:
            assert client.get('/api/explore/songs?'+query).status_code == 422
        for query in ['kind=bad','order=bad','limit=0','limit=101','offset=-1','kind=utawaku&published_only=true','kind=cover&published_only=bad']:
            assert client.get('/api/explore/songs?'+query).status_code == 422
        assert client.get('/api/explore/songs?kind=cover&artist_ids=2&artist_ids=1&artist_ids=2').status_code==200
        assert calls[-1]['artist_ids']==[1,2]
        assert client.get('/api/explore/songs?kind=utawaku&artist_ids=1&artist_ids=2').status_code==200
        assert calls[-1]['artist_ids']==[1,2]
        for query in ['kind=cover&artist_ids=0','kind=original&artist_ids=bad','kind=utawaku&artist_ids=-1']:
            assert client.get('/api/explore/songs?'+query).status_code==422
        assert client.get('/api/explore/songs?kind=cover&start=2026-10-01&end=2026-10-31').status_code==200
        assert str(calls[-1]['start'])=='2026-10-01' and str(calls[-1]['end'])=='2026-10-31'
        for query in ['kind=cover&start=bad','kind=original&start=2026-10-31&end=2026-10-01','kind=utawaku&start=2026-10-01']:
            assert client.get('/api/explore/songs?'+query).status_code==422


@pytest.mark.parametrize('kind', ['original', 'cover'])
def test_home_songs_filter_before_pagination_and_use_publication_order(store, kind):
    db, engine = store
    artist, *_ = seed(db)
    account = db.execute('SELECT account_id FROM artist_external_accounts WHERE artist_id=%s', (artist,)).fetchone()[0]
    for n in range(14):
        stamp = None if n == 12 else ('2999-01-01T00:00:00Z' if n == 13 else f'2020-01-{n+1:02}T00:00:00Z')
        video = row(db, 'videos', platform='youtube', platform_video_id=f'home{n:07}', title='Song cover' if kind == 'cover' else 'Official MV', published_at=stamp, duration_seconds=240, source_account_id=account)
        if kind == 'cover':
            row(db, 'covers', video_id=video)
        else:
            recording = row(db, 'recordings', title_native=f'Song {n}', official_video_id=video)
            row(db, 'recording_artists', recording_id=recording, artist_id=artist, role='primary')
    db.commit()
    with Session(engine) as session:
        page = explore(session, kind=kind, agency='all', q='', order='latest', offset=0, limit=10, published_only=True)
        assert page['total'] == 12
        assert [item['youtube_video_id'] for item in page['items']] == [f'home{n:07}' for n in range(11, 1, -1)]


def test_original_mv_only_excludes_topic_distribution_audio(store):
    db, engine = store
    artist, *_ = seed(db)
    account = db.execute('SELECT account_id FROM artist_external_accounts WHERE artist_id=%s', (artist,)).fetchone()[0]
    topic = row(db, 'external_accounts', platform='youtube', platform_id='UC'+'t'*22,
                url='https://www.youtube.com/channel/UC'+'t'*22, collection_enabled=False)
    for name, source in [('mvvideo0001', account), ('topicaudio1', topic)]:
        video = row(db, 'videos', platform='youtube', platform_video_id=name, title=name,
                    published_at='2020-01-01T00:00:00Z', duration_seconds=240, source_account_id=source)
        recording = row(db, 'recordings', title_native=name, official_video_id=video)
        row(db, 'recording_artists', recording_id=recording, artist_id=artist, role='primary')
    db.commit()
    with Session(engine) as session:
        everything = explore(session, kind='original', agency='all', q='', order='name', offset=0, limit=10, published_only=True)
        mv = explore(session, kind='original', agency='all', q='', order='name', offset=0, limit=10,
                     published_only=True, mv_only=True)
    assert {item['youtube_video_id'] for item in everything['items']} == {'mvvideo0001', 'topicaudio1'}
    assert [item['youtube_video_id'] for item in mv['items']] == ['mvvideo0001']


def test_view_batches_keep_previous_video_counts_and_other_namespaces(store):
    db, engine = store
    artist, *_ = seed(db)
    account = db.execute('SELECT account_id FROM artist_external_accounts WHERE artist_id=%s', (artist,)).fetchone()[0]
    db.execute('UPDATE external_accounts SET platform_id=%s WHERE id=%s', ('UC'+'a'*22, account))
    db.commit()
    with Session(engine) as session:
        session.execute(text("INSERT INTO collection_states(external_account_id,provider_state) VALUES (:id,CAST(:state AS jsonb))"),
            {'id': account, 'state': json.dumps({'youtube_channel_statistics': {'subscriber_count': 123}})})
        first = VideoStatistics(video_id='abcdefghijk',channel_id='UC'+'a'*22,view_count=10,captured_at=datetime.now(UTC))
        second = first.model_copy(update={'video_id':'abcdefghij0','view_count':20})
        persist(session, account, [first])
        persist(session, account, [second])
        session.commit()
        state = session.execute(text('SELECT provider_state FROM collection_states WHERE external_account_id=:id'), {'id':account}).scalar_one()
        assert state['youtube_channel_statistics']['subscriber_count'] == 123
        assert state['youtube_video_statistics']['abcdefghijk']['view_count'] == 10
        assert state['youtube_video_statistics']['abcdefghij0']['view_count'] == 20


def test_song_explore_excludes_unknown_originals_and_shorts_and_finds_singers(store):
    db, engine = store
    artist, guest, original, archive, *_ = seed(db)
    row(db, 'performances', archive_id=archive,ordinal=3,start_seconds=150,raw_title='No original')
    account = db.execute('SELECT account_id FROM artist_external_accounts WHERE artist_id=%s',(artist,)).fetchone()[0]
    for index, (title,duration) in enumerate([('Normal cover',240),('Song #shorts',30),('Short normal cover',120)]):
        video=row(db,'videos',platform='youtube',platform_video_id=f'clip{index:07}',title=title,duration_seconds=duration,source_account_id=account)
        row(db,'covers',video_id=video)
    db.commit()
    with Session(engine) as session:
        page=explore(session,kind='utawaku',agency='all',q='Singer',order='high',offset=0,limit=24)
        assert page['total']==1 and page['items'][0]['performance_count']==2
        assert page['items'][0]['artist_name']=='Original'
        from app.repositories.catalog_read import CatalogReadRepository
        assert {r['id'] for r in performers(CatalogReadRepository(session),page['items'][0]['key'],'all')} == {artist,guest}
        covers=explore(session,kind='cover',agency='all',q='Singer',order='high',offset=0,limit=24)
        assert [r['title'] for r in covers['items']]==['Normal cover']


def test_original_recording_is_not_hidden_by_old_description_only_cover(store):
    db,engine=store
    artist,guest,original,archive,concert,album,recording=seed(db)
    account=db.execute('SELECT account_id FROM artist_external_accounts WHERE artist_id=%s',(artist,)).fetchone()[0]
    credit_singer(db,recording,artist)
    video=row(db,'videos',platform='youtube',platform_video_id='originalMV1',title='Original Music Video',source_account_id=account,duration_seconds=240)
    row(db,'covers',video_id=video)
    db.execute('UPDATE recordings SET official_video_id=%s WHERE id=%s',(video,recording));db.commit()
    with Session(engine) as session:
        assert explore(session,kind='cover',agency='all',q='',order='high',offset=0,limit=24)['total']==0
        page=explore(session,kind='original',agency='all',q='',order='high',offset=0,limit=24)
        assert page['total']==1 and page['items'][0]['youtube_video_id']=='originalMV1'


def test_originals_deduplicate_same_video_before_pagination_but_keep_other_videos(store):
    db,engine=store
    artist,guest,original,archive,concert,album,recording=seed(db)
    video=row(db,'videos',platform='youtube',platform_video_id='sameVideo01',title='Official MV')
    other=row(db,'videos',platform='youtube',platform_video_id='otherVideo1',title='Another version')
    db.execute('UPDATE recordings SET official_video_id=%s WHERE id=%s',(video,recording))
    for title,video_id in [('Album title',video),('Another version',other),('No video',None)]:
        duplicate=row(db,'recordings',title_native=title,official_video_id=video_id)
        row(db,'recording_artists',recording_id=duplicate,artist_id=artist,role='primary')
    db.commit()
    with Session(engine) as session:
        page=explore(session,kind='original',agency='all',q='',order='high',offset=0,limit=1)
        assert page['total']==3
        pages=[explore(session,kind='original',agency='all',q='',order='high',offset=i,limit=1) for i in range(3)]
        ids=[p['items'][0]['youtube_video_id'] for p in pages]
        assert len(ids)==len(set(ids))==3
        alternate=explore(session,kind='original',agency='all',q='Album title',order='high',offset=0,limit=24)
        assert alternate['total']==1 and alternate['items'][0]['youtube_video_id']=='sameVideo01'


def test_original_recommendation_omits_marked_instrumental_versions(store):
    from app.repositories.utawaku_recommend import original_releases

    db, engine = store
    artist, *_ = seed(db)
    versions = [
        ('Original001', 'Vocal single', None, 'Official MV'),
        ('Original002', 'Vocal single (Instrumental)', None, 'Backing track'),
        ('Original003', 'Vocal single', 'Off Vocal', 'Backing track'),
        ('Original004', 'Another song', None, 'Another song (INSTRUNMENTAL)'),
        ('Original005', 'Instrumentalist', None, 'Official MV'),
    ]
    for video_id, title, version, video_title in versions:
        video = row(db, 'videos', platform='youtube', platform_video_id=video_id, title=video_title,
                    published_at='2026-01-10T00:00:00Z')
        release = row(db, 'recordings', title_native=title, version_label=version, official_video_id=video)
        row(db, 'recording_artists', recording_id=release, artist_id=artist, role='primary')
    db.commit()

    with Session(engine) as session:
        releases, _ = original_releases(session, [])
        assert {item['youtube_video_id'] for item in releases} == {'Original001', 'Original005'}
        page = explore(session, kind='original', agency='all', q='', order='high',
                       offset=0, limit=24, published_only=True)
        assert {item['youtube_video_id'] for item in page['items']} == {version[0] for version in versions}


def test_artist_union_keeps_collaborator_names_and_scopes_before_pagination(store):
    db,engine=store
    artist,guest,original,archive,concert,album,recording=seed(db)
    account=db.execute('SELECT account_id FROM artist_external_accounts WHERE artist_id=%s',(artist,)).fetchone()[0]
    row(db,'artist_external_accounts',artist_id=guest,account_id=account,relationship='owner')
    guest_account=row(db,'external_accounts',platform='youtube',url='https://youtube.com/@guest')
    row(db,'artist_external_accounts',artist_id=guest,account_id=guest_account,relationship='owner')
    for n,source in enumerate([account,guest_account]):
        video=row(db,'videos',platform='youtube',platform_video_id=f'coverunion{n}',title=f'Song {n} cover',duration_seconds=240,source_account_id=source)
        row(db,'covers',video_id=video)
    credit_singer(db,recording,artist)
    row(db,'recording_artists',recording_id=recording,artist_id=guest,role='featured')
    second=row(db,'recordings',title_native='Guest song')
    row(db,'recording_artists',recording_id=second,artist_id=guest,role='primary')
    db.commit()
    with Session(engine) as s:
        for kind in ['cover','original']:
            def page(ids,offset=0,agency='all'):
                return explore(s,kind=kind,agency=agency,q='',order='high',offset=offset,limit=1,artist_ids=ids)
            assert page([])['total']==2
            assert page([artist])['total']==1
            assert page([guest])['total']==2
            assert page([artist,guest])['total']==2
            assert page([artist,guest],1)['total']==2
            assert page([original])['total']==0
            assert page([artist],agency='Other agency')['total']==0
            assert 'Singer' in page([artist])['items'][0]['artist_name']
            assert 'Guest' in page([artist])['items'][0]['artist_name']


def test_utawaku_selection_counts_only_selected_singers_without_duplicate_duets(store):
    db,engine=store
    artist,guest,original,archive,*_=seed(db)
    perf=db.execute('SELECT id FROM performances WHERE archive_id=%s AND ordinal=1',(archive,)).fetchone()[0]
    row(db,'performance_artists',performance_id=perf,artist_id=guest,role='guest')
    db.commit()
    with Session(engine) as s:
        def page(ids):return explore(s,kind='utawaku',agency='all',q='',order='high',offset=0,limit=24,artist_ids=ids)
        one=page([artist])
        assert one['total']==1 and one['items'][0]['performance_count']==1 and one['items'][0]['artist_count']==1
        assert page([guest])['items'][0]['performance_count']==2
        both=page([artist,guest])
        assert both['total']==1 and both['items'][0]['performance_count']==2 and both['items'][0]['artist_count']==2
        assert page([original])['total']==0


def test_song_publication_range_includes_both_korean_calendar_dates_before_paging(store):
    from datetime import date
    db,engine=store
    artist,*_=seed(db)
    account=db.execute('SELECT account_id FROM artist_external_accounts WHERE artist_id=%s',(artist,)).fetchone()[0]
    for kind,prefix in [('cover','datecover'),('original','dateorigi')]:
        for n,stamp in enumerate(['2026-10-01T15:00:00Z','2026-10-02T15:00:00Z']):
            video=row(db,'videos',platform='youtube',platform_video_id=f'{prefix}{n:02}',title='Song cover' if kind=='cover' else 'Official MV',published_at=stamp,duration_seconds=240,source_account_id=account)
            if kind=='cover':row(db,'covers',video_id=video)
            else:
                recording=row(db,'recordings',title_native=f'Dated {n}',official_video_id=video)
                row(db,'recording_artists',recording_id=recording,artist_id=artist,role='primary')
    db.commit()
    with Session(engine) as s:
        for kind in ['cover','original']:
            kwargs=dict(kind=kind,agency='all',q='',order='high',artist_ids=[artist],start=date(2026,10,2),end=date(2026,10,2))
            page=explore(s,offset=0,limit=1,**kwargs)
            assert page['total']==1 and page['items'][0]['youtube_video_id'].endswith('00')
            assert explore(s,offset=9,limit=1,**kwargs)['total']==1
            kwargs['end']=date(2026,10,3)
            assert explore(s,offset=0,limit=1,**kwargs)['total']==2


def test_approved_group_originals_visible_and_filterable_without_fake_member_credits(store):
    db,engine=store
    agency=row(db,'agencies',name_native='RK Music')
    group=row(db,'artists',slug='vesperbell',name_native='VESPERBELL',show_in_catalog=False,agency_id=agency)
    member=row(db,'artists',slug='vesperbell-yomi',name_native='YOMI',show_in_catalog=True,agency_id=agency)
    hidden=row(db,'artists',slug='unrelated-hidden',name_native='Hidden',show_in_catalog=False,agency_id=agency)
    row(db,'artist_group_members',group_id=group,member_id=member)
    account=row(db,'external_accounts',platform='youtube',platform_id='UCPd0Z22gF43dUidPYEQO5-w',url='https://youtube.com/@VESPERBELL')
    row(db,'artist_external_accounts',artist_id=group,account_id=account,relationship='owner')
    for artist,title in [(group,'Group original'),(hidden,'Hidden original')]:
        recording=row(db,'recordings',title_native=title)
        row(db,'recording_artists',recording_id=recording,artist_id=artist,role='primary')
    db.commit()
    with Session(engine) as s:
        def page(ids=[],agency='all'):
            return explore(s,kind='original',agency=agency,q='',order='high',offset=0,limit=24,artist_ids=ids)
        assert page()['total']==1
        assert page([member])['items'][0]['artist_name']=='VESPERBELL'
        assert page([member],agency='RK Music')['total']==1
        assert page([member],agency='Other agency')['total']==0
        assert page([member,group])['total']==1
        assert page([hidden])['total']==0
        assert db.execute('SELECT count(*) FROM recording_artists WHERE artist_id=%s',(member,)).fetchone()[0]==0


@pytest.mark.parametrize('group_slug,member_slug,group_name',[
    ('kmnz','kmnz-tina','KMNZ'),('vesperbell','vesperbell-yomi','VESPERBELL'),
    ('honk-the-horn','moco','HONK THE HORN'),('nurojunk','kagura','NUROJUNK'),
])
def test_original_member_credits_display_as_approved_group_without_youtube_account(store,group_slug,member_slug,group_name):
    db,engine=store
    group=row(db,'artists',slug=group_slug,name_native=group_name,show_in_catalog=False)
    member=row(db,'artists',slug=member_slug,name_native='Member',show_in_catalog=True)
    row(db,'artist_group_members',group_id=group,member_id=member)
    recording=row(db,'recordings',title_native='Solo original')
    row(db,'recording_artists',recording_id=recording,artist_id=member,role='primary')
    db.commit()
    with Session(engine) as s:
        def page(ids):return explore(s,kind='original',agency='all',q='',order='high',offset=0,limit=24,artist_ids=ids)
        assert page([group])['items'][0]['artist_name']==group_name
        assert page([group,member])['total']==1
        assert page([member])['total']==1
        artists=CatalogReadRepository(s).artists()
        assert next(a for a in artists if a['id']==member)['original_song_group']['id']==group
        assert db.execute('SELECT artist_id FROM recording_artists WHERE recording_id=%s',(recording,)).fetchone()[0]==member



def test_member_discography_includes_approved_group_releases(store):
    db,engine=store
    group=row(db,'artists',slug='honk-the-horn',name_native='HONK THE HORN',show_in_catalog=False)
    member=row(db,'artists',slug='bambi',name_native='BAMBI',show_in_catalog=True)
    outsider=row(db,'artists',slug='other-unit',name_native='Other',show_in_catalog=True)
    other_group=row(db,'artists',slug='unapproved',name_native='Unapproved',show_in_catalog=False)
    row(db,'artist_group_members',group_id=group,member_id=member)
    row(db,'artist_group_members',group_id=other_group,member_id=outsider)
    for title,owner in [('Group single',group),('Member single',member),('Unapproved single',other_group)]:
        album=row(db,'albums',title_native=title,album_type='single',release_year=2026)
        row(db,'album_artists',album_id=album,artist_id=owner)
    db.commit()
    with Session(engine) as s:
        repo=CatalogReadRepository(s)
        listed={a['name']:a['is_primary'] for a in repo.albums(artist_id=member)}
        assert listed=={'Group single':True,'Member single':True}
        assert [a['name'] for a in repo.albums(artist_id=group)]==['Group single']
        assert [a['name'] for a in repo.albums(artist_id=outsider)]==[]  # only approved groups widen

def test_released_covers_are_not_originals(store):
    db,engine=store
    artist,guest,original,archive,concert,album,recording=seed(db)
    group=row(db,'artists',entity_kind='group',slug='unit',name_native='Unit',show_in_catalog=True)
    row(db,'artist_group_members',group_id=group,member_id=artist)
    def recording_of(title,credits,version=None):
        song=row(db,'songs',title_native=title) if credits is not None else None
        for credited in credits or []:
            row(db,'song_artists',song_id=song,artist_id=credited)
        made=row(db,'recordings',title_native=title,song_id=song,version_label=version)
        row(db,'recording_artists',recording_id=made,artist_id=artist,role='primary')
    recording_of('Live Cover Song - Cover Live',None)
    recording_of('カバー曲',None)
    recording_of('歌ってみたアルバム曲',None)
    recording_of('Covered elsewhere',[original])          # someone else's song
    recording_of('Plain title',None,version='Cover')      # marked in the version label
    recording_of('Discover',None)                         # word boundary: stays original
    recording_of('Own song',[artist])
    recording_of('Collab song',[artist,original])
    recording_of('Unit song',[group])                     # credited to the singer's group
    recording_of('Uncredited song',[])                    # song without credits: unknown, kept
    db.commit()
    with Session(engine) as session:
        page=explore(session,kind='original',agency='all',q='',order='name',offset=0,limit=50)
        titles={item['title'] for item in page['items']}
        assert {'Discover','Own song','Collab song','Unit song','Uncredited song'} <= titles
        assert not titles & {'Live Cover Song - Cover Live','カバー曲','歌ってみたアルバム曲','Covered elsewhere','Plain title','Title'}
        from app.repositories.recording_lyrics import released_cover_entries
        excluded={e['title'] for e in released_cover_entries(session)}
        assert {'Covered elsewhere','Plain title','Title'} <= excluded and 'Own song' not in excluded


def test_cover_search_finds_korean_song_title_and_original_artist_names(store, monkeypatch):
    """Covers have no song_id: the matched song's Korean title and original artists also find the cover."""
    import app.services.catalog_read as catalog_read_service
    from app.services.catalog_read import CatalogRead
    monkeypatch.setattr(catalog_read_service, '_title_index', None)
    monkeypatch.setattr(catalog_read_service, '_cover_songs', None)
    db, engine = store
    artist, *_ = seed(db)
    account = db.execute('SELECT account_id FROM artist_external_accounts WHERE artist_id=%s',(artist,)).fetchone()[0]
    for index, title in enumerate(['Title / Original (Cover)', 'Unrelated cover']):
        video=row(db,'videos',platform='youtube',platform_video_id=f'kosearch{index:03}',title=title,duration_seconds=240,source_account_id=account)
        row(db,'covers',video_id=video)
    db.commit()
    with Session(engine) as session:
        service = CatalogRead(session)
        search = lambda q: [r['title'] for r in service.explore_songs(kind='cover',agency='all',q=q,order='high',offset=0,limit=24)['items']]
        for q in ['제목', '원곡자', 'Nickname', 'Romanized']:
            assert search(q) == ['Title / Original (Cover)'], q
        assert set(search('가창자')) == {'Title / Original (Cover)', 'Unrelated cover'}
        assert search('없는곡') == []
        # One normalized character only uses the title/singer match.
        assert search('제') == []


def test_matching_cover_keys_uses_matched_song_names_without_db(monkeypatch):
    import app.services.catalog_read as service
    import app.repositories.cover_song_search as repository
    from app.services.cover_song_match import build_title_index
    songs = [dict(id=1, title_native='フォニイ', title_latin='phony', artists=['ツミキ']),
             dict(id=2, title_native='アイドル', title_latin=None, artists=['YOASOBI'])]
    monkeypatch.setattr(service, '_title_index', (float('inf'), build_title_index(songs)))
    monkeypatch.setattr(service, '_cover_songs', None)
    monkeypatch.setattr(repository, 'cover_titles', lambda session: [
        dict(cover_id=10, title='フォニイ / 星街すいせい(Cover)', singers=['星街すいせい']),
        dict(cover_id=11, title='アイドル covered by 音ノ乃のの', singers=['音ノ乃のの']),
        dict(cover_id=12, title='KING / 星街すいせい(Cover)', singers=['星街すいせい'])])
    monkeypatch.setattr(repository, 'song_search_texts', lambda session: {
        1: 'フォニイ phony 포니 ツミキ 츠미키 tsumiki', 2: 'アイドル 아이돌 YOASOBI 요아소비'})
    assert service.matching_cover_keys(None, '포니') == ['cover:10']
    assert service.matching_cover_keys(None, '츠미 키') == ['cover:10']
    assert service.matching_cover_keys(None, '요아소비') == ['cover:11']
    assert service.matching_cover_keys(None, '킹') == []
    assert service.matching_cover_keys(None, '포') == []


def test_original_search_matches_korean_title_answers_without_db(monkeypatch):
    import app.services.catalog_read as service
    import app.services.quiz_room_pool as pool
    monkeypatch.setattr(pool, 'title_answers', lambda: {
        1: dict(ko_translation='식충식물', ko_reading='쇼쿠추쇼쿠부츠', ko_hanja=None, aliases=[]),
        2: dict(ko_translation='스텔라 스텔라', ko_reading='스텔라 스텔라', ko_hanja=None, aliases=['스텔스텔']),
        3: dict(ko_translation=None, ko_reading=None, ko_hanja=None, aliases=None)})
    assert service.matching_title_answer_recordings('식충 식물') == [1]
    assert service.matching_title_answer_recordings('스텔라') == [2]
    assert service.matching_title_answer_recordings('스텔스텔') == [2]
    assert service.matching_title_answer_recordings('식') == []


def test_original_search_includes_answer_recordings(store):
    db, engine = store
    seed(db)
    db.commit()
    with Session(engine) as session:
        recording = session.execute(text('SELECT min(id) FROM recordings')).scalar()
        found = explore(session, kind='original', agency='all', q='없는한국어제목', order='high', offset=0, limit=24,
                        recording_ids=[recording])
        missing = explore(session, kind='original', agency='all', q='없는한국어제목', order='high', offset=0, limit=24)
        assert missing['total'] == 0
        assert found['total'] <= 1 and all(r['recording_id'] == recording for r in found['items'])


def test_single_artist_filter_contract(monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix='/api')
    calls = []
    def explore_songs(**kwargs):
        calls.append(kwargs)
        return dict(items=[], total=0, offset=0, limit=24)
    app.dependency_overrides[catalog] = lambda: SimpleNamespace(query_ms=0, query_count=0, explore_songs=explore_songs)
    monkeypatch.setattr(settings, 'api_key', 'fixture')
    with TestClient(app, headers={'X-API-Key': 'fixture'}) as client:
        for kind in ['utawaku', 'cover']:
            assert client.get('/api/explore/songs', params=dict(kind=kind, single_artist='true')).status_code == 200
            assert calls[-1]['single_artist'] is True
        assert client.get('/api/explore/songs', params=dict(kind='cover')).status_code == 200
        assert calls[-1]['single_artist'] is False
        assert client.get('/api/explore/songs', params=dict(kind='original', single_artist='true')).status_code == 422


def test_single_artist_cover_keys_skip_shared_and_unmatched_songs_without_db(monkeypatch):
    import app.services.catalog_read as service
    import app.repositories.cover_song_search as repository
    from app.services.cover_song_match import build_title_index
    songs = [dict(id=1, title_native='フォニイ', title_latin=None, artists=['ツミキ']),
             dict(id=2, title_native='アイドル', title_latin=None, artists=['YOASOBI'])]
    monkeypatch.setattr(service, '_title_index', (float('inf'), build_title_index(songs)))
    monkeypatch.setattr(service, '_cover_songs', None)
    monkeypatch.setattr(repository, 'song_search_texts', lambda session: {})
    monkeypatch.setattr(repository, 'cover_titles', lambda session: [
        dict(cover_id=10, title='フォニイ / 星街すいせい(Cover)', singers=['星街すいせい']),
        dict(cover_id=11, title='フォニイ (Cover) 2nd take / 星街すいせい', singers=['星街すいせい']),
        dict(cover_id=12, title='アイドル covered by 音ノ乃のの', singers=['音ノ乃のの']),
        dict(cover_id=13, title='アイドル / 獅子神レオナ (Cover)', singers=['獅子神レオナ']),
        dict(cover_id=14, title='Unknown song / 星街すいせい(Cover)', singers=['星街すいせい'])])
    # Same singer twice still counts as one; two singers of アイドル do not; unmatched titles are left out.
    assert service.single_artist_cover_keys(None) == ['cover:10', 'cover:11']


def test_base_title_groups_setlist_spellings_of_one_title():
    from app.services.catalog_read import base_title
    same = ['おジャ魔女カーニバル!!', '〜　おジャ魔女カーニバル', 'おジャ魔女カーニバル！！', '「おジャ魔女カーニバル」',
            'おジャ魔女カーニバル (Ojamajo Carnival)', 'おジャ魔女カーニバル【アカペラ】', 'おジャ魔女カーニバル / MAHO堂',
            '12.おジャ魔女カーニバル', 'おジャ魔女カーニバル～TV size～', 'おジャ魔女カーニバル - piano ver']
    assert {base_title(t) for t in same} == {'おジャ魔女カーニバル'}
    assert base_title('​香水') == base_title('香水')
    assert base_title('傘 (初)') == '傘' and base_title('炎 (Homura) - LiSA piano ver') == '炎'
    assert base_title('1/3の純情な感情') == '13の純情な感情'
    assert base_title('1.2.3') == '123' and base_title('(未題)') == '未題'


def test_single_artist_utawaku_keys_count_singers_per_base_title_without_db(monkeypatch):
    import app.services.catalog_read as service
    import app.repositories.song_explore as repository
    monkeypatch.setattr(service, '_utawaku_single', None)
    monkeypatch.setattr(repository, 'utawaku_key_singers', lambda session: [
        ('song:1', 'ヒロイン', [1, 2]),
        ('raw:a', 'ヒロイン (Heroine)', [3]),          # same title as song:1 sung by others
        ('raw:b', '渡月橋～君想ふ～', [4]),
        ('raw:c', '渡月橋 / 倉木麻衣', [4]),             # same singer, other spelling
        ('raw:d', 'アローラ!!', [5]),
        ('raw:e', 'アローラ！！', [6])])
    assert service.single_artist_utawaku_keys(None) == ['raw:b', 'raw:c']


def test_utawaku_single_artist_counts_every_catalog_singer_before_scope(store):
    db, engine = store
    artist, guest, original, archive, *_ = seed(db)
    db.commit()
    with Session(engine) as s:
        def page(**kw): return explore(s, kind='utawaku', agency='all', q='', order='high', offset=0, limit=24, **kw)
        import app.services.catalog_read as service
        service._utawaku_single = None
        keys = service.single_artist_utawaku_keys(s)
        everyone = page()
        solo = page(only_keys=keys)
        assert solo['total'] <= everyone['total']
        assert all(item['artist_count'] == 1 for item in solo['items'])
        # Selecting one singer does not turn songs others also sang into single-artist songs.
        shared = {item['key'] for item in everyone['items'] if item['artist_count'] > 1}
        assert not shared & {item['key'] for item in page(only_keys=keys, artist_ids=[artist])['items']}
        service._utawaku_single = None


def test_artist_count_order_is_utawaku_only(monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix='/api')
    calls = []
    def explore_songs(**kwargs):
        calls.append(kwargs)
        return dict(items=[], total=0, offset=0, limit=24)
    app.dependency_overrides[catalog] = lambda: SimpleNamespace(query_ms=0, query_count=0, explore_songs=explore_songs)
    monkeypatch.setattr(settings, 'api_key', 'fixture')
    with TestClient(app, headers={'X-API-Key': 'fixture'}) as client:
        for order in ['artists_high', 'artists_low']:
            assert client.get('/api/explore/songs', params=dict(kind='utawaku', order=order)).status_code == 200
            assert calls[-1]['order'] == order
            for kind in ['cover', 'original']:
                assert client.get('/api/explore/songs', params=dict(kind=kind, order=order)).status_code == 422


def test_cover_siblings_lists_covers_of_the_matched_song(monkeypatch):
    import app.services.catalog_read as service
    import app.repositories.song_explore as song_explore
    monkeypatch.setattr(service, '_cover_song_index', lambda session: ({1: 7, 2: 7, 3: 8, 4: None}, {}, {}))
    seen = {}
    def explore(session, **kwargs):
        seen.update(kwargs)
        return dict(items=[dict(key='cover:2', title='B', artist_name='S2'), dict(key='cover:1', title='A', artist_name='S1')])
    monkeypatch.setattr(song_explore, 'explore', explore)
    monkeypatch.setattr(service, 'with_korean_names', lambda session, page, kind: page)
    session = SimpleNamespace(execute=lambda *a, **k: SimpleNamespace(first=lambda: ('曲', '곡')))
    catalog_service = service.CatalogRead.__new__(service.CatalogRead)
    catalog_service.repository = SimpleNamespace(session=session)
    result = catalog_service.cover_siblings('cover:1')
    assert sorted(seen['only_keys']) == ['cover:1', 'cover:2'] and seen['kind'] == 'cover'
    assert result['song_title'] == '曲' and [i['key'] for i in result['items']] == ['cover:2', 'cover:1']
    assert catalog_service.cover_siblings('cover:4')['items'] == []


def test_service_drops_single_artist_flag_for_every_kind(monkeypatch):
    """The router always passes single_artist; explore() itself never takes it (originals once failed with 500)."""
    import app.services.catalog_read as service
    import app.repositories.song_explore as song_explore
    import app.services.music_tags as music_tags
    seen = []
    monkeypatch.setattr(song_explore, 'explore', lambda session, **kwargs: seen.append(kwargs) or dict(items=[]))
    monkeypatch.setattr(music_tags, 'tag_rows', lambda: [])
    catalog_service = service.CatalogRead.__new__(service.CatalogRead)
    catalog_service.repository = SimpleNamespace(session=None)
    for kind in ['utawaku', 'cover', 'original']:
        catalog_service.explore_songs(kind=kind, agency='all', q='', order='high', offset=0, limit=24, single_artist=False)
    assert len(seen) == 3 and all('single_artist' not in kwargs for kwargs in seen)


def test_acoustic_stream_contract(monkeypatch):
    app = FastAPI()
    app.include_router(router, prefix='/api')
    calls = []
    def explore_songs(**kwargs):
        calls.append(kwargs)
        return dict(items=[], total=0, offset=0, limit=24)
    app.dependency_overrides[catalog] = lambda: SimpleNamespace(query_ms=0, query_count=0, explore_songs=explore_songs)
    monkeypatch.setattr(settings, 'api_key', 'fixture')
    with TestClient(app, headers={'X-API-Key': 'fixture'}) as client:
        for style in ['all', 'hikigatari', 'acapella', 'sleep', 'anisong', 'vocaloid', 'piano', 'unplugged']:
            response = client.get('/api/explore/songs', params=dict(kind='acoustic', style=style, start='2026-01-01'))
            assert response.status_code == 200 and calls[-1]['style'] == style and calls[-1]['kind'] == 'acoustic'
        for params in [dict(kind='utawaku', style='hikigatari'), dict(kind='acoustic', style='bad'),
                       dict(kind='acoustic', single_artist='true'), dict(kind='acoustic', published_only='true'),
                       dict(kind='acoustic', order='artists_high')]:
            assert client.get('/api/explore/songs', params=params).status_code == 422, params


def test_acoustic_streams_by_title_with_setlist_search(store):
    db, engine = store
    artist, guest, original, archive, *_ = seed(db)
    video = db.execute('SELECT video_id FROM live_archives WHERE id=%s', (archive,)).fetchone()[0]
    db.execute("UPDATE videos SET title='【弾き語り】歌枠' WHERE id=%s", (video,))
    db.commit()
    with Session(engine) as s:
        def page(**kw):
            return explore(s, kind='acoustic', agency='all', q=kw.pop('q', ''), order='latest', offset=0, limit=24, **kw)
        found = page()
        assert found['total'] == 1 and found['items'][0]['key'] == f'live:{archive}'
        assert found['items'][0]['hikigatari'] is True and found['items'][0]['acapella'] is False
        assert page(style='acapella')['total'] == 0 and page(style='sleep')['total'] == 0
        assert page(style='anisong')['total'] == 0 and page(style='vocaloid')['total'] == 0
        assert page(style='piano')['total'] == 0 and page(style='unplugged')['total'] == 0
        assert page(q='Title')['total'] == 1          # a song sung in the stream
        assert page(artist_ids=[original])['total'] == 0
    db.execute("UPDATE videos SET title='【睡眠導入歌枠】おやすみ前に' WHERE id=%s", (video,))
    db.commit()
    with Session(engine) as s:
        found = explore(s, kind='acoustic', agency='all', q='', order='latest', offset=0, limit=24, style='sleep')
        assert found['total'] == 1 and found['items'][0]['sleep'] is True and found['items'][0]['hikigatari'] is False
    db.execute("UPDATE videos SET title='【歌枠】アニソン縛り！' WHERE id=%s", (video,))
    db.commit()
    with Session(engine) as s:
        found = explore(s, kind='acoustic', agency='all', q='', order='latest', offset=0, limit=24, style='anisong')
        assert found['total'] == 1 and found['items'][0]['anisong'] is True and found['items'][0]['sleep'] is False
    db.execute("UPDATE videos SET title='【歌枠】ボカロ縛り！' WHERE id=%s", (video,))
    db.commit()
    with Session(engine) as s:
        found = explore(s, kind='acoustic', agency='all', q='', order='latest', offset=0, limit=24, style='vocaloid')
        assert found['total'] == 1 and found['items'][0]['vocaloid'] is True and found['items'][0]['anisong'] is False
    db.execute("UPDATE videos SET title='【歌枠】ピアノ伴奏とアコギで' WHERE id=%s", (video,))
    db.commit()
    with Session(engine) as s:
        for style in ['piano', 'unplugged']:
            found = explore(s, kind='acoustic', agency='all', q='', order='latest', offset=0, limit=24, style=style)
            assert found['total'] == 1 and found['items'][0]['piano'] is True and found['items'][0]['unplugged'] is True


def test_sleep_pattern_skips_chat_and_song_titles():
    import re
    from app.repositories.utawaku_recommend import SLEEP_PATTERN
    hit = lambda title: re.search(SLEEP_PATTERN, title, re.IGNORECASE) is not None
    assert all(hit(t) for t in ['【 睡眠導入歌枠 】', '深夜にひっそり安眠歌枠', '寝落ち・作業用枠', '眠れない夜に一曲どうぞ', 'おやすみ前にpiano伴奏縛り'])
    assert not any(hit(t) for t in ['最近ずっと眠いねん', '【歌枠】おやすみ世界', '冬眠したい'])


def test_genre_only_patterns_need_an_only_word():
    import re
    from app.repositories.utawaku_recommend import ANISONG_PATTERN, VOCALOID_PATTERN
    ani = lambda title: re.search(ANISONG_PATTERN, title, re.IGNORECASE) is not None
    voc = lambda title: re.search(VOCALOID_PATTERN, title, re.IGNORECASE) is not None
    assert all(ani(t) for t in ['【歌枠】アニソン縛り！', 'アニメソングしばりッ！！！', 'アニソンONLY歌枠！',
                                '平成アニソン限定歌枠', 'ロボットアニメ縛り歌枠', 'アニソンオンリー🌠', '令和アニソンのみ！',
                                '《 アニソン歌枠 / KARAOKE 》', '【 #アニソン 歌枠 】', 'アニメソング歌枠ッ！', 'Singing Anime Songs'])
    assert not any(ani(t) for t in ['アニソンもボカロも好きよね？', '【歌枠】アニソン歌う★', 'ボカロ縛り歌枠',
                                    '好きなアニソンを好きなだけ', 'アニソン✨一曲だけ聴いて'])
    assert all(voc(t) for t in ['ボカロ縛り歌枠', 'ボカロしばりッ！！！', 'VOCALOID ONLY', 'ボカロ曲限定で歌うよ',
                                'ボカロオンリー歌枠', 'ボカロだけ！', 'ボカロのみで癒しの時間',
                                '【 ボカロ歌枠 】', '縦型ボカロ歌枠', 'ボーカロイド歌枠'])
    assert not any(voc(t) for t in ['ボカロ多め', 'ボカロを好きなだけ歌おう', 'ボカロをピアノ伴奏だけで', 'アニソン縛り'])


def test_instrument_patterns():
    import re
    from app.repositories.utawaku_recommend import PIANO_PATTERN, UNPLUGGED_PATTERN
    piano = lambda title: re.search(PIANO_PATTERN, title, re.IGNORECASE) is not None
    unplugged = lambda title: re.search(UNPLUGGED_PATTERN, title, re.IGNORECASE) is not None
    assert all(piano(t) for t in ['ピアノ伴奏縛り', 'piano only歌枠', 'Sing With a Piano', 'ピアノ弾き語り'])
    assert all(unplugged(t) for t in ['本気のアコースティック歌枠', 'アコギ伴奏縛り', 'まったりギター', 'ACOUSTIC ONLY', 'ウクレレ弾き語り'])
    assert not piano('アコギ伴奏縛り') and not unplugged('ピアノ伴奏縛り')


def test_utawaku_artwork_prefers_mv_then_album_else_none():
    from app.services.catalog_read import with_artwork
    class Rows:
        def __init__(self, rows): self.rows = rows
        def all(self): return self.rows
    class FakeSession:
        def execute(self, sql, params):
            assert sorted(params['ids']) == [1, 2, 3]
            return Rows([(1, 'mvVideo0001', 'https://i.scdn.co/a'), (2, None, 'https://i.scdn.co/b'), (3, 'bad', None)])
    page = {'items': [
        {'key': 'song:1'}, {'key': 'song:2'}, {'key': 'song:3'}, {'key': 'raw:abc'},
    ]}
    items = with_artwork(FakeSession(), page)['items']
    assert [(i['image_url'], i['image_source']) for i in items] == [
        ('https://i.ytimg.com/vi/mvVideo0001/mqdefault.jpg', 'mv'),
        ('https://i.scdn.co/b', 'album'),
        (None, None),
        (None, None),
    ]
