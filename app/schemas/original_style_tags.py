"""Discogs400 detail labels shared by the offline export and the read APIs."""
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

_STYLES = Path(__file__).resolve().parents[1] / 'resources/classification/discogs_detail_styles.json'
_LABELS_KO = {
    'Alternative Rock': '얼터너티브 록', 'Hard Rock': '하드 록',
    'Heavy Metal': '헤비 메탈', 'Metalcore': '메탈코어',
    'Black Metal': '블랙 메탈', 'Death Metal': '데스 메탈',
    'Doom Metal': '둠 메탈', 'Nu Metal': '뉴 메탈',
    'Gothic Metal': '고딕 메탈', 'Power Metal': '파워 메탈',
    'Progressive Metal': '프로그레시브 메탈', 'Symphonic Rock': '심포닉 록',
    'Indie Rock': '인디 록', 'Pop Rock': '팝 록', 'Punk': '펑크 록',
    'Pop Punk': '팝 펑크', 'Post Rock': '포스트 록', 'Grunge': '그런지',
    'Shoegaze': '슈게이즈', 'Prog Rock': '프로그레시브 록',
    'City Pop': '시티팝', 'Indie Pop': '인디 팝', 'Europop': '유로팝',
    'Synthwave': '신스웨이브', 'Eurodance': '유로댄스', 'Eurobeat': '유로비트',
    'Electro': '일렉트로', 'Electro House': '일렉트로 하우스', 'House': '하우스',
    'Techno': '테크노', 'Trance': '트랜스', 'Disco': '디스코',
    'Nu-Disco': '누 디스코', 'Ambient': '앰비언트', 'Chillwave': '칠웨이브',
    'Drum n Bass': '드럼 앤 베이스', 'Dubstep': '덥스텝',
    'Contemporary R&B': '컨템퍼러리 R&B', 'Neo Soul': '네오 소울', 'Soul': '소울',
    'New Jack Swing': '뉴 잭 스윙', 'Boogie': '부기', 'RnB/Swing': 'R&B·스윙',
    'Pop Rap': '팝 랩', 'Cloud Rap': '클라우드 랩', 'Trap': '트랩',
    'Jazzy Hip-Hop': '재즈 힙합', 'Conscious': '컨셔스 힙합', 'Gangsta': '갱스터 랩',
    'Grime': '그라임', 'Trip Hop': '트립합', 'Folk': '포크', 'Country': '컨트리',
    'Flamenco': '플라멩코', 'Reggaeton': '레게톤', 'Rumba': '룸바', 'Cumbia': '쿰비아',
    'Neo-Classical': '신고전주의', 'Contemporary': '현대 클래식', 'Soundtrack': '사운드트랙',
}


def _slug(style: str) -> str:
    ascii_style = unicodedata.normalize('NFKD', style).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]+', '-', ascii_style.lower()).strip('-')


DISCOGS_DETAIL_TAGS = {}
ORIGINAL_STYLE_LABELS = {}
_FAMILIES = {
    'Rock': ('rock', '록'), 'Electronic': ('electronic', '일렉트로닉'), 'Pop': ('pop', '팝'),
    'Funk / Soul': ('funk', 'R&B·소울'), 'Hip Hop': ('hiphop', '힙합'),
    'Folk, World, & Country': ('folk', '포크·월드'), 'Latin': ('latin', '라틴'),
    'Classical': ('classical', '클래식'), 'Stage & Screen': ('stage', '사운드트랙'),
}
_FAMILY_BY_TAG = {}
for family, styles in json.loads(_STYLES.read_text(encoding='utf-8')).items():
    for style in styles:
        tag = f'style-{_FAMILIES[family][0]}-{_slug(style)}'
        DISCOGS_DETAIL_TAGS[f'{family}---{style}'] = tag
        ORIGINAL_STYLE_LABELS[tag] = _LABELS_KO.get(style, style)
        _FAMILY_BY_TAG[tag] = family

_LABEL_COUNTS = Counter(ORIGINAL_STYLE_LABELS.values())
for tag, label in ORIGINAL_STYLE_LABELS.items():
    if _LABEL_COUNTS[label] > 1:
        ORIGINAL_STYLE_LABELS[tag] = f'{label} ({_FAMILIES[_FAMILY_BY_TAG[tag]][1]})'

ORIGINAL_STYLE_LABELS.update({
    'style-rock-metal': '메탈',
    'style-jazz-jazz': '재즈',
    'style-funk-funk': '펑크 (Funk)',
})
DISCOGS_DETAIL_TAGS.update({
    'Funk / Soul---Funk': 'style-funk-funk',
    'Funk / Soul---Disco': 'style-electronic-disco',
})
REVIEWED_STYLE_DETAILS = {
    'alternative-rock': 'style-rock-alternative-rock',
    'hard-rock': 'style-rock-hard-rock',
    'metal': 'style-rock-metal',
    'jazz': 'style-jazz-jazz',
    'funk': 'style-funk-funk',
    'disco': 'style-electronic-disco',
    'city-pop': 'style-pop-city-pop',
}
