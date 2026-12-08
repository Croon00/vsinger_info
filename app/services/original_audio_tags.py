"""Read the saved audio classification shared by song lists and recommendations."""
from functools import lru_cache
from pathlib import Path

from app.schemas.original_style_tags import REVIEWED_STYLE_DETAILS
from app.schemas.utawaku_recommend import ALL_TAGS, OriginalRecommendTagCatalog

CATALOG = Path(__file__).resolve().parents[1] / 'resources/classification/original_recommend_tags.json'
REVIEWED_ROCK_TAGS = {'metal', 'alternative-rock', 'hard-rock'}


@lru_cache(maxsize=2)
def _load(path: Path, modified: int):
    return OriginalRecommendTagCatalog.model_validate_json(path.read_text(encoding='utf-8'))


def audio_tag_catalog():
    return _load(CATALOG, CATALOG.stat().st_mtime_ns)


def original_tag_selection(catalog, video_id, reviewed_tags):
    supported = [tag for value in reviewed_tags
                 if (tag := REVIEWED_STYLE_DETAILS.get(value, value)) in ALL_TAGS]
    reviewed_groups = {ALL_TAGS[tag][0] for tag in supported}
    verified_rock_only = {tag for tag in supported if ALL_TAGS[tag][0] == 'style'} == {'rock'}
    if REVIEWED_ROCK_TAGS.intersection(reviewed_tags):
        supported.append('rock')
    inferred = [tag for tag in dict.fromkeys(catalog.items.get(video_id, []))
                if tag != 'funk' and (ALL_TAGS[tag][0] not in reviewed_groups | {'genre'}
                                      or (verified_rock_only and tag.startswith('style-rock-')))]
    return supported, inferred
