import { ref, watch } from 'vue'

import { isMock } from '@/api/config'
import { isRecapLanguage, type RecapLanguage } from '@/lib/recap-locales'
const prefix = isMock ? 'schedule-music-draft:' : 'schedule-music-api:'
const favoriteKey = isMock ? 'favorites' : 'catalog-v1-favorites'
function read<T>(key: string, fallback: T, validate: (v: unknown) => boolean): T {
  try {
    const value = JSON.parse(localStorage.getItem(prefix + key) ?? 'null')
    return validate(value) ? (value as T) : fallback
  } catch {
    return fallback
  }
}
export const favoriteIds = ref(
  read<number[]>(
    favoriteKey,
    isMock ? [1, 2, 3, 4, 5, 6] : [],
    (v) => Array.isArray(v) && v.every(Number.isInteger),
  ),
)
export type Theme = 'system' | 'light' | 'dark'
export const theme = ref(
  read<Theme>('theme', 'system', (v) => ['system', 'light', 'dark'].includes(v as string)),
)
export const recapLanguage = ref(read<RecapLanguage>('recap-language', 'ko', isRecapLanguage))
export const calendarArtistIds = ref(
  read<number[]>('calendar-artists', [], (v) => Array.isArray(v) && v.every(Number.isInteger)),
)
export const calendarScope = ref(
  read<'favorites' | 'all' | 'custom'>(
    'calendar-scope',
    isMock ? 'favorites' : 'all',
    (v) =>
      v === 'favorites' || v === 'all' || (v === 'custom' && calendarArtistIds.value.length > 0),
  ),
)
export const calendarView = ref<'calendar' | 'list'>(
  read('calendar-view', 'calendar', (v) => v === 'calendar' || v === 'list'),
)
// Card or list layout per song/video list. Phones (768px or narrower) start as lists, wider screens
// as cards; once a section is switched, that choice is kept for it.
export type ListView = 'card' | 'list'
export const LIST_VIEW_SECTIONS = [
  'artist-lives',
  'artist-covers',
  'artist-originals',
  'explore-utawaku',
  'explore-cover',
  'explore-original',
  'explore-acoustic',
] as const
export type ListViewSection = (typeof LIST_VIEW_SECTIONS)[number]
const compactQuery = window.matchMedia('(max-width: 768px)')
const compact = ref(compactQuery.matches)
compactQuery.addEventListener('change', (event) => (compact.value = event.matches))
export const listViewChoices = ref(
  read<Partial<Record<ListViewSection, ListView>>>(
    'list-view-choices',
    {},
    (v) =>
      !!v &&
      typeof v === 'object' &&
      !Array.isArray(v) &&
      Object.entries(v).every(
        ([k, view]) =>
          (LIST_VIEW_SECTIONS as readonly string[]).includes(k) &&
          (view === 'card' || view === 'list'),
      ),
  ),
)
export function listView(section: ListViewSection): ListView {
  return listViewChoices.value[section] ?? (compact.value ? 'list' : 'card')
}
export function chooseListView(section: ListViewSection, view: ListView) {
  listViewChoices.value = { ...listViewChoices.value, [section]: view }
}
// Starred songs (YouTube video IDs) for "별표만 재생"; the same video is starred everywhere it is listed.
const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/
export const starredVideos = ref<string[]>(
  read<string[]>(
    'starred-videos',
    [],
    (v) => Array.isArray(v) && v.every((id) => VIDEO_ID.test(String(id))),
  ),
)
export function isStarred(videoId: string | null | undefined) {
  return !!videoId && starredVideos.value.includes(videoId)
}
export function toggleStar(videoId: string) {
  starredVideos.value = isStarred(videoId)
    ? starredVideos.value.filter((id) => id !== videoId)
    : [...starredVideos.value, videoId]
}
export function setStars(videoIds: string[], starred: boolean) {
  const ids = new Set(videoIds.filter((id) => VIDEO_ID.test(id)))
  starredVideos.value = starred
    ? [...new Set([...starredVideos.value, ...ids])]
    : starredVideos.value.filter((id) => !ids.has(id))
}
export const statusMessage = ref('')
let announceTimer: ReturnType<typeof setTimeout>
export function announce(message: string) {
  statusMessage.value = message
  clearTimeout(announceTimer)
  announceTimer = setTimeout(() => {
    statusMessage.value = ''
  }, 3000)
}
export function toggleFavorite(id: number, name: string) {
  const exists = favoriteIds.value.includes(id)
  favoriteIds.value = exists
    ? favoriteIds.value.filter((v) => v !== id)
    : [...favoriteIds.value, id]
  announce(`${name} ${exists ? '즐겨찾기를 해제했어요' : '즐겨찾기에 추가했어요'}`)
}
function save(key: string, value: unknown) {
  try {
    localStorage.setItem(prefix + key, JSON.stringify(value))
  } catch {
    announce('저장 공간을 사용할 수 없어 이번 방문 동안만 유지해요.')
  }
}
watch(favoriteIds, (v) => save(favoriteKey, v), { deep: true })
watch(recapLanguage, (v) => save('recap-language', v))
watch(calendarScope, (v) => save('calendar-scope', v))
watch(calendarArtistIds, (v) => save('calendar-artists', v))
watch(calendarView, (v) => save('calendar-view', v))
watch(listViewChoices, (v) => save('list-view-choices', v), { deep: true })
watch(starredVideos, (v) => save('starred-videos', v))
const media = window.matchMedia('(prefers-color-scheme: dark)')
function applyTheme() {
  const dark = theme.value === 'dark' || (theme.value === 'system' && media.matches)
  document.documentElement.classList.toggle('dark', dark)
  document.documentElement.style.colorScheme = dark ? 'dark' : 'light'
}
watch(theme, (value) => {
  save('theme', value)
  applyTheme()
})
media.addEventListener('change', applyTheme)
applyTheme()
