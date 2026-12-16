import type { RecapLanguage } from '@/lib/recap-locales'

// The catalog stores reviewed event notes in Korean. Keep venue names, times, and
// artist names in place while translating the descriptions and venue spellings.
const terms: Record<string, readonly [english: string, japanese: string]> = {
  'KMNZ 주최 행사': ['Event hosted by KMNZ', 'KMNZ主催イベント'],
  'KMNZ 주최': ['Hosted by KMNZ', 'KMNZ主催'],
  'NUROJUNK 출연': ['Featuring NUROJUNK', 'NUROJUNK出演'],
  '단독 밴드 라이브': ['Solo band show', 'ソロバンドライブ'],
  '첫 단독': ['First solo show', '初のワンマン'],
  단독: ['Solo show', 'ワンマン'],
  투어: ['Tour', 'ツアー'],
  '레이블 합동': ['Label showcase', 'レーベル合同'],
  '외부 합동': ['Joint show with other acts', '外部との合同公演'],
  '합동 이벤트': ['Joint event', '合同イベント'],
  합동: ['Joint show', '合同公演'],
  어쿠스틱: ['Acoustic show', 'アコースティックライブ'],
  '생일 공연': ['Birthday show', 'バースデーライブ'],
  '록 페스티벌': ['Rock festival', 'ロックフェス'],
  '밴드 페스티벌': ['Band festival', 'バンドフェス'],
  페스티벌: ['Festival', 'フェス'],
  투맨: ['Two-act show', 'ツーマン'],
  '클럽 이벤트': ['Club event', 'クラブイベント'],
  '기념 이벤트': ['Commemorative event', '記念イベント'],
  팬미팅: ['Fan meeting', 'ファンミーティング'],
  '낮 공연': ['Matinee', '昼公演'],
  게스트: ['Guests:', 'ゲスト'],
  ' 외': [' and others', 'ほか'],
  '2회 현장+중계': ['2 in-person shows with livestreams', '現地＋配信の2公演'],
  '현장 2회': ['2 in-person shows', '現地2公演'],
  '현장+중계': ['In person + livestream', '現地＋配信'],
  아키하바라: ['Akihabara', '秋葉原'],
  '타치카와 스테이지 가든': ['Tachikawa Stage Garden', '立川ステージガーデン'],
  타이베이: ['Taipei', '台北'],
  '도쿄 미나토구': ['Minato, Tokyo', '東京都港区'],
  도쿄: ['Tokyo', '東京'],
  '오사카 신사이바시': ['Shinsaibashi, Osaka', '大阪・心斎橋'],
  오사카: ['Osaka', '大阪'],
  다이칸야마: ['Daikanyama', '代官山'],
  '시부야 스트림 홀': ['Shibuya Stream Hall', '渋谷ストリーム ホール'],
  '프라임 스테이지': ['Prime Stage', 'プライムステージ'],
  기치조지: ['Kichijoji', '吉祥寺'],
  오츠카: ['Otsuka', '大塚'],
}
const eventTerms = new RegExp(
  Object.keys(terms)
    .sort((a, b) => b.length - a.length)
    .map((term) => term.replace(/\+/g, '\\+'))
    .join('|'),
  'g',
)

export function recapShowDetail(detail: string, language: RecapLanguage) {
  if (language === 'ko') return detail
  return detail.replace(eventTerms, (term) => terms[term][language === 'en' ? 0 : 1])
}
