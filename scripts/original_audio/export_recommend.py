"""Build the recommendation tag estimates from local, audio-only reports."""

import argparse
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.schemas.utawaku_recommend import OriginalRecommendTagCatalog  # noqa: E402


STYLE_LABELS = {
    'Electronic---Synth-pop': 'synth-pop', 'Electronic---Dance-pop': 'dance-pop',
    'Pop---Ballad': 'ballad', 'Funk / Soul---Funk': 'funk', 'Funk / Soul---Disco': 'funk',
    'Electronic---Disco': 'funk', 'Electronic---Nu-Disco': 'funk',
}
MOOD_LABELS = {
    'calm': ('calm', .05), 'relaxing': ('calm', .10), 'upbeat': ('upbeat', .05),
    'powerful': ('powerful', .05), 'epic': ('grand', .15), 'happy': ('bright', .15),
    'melancholic': ('melancholic', .05), 'sad': ('melancholic', .07),
    'dream': ('dreamy', .05), 'dark': ('dark', .08),
}


def classify(styles, evidence):
    tags = []
    for candidate in styles[:3]:
        style = candidate['style']
        if style == 'Rock---Acoustic':
            tags.append('acoustic')
        elif style.startswith('Rock---') and style not in {'Rock---Lounge', 'Rock---Parody'}:
            tags.append('rock')
        elif style.startswith('Jazz---'):
            tags.append('funk')
        elif style in STYLE_LABELS:
            tags.append(STYLE_LABELS[style])
        if style.startswith('Electronic---'):
            tags.append('electronic')

    instruments = evidence.get('instrument', {})
    score = lambda label: instruments.get(label, 0)
    if score('electricguitar') >= .30 and score('drums') >= .30 and score('bass') >= .20:
        tags.append('band')
    if score('piano') >= 0.30:
        tags.append('piano')
    if max(score('acousticguitar'), score('classicalguitar')) >= max(.20, score('electricguitar')):
        tags.append('acoustic')
    if score('orchestra') >= .15 or (score('strings') >= .18 and score('violin') >= .15):
        tags.append('orchestral')
    if max(score('synthesizer'), score('drummachine')) >= 0.40:
        tags.append('electronic')

    mood_scores = evidence.get('moodtheme', {})
    moods = sorted(mood_scores, key=mood_scores.__getitem__)
    candidates = []
    for label in reversed(moods[-5:]):
        if label in MOOD_LABELS:
            tag, cutoff = MOOD_LABELS[label]
            if mood_scores[label] >= cutoff:
                candidates.append(tag)
    if mood_scores.get('energetic', 0) >= .35 and score('drums') >= .35:
        candidates.append('powerful')
    if 'calm' in candidates and any(tag in candidates for tag in ('upbeat', 'powerful')):
        conflicts = {'calm', 'upbeat', 'powerful'}
        strongest = next(tag for tag in candidates if tag in conflicts)
        candidates = [tag for tag in candidates if tag not in conflicts or (tag == 'calm') == (strongest == 'calm')]
    return list(dict.fromkeys([*tags, *candidates]))


def export(report, evidence_dir, output):
    scores = json.loads(report.read_text(encoding='utf-8'))
    items = {}
    supplemental = 0
    for row in scores['items']:
        if row['status'] != 'completed':
            continue
        video_id = row['youtube_video_id']
        path = evidence_dir / f'{video_id}.json'
        evidence = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
        supplemental += bool(evidence)
        items[video_id] = classify(row['candidates'], evidence)
    data = OriginalRecommendTagCatalog(source=(
        f'오리지널 음원 모델 추정 태그 · 스타일 {len(items):,}곡, 악기·분위기 {supplemental:,}곡. '
        '기존에 검수한 태그도 함께 표시합니다.'
    ), items=items)
    lines = ',\n'.join(f'    {json.dumps(key)}: {json.dumps(val)}' for key, val in sorted(data.items.items()))
    content = f'{{\n  "source": {json.dumps(data.source, ensure_ascii=False)},\n  "items": {{\n{lines}\n  }}\n}}\n'
    temp = output.with_suffix('.tmp')
    temp.write_text(content, encoding='utf-8')
    temp.replace(output)
    print(f'releases={len(items)} supplemental={supplemental}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT / 'app/resources/classification/original_recommend_tags.json')
    args = parser.parse_args()
    export(args.report, args.evidence, args.output)
