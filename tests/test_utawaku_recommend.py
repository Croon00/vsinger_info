import json
import sys

from app.services import utawaku_recommend as svc
from app.services import original_audio_tags
from scripts import merge_utawaku_tag_batches


def rows():
    # artist 1: mostly vocaloid; artist 2: mostly anime; artist 3: too little history
    data = [(1, 10, 40), (1, 11, 5), (1, 12, 1), (2, 11, 30), (2, 12, 20), (2, 10, 2), (3, 10, 5)]
    return [dict(artist_id=a, name=f'A{a}', name_ko=None, agency='X' if a != 2 else None, song_id=s, n=n)
            for a, s, n in data]


SONGS = [dict(song_id=10, title='voc', title_ko=None, artist_name='P'),
         dict(song_id=11, title='ani', title_ko='애니', artist_name='Q'),
         dict(song_id=12, title='calm', title_ko=None, artist_name='R')]
TAGS = {10: ('voc', ['vocaloid', 'upbeat', 'synth-pop']),
        11: ('ani', ['anime', 'jpop', 'dance-pop']), 12: ('renamed', ['calm'])}


def index():
    return {**svc.build_index(rows(), SONGS, TAGS), 'tag_source': 'test'}


def test_original_audio_style_and_instrument_candidates_are_independent():
    from scripts.original_audio.export_recommend import classify

    styles = [{'style': style} for style in ('Pop---J-pop', 'Rock---Pop Rock', 'Electronic---Synth-pop',
                                             'Electronic---Dance-pop')]
    assert classify(styles, {}) == ['rock', 'synth-pop', 'electronic']
    evidence = {'instrument': {'electricguitar': .35, 'drums': .40, 'bass': .25},
                'moodtheme': {'upbeat': .35, 'calm': .25, 'melancholic': .20}}
    assert classify([], evidence) == ['band', 'upbeat', 'melancholic']


def test_original_style_export_merges_ranked_detail_without_losing_existing_tags(tmp_path):
    from scripts.original_audio.export_recommend import export
    from app.schemas.utawaku_recommend import OriginalRecommendTagCatalog

    base = tmp_path / 'base.json'
    report = tmp_path / 'report.json'
    output = tmp_path / 'recommend.json'
    base.write_text(json.dumps({'source': 'test', 'items': {
        'Original001': ['rock', 'bright', 'style-rock-hard-rock'], 'Original002': ['dance-pop'],
    }}), encoding='utf-8')
    report.write_text(json.dumps({'items': [{
        'status': 'completed', 'youtube_video_id': 'Original001', 'candidates': [
            {'style': 'Rock---Gothic Metal', 'score': 0.22},
            {'style': 'Rock---Melodic Death Metal', 'score': 0.14},
            {'style': 'Electronic---Eurodance', 'score': 0.09},
            {'style': 'Pop---K-pop', 'score': 0.08},
            {'style': 'Rock---Power Metal', 'score': 0.04},
            {'style': 'Rock---Indie Rock', 'score': 0.03},
        ],
    }]}), encoding='utf-8')
    export(report, tmp_path, output, base)
    tags = OriginalRecommendTagCatalog.model_validate_json(output.read_bytes()).items
    assert tags['Original001'] == [
        'rock', 'bright', 'electronic', 'style-rock-gothic-metal',
        'style-rock-melodic-death-metal', 'style-electronic-eurodance',
    ]
    assert tags['Original002'] == ['dance-pop']


def test_original_exports_split_jazz_funk_and_disco_from_city_pop():
    from scripts.original_audio.export_recommend import with_style_details

    def classify(label):
        return with_style_details(['funk', 'bright'], [{'style': label, 'score': .12}])

    assert classify('Jazz---Smooth Jazz') == ['bright', 'style-jazz-jazz']
    assert classify('Funk / Soul---Funk') == ['bright', 'style-funk-funk']
    assert classify('Funk / Soul---Disco') == ['bright', 'style-electronic-disco']
    assert classify('Pop---City Pop') == ['bright', 'style-pop-city-pop']
    assert classify('Hip Hop---Pop Rap') == ['bright', 'style-hiphop-pop-rap']
    assert classify('Funk / Soul---Contemporary R&B') == ['bright', 'style-funk-contemporary-r-b']
    assert classify('Non-Music---Radioplay') == ['bright']


def test_original_style_imports_standalone_url_json_with_matching_catalog_id(tmp_path):
    from scripts.original_audio.export_recommend import merge_url_results

    catalog = tmp_path / 'recommend.json'
    catalog.write_text(json.dumps({'source': 'test', 'items': {
        'Original001': ['rock', 'bright'], 'Original002': ['dance-pop'],
    }}), encoding='utf-8')
    results = tmp_path / 'results'
    results.mkdir()
    for video_id in ('Original001', 'Unmatched01'):
        (results / f'{video_id}.json').write_text(json.dumps({'youtube_id': video_id, 'genres': [
            {'label': 'Rock---Gothic Metal', 'score': 0.22},
        ]}), encoding='utf-8')

    assert merge_url_results(results, catalog, catalog) == (1, 1)
    assert merge_url_results(results, catalog, catalog) == (1, 0)
    assert json.loads(catalog.read_text(encoding='utf-8'))['items'] == {
        'Original001': ['rock', 'bright', 'style-rock-gothic-metal'], 'Original002': ['dance-pop'],
    }


def test_original_style_backfill_recovers_missing_styles_without_tagging_mc(tmp_path):
    from scripts.original_audio.export_recommend import merge_url_results

    catalog = tmp_path / 'recommend.json'
    catalog.write_text(json.dumps({'source': 'fixture', 'items': {
        'Original001': [], 'Original002': ['bright'], 'Original003': [],
    }}), encoding='utf-8')
    results = tmp_path / 'results'
    results.mkdir()
    report = tmp_path / 'report.json'
    report.write_text(json.dumps({'items': [
        dict(youtube_video_id='Original001', status='completed', title='MC2 - Live',
             candidates=[dict(style='Folk, World, & Country---Folk', score=.10)]),
        dict(youtube_video_id='Original002', status='completed', title='Track',
             candidates=[dict(style='Pop---K-pop', score=.25),
                         dict(style='Hip Hop---Trap', score=.07),
                         dict(style='Pop---Ballad', score=.06)]),
        dict(youtube_video_id='Original003', status='completed', title='Another track',
             candidates=[dict(style='Funk / Soul---Contemporary R&B', score=.12)]),
    ]}), encoding='utf-8')
    (results / 'Original003.json').write_text(json.dumps({
        'youtube_id': 'Original003', 'genres': [{'label': 'Hip Hop---Pop Rap', 'score': .15}],
    }), encoding='utf-8')

    assert merge_url_results(results, catalog, catalog, report) == (2, 2)
    assert merge_url_results(results, catalog, catalog, report) == (2, 0)
    assert json.loads(catalog.read_text(encoding='utf-8'))['items'] == {
        'Original001': [], 'Original002': ['bright', 'ballad'], 'Original003': ['style-hiphop-pop-rap'],
    }


def test_new_original_url_json_adds_styles_and_moods_when_requested(tmp_path):
    from scripts.original_audio.export_recommend import merge_url_results

    catalog = tmp_path / 'recommend.json'
    catalog.write_text(json.dumps({'source': 'fixture', 'items': {'Original001': ['band']}}),
                       encoding='utf-8')
    results = tmp_path / 'results'
    results.mkdir()
    (results / 'Original002.json').write_text(json.dumps({
        'youtube_id': 'Original002',
        'genres': [{'label': 'Hip Hop---Pop Rap', 'score': .15}, {'label': 'Rock---Hard Rock', 'score': .03}],
        'moods': [{'label': 'upbeat', 'score': .12}, {'label': 'dark', 'score': .03}],
    }), encoding='utf-8')

    assert merge_url_results(results, catalog, catalog, include_new=True) == (1, 1)
    assert merge_url_results(results, catalog, catalog, include_new=True) == (1, 0)
    assert json.loads(catalog.read_text(encoding='utf-8'))['items'] == {
        'Original001': ['band'], 'Original002': ['upbeat', 'style-hiphop-pop-rap'],
    }


def test_original_recommend_uses_video_tags_and_credited_artists(monkeypatch, tmp_path):
    path = tmp_path / 'original.json'
    path.write_text('''{"source":"audio estimates","items":{
        "Original001":["rock","band","style-rock-hard-rock"],
        "Original002":["dance-pop","style-electronic-eurodance","style-jazz-jazz"]}}''', encoding='utf-8')
    monkeypatch.setattr(original_audio_tags, 'CATALOG', path)
    monkeypatch.setattr(svc, 'tag_rows', lambda: [])
    monkeypatch.setattr(svc, '_cache', {})
    releases = [
        dict(recording_id=10, youtube_video_id='Original001', title='Rock song', title_ko=None,
             artist_name='A and B', credited_artist_ids=[1, 2], genres=['synth-pop'], moods=[]),
        dict(recording_id=11, youtube_video_id='Original002', title='Dance song', title_ko=None,
             artist_name='C', credited_artist_ids=[3], genres=[], moods=[]),
    ]
    artists = {i: dict(artist_id=i, name=f'Artist {i}', name_ko=None, agency=None) for i in (1, 2, 3)}
    monkeypatch.setattr(svc.repository, 'original_releases', lambda session, reviewed: (releases, artists))

    original = svc.load_index(None, 'original')
    tags = {row['value']: row['song_count'] for row in svc.options(original)['tags']}
    assert tags['vsinger-original'] == 2 and tags['band'] == 1
    assert tags['rock'] == 0 and tags['synth-pop'] == 1
    assert 'hikigatari' not in tags and 'anime' not in tags
    assert 'style-rock-hard-rock' not in tags and tags['style-electronic-eurodance'] == 1
    assert 'funk' not in tags and tags['style-jazz-jazz'] == 1
    chosen = svc.recommend(original, tags=['vsinger-original', 'band'])['items']
    assert [row['artist_id'] for row in chosen] == [1, 2]
    assert all(row['top_songs'][0]['video_id'] == 'Original001' for row in chosen)
    assert svc.song_page(original, tags=['dance-pop'])['total'] == 1
    assert svc.song_page(original, tags=['style-electronic-eurodance'])['items'][0]['song_id'] == 11
    assert svc.song_page(original, tags=['funk'])['items'][0]['song_id'] == 11
    assert svc.recommend(original, tags=['funk'])['items'][0]['artist_id'] == 3
    assert svc.recommend(original, song_ids=[11])['items'][0]['artist_id'] == 3


def test_tags_require_matching_title_and_counts_are_summed():
    idx = index()
    assert idx['songs'][12]['tags'] == []  # stored title changed: tag not applied
    assert idx['songs'][10]['performance_count'] == 47 and idx['songs'][10]['singer_count'] == 3
    assert idx['singers'][1]['total'] == 46


def test_merge_fill_empty_preserves_catalog_tags(monkeypatch, tmp_path):
    catalog = tmp_path / 'catalog.json'
    original = {
        'source': 'fixture', 'generated_on': '2026-12-07',
        'items': [
            {'song_id': 10, 'title': 'Tagged', 'tags': ['rock']},
            {'song_id': 11, 'title': 'Empty', 'tags': []},
            {'song_id': 12, 'title': 'Still empty', 'tags': []},
        ],
    }
    catalog.write_text(json.dumps(original), encoding='utf-8')
    monkeypatch.setattr(merge_utawaku_tag_batches, 'TAGS_FILE', catalog)
    inputs = original['items'] + [{'song_id': 13, 'title': 'New'}]
    result = [
        {'song_id': 10, 'style': ['dance-pop']},
        {'song_id': 11, 'style': ['synth-pop']},
        {'song_id': 12, 'style': []},
        {'song_id': 13, 'style': ['dance-pop']},
    ]
    for name, rows in [('batch_00.jsonl', inputs), ('batch_00.result.jsonl', result)]:
        (tmp_path / name).write_text('\n'.join(json.dumps(row) for row in rows), encoding='utf-8')

    command = ['merge', str(tmp_path), '--fill-empty']
    monkeypatch.setattr(sys, 'argv', [*command, '--dry-run'])
    merge_utawaku_tag_batches.main()
    assert json.loads(catalog.read_text(encoding='utf-8')) == original

    monkeypatch.setattr(sys, 'argv', command)
    merge_utawaku_tag_batches.main()
    actual = json.loads(catalog.read_text(encoding='utf-8'))['items']
    assert {item['song_id']: item['tags'] for item in actual} == {
        10: ['rock'], 11: ['synth-pop'], 12: [], 13: ['dance-pop'],
    }


def test_tag_recommendation_ranks_by_share_and_skips_small_history():
    result = svc.recommend(index(), tags=['vocaloid'])
    assert [item['artist_id'] for item in result['items']] == [1, 2]
    assert result['candidate_count'] == 2
    top = result['items'][0]
    assert top['matched_performances'] == 40 and top['top_songs'][0]['song_id'] == 10


def test_tag_groups_weight_partial_matches():
    # genre=vocaloid + energy=calm: song 10 matches 1 of 2 groups, so it counts half
    result = svc.recommend(index(), tags=['vocaloid', 'calm'])
    assert result['items'][0]['artist_id'] == 1
    groups, hiki = svc._selected_groups(['vocaloid', 'calm'])
    assert svc._matches(['vocaloid', 'upbeat'], groups) == 1 and len(groups) == 2 and not hiki


def hiki_index():
    # artist 1: 40 of 46 performances in 弾き語り streams; artist 2: 2 of 60
    data = [(1, 10, 40, 36), (1, 11, 5, 4), (1, 12, 1, 0), (2, 11, 30, 2), (2, 12, 20, 0), (2, 10, 10, 0)]
    rows = [dict(artist_id=a, name=f'A{a}', name_ko=None, agency=None, song_id=s, n=n, hiki=h)
            for a, s, n, h in data]
    return {**svc.build_index(rows, SONGS, TAGS), 'tag_source': 'test'}


def test_hikigatari_badge_filter_and_score():
    idx = hiki_index()
    assert idx['profiles'][1]['hikigatari'] is True and idx['profiles'][1]['hikigatari_performances'] == 40
    assert idx['profiles'][2]['hikigatari'] is False  # 2/52 is far under the badge share
    assert idx['songs'][10]['hikigatari_count'] == 36
    # Hikigatari alone ranks by the share of 弾き語り performances, across untagged songs too
    alone = svc.recommend(idx, tags=['hikigatari'])
    assert [item['artist_id'] for item in alone['items']][0] == 1 and alone['items'][0]['hikigatari']
    assert alone['items'][0]['matched_performances'] == 40  # 弾き語り performances, not every play
    # anime alone favours artist 2; adding hikigatari favours artist 1, who sings in 弾き語り streams
    assert svc.recommend(idx, tags=['anime'])['items'][0]['artist_id'] == 2
    both = svc.recommend(idx, tags=['anime', 'hikigatari'])
    assert [item['artist_id'] for item in both['items']] == [1, 2]
    assert both['items'][0]['score'] > both['items'][1]['score']
    # Song list: songs sung in a 弾き語り stream, AND with other groups
    assert svc.song_page(idx, tags=['hikigatari'])['total'] == 2
    assert svc.song_page(idx, tags=['hikigatari', 'anime'])['total'] == 1
    opts = {tag['value']: tag for tag in svc.options(idx)['tags']}
    assert opts['hikigatari']['group'] == 'perform' and opts['hikigatari']['song_count'] == 2


def test_cover_rows_count_hikigatari_titles():
    rows, _, _ = svc.cover_count_rows(
        [dict(cover_id=1, video_id='a' * 11, title='voc 弾き語り', published_at='2026-05-01', artist_id=1, name='A1', name_ko=None,
              agency=None),
         dict(cover_id=2, video_id='b' * 11, title='voc', published_at='2025-01-01', artist_id=1, name='A1', name_ko=None,
              agency=None)],
        [dict(id=10, title_native='voc', title_latin=None, artists=['P'])], song_tags={10: ['vocaloid']})
    assert rows == [dict(artist_id=1, name='A1', name_ko=None, agency=None, song_id=10, n=2, hiki=1,
                         video_id='a' * 11)]
    idx = {**svc.build_index(rows * 4, SONGS[:1], TAGS, min_count=8, source='cover'), 'tag_source': 'test'}
    assert svc.recommend(idx, tags=['vocaloid'])['items'][0]['top_songs'][0]['video_id'] == 'a' * 11


def test_song_recommendation_and_agency_filter():
    result = svc.recommend(index(), song_ids=[11, 12])
    assert result['items'][0]['artist_id'] == 2
    assert result['items'][0]['score'] == 1.0
    independent = svc.recommend(index(), song_ids=[11], agency='independent')
    assert [item['artist_id'] for item in independent['items']] == [2]
    assert svc.recommend(index(), song_ids=[999])['items'] == []


def test_song_page_filters_and_options():
    idx = index()
    page = svc.song_page(idx, q='애니')
    assert [song['song_id'] for song in page['items']] == [11]
    assert svc.song_page(idx, tags=['vocaloid'])['total'] == 1
    assert svc.song_page(idx, tags=['anime', 'vocaloid'])['total'] == 2  # same group: OR
    assert svc.song_page(idx, tags=['anime', 'upbeat'])['total'] == 0  # across groups: AND
    assert svc.song_page(idx, tags=['synth-pop', 'dance-pop'])['total'] == 2
    assert svc.song_page(idx, tags=['dance-pop', 'vocaloid'])['total'] == 0
    opts = svc.options(idx)
    assert {tag['label'] for tag in opts['tags'] if tag['group'] == 'style' and tag['song_count']} == {
        '신스팝', '댄스팝'
    }
    assert {tag['value']: tag['group'] for tag in opts['tags']}['melancholic'] == 'emotion'
    assert opts['tagged_song_count'] == 2
    assert {tag['value']: tag['song_count'] for tag in opts['tags']}['anime'] == 1


def test_published_tag_file_is_valid():
    source, items = svc.tag_catalog()
    assert source and items


def test_profiles_mark_feature_tags_and_versatile_mode():
    idx = index()
    # artist 1 sings mostly the vocaloid song, so vocaloid stands out against the pooled share
    features = {tag['value'] for tag in idx['profiles'][1]['feature_tags']}
    assert 'vocaloid' in features and idx['profiles'][1]['balanced'] is False
    assert svc.profile(idx, 3)['available'] is False  # under the history threshold
    assert svc.profile(idx, 999)['available'] is False
    alone = svc.recommend(idx, mode='versatile')
    assert alone['items'] and alone['items'][0]['matched_performances'] == alone['items'][0]['total_performances']
    mixed = svc.recommend(idx, tags=['vocaloid'], mode='versatile')
    assert {item['artist_id'] for item in mixed['items']} == {1, 2}


def test_versatility_prefers_even_repertoires():
    data = [(1, 10, 40), (1, 11, 40), (2, 10, 80)]  # 1: half vocaloid, half anime; 2: vocaloid only
    rows = [dict(artist_id=a, name=f'A{a}', name_ko=None, agency=None, song_id=s, n=n) for a, s, n in data]
    idx = {**svc.build_index(rows, SONGS[:2], TAGS), 'tag_source': 'test'}
    assert idx['profiles'][1]['versatility'] > idx['profiles'][2]['versatility']
    assert [item['artist_id'] for item in svc.recommend(idx, mode='versatile')['items']] == [1, 2]
