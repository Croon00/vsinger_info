import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { recapLanguage } from '@/composables/preferences'
import { recapLanguages, resolveRecapLanguage } from '@/lib/recap-locales'
import { messages } from '@/lib/recap-messages'

export function useRecapLanguage() {
  const route = useRoute()
  const language = computed(() => resolveRecapLanguage(route.query.lang, recapLanguage.value))
  const index = computed(() => recapLanguages.findIndex(({ code }) => code === language.value))
  const localize = (text: readonly [string, string, string]) => text[index.value]
  function t(key: keyof typeof messages, values: Record<string, string | number> = {}) {
    return localize(messages[key]).replace(/\{(\w+)\}/g, (_, name: string) => String(values[name]))
  }

  const formatting = computed(() => {
    const locale = { ko: 'ko-KR', en: 'en-US', ja: 'ja-JP' }[language.value]
    return {
      number: new Intl.NumberFormat(locale),
      month: new Intl.DateTimeFormat(locale, { month: 'short', timeZone: 'UTC' }),
      date: new Intl.DateTimeFormat(locale, { month: 'short', day: 'numeric', timeZone: 'UTC' }),
    }
  })
  return {
    language,
    localize,
    t,
    number: (value: number) => formatting.value.number.format(value),
    monthLabel: (month: number) => formatting.value.month.format(Date.UTC(2026, month - 1, 1)),
    date: (iso: string) => formatting.value.date.format(new Date(iso.slice(0, 10))),
  }
}
