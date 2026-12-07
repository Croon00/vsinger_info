"""Export utawaku songs that still lack tags into batch files for LLM tagging (DB read-only).

Songs are ranked by identified utawaku performances (same visibility rules as the recommendation
aggregate). Songs already present in the tag list are skipped by default. Output: <out>/batch_NN.jsonl with
{"song_id","title","artist"} per line. Tagging rules: specs/019-utawaku-recommend/tagging-guide.md

  .venv\\Scripts\\python.exe scripts/export_utawaku_tag_batches.py --out outputs/utawaku-tagging --size 175 --start 3
  .venv\\Scripts\\python.exe scripts/export_utawaku_tag_batches.py --out outputs/utawaku-llm --include-empty --exclude-originals
"""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.catalog_session import get_catalog_session  # noqa: E402
from app.repositories.song_explore import original_song_ids  # noqa: E402
from app.repositories.utawaku_recommend import singer_song_counts, songs  # noqa: E402
from app.services.utawaku_recommend import tag_catalog  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--size', type=int, default=200, help='songs per batch')
    parser.add_argument('--start', type=int, default=0, help='first batch number')
    parser.add_argument('--limit', type=int, default=None, help='max songs to export')
    parser.add_argument('--include-empty', action='store_true', help='include existing entries with empty tags')
    parser.add_argument('--exclude-originals', action='store_true', help='exclude songs in the original catalog')
    args = parser.parse_args()

    _, catalog = tag_catalog()
    skipped = {sid for sid, (_, tags) in catalog.items() if tags or not args.include_empty}
    with closing(get_catalog_session()) as sessions:
        session = next(sessions)
        counts = Counter()
        for row in singer_song_counts(session):
            counts[row['song_id']] += row['n']
        pending = [sid for sid in sorted(counts, key=lambda sid: (-counts[sid], sid)) if sid not in skipped]
        if args.exclude_originals and pending:
            originals = original_song_ids(session, pending)
            pending = [sid for sid in pending if sid not in originals]
        pending = pending[:args.limit] if args.limit is not None else pending
        info = {row['song_id']: row for row in songs(session, pending)} if pending else {}

    args.out.mkdir(parents=True, exist_ok=True)
    for index in range(0, len(pending), args.size):
        path = args.out / f'batch_{args.start + index // args.size:02}.jsonl'
        with path.open('w', encoding='utf-8') as file:
            for sid in pending[index:index + args.size]:
                file.write(json.dumps(dict(song_id=sid, title=info[sid]['title'], artist=info[sid]['artist_name']),
                                      ensure_ascii=False) + '\n')
        print(f'{path}: {min(args.size, len(pending) - index)} songs')
    print(f'pending {len(pending)} (skipped catalog entries {len(skipped)})')


if __name__ == '__main__':
    main()
