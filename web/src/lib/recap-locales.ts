export const recapLanguages = [
  { code: 'ko', label: '한국어', skip: '본문으로 이동' },
  { code: 'en', label: 'English', skip: 'Skip to content' },
  { code: 'ja', label: '日本語', skip: '本文へ移動' },
] as const

export type RecapLanguage = (typeof recapLanguages)[number]['code']

export function isRecapLanguage(value: unknown): value is RecapLanguage {
  return recapLanguages.some(({ code }) => code === value)
}

export function resolveRecapLanguage(query: unknown, preference: RecapLanguage) {
  return isRecapLanguage(query) ? query : preference
}
