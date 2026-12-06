"""Merge the title-quiz answer batches into the application resource (2026-12-01).

Input: `data/quiz/title-answers/batches/batch-NN.json` (questions) and `out/batch-NN.json` (answers written
from model knowledge, not reviewed). Output: `app/resources/quiz/original_title_answers.json`, keyed by
`recording_id`. The values are only used to judge chat answers in the rooms; they are not written to
`recordings.title_ko` or song aliases.

Songs without a recording (covers and utawaku songs seeded from setlists, 2026-12-06) use
`song-batches/batch-NN.json` and `song-out/batch-NN.json` keyed by `song_id`, written to
`app/resources/quiz/song_title_answers.json`.

Usage: python scripts/build_quiz_title_answers.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/quiz/title-answers'
TARGET = ROOT / 'app/resources/quiz/original_title_answers.json'
SONG_TARGET = ROOT / 'app/resources/quiz/song_title_answers.json'
SOURCE = 'quiz-title-answers-v1'
# Korean hanja readings of kanji-only titles (透影 -> 투영), written by hand on 2026-12-01.
HANJA = DATA / 'hanja-readings.json'


def collect(questions_dir: Path, answers_dir: Path, id_field: str, hanja: dict) -> dict[str, dict]:
    items: dict[str, dict] = {}
    for batch in sorted(questions_dir.glob('batch-*.json')):
        questions = json.loads(batch.read_text(encoding='utf-8'))
        answers = json.loads((answers_dir / batch.name).read_text(encoding='utf-8'))
        if len(questions) != len(answers):
            raise SystemExit(f'{batch.name}: {len(questions)} questions but {len(answers)} answers')
        for question, answer in zip(questions, answers):
            if question[id_field] != answer[id_field] or question['title'] != answer['title']:
                raise SystemExit(f'{batch.name}: order differs at {id_field} {question[id_field]}')
            if not (answer.get('clean_title') or '').strip() or not (answer.get('ko_reading') or '').strip():
                raise SystemExit(f'{batch.name}: empty clean_title/ko_reading at {answer[id_field]}')
            key = str(answer[id_field])
            if key in items:
                raise SystemExit(f'duplicate {id_field} {key}')
            items[key] = dict(
                title=answer['title'], clean_title=answer['clean_title'].strip(),
                ko_translation=(answer.get('ko_translation') or '').strip() or None,
                ko_reading=answer['ko_reading'].strip(),
                aliases=[a.strip() for a in answer.get('aliases') or [] if a and a.strip()][:4],
                ko_hanja=hanja.get(key))
    return items


def main() -> None:
    hanja = json.loads(HANJA.read_text(encoding='utf-8'))['items']
    items = collect(DATA / 'batches', DATA / 'out', 'recording_id', hanja)
    if unknown := set(hanja) - set(items):
        raise SystemExit(f'hanja readings for unknown recordings: {sorted(unknown)}')
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(json.dumps(dict(
        source=SOURCE,
        note='검수 전 추정 자료: 같이 맞추기 채팅 정답 판정에만 쓴다. 곡 마스터 title_ko·별칭에는 넣지 않는다.',
        generated_on='2026-12-01',
        items=items,
    ), ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(items)} recordings -> {TARGET.relative_to(ROOT)}')
    songs = collect(DATA / 'song-batches', DATA / 'song-out', 'song_id', {})
    SONG_TARGET.write_text(json.dumps(dict(
        source=SOURCE,
        note='검수 전 추정 자료(곡 기준): 녹음 정답이 없는 커버·우타와꾸 곡의 같이 맞추기 채팅 정답 판정에만 쓴다.',
        generated_on='2026-12-06',
        items=songs,
    ), ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(songs)} songs -> {SONG_TARGET.relative_to(ROOT)}')


if __name__ == '__main__':
    main()
