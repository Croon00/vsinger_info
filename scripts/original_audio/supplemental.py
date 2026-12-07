"""Score instrument and mood labels from two excerpts of each local original track."""

import argparse
import json
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from analyze import AUDIO_EXTENSIONS, EMBEDDING, SAMPLE_RATE, read_batch


HEADS = ('instrument', 'moodtheme')


def initialize(models):
    global numpy, embed, heads
    import essentia
    import numpy
    from essentia.standard import TensorflowPredict2D, TensorflowPredictEffnetDiscogs

    essentia.log.infoActive = False
    essentia.log.warningActive = False
    embed = TensorflowPredictEffnetDiscogs(graphFilename=str(models / EMBEDDING),
                                          output='PartitionedCall:1', lastBatchMode='same')
    heads = []
    for name in HEADS:
        model = models / f'mtg_jamendo_{name}-discogs-effnet-1.pb'
        config = json.loads(model.with_suffix('.json').read_text(encoding='utf-8'))
        heads.append((name, config['classes'], TensorflowPredict2D(graphFilename=str(model))))


def score(job):
    path, destination = job
    try:
        decoded = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', str(path),
                                  '-map', '0:a:0', '-ac', '1', '-ar', str(SAMPLE_RATE), '-f', 'f32le', 'pipe:1'],
                                 check=True, capture_output=True, timeout=60)
        audio = numpy.frombuffer(decoded.stdout, dtype='<f4')
        if not audio.size or not numpy.any(audio):
            raise ValueError('No audio')
        width = 12 * SAMPLE_RATE
        offsets = [round(ratio * max(0, len(audio) - width)) for ratio in (.25, .65)]
        excerpts = numpy.concatenate([audio[offset:offset + width] for offset in dict.fromkeys(offsets)])
        embeddings = embed(excerpts)
        result = {}
        for name, labels, classifier in heads:
            values = classifier(embeddings).mean(axis=0)
            if not numpy.isfinite(values).all():
                raise ValueError('Non-finite scores')
            result[name] = dict(zip(labels, (round(float(v), 6) for v in values), strict=True))
        result['excerpt_start_seconds'] = [round(offset / SAMPLE_RATE, 3) for offset in dict.fromkeys(offsets)]
        temporary = destination.with_suffix('.tmp')
        temporary.write_text(json.dumps(result) + '\n', encoding='utf-8')
        temporary.replace(destination)
        return None
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as error:
        return f'{path.stem} {type(error).__name__}'


def run(batch, audio, output, models, workers):
    output.mkdir(parents=True, exist_ok=True)
    by_id = {}
    for file in sorted(audio.iterdir()):
        if file.is_file() and file.suffix.lower() in AUDIO_EXTENSIONS:
            by_id.setdefault(file.stem, []).append(file)
    jobs, missing, skipped = [], 0, 0
    for video_id in read_batch(batch):
        destination = output / f'{video_id}.json'
        if destination.is_file():
            skipped += 1
        elif len(by_id.get(video_id, [])) == 1:
            jobs.append((by_id[video_id][0], destination))
        else:
            missing += 1
    failed = 0
    print(f'queued={len(jobs)} skipped={skipped} unavailable={missing}', flush=True)
    if jobs:
        with ProcessPoolExecutor(max_workers=workers, initializer=initialize, initargs=(models,)) as executor:
            for total, error in enumerate(executor.map(score, jobs), 1):
                if error:
                    failed += 1
                    print(error, flush=True)
                if total % 50 == 0 or total == len(jobs):
                    print(f'processed={total}/{len(jobs)} failed={failed}', flush=True)
    return int(bool(failed or missing))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--batch', type=Path, required=True)
    parser.add_argument('--audio', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--models', type=Path, required=True)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    raise SystemExit(run(args.batch, args.audio, args.output, args.models, args.workers))
