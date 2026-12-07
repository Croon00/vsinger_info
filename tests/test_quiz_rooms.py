"""Multiplayer title quiz rooms (beta): fixture songs only, no database or YouTube."""
import asyncio
import dataclasses
import random

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.api.routers import quiz_rooms as router_module
from app.services import quiz_room_pool as pool
from app.services import quiz_rooms
from app.services.quiz_rooms import Hub, RoomError


def song(n, artist='A', agency='KAMITSUBAKI', duration=240):
    return pool.Song(video_id=f'vid{n:08d}', recording_id=n, title=f'Song {n}', title_ko=None, artist=artist,
                     artist_ids=frozenset({hash(artist) % 1000}), agencies=frozenset({agency}), duration=duration)


SONGS = [song(i, artist='A' if i % 2 else 'B') for i in range(12)] + \
        [song(100 + i, artist='C', agency='RK Music') for i in range(3)]


ANSWERS = {n: dict(clean_title=f'Song {n}', ko_translation=f'노래 {n}', ko_reading=f'송 {n}', aliases=[])
           for n in range(200)}


def test_draw_gives_distinct_titles_answers_and_clip_inside_song():
    questions = pool.draw(SONGS, count=10, listen=20, rng=random.Random(1), answers=ANSWERS)
    assert len(questions) == 10
    assert len({q['video_id'] for q in questions}) == 10
    for q in questions:
        titles = [o['title'] for o in q['options']]
        assert len(titles) == 4 and len(set(titles)) == 4
        assert q['options'][q['correct']]['title'] == q['song']['clean_title']
        n = int(q['video_id'][3:])
        assert set(q['answers']) == {f'song{n}', f'노래{n}', f'송{n}'}
        assert q['song']['ko_reading'] == f'송 {n}'
        assert pool.INTRO_SECONDS <= q['clip_start'] <= 240 - pool.OUTRO_SECONDS - 20


def test_draw_needs_four_titles_and_scope_filters_agencies():
    rk = pool.scoped(SONGS, ['RK Music'])
    assert len(rk) == 3
    with pytest.raises(ValueError):
        pool.draw(rk, count=5, listen=20, rng=random.Random(1), answers=ANSWERS)
    assert pool.clip_start(song(1, duration=40), 30, random.Random(1)) == 10  # short MV: as late as fits


def test_scope_mixes_groups_single_singers_and_others(monkeypatch):
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)
    solo = dataclasses.replace(song(300, artist='D', agency=None), agencies=frozenset())
    other_agency = song(301, artist='E', agency='Other Label')
    songs = [*SONGS, solo, other_agency]
    c_id, a_id = hash('C') % 1000, hash('A') % 1000
    assert len(pool.scoped(songs, [])) == len(songs)
    assert {s.recording_id for s in pool.scoped(songs, ['others'])} == {300, 301}
    mixed = pool.scoped(songs, ['others'], [c_id, a_id])  # group + singers of two other groups
    assert {s.artist for s in mixed} == {'A', 'C', 'D', 'E'}
    assert {s.artist for s in pool.scoped(songs, [], [c_id])} == {'C'}
    artists = {c_id: dict(name='C', name_ko='씨', agency='RK Music'),
               hash('D') % 1000: dict(name='D', name_ko=None, agency=None)}
    summary = pool.summary(songs, artists)
    assert [g['name'] for g in summary['agencies']] == [*pool.SELECTABLE_AGENCIES, 'others']
    assert {g['name']: g['count'] for g in summary['agencies']}['others'] == 2
    assert summary['artists'] == [dict(id=c_id, name='C', name_ko='씨', group='RK Music', agency='RK Music', count=3),
                                  dict(id=hash('D') % 1000, name='D', name_ko=None, group='others', agency=None,
                                       count=1)]


def test_load_leaves_out_unplayable_videos(monkeypatch):
    pool.clear_cache()
    monkeypatch.setitem(pool._LOADERS, 'original', lambda session: list(SONGS))
    monkeypatch.setattr(pool, 'unplayable_videos', lambda: frozenset({SONGS[0].video_id, SONGS[3].video_id}))
    songs = pool.load(None, 'original', now=0)
    assert len(songs) == len(SONGS) - 2 and SONGS[0] not in songs and SONGS[3] not in songs
    assert len(pool.load(None, 'original', now=1, include_unplayable=True)) == len(SONGS)  # checker sees all
    pool.clear_cache()


def test_distractors_prefer_same_singer():
    answer = SONGS[1]
    picked = pool.distractors(answer, SONGS, random.Random(3))
    assert all(p.artist == answer.artist for p in picked)


def test_answers_ignore_spacing_case_kana_and_allow_one_typo():
    entry = pool.answer_entry(
        pool.Song(video_id='v', recording_id=1, title='【MV】未来証明 (feat. 誰か) / 歌手', title_ko=None, artist='A',
                  artist_ids=frozenset(), agencies=frozenset(), duration=200),
        {1: dict(clean_title='未来証明', ko_translation='미래 증명', ko_reading='미라이쇼메이',
                 aliases=['미라이쇼우메이'])})
    answers = entry['answers']
    assert entry['display']['clean_title'] == '未来証明'
    for typed in ('未来証明', '미래증명', '미 라 이 쇼 메 이', '미라이쇼우메이', '미라이쇼메', '미라이소메이'):
        assert pool.is_correct(typed, answers), typed
    for typed in ('미래', '쇼메이', '', '!!!'):
        assert not pool.is_correct(typed, answers), typed
    english = pool.answer_entry(song(7), {})  # no answer data: a Latin title is asked as is
    assert pool.is_correct('song7', english['answers']) and pool.is_correct('SONG 7!', english['answers'])
    assert pool.normalize_answer('ドライ・フラワー') == pool.normalize_answer('どらいふらわー')
    assert pool.is_correct('Song', ['song']) and not pool.is_correct('Son', ['song'])  # short: no typo allowed
    kana_only = pool.Song(video_id='k', recording_id=99, title='未来', title_ko=None, artist='A',
                          artist_ids=frozenset(), agencies=frozenset(), duration=200)
    assert pool.answer_entry(kana_only, {}) is None  # cannot be typed without answer data


class Inbox:
    def __init__(self):
        self.messages = []

    async def __call__(self, message):
        self.messages.append(message)

    def last(self, kind='room'):
        return next(m for m in reversed(self.messages) if m['type'] == kind)


async def songs(source='original'):
    return SONGS


def run(coro):
    return asyncio.run(coro)


def title_of(room):
    return room.question['song']['clean_title']


def test_room_game_flow_first_correct_chat_scores_and_ranks(monkeypatch):
    monkeypatch.setattr(quiz_rooms, 'LEAD_MS', 0)
    monkeypatch.setattr(quiz_rooms, 'CHAT_WINDOW', 0)  # no rate limit while replaying a whole game
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)

    async def scenario():
        hub = Hub(songs, rng=random.Random(5))
        host_inbox, guest_inbox = Inbox(), Inbox()
        room, host = await hub.create('호스트', host_inbox)
        assert host_inbox.messages[0]['type'] == 'welcome' and len(room.code) == quiz_rooms.CODE_LENGTH
        _, guest = await hub.join(room.code.lower(), '게스트', None, guest_inbox)
        with pytest.raises(RoomError) as denied:
            await hub.start(room, guest)
        assert denied.value.code == 'not_host'
        await hub.update_settings(room, host, dict(count=10, listen_seconds=15, agencies=[]))
        await hub.start(room, host)
        snap = guest_inbox.last()['room']
        assert snap['state'] == 'question' and snap['total'] == 10
        assert 'answers' not in snap['question'] and 'song' not in snap['question']
        for index in range(10):
            await hub.chat(room, guest, dict(text='모르겠다'))  # wrong: shown to everyone, still open
            wrong = host_inbox.last('chat')['message']
            assert wrong['text'] == '모르겠다' and wrong['name'] == '게스트' and wrong['kind'] == 'chat'
            assert room.state == 'question'
            await hub.chat(room, host, dict(text=' ' + title_of(room).upper().replace(' ', '') + ' '))
            assert room.state == 'question'  # the singer is still open
            with pytest.raises(RoomError) as taken:
                await hub.chat(room, guest, dict(text=title_of(room)))  # found already: refused privately
            assert taken.value.code == 'claimed'
            await hub.chat(room, host, dict(text=room.question['song']['artist']))
            assert room.state == 'reveal'  # title and singer found (no year on these clips): reveal at once
            after = guest_inbox.last()['room']
            assert after['reveal']['winner']['name'] == '호스트'
            assert after['reveal']['song']['clean_title'] == title_of(room)
            texts = [m['text'] for m in after['chat']]
            assert any(t.startswith('호스트님 제목 정답! +') for t in texts)
            assert title_of(room).upper() not in ' '.join(texts)  # answer hidden
            await hub.chat(room, guest, dict(text=title_of(room)))  # after the reveal: plain chat, no points
            assert guest.score == 0
            await hub.next(room, host)
        final = host_inbox.last()['room']
        assert final['state'] == 'finished'
        assert [r['name'] for r in final['ranking']] == ['호스트', '게스트']
        assert final['ranking'][0]['correct'] == 10 and final['ranking'][1]['score'] == 0
        singer = quiz_rooms.PART_POINTS['artist']
        assert 10 * (quiz_rooms.BASE_POINTS + singer) <= final['ranking'][0]['score'] <= \
            10 * (quiz_rooms.BASE_POINTS + quiz_rooms.SPEED_POINTS + singer)
        if room.timer:
            room.timer.cancel()
    run(scenario())


def test_join_rules_reconnect_and_host_handover(monkeypatch):
    monkeypatch.setattr(quiz_rooms, 'MAX_PLAYERS', 2)

    async def scenario():
        hub = Hub(songs)
        a, b = Inbox(), Inbox()
        room, host = await hub.create('a', a)
        with pytest.raises(RoomError) as taken:
            await hub.join(room.code, 'a', None, Inbox())
        assert taken.value.code == 'name_taken'
        _, guest = await hub.join(room.code, 'b', None, b)
        assert (host.color, guest.color) == (0, 1)  # each player gets the lowest free name color
        with pytest.raises(RoomError) as full:
            await hub.join(room.code, 'c', None, Inbox())
        assert full.value.code == 'room_full'
        with pytest.raises(RoomError) as missing:
            await hub.join('ZZZZZ', 'c', None, Inbox())
        assert missing.value.code == 'room_not_found'
        # Reconnect with the token keeps the same player.
        b2 = Inbox()
        _, again = await hub.join(room.code, 'ignored', guest.token, b2)
        assert again is guest and guest.send is b2
        await hub.leave(room, guest, b)  # stale socket: nothing happens
        assert guest.id in room.players
        # The host leaves the lobby: the guest becomes host.
        await hub.leave(room, host, a)
        assert room.host == guest.id and host.id not in room.players
        _, newcomer = await hub.join(room.code, 'c', None, Inbox())
        assert newcomer.color == 0  # the color of the player who left is reused
        await hub.leave(room, newcomer, newcomer.send)
        await hub.leave(room, guest, b2)
        assert room.code not in hub.rooms
    run(scenario())


def test_choice_mode_reveals_when_everyone_has_picked(monkeypatch):
    monkeypatch.setattr(quiz_rooms, 'LEAD_MS', 0)
    monkeypatch.setattr(quiz_rooms, 'CHAT_WINDOW', 0)
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)

    async def scenario():
        hub = Hub(songs, rng=random.Random(7))
        a_inbox, b_inbox, c_inbox = Inbox(), Inbox(), Inbox()
        room, a = await hub.create('a', a_inbox)
        _, b = await hub.join(room.code, 'b', None, b_inbox)
        _, c = await hub.join(room.code, 'c', None, c_inbox)
        with pytest.raises(RoomError):
            await hub.update_settings(room, a, dict(mode='typing'))
        await hub.update_settings(room, a, dict(count=10, listen_seconds=15, mode='choice'))
        await hub.start(room, a)
        snap = b_inbox.last()['room']
        assert snap['settings']['mode'] == 'choice' and len(snap['question']['options']) == 4
        assert 'correct' not in snap['question']
        option = snap['question']['options'][0]  # translation/reading and Korean names come with each option
        assert option['ko_translation'].startswith('노래 ') and option['ko_reading'].startswith('송 ')
        assert set(option) >= {'title', 'artist', 'artist_ko', 'ko_translation', 'ko_reading'}
        for index in range(10):
            correct = room.question['correct']
            wrong = (correct + 1) % 4
            await hub.answer(room, b, dict(index=index, choice=correct))
            await hub.answer(room, a, dict(index=index, choice=correct))
            await hub.answer(room, a, dict(index=index, choice=wrong))  # second pick ignored
            assert room.state == 'question'  # c has not confirmed yet
            assert b_inbox.last()['room']['question']['my_choice'] == correct
            with pytest.raises(RoomError) as spoiler:
                await hub.chat(room, c, dict(text=room.question['song']['clean_title']))
            assert spoiler.value.code == 'spoiler'
            await hub.chat(room, c, dict(text='이거 어렵다'))  # other chat still works
            await hub.answer(room, c, dict(index=index, choice=wrong if index else correct))
            assert room.state == 'reveal'  # everyone confirmed: revealed at once
            assert all(p['answered'] for p in a_inbox.last()['room']['players'])
            reveal = a_inbox.last()['room']['reveal']
            assert reveal['correct'] == correct and len(reveal['results']) == 3
            points = {r['player']: r['points'] for r in reveal['results']}
            # Correct picks score 500 plus a speed bonus; confirmed right after the start, nearly all of it.
            assert all(quiz_rooms.BASE_POINTS < points[p.id] <= quiz_rooms.BASE_POINTS + quiz_rooms.SPEED_POINTS
                       for p in (a, b) + ((c,) if index == 0 else ()))
            if index:
                assert points[c.id] == 0
            assert a_inbox.last()['room']['chat'][-1]['text'].endswith(f'{3 if index == 0 else 2}명 정답')
            await hub.next(room, a)
        final = a_inbox.last()['room']
        ranking = [(r['name'], r['correct']) for r in final['ranking']]
        assert sorted(ranking[:2]) == [('a', 10), ('b', 10)] and ranking[2] == ('c', 1)
        assert all(9000 < r['score'] <= 10000 for r in final['ranking'][:2]) and 500 < final['ranking'][2]['score'] <= 1000
        if room.timer:
            room.timer.cancel()
    run(scenario())


def test_choice_mode_ten_seconds_and_disconnected_players_are_not_waited_for(monkeypatch):
    monkeypatch.setattr(quiz_rooms, 'LEAD_MS', 0)
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)

    async def scenario():
        hub = Hub(songs, rng=random.Random(2))
        a_inbox, b_inbox, c_inbox = Inbox(), Inbox(), Inbox()
        room, a = await hub.create('a', a_inbox)
        _, b = await hub.join(room.code, 'b', None, b_inbox)
        _, c = await hub.join(room.code, 'c', None, c_inbox)
        with pytest.raises(RoomError):
            await hub.update_settings(room, a, dict(listen_seconds=10))  # chat mode: 10 s is not offered
        await hub.update_settings(room, a, dict(count=10, listen_seconds=10, mode='choice'))
        assert room.listen == 10
        await hub.start(room, a)
        assert room.question['listen_seconds'] == 10
        await hub.answer(room, a, dict(index=0, choice=0))
        await hub.leave(room, c, c_inbox)  # c drops mid-game: not waited for
        assert room.state == 'question'
        await hub.answer(room, b, dict(index=0, choice=1))
        assert room.state == 'reveal'
        await hub.next(room, a)
        await hub.answer(room, a, dict(index=1, choice=0))
        await hub.leave(room, b, b_inbox)  # the last one still to pick leaves: reveal now
        assert room.state == 'reveal' and room.index == 1
        room.timer.cancel()
        a_after = Inbox()
        room2, host = await hub.create('h', a_after)
        await hub.update_settings(room2, host, dict(mode='choice', listen_seconds=10))
        await hub.update_settings(room2, host, dict(mode='chat'))  # back to chat: 10 s becomes 15 s
        assert room2.listen == 15
    run(scenario())


def covers_by_many():
    """Five singers covering songs 0..5; each song is sung by several of them."""
    singers = [('S1', '가수일', 'RK Music'), ('S2', None, 'RK Music'), ('S3', '가수삼', 'KAMITSUBAKI'),
               ('S4', None, None), ('S5', None, 'RIOT MUSIC')]
    out = []
    for n in range(6):
        for i, (name, ko, agency) in enumerate(singers):
            if (n + i) % 2:
                continue
            out.append(dataclasses.replace(song(n, artist=name, agency=agency or 'x'), artist_ko=ko,
                                           video_id=f'v{n:02d}{i:07d}', original_artist='原曲歌手',
                                           avatar_url=f'https://img.example/{name}.png',
                                           agencies=frozenset({agency} - {None})))
    return out


def test_singer_target_asks_who_sings_with_other_singers_of_the_same_song():
    clips = covers_by_many()
    questions = pool.draw(clips, count=6, listen=20, rng=random.Random(4), answers=ANSWERS, target='singer')
    assert len(questions) == 6
    for q in questions:
        singer = q['song']['artist']
        names = [o['title'] for o in q['options']]
        assert q['target'] == 'singer' and names[q['correct']] == singer and len(set(names)) == len(names) == 4
        assert pool.normalize_answer(singer) in q['answers'] and q['artist_answers'] == []
        # Each singer option carries that singer's profile image.
        assert [o['avatar_url'] for o in q['options']] == [f'https://img.example/{n}.png' for n in names]
        assert q['prompt']['title'] == q['song']['clean_title'] and q['prompt']['original_artist'] == '原曲歌手'
        title_key = pool.normalize(q['song']['title'])
        same_song = {c.artist for c in clips if c.key == title_key}
        # Other singers of the same song come first, so the title gives nothing away.
        assert set(names) & same_song == set(names) if len(same_song) >= 4 else same_song <= set(names)
    title_q = pool.draw(clips, count=6, listen=20, rng=random.Random(4), answers=ANSWERS)
    assert all(o['original_artist'] == '原曲歌手' for q in title_q for o in q['options'])
    assert all(q['target'] == 'title' and 'prompt' not in q for q in title_q)
    with pytest.raises(ValueError):  # a single singer cannot be told apart
        pool.draw([c for c in clips if c.artist == 'S1'] * 2, count=5, listen=20, rng=random.Random(1),
                  answers=ANSWERS, target='singer')


def test_singer_target_setting_and_chat(monkeypatch):
    monkeypatch.setattr(quiz_rooms, 'LEAD_MS', 0)
    monkeypatch.setattr(quiz_rooms, 'CHAT_WINDOW', 0)
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)

    async def clips(source='original'):
        return covers_by_many()

    async def scenario():
        hub = Hub(clips, rng=random.Random(6))
        inbox = Inbox()
        room, host = await hub.create('h', inbox)
        with pytest.raises(RoomError):
            await hub.update_settings(room, host, dict(target='singer'))  # originals: one singer per MV
        await hub.update_settings(room, host, dict(source='cover', target='singer', count=10, listen_seconds=15))
        await hub.start(room, host)
        snap = inbox.last()['room']
        assert snap['question']['target'] == 'singer' and snap['question']['prompt']['title']
        assert snap['question']['kinds'] == ['title', 'year'] or snap['question']['kinds'] == ['title']
        singer = room.question['song']['artist']
        await hub.chat(room, host, dict(text=singer))
        snap = inbox.last()['room']
        line = next(m for m in snap['chat'] if m['kind'] == 'correct')
        assert line['text'].startswith('h님 가수 정답!')
        found = snap['question']['found'][0]
        assert found['kind'] == 'title' and found['value'].startswith(singer)
        assert snap['state'] == 'reveal'  # no year in these clips: the singer was the only answer
        await hub.next(room, host)
        room.timer.cancel()
        room.state = 'lobby'
        await hub.update_settings(room, host, dict(source='original'))  # back to originals: title again
        assert room.target == 'title'
    run(scenario())


def test_choice_points_grow_with_speed():
    points = quiz_rooms.Hub._choice_points
    assert points(False, 0, 20) == 0
    assert points(True, 0, 20) == 1000
    assert points(True, 5000, 20) == 875 > points(True, 15000, 20) == 625
    assert points(True, 21000, 20) == 500  # confirmed in the grace time: base points only


def test_hanja_reading_is_accepted():
    title = pool.Song(video_id='t', recording_id=5, title='透影', title_ko=None, artist='A',
                      artist_ids=frozenset(), agencies=frozenset(), duration=200)
    entry = pool.answer_entry(title, {5: dict(clean_title='透影', ko_translation='투명한 그림자',
                                              ko_reading='토에이', ko_hanja='투영', aliases=[])})
    assert pool.is_correct('투영', entry['answers']) and pool.is_correct('토에이', entry['answers'])


def test_cover_and_utawaku_songs_use_korean_title_aliases_and_stay_inside_the_song():
    sung = pool.Song(video_id='u', recording_id=None, title='うっせぇわ', title_ko='시끄러워', artist='A',
                     artist_ids=frozenset(), agencies=frozenset(), duration=200, offset=3600,
                     aliases=('Usseewa',), original_artist='Ado')
    entry = pool.answer_entry(sung, {})
    assert pool.is_correct('시끄러워', entry['answers']) and pool.is_correct('usseewa', entry['answers'])
    assert pool.hints(entry['display']) == [dict(label='한국어 제목', text='ㅅㄲㄹㅇ')]
    no_korean = pool.Song(video_id='k', recording_id=None, title='いかないで', title_ko=None, artist='A',
                          artist_ids=frozenset(), agencies=frozenset(), duration=200)
    assert pool.answer_entry(no_korean, {}) is None  # nothing a Korean keyboard can type
    latin = pool.answer_entry(dataclasses.replace(no_korean, title='Lemon'), {})
    assert pool.hints(latin['display']) == []  # initials of a Latin title would give it away
    rng = random.Random(1)
    assert all(3600 <= pool.clip_start(sung, 20, rng) <= 3600 + 200 - 20 for _ in range(50))
    others = [dataclasses.replace(sung, video_id=f'x{i}', title=f'T{i}', title_ko=None, aliases=()) for i in range(4)]
    questions = pool.draw([sung, *others], count=5, listen=20, rng=random.Random(4), answers={})
    question = next(q for q in questions if q['video_id'] == 'u')
    assert question['song']['original_artist'] == 'Ado'


def test_room_source_setting_picks_the_loader(monkeypatch):
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)
    asked = []

    async def by_source(source='original'):
        asked.append(source)
        return SONGS

    async def scenario():
        hub = Hub(by_source, rng=random.Random(1))
        inbox = Inbox()
        room, host = await hub.create('a', inbox)
        with pytest.raises(RoomError):
            await hub.update_settings(room, host, dict(source='karaoke'))
        with pytest.raises(RoomError):
            await hub.update_settings(room, host, dict(count=5))  # 10..100 by tens
        await hub.update_settings(room, host, dict(source='utawaku', count=100))
        assert inbox.last()['room']['settings']['source'] == 'utawaku'
        for bad in (['x'], [0], ['1'], list(range(1, pool.MAX_PICKED_ARTISTS + 2))):
            with pytest.raises(RoomError):
                await hub.update_settings(room, host, dict(artists=bad))
        with pytest.raises(RoomError):
            await hub.update_settings(room, host, dict(agencies=['Unknown']))
        await hub.update_settings(room, host, dict(agencies=['others'], artists=[7, 3, 7]))
        assert inbox.last()['room']['settings']['artists'] == [3, 7]
        await hub.update_settings(room, host, dict(agencies=[], artists=[]))
        await hub.start(room, host)
        assert asked == ['utawaku'] and len(room.questions) == 15  # fewer songs than asked: all of them
        room.timer.cancel()
    run(scenario())


def test_initials_keep_spaces_and_non_hangul():
    assert pool.initials('미라이 쇼메이') == 'ㅁㄹㅇ ㅅㅁㅇ'
    assert pool.initials('1R 바캉스!') == '1R ㅂㅋㅅ!'
    assert pool.hints(dict(ko_reading='사미시이 히토', ko_translation='외로운 사람')) == [
        dict(label='독음', text='ㅅㅁㅅㅇ ㅎㅌ'), dict(label='번역', text='ㅇㄹㅇ ㅅㄹ')]
    assert pool.hints(dict(ko_reading='에러', ko_translation=None)) == [dict(label='독음', text='ㅇㄹ')]
    assert len(pool.hints(dict(ko_reading='엑스 마키나', ko_translation='엑스마키나'))) == 1  # same words once


def test_chat_hint_shows_initials_only_when_unsolved(monkeypatch):
    monkeypatch.setattr(quiz_rooms, 'LEAD_MS', 0)
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)

    async def scenario():
        hub = Hub(songs, rng=random.Random(2))
        inbox = Inbox()
        room, host = await hub.create('a', inbox)
        await hub.update_settings(room, host, dict(count=10, listen_seconds=15))
        await hub.start(room, host)
        assert room.hint_timer is not None and 'hint' not in inbox.last()['room']['question']
        n = int(room.question['video_id'][3:])
        await hub._show_hint(room, 0)
        snap = inbox.last()['room']
        assert snap['question']['hint'] == [dict(label='독음', text=f'ㅅ {n}'), dict(label='번역', text=f'ㄴㄹ {n}')]
        assert snap['chat'][-1]['text'] == f'초성 힌트: 독음 ㅅ {n} · 번역 ㄴㄹ {n}'
        await hub.chat(room, host, dict(text=room.question['song']['clean_title']))
        await hub.chat(room, host, dict(text=room.question['song']['artist']))
        assert room.state == 'reveal' and room.hint_timer is None
        await hub.next(room, host)
        await hub.chat(room, host, dict(text=room.question['song']['clean_title']))  # solved early
        await hub._show_hint(room, 1)
        assert not room.hint_shown  # no hint after the title was found
        room.timer.cancel()
    run(scenario())


def test_chat_title_singer_and_year_score_in_any_order(monkeypatch):
    monkeypatch.setattr(quiz_rooms, 'LEAD_MS', 0)
    monkeypatch.setattr(quiz_rooms, 'CHAT_WINDOW', 0)
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)
    named = [dataclasses.replace(s, artist='カピバラ', artist_names=('カピバラ', '카피바라', 'Capy'), year=2024)
             for s in SONGS]

    async def named_songs(source='original'):
        return named

    async def scenario():
        hub = Hub(named_songs, rng=random.Random(3))
        host_inbox, guest_inbox = Inbox(), Inbox()
        room, host = await hub.create('호스트', host_inbox)
        _, guest = await hub.join(room.code, '게스트', None, guest_inbox)
        await hub.update_settings(room, host, dict(count=10, listen_seconds=15))
        await hub.start(room, host)
        snap = host_inbox.last()['room']
        assert snap['question']['kinds'] == ['title', 'artist', 'year'] and snap['question']['found'] == []
        await hub.chat(room, guest, dict(text='카피 바라'))  # any name or alias of the singer, spacing ignored
        snap = host_inbox.last()['room']  # a found answer comes with the snapshot, shown to everyone at once
        line = snap['chat'][-1]
        assert line['kind'] == 'part' and line['text'] == '게스트님 가수 정답! +300' and room.state == 'question'
        assert snap['question']['found'] == [dict(kind='artist', player=guest.id, name='게스트', points=300,
                                                  value='カピバラ')]
        with pytest.raises(RoomError) as taken:
            await hub.chat(room, host, dict(text='capy'))  # already claimed: refused privately
        assert taken.value.code == 'claimed'
        await hub.chat(room, host, dict(text='2023'))  # wrong year is a plain guess
        assert host_inbox.last('chat')['message']['kind'] == 'chat'
        await hub.chat(room, host, dict(text='2024년'))
        assert host_inbox.last()['room']['chat'][-1]['text'] == '호스트님 연도 정답! +100'
        await hub.chat(room, guest, dict(text=title_of(room)))  # all three found: reveal at once
        snap = host_inbox.last()['room']
        assert snap['state'] == 'reveal'
        assert {(p['kind'], p['name'], p['points']) for p in snap['reveal']['parts']} == {
            ('artist', '게스트', 300), ('year', '호스트', 100)}
        assert snap['reveal']['song']['year'] == 2024 and snap['chat'][-1]['text'].endswith('· カピバラ · 2024년')
        assert host.score == 100 and guest.score >= 300 + quiz_rooms.BASE_POINTS
        await hub.next(room, host)
        assert room.claimed == {}  # each question starts over
        await hub.chat(room, host, dict(text=title_of(room)))  # title first this time
        assert room.state == 'question' and room.winner == host.id
        found = guest_inbox.last()['room']['question']['found']
        assert [(f['kind'], f['name']) for f in found] == [('title', '호스트')]
        assert found[0]['value'] == title_of(room) and found[0]['points'] > quiz_rooms.BASE_POINTS
        await hub.chat(room, guest, dict(text='2024'))
        assert room.state == 'question'
        with pytest.raises(RoomError) as taken:
            await hub.chat(room, host, dict(text='2024년'))
        assert taken.value.code == 'claimed' and taken.value.message == '연도는 이미 누가 맞혔어요.'
        await hub.chat(room, guest, dict(text='Capy'))
        assert room.state == 'reveal'
        room.timer.cancel()
    run(scenario())


def test_chat_limits_early_answer_and_timeout_reveal(monkeypatch):
    monkeypatch.setattr(quiz_rooms, 'LEAD_MS', 60_000)  # the clip has not started yet
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)

    async def scenario():
        hub = Hub(songs)
        inbox = Inbox()
        room, host = await hub.create('a', inbox)
        _, guest = await hub.join(room.code, 'b', None, Inbox())
        await hub.chat(room, host, dict(text='안녕' * 40))  # lobby chat, cut to 50 characters
        assert len(inbox.last('chat')['message']['text']) == quiz_rooms.CHAT_MAX
        await hub.update_settings(room, host, dict(count=10, listen_seconds=15, agencies=['KAMITSUBAKI']))
        with pytest.raises(RoomError):
            await hub.update_settings(room, host, dict(count=7))
        await hub.start(room, host)
        assert room.chat == type(room.chat)()  # a new game starts with an empty chat
        with pytest.raises(RoomError) as early:
            await hub.chat(room, guest, dict(text=title_of(room)))
        assert early.value.code == 'too_early' and room.state == 'question' and not room.chat
        with pytest.raises(RoomError):
            await hub.next(room, host)
        with pytest.raises(RoomError) as no_options:
            await hub.answer(room, host, dict(index=0, choice=0))  # chat mode has no options
        assert no_options.value.code == 'closed'
        for n in range(quiz_rooms.CHAT_BURST - 1):
            await hub.chat(room, host, dict(text=f'틀림{n}'))
        with pytest.raises(RoomError) as slow:
            await hub.chat(room, host, dict(text='또'))
        assert slow.value.code == 'slow'
        # Nobody gets it: the round closes when its timer fires.
        await hub._reveal(room, 0)
        snap = inbox.last()['room']
        assert snap['state'] == 'reveal' and snap['reveal']['winner'] is None
        assert snap['chat'][-1]['kind'] == 'system' and title_of(room) in snap['chat'][-1]['text']
        assert host.score == guest.score == 0
        room.timer.cancel()
    run(scenario())


def test_start_without_enough_songs_returns_to_lobby(monkeypatch):
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)

    async def few(source='original'):
        return SONGS[12:]

    async def scenario():
        hub = Hub(few)
        room, host = await hub.create('a', Inbox())
        with pytest.raises(RoomError) as error:
            await hub.start(room, host)
        assert error.value.code == 'not_enough_songs' and room.state == 'lobby'
    run(scenario())


def test_finished_room_returns_to_lobby_for_new_settings(monkeypatch):
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)

    async def scenario():
        hub = Hub(songs)
        inbox = Inbox()
        room, host = await hub.create('a', inbox)
        _, guest = await hub.join(room.code, 'b', None, Inbox())
        with pytest.raises(RoomError) as early:
            await hub.to_lobby(room, host)  # only after a game
        assert early.value.code == 'not_finished'
        await hub.update_settings(room, host, dict(count=10))
        await hub.start(room, host)
        host.score = 30
        room.index = len(room.questions) - 1
        await hub._next_question(room)
        assert room.state == 'finished'
        with pytest.raises(RoomError) as not_host:
            await hub.to_lobby(room, guest)
        assert not_host.value.code == 'not_host'
        await hub.to_lobby(room, host)
        snap = inbox.last()['room']
        assert room.state == 'lobby' and snap['state'] == 'lobby' and 'ranking' not in snap
        assert host.score == 0 and set(room.players) == {host.id, guest.id}  # everyone stays
        await hub.update_settings(room, host, dict(count=20, mode='choice'))
        await hub.start(room, host)
        assert room.state == 'question' and room.count == 20 and room.mode == 'choice'
        if room.timer:
            room.timer.cancel()
    run(scenario())


def test_rooms_are_closed_unless_enabled(monkeypatch):
    monkeypatch.setattr(router_module.settings, 'quiz_rooms_enabled', False)
    app = FastAPI()
    app.include_router(router_module.router, prefix='/api')
    client = TestClient(app)
    with pytest.raises(Exception):
        with client.websocket_connect('/api/quiz/rooms/ws') as denied:
            denied.receive_json()


def test_websocket_create_join_and_api_key(monkeypatch):
    monkeypatch.setattr(router_module, 'hub', Hub(songs))
    monkeypatch.setattr(router_module.settings, 'quiz_rooms_enabled', True)
    monkeypatch.setattr(router_module.settings, 'api_key', None)
    app = FastAPI()
    app.include_router(router_module.router, prefix='/api')
    client = TestClient(app)
    with client.websocket_connect('/api/quiz/rooms/ws') as host:
        host.send_json(dict(type='start'))
        assert host.receive_json()['code'] == 'not_joined'
        host.send_text('x' * (router_module.MAX_MESSAGE_BYTES + 1))
        assert host.receive_json()['code'] == 'too_large'
        host.send_json(dict(type='create', name='호스트'))
        welcome = host.receive_json()
        assert welcome['type'] == 'welcome' and welcome['room']['host'] == welcome['you']['id']
        with client.websocket_connect('/api/quiz/rooms/ws') as guest:
            guest.send_json(dict(type='join', code=welcome['room']['code'], name='게스트'))
            assert guest.receive_json()['type'] == 'welcome'
            assert [p['name'] for p in host.receive_json()['room']['players']] == ['호스트', '게스트']
    monkeypatch.setattr(router_module.settings, 'api_key', 'secret')
    with pytest.raises(Exception):
        with client.websocket_connect('/api/quiz/rooms/ws') as denied:
            denied.receive_json()
    with client.websocket_connect('/api/quiz/rooms/ws', headers={'X-API-Key': 'secret'}) as allowed:
        allowed.send_json(dict(type='ping'))
        assert allowed.receive_json()['type'] == 'pong'


def test_genre_setting_filters_cover_and_utawaku_songs(monkeypatch):
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)
    tagged = [dataclasses.replace(s, genres=frozenset({'anime'} if i < 5 else {'vocaloid'} if i < 9 else set()))
              for i, s in enumerate(SONGS)]
    assert len(pool.scoped(tagged, [], genres=['anime'])) == 5
    assert len(pool.scoped(tagged, [], genres=['anime', 'vocaloid'])) == 9
    assert len(pool.scoped(tagged, [], genres=[])) == len(tagged)

    async def by_source(source='original'):
        return tagged

    async def scenario():
        hub = Hub(by_source, rng=random.Random(1))
        inbox = Inbox()
        room, host = await hub.create('a', inbox)
        with pytest.raises(RoomError):
            await hub.update_settings(room, host, dict(genres=['rock']))
        with pytest.raises(RoomError):
            await hub.update_settings(room, host, dict(genres='anime'))
        await hub.update_settings(room, host, dict(source='cover', genres=['vocaloid', 'anime', 'anime']))
        assert inbox.last()['room']['settings']['genres'] == ['anime', 'vocaloid']
        await hub.update_settings(room, host, dict(count=30))
        await hub.start(room, host)
        assert len(room.questions) == 9  # only the 9 songs of the picked genres
        room.timer.cancel()
    run(scenario())


def test_original_source_ignores_genres(monkeypatch):
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)

    async def by_source(source='original'):
        return SONGS  # original MVs carry no genre

    async def scenario():
        hub = Hub(by_source, rng=random.Random(1))
        room, host = await hub.create('a', Inbox())
        await hub.update_settings(room, host, dict(genres=['jpop']))
        await hub.start(room, host)
        assert len(room.questions) == 10
        room.timer.cancel()
    run(scenario())


def test_song_keyed_answers_cover_songs_without_recording_answers(monkeypatch):
    monkeypatch.setattr(pool, 'song_title_answers', lambda: {
        42: dict(clean_title='世界の約束', ko_translation='세계의 약속', ko_reading='세카이노 야쿠소쿠', aliases=[])})
    sung = pool.Song(video_id='s', recording_id=None, song_id=42, title='世界の約束', title_ko=None, artist='A',
                     artist_ids=frozenset({1}), agencies=frozenset(), duration=60)
    entry = pool.answer_entry(sung, {})
    assert entry is not None and pool.is_correct('세계의 약속', entry['answers'])
    # Recording answers win over the song file.
    recorded = dataclasses.replace(sung, recording_id=7)
    entry = pool.answer_entry(recorded, {7: dict(clean_title='世界の約束', ko_translation='약속', ko_reading='야쿠소쿠',
                                                 aliases=[])})
    assert pool.is_correct('약속', entry['answers']) and not pool.is_correct('세계의 약속', entry['answers'])
    assert pool.answer_entry(dataclasses.replace(sung, song_id=43), {}) is None


def test_difficulty_by_singer_count(monkeypatch):
    monkeypatch.setattr(pool, 'title_answers', lambda: ANSWERS)
    # 15 songs: singer counts 1..15 (each song its own title).
    counted = [dataclasses.replace(s, singers=i + 1) for i, s in enumerate(SONGS)]
    cover = {level: {s.singers for s in pool.by_difficulty(counted, 'cover', level)} for level in ('easy', 'normal', 'hard')}
    assert cover == dict(easy=set(range(4, 16)), normal={2, 3}, hard={1})
    utawaku = {level: len(pool.by_difficulty(counted, 'utawaku', level)) for level in ('easy', 'normal', 'hard')}
    assert utawaku == dict(easy=6, normal=7, hard=2)
    assert len(pool.by_difficulty(counted, 'cover', 'random')) == 15
    assert len(pool.by_difficulty(counted, 'original', 'hard')) == 15  # originals have no difficulty
    assert pool.difficulty_counts(counted, 'cover') == [dict(name='easy', count=12), dict(name='normal', count=2),
                                                        dict(name='hard', count=1)]
    assert pool.difficulty_counts(counted, 'original') == []

    async def by_source(source='original'):
        return counted

    async def scenario():
        hub = Hub(by_source, rng=random.Random(1))
        inbox = Inbox()
        room, host = await hub.create('a', inbox)
        assert room.settings()['difficulty'] == 'random'
        with pytest.raises(RoomError):
            await hub.update_settings(room, host, dict(difficulty='extreme'))
        await hub.update_settings(room, host, dict(source='utawaku', difficulty='normal', count=30))
        assert inbox.last()['room']['settings']['difficulty'] == 'normal'
        await hub.start(room, host)
        assert len(room.questions) == 7  # singer counts 3..9
        room.timer.cancel()
        room.state = 'lobby'
        await hub.update_settings(room, host, dict(difficulty='hard'))
        with pytest.raises(RoomError):  # two titles: fewer than MIN_SONGS
            await hub.start(room, host)
    run(scenario())
