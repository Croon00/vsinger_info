"""Build the recommendation tag estimates from local, audio-only reports."""

import argparse
import json
from pathlib import Path
import re
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.schemas.original_style_tags import DISCOGS_DETAIL_TAGS  # noqa: E402
from app.schemas.utawaku_recommend import OriginalRecommendTagCatalog  # noqa: E402


STYLE_LABELS = {
    'Electronic---Synth-pop': 'synth-pop', 'Electronic---Dance-pop': 'dance-pop',
    'Pop---Ballad': 'ballad',
}
MOOD_LABELS = {
    'calm': ('calm', .05), 'relaxing': ('calm', .10), 'upbeat': ('upbeat', .05),
    'powerful': ('powerful', .05), 'epic': ('grand', .15), 'happy': ('bright', .15),
    'melancholic': ('melancholic', .05), 'sad': ('melancholic', .07),
    'dream': ('dreamy', .05), 'dark': ('dark', .08),
}
DETAIL_SCORE_MINIMUM = 0.05
ADDITIONAL_STYLE_SCORE_MINIMUM = 0.075
ADDITIONAL_STYLE_FAMILIES = {
    'Funk / Soul', 'Hip Hop', 'Folk, World, & Country', 'Latin', 'Classical', 'Stage & Screen',
}
REPLACED_STYLE_TAGS = {*DISCOGS_DETAIL_TAGS.values(), 'funk', 'style-jazz-jazz'}
SPOKEN_INTERLUDE = re.compile(r'^MC[\s_-]*\d+(?:\b|(?=\s*[-‐–—]))', re.I)


def with_style_details(tags, styles):
    details = {}
    for candidate in styles[:5]:
        style = candidate['style']
        family = style.partition('---')[0]
        tag = 'style-jazz-jazz' if family == 'Jazz' else DISCOGS_DETAIL_TAGS.get(style)
        minimum = (ADDITIONAL_STYLE_SCORE_MINIMUM if family in ADDITIONAL_STYLE_FAMILIES
                   and style != 'Funk / Soul---Disco' and style != 'Funk / Soul---Funk'
                   else DETAIL_SCORE_MINIMUM)
        if tag and candidate.get('score', 0) >= minimum:
            details[style] = tag
    families = []
    if any(style.startswith('Rock---') for style in details):
        families.append('rock')
    if any(style.startswith('Electronic---') for style in details):
        families.append('electronic')
    coarse_tags = [tag for tag in tags if tag not in REPLACED_STYLE_TAGS]
    if not details and not ({'rock', *STYLE_LABELS.values()} & set(coarse_tags)):
        fallback = next((STYLE_LABELS[row['style']] for row in styles[:5]
                         if row['style'] in STYLE_LABELS and row.get('score', 0) >= DETAIL_SCORE_MINIMUM), None)
        if fallback:
            coarse_tags.append(fallback)
    return list(dict.fromkeys([*coarse_tags, *families, *details.values()]))


def classify(styles, evidence):
    tags = []
    for candidate in styles[:3]:
        style = candidate['style']
        if style == 'Rock---Acoustic':
            tags.append('acoustic')
        elif style.startswith('Rock---') and style not in {'Rock---Lounge', 'Rock---Parody'}:
            tags.append('rock')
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
    return with_style_details([*tags, *candidates], styles)


def export(report, evidence_dir, output, base=None):
    scores = json.loads(report.read_text(encoding='utf-8'))
    previous = OriginalRecommendTagCatalog.model_validate_json(base.read_text(encoding='utf-8')) if base else None
    items = dict(previous.items) if previous else {}
    supplemental = 0
    for row in scores['items']:
        if row['status'] != 'completed':
            continue
        video_id = row['youtube_video_id']
        if SPOKEN_INTERLUDE.match(row.get('title') or ''):
            continue
        if previous and video_id in previous.items:
            items[video_id] = with_style_details(previous.items[video_id], row['candidates'])
            continue
        path = evidence_dir / f'{video_id}.json'
        evidence = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
        supplemental += bool(evidence)
        items[video_id] = classify(row['candidates'], evidence)
    source = previous.source.partition(' · 세부 장르')[0] if previous else (
        f'오리지널 음원 모델 추정 태그 · 스타일 {len(items):,}곡, 악기·분위기 {supplemental:,}곡. '
        '기존에 검수한 태그도 함께 표시합니다.'
    )
    detail_count = write_catalog(output, source, items)
    print(f'releases={len(items)} supplemental={supplemental} detailed={detail_count}')


def merge_url_results(result_dir, output, base, fallback_report=None, include_new=False):
    """Read the JSON written by the standalone Essentia URL tool."""
    catalog = OriginalRecommendTagCatalog.model_validate_json(base.read_text(encoding='utf-8'))
    items = dict(catalog.items)
    fallback_rows = {}
    if fallback_report:
        report = json.loads(fallback_report.read_text(encoding='utf-8'))
        fallback_rows = {row['youtube_video_id']: row for row in report['items'] if row['status'] == 'completed'}
    matched = changed = 0
    video_ids = set(items)
    if include_new:
        video_ids.update(path.stem for path in result_dir.glob('*.json'))
    for video_id in sorted(video_ids):
        row = fallback_rows.get(video_id, {})
        if SPOKEN_INTERLUDE.match(row.get('title') or ''):
            continue
        path = result_dir / f'{video_id}.json'
        if path.is_file():
            result = json.loads(path.read_text(encoding='utf-8'))
            if result['youtube_id'] != video_id:
                raise ValueError(f'YouTube ID does not match the analysis filename: {path.name}')
            candidates = [{'style': item['label'], 'score': item['score']} for item in result['genres']]
        elif row and video_id in items:
            candidates = row['candidates']
        else:
            continue
        if video_id in items:
            updated = with_style_details(items[video_id], candidates)
        else:
            supported = [candidate for candidate in candidates if candidate['score'] >= DETAIL_SCORE_MINIMUM]
            evidence = {'moodtheme': {item['label']: item['score'] for item in result['moods']}}
            updated = classify(supported, evidence)
        matched += 1
        changed += updated != items.get(video_id)
        items[video_id] = updated
    if changed or output != base:
        source = catalog.source.partition(' · 세부 장르')[0]
        if len(items) > len(catalog.items):
            source = re.sub(r'스타일 [\d,]+곡', f'스타일 {len(items):,}곡', source, count=1)
        write_catalog(output, source, items)
    return matched, changed


def write_catalog(output, source, items):
    detail_count = sum(any(tag.startswith('style-') for tag in tags) for tags in items.values())
    data = OriginalRecommendTagCatalog(source=f'{source} · 세부 장르 추정 태그 {detail_count:,}곡', items=items)
    lines = ',\n'.join(f'    {json.dumps(key)}: {json.dumps(val)}' for key, val in sorted(data.items.items()))
    content = f'{{\n  "source": {json.dumps(data.source, ensure_ascii=False)},\n  "items": {{\n{lines}\n  }}\n}}\n'
    temp = output.with_suffix('.tmp')
    temp.write_text(content, encoding='utf-8')
    temp.replace(output)
    return detail_count


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    input_mode = parser.add_mutually_exclusive_group(required=True)
    input_mode.add_argument('--report', type=Path)
    input_mode.add_argument('--url-results', type=Path, help='Directory of analyze_song.py results.')
    parser.add_argument('--base', type=Path, help='Preserve existing tags while adding details from the report.')
    parser.add_argument('--evidence', type=Path)
    parser.add_argument('--fallback-report', type=Path, help='Use completed batch results when URL JSON is absent.')
    parser.add_argument('--include-new', action='store_true', help='Classify new video IDs from the URL results directory.')
    parser.add_argument('--output', type=Path, default=ROOT / 'app/resources/classification/original_recommend_tags.json')
    args = parser.parse_args()
    if args.url_results:
        if not args.base or not args.url_results.is_dir():
            parser.error('--url-results requires an existing results directory and --base')
        matched, changed = merge_url_results(args.url_results, args.output, args.base, args.fallback_report,
                                            include_new=args.include_new)
        print(f'matched={matched} changed={changed}')
    else:
        if not args.evidence:
            parser.error('--report requires --evidence')
        export(args.report, args.evidence, args.output, args.base)
