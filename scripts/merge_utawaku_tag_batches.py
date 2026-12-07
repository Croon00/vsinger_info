"""Validate tagged batch results and merge them into the utawaku song tag list (no DB access).

Each result line must follow specs/019-utawaku-recommend/tagging-guide.md:
  {"song_id": 1, "genre": [], "sound": [], "style": [], "energy": [], "emotion": [], "vocal": []}
Result files are paired with their input batch (batch_NN.jsonl → batch_NN.result.jsonl); song_id
order must match. Invalid tags or rule violations stop the merge (nothing is written) unless
--fix drops them with a warning. --fill-empty fills empty entries while preserving nonempty ones.
--replace permits overwriting nonempty entries as well.

  .venv\\Scripts\\python.exe scripts/merge_utawaku_tag_batches.py outputs/utawaku-tagging --dry-run
"""
import argparse
import json
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.utawaku_recommend import TAGS, UtawakuSongTagCatalog  # noqa: E402
from app.services.utawaku_recommend import TAGS_FILE  # noqa: E402

GROUPS = ('genre', 'sound', 'style', 'energy', 'emotion', 'vocal')
LIMITS = {'genre': 2, 'sound': 2, 'style': 2, 'energy': 2, 'emotion': 2, 'vocal': 2}


def check(row, fix):
    """Return (tags, problems) for one result row."""
    problems, tags = [], []
    for group in GROUPS:
        values = list(dict.fromkeys(row.get(group) or []))
        bad = [v for v in values if TAGS.get(v, (None,))[0] != group]
        if bad:
            problems.append(f'{group}: unknown {bad}')
            values = [v for v in values if v not in bad]
        if len(values) > LIMITS[group]:
            problems.append(f'{group}: more than {LIMITS[group]} tags')
            values = values[:LIMITS[group]]
        if group == 'energy' and 'calm' in values and {'upbeat', 'powerful'} & set(values):
            problems.append('energy: calm with upbeat/powerful')
            values = [v for v in values if v not in ('upbeat', 'powerful')]
        tags += values
    extra = set(row) - {'song_id', *GROUPS}
    if extra:
        problems.append(f'unexpected keys {sorted(extra)}')
    return tags, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('folder', type=Path)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--fix', action='store_true', help='drop invalid tags instead of stopping')
    updates = parser.add_mutually_exclusive_group()
    updates.add_argument('--replace', action='store_true', help='overwrite songs already in the list')
    updates.add_argument('--fill-empty', action='store_true', help='fill empty entries and preserve nonempty ones')
    parser.add_argument('--source', help='replace the catalog source text')
    args = parser.parse_args()

    catalog = json.loads(TAGS_FILE.read_text(encoding='utf-8'))
    existing = {item['song_id']: item for item in catalog['items']}
    merged, errors, counts, empty = {}, [], Counter(), 0
    for batch in sorted(args.folder.glob('batch_*.jsonl')):
        if batch.name.endswith('.result.jsonl'):
            continue
        result = batch.with_name(batch.stem + '.result.jsonl')
        if not result.exists():
            print(f'skip {batch.name}: no result yet')
            continue
        songs = [json.loads(line) for line in batch.read_text(encoding='utf-8').splitlines() if line.strip()]
        rows = [json.loads(line) for line in result.read_text(encoding='utf-8').splitlines() if line.strip()]
        if [s['song_id'] for s in songs] != [r.get('song_id') for r in rows]:
            errors.append(f'{result.name}: song_id list/order differs from {batch.name}')
            continue
        for song, row in zip(songs, rows):
            tags, problems = check(row, args.fix)
            errors += [f'{result.name} song {song["song_id"]}: {p}' for p in problems]
            current = existing.get(song['song_id'])
            if current and not args.replace and not (args.fill_empty and tags and not current['tags']):
                continue
            merged[song['song_id']] = dict(song_id=song['song_id'], title=song['title'], tags=tags)
            counts.update(tags)
            empty += not tags
        print(f'{result.name}: {len(rows)} rows')

    for error in errors:
        print(('FIXED ' if args.fix else 'ERROR ') + error)
    if errors and not args.fix:
        sys.exit('Merge stopped; fix the results or rerun with --fix.')
    for sid, item in merged.items():
        if sid in existing:
            existing[sid].update(item)
        else:
            catalog['items'].append(item)
    if args.source:
        catalog['source'] = args.source
    UtawakuSongTagCatalog.model_validate(catalog)
    print(f'merged {len(merged)} songs ({empty} without tags), list total {len(catalog["items"])}')
    print(counts.most_common())
    if not args.dry_run:
        TAGS_FILE.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f'wrote {TAGS_FILE}')


if __name__ == '__main__':
    main()
