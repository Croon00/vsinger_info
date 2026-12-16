<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch, watchPostEffect } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useEventListener, useFetch, useSwipe } from '@vueuse/core'
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  AudioLines,
  CalendarDays,
  Check,
  Info,
  Link2,
  Play,
  RotateCcw,
  TrendingUp,
  Users,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogTrigger,
} from '@/components/ui/dialog'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import recap from '@/data/rk-recap-2026.json'
import liveUrl from '@/data/rk-live-2026.json?url'
import ArchiveThumbnail from '@/components/ArchiveThumbnail.vue'
import RecapCatalog from '@/components/RecapCatalog.vue'
import RecapArtwork from '@/components/RecapArtwork.vue'
import RecapMusic from '@/components/RecapMusic.vue'
import { recapLanguage } from '@/composables/preferences'
import { useRecapLanguage } from '@/composables/useRecapLanguage'
import { isRecapLanguage, recapLanguages } from '@/lib/recap-locales'
import { methodology, methodologyIntro } from '@/lib/recap-messages'

const route = useRoute()
const router = useRouter()
const { language, localize, t, monthLabel, number } = useRecapLanguage()
function setLanguage(value: unknown) {
  if (!isRecapLanguage(value)) return
  recapLanguage.value = value
  void router.replace({ query: { ...route.query, lang: value } })
}
// Chapter order lives here only: templates compare ids, never positions.
const ids = [
  'intro',
  'summary',
  'stats',
  'collabs',
  'live',
  'original',
  'cover',
  'monthly',
  'releases',
  'debuts',
  'shows',
  'longest',
] as const
type ChapterId = (typeof ids)[number]
const chapters = computed(() => ids.map((id) => t(id)))
const at = (id: ChapterId) => ids.indexOf(id)
const pad = (n: number) => String(n).padStart(2, '0')
const index = computed(() => {
  const n = Number(route.query.track)
  return Number.isInteger(n) && n >= 1 && n <= ids.length ? n - 1 : 0
})
const chapter = computed(() => ids[index.value])
const catalogKind = computed(() => {
  const id = chapter.value
  return id === 'longest' ||
    id === 'stats' ||
    id === 'collabs' ||
    id === 'releases' ||
    id === 'debuts' ||
    id === 'shows'
    ? id
    : undefined
})
const info = ref(false)
const copyState = ref<'copy' | 'copied' | 'copyError'>('copy')
let copyTimer: ReturnType<typeof setTimeout>
onBeforeUnmount(() => clearTimeout(copyTimer))
const stage = ref<HTMLElement>()
const shell = ref<HTMLElement>()
const music = ref<InstanceType<typeof RecapMusic>>()
const day = (iso: string) => iso.slice(0, 10).replaceAll('-', '.')
const live = recap.overall
const singer = computed(() => recap.singers.find((s) => String(s.id) === route.query.artist))
const stats = computed(() => singer.value ?? live)
const videos = computed(() => (chapter.value === 'original' ? recap.original : recap.cover))
const artist = computed(() => videos.value.artists.find((a) => String(a.id) === route.query.artist))
const isVideo = (i: number) => ids[i] === 'original' || ids[i] === 'cover'
const videoMonth = computed(() => {
  const m = Number(route.query.month)
  return isVideo(index.value) && Number.isInteger(m) && m >= 1 && m <= 12 ? m : 0
})
const byViews = computed(() => isVideo(index.value) && route.query.sort === 'views')
const releases = computed(() =>
  videos.value.top
    .filter((row) => !artist.value || row.artists.includes(artist.value.id))
    .map((row) => ({ ...row, month: Number(row.date.slice(5, 7)) }))
    .sort((a, b) =>
      byViews.value
        ? b.views - a.views || b.date.localeCompare(a.date)
        : b.date.localeCompare(a.date) || a.title.localeCompare(b.title, 'ja'),
    ),
)
const monthCounts = computed(() => {
  const counts = Array<number>(13).fill(0)
  for (const row of releases.value) counts[row.month]++
  return counts
})
const published = computed(() =>
  releases.value.filter((row) => !videoMonth.value || row.month === videoMonth.value),
)
const {
  data: liveCharts,
  error: liveError,
  execute: loadLive,
} = useFetch(liveUrl, {
  immediate: false,
}).json<Record<number, typeof live.top>>()
watch(
  index,
  (i) => {
    if (ids[i] === 'live' && !liveCharts.value) void loadLive()
  },
  { immediate: true },
)
const bySingers = computed(() => chapter.value === 'live' && route.query.sort === 'singers')
// Each singer's complete chart has one row per song, including duets.
const songSingers = computed(() => {
  const bySong = new Map<number, { artist: (typeof recap.singers)[number]; count: number }[]>()
  const charts = liveCharts.value
  if (!charts) return bySong
  for (const artist of recap.singers) {
    for (const row of charts[artist.id]) {
      const list = bySong.get(row.songId) ?? []
      list.push({ artist, count: row.count })
      bySong.set(row.songId, list)
    }
  }
  // Most frequent singers of the song first; stable sort keeps name order on ties.
  for (const list of bySong.values()) list.sort((a, b) => b.count - a.count)
  return bySong
})
const singerCounts = computed(
  () => new Map([...songSingers.value].map(([songId, list]) => [songId, list.length])),
)
const avatarLimit = 5
function songAvatars(songId: number) {
  return (songSingers.value.get(songId) ?? []).slice(0, avatarLimit)
}
function avatarTitle(songId: number) {
  return (songSingers.value.get(songId) ?? [])
    .map(({ artist, count }) => artist.name + ' ' + t('times', { count: number(count) }))
    .join(' · ')
}
function singerCountLabel(songId: number) {
  const count = singerCounts.value.get(songId)
  if (!count) return ''
  return count === 1 ? t('oneSinger') : t('singerCount', { count })
}
const chart = computed(() => {
  if (chapter.value !== 'live') return published.value
  const rows = liveCharts.value?.[singer.value?.id ?? 0]
  if (!rows) return bySingers.value ? [] : stats.value.top
  if (!bySingers.value) return rows
  const counts = singerCounts.value
  // Stable sorting preserves performance count and song ID as tie-breakers.
  return [...rows].sort((a, b) => counts.get(b.songId)! - counts.get(a.songId)!)
})
const pageSize = 20
const limit = ref(pageSize)
const list = ref<HTMLElement>()
watch([index, () => route.query.artist, videoMonth, byViews, bySingers], () => {
  limit.value = pageSize
  list.value?.scrollTo(0, 0)
})
function nextPage() {
  limit.value += pageSize
}
function onChartScroll() {
  const el = list.value
  if (
    el &&
    limit.value < chart.value.length &&
    el.scrollHeight - el.clientHeight - el.scrollTop <= 220
  )
    nextPage()
}
const peak = Math.max(...recap.months.map((m) => m.performances))
const peakIndex = recap.months.findIndex((m) => m.performances === peak)
const dailyPeak = Math.round(peak / new Date(2026, peakIndex + 1, 0).getDate())
const month = computed(() =>
  recap.months[Number(route.query.month) - 1] ? Number(route.query.month) - 1 : peakIndex,
)
const monthly = computed(() => recap.months[month.value])
const metrics = [
  [recap.singers.length, 'peopleUnit', 'singersMetric'],
  [live.archives, 'streamsUnit', 'archivesMetric'],
  [live.songs, 'songsUnit', 'songsMetric'],
  [recap.original.total, 'videosUnit', 'originalMetric'],
  [recap.cover.total, 'videosUnit', 'coverMetric'],
] as const
function videoUrl(row: { video: string; seconds?: number | null }) {
  return (
    'https://www.youtube.com/watch?v=' + row.video + (row.seconds ? '&t=' + row.seconds + 's' : '')
  )
}
// Live chart rows open UtaMowa search scoped to the same song, agency, year and singer,
// so the list there shows the same performances the count was built from.
function rowLink(row: { video: string; seconds?: number | null; title: string; songId?: number }) {
  if (row.songId === undefined)
    return {
      href: videoUrl(row),
      title: row.title + ' · ' + t('openYouTube'),
    }
  return {
    to: {
      path: '/search',
      query: {
        q: row.title.slice(0, 200),
        song_key: 'song:' + row.songId,
        agency: 'RK Music',
        start: '2026-01-01',
        end: recap.asOf.slice(0, 10),
        artist_ids: singer.value ? String(singer.value.id) : undefined,
      },
    },
    title: row.title + ' · ' + t('openSearch'),
  }
}
function startRecap() {
  music.value?.start()
  move(1)
}
function move(next: number) {
  if (next < 0 || next >= ids.length || next === index.value) return
  const keepFilters = isVideo(index.value) && isVideo(next)
  router.replace({
    query: {
      ...(keepFilters ? route.query : {}),
      track: next ? next + 1 : undefined,
      lang: isRecapLanguage(route.query.lang) ? route.query.lang : undefined,
    },
  })
  window.scrollTo({ top: 0, behavior: 'instant' })
  shell.value?.scrollTo(0, 0)
}
function filter(key: string, value: string | number) {
  router.replace({ query: { ...route.query, [key]: value || undefined } })
}
watchPostEffect(() => {
  const el = stage.value
  if (!el) return
  el.classList.remove('is-shown')
  void el.offsetHeight
  el.classList.add('is-shown')
})
useEventListener('keydown', (e) => {
  if (
    info.value ||
    document.querySelector('[role="dialog"]') ||
    e.altKey ||
    e.ctrlKey ||
    e.metaKey ||
    (e.target as HTMLElement)?.closest('select')
  )
    return
  if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
    e.preventDefault()
    move(index.value + (e.key === 'ArrowRight' ? 1 : -1))
  }
})
useSwipe(stage, {
  threshold: 60,
  onSwipeEnd(event, direction) {
    if (
      (event.target as HTMLElement)?.closest('.recap-scroll') ||
      document.querySelector('[role="dialog"]')
    )
      return
    if (direction === 'left') move(index.value + 1)
    if (direction === 'right') move(index.value - 1)
  },
})
async function copy() {
  try {
    const url = new URL(location.href)
    url.searchParams.set('lang', language.value)
    await navigator.clipboard.writeText(url.href)
    copyState.value = 'copied'
  } catch {
    copyState.value = 'copyError'
  }
  clearTimeout(copyTimer)
  copyTimer = setTimeout(() => {
    copyState.value = 'copy'
  }, 2200)
}
</script>
<template>
  <div class="recap dark" :class="{ 'recap-intro': !index }" :lang="language">
    <RecapArtwork :cover="false" />
    <div ref="shell" class="recap-shell">
      <header class="recap-header">
        <RouterLink to="/" class="brand" :aria-label="t('home')">
          <AudioLines :stroke-width="2.8" />
          UtaMowa
        </RouterLink>
        <div class="flex flex-wrap items-center justify-end gap-2">
          <NativeSelect
            :aria-label="t('language')"
            :model-value="language"
            @update:model-value="setLanguage($event)"
          >
            <NativeSelectOption
              v-for="option in recapLanguages"
              :key="option.code"
              :value="option.code"
              :lang="option.code"
            >
              {{ option.label }}
            </NativeSelectOption>
          </NativeSelect>
          <Dialog v-model:open="info">
            <DialogTrigger as-child>
              <Button variant="ghost" :aria-label="t('methodology')">
                <Info data-icon="inline-start" />
                <span class="hidden lg:inline">{{ t('methodology') }}</span>
              </Button>
            </DialogTrigger>
            <DialogContent
              class="max-h-[85svh] overflow-y-auto"
              :lang="language"
              :close-label="t('close')"
            >
              <DialogHeader>
                <DialogTitle>{{ t('methodologyTitle') }}</DialogTitle>
                <DialogDescription>
                  2026.01.01 – {{ day(recap.asOf) }} {{ recap.asOf.slice(11, 16) }} (KST)
                </DialogDescription>
              </DialogHeader>
              <div class="grid gap-4 leading-relaxed">
                <p>{{ localize(methodologyIntro) }}</p>
                <p v-for="item in methodology" :key="item.title[0]">
                  <b>{{ localize(item.title) }}</b>
                  · {{ localize(item.body) }}
                </p>
                <p class="text-muted-foreground">
                  {{ t('artwork') }} ·
                  <a
                    class="underline"
                    href="https://rkmusic.jp/artist/227/"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    HACHI / RK Music
                  </a>
                </p>
              </div>
            </DialogContent>
          </Dialog>
          <Button variant="outline" @click="copy" :aria-label="t('copy')" :title="t('copy')">
            <Check v-if="copyState === 'copied'" data-icon="inline-start" />
            <Link2 v-else data-icon="inline-start" />
            <span class="hidden lg:inline">{{ t(copyState) }}</span>
          </Button>
          <span
            role="status"
            :class="copyState === 'copy' ? 'sr-only' : 'basis-full text-right text-xs lg:sr-only'"
          >
            {{ copyState === 'copy' ? '' : t(copyState) }}
          </span>
        </div>
      </header>
      <section ref="stage" :key="index" class="recap-stage t-stagger" :aria-label="chapters[index]">
        <div v-if="!index" class="recap-hero">
          <div class="recap-copy t-stagger-line t-stagger-line--1">
            <div class="recap-kicker">
              <span class="recap-signal" aria-hidden="true">
                <i
                  v-for="(h, i) in [6, 13, 21, 11, 17, 8, 4]"
                  :key="i"
                  :style="{ height: h + 'px' }"
                ></i>
              </span>
              YEAR IN REVIEW
            </div>
            <h1>
              RK Music
              <br />
              <em>2026 Recap</em>
            </h1>
            <p>
              {{
                t('introCount', {
                  archives: number(live.archives),
                  performances: number(live.performances),
                })
              }}
              <br />
              {{ t('introPrompt') }}
            </p>
            <div class="recap-start">
              <Button size="lg" @click="startRecap">
                <Play fill="currentColor" data-icon="inline-start" />
                {{ t('start') }}
              </Button>
            </div>
          </div>
          <RecapArtwork cover class="t-stagger-line t-stagger-line--2" />
        </div>
        <RecapCatalog
          v-else-if="catalogKind"
          :kind="catalogKind"
          :track="index + 1"
          :as-of="recap.asOf"
        />
        <template v-else>
          <div class="recap-lead t-stagger-line t-stagger-line--1">
            <div class="recap-kicker">
              RK Music 2026
              <span>/</span>
              {{ pad(index + 1) }}
            </div>
            <template v-if="chapter === 'summary'">
              <h1>
                {{ t('summaryLead') }}
                <br />
                <em>{{ t('summaryCount', { count: number(live.performances) }) }}</em>
                {{ t('summaryEnd') }}
              </h1>
              <p>
                {{
                  t('summaryPeak', { month: monthLabel(peakIndex + 1), count: number(dailyPeak) })
                }}
              </p>
            </template>
            <template v-else-if="chapter === 'live'">
              <h1>
                {{ t('liveLead') }}
                <br />
                <em>{{ t(bySingers ? 'mostSingers' : 'liveTitle') }}</em>
              </h1>
              <div class="recap-sort" role="group" :aria-label="t('sort')">
                <Button
                  :variant="bySingers ? 'outline' : 'default'"
                  :aria-pressed="!bySingers"
                  @click="filter('sort', '')"
                >
                  <AudioLines data-icon="inline-start" />
                  {{ t('byPerformances') }}
                </Button>
                <Button
                  :variant="bySingers ? 'default' : 'outline'"
                  :aria-pressed="bySingers"
                  @click="filter('sort', 'singers')"
                >
                  <Users data-icon="inline-start" />
                  {{ t('bySingers') }}
                </Button>
              </div>
              <NativeSelect
                :aria-label="t('selectSinger')"
                :model-value="String(singer?.id || '')"
                @update:model-value="filter('artist', String($event))"
              >
                <NativeSelectOption value="">{{ t('allRK') }}</NativeSelectOption>
                <NativeSelectOption v-for="s in recap.singers" :key="s.id" :value="String(s.id)">
                  {{ s.name }}
                </NativeSelectOption>
              </NativeSelect>
              <p>
                {{
                  t('liveTotals', {
                    streams: number(stats.archives),
                    count: number(stats.performances),
                  })
                }}
                <br />
                {{ t('livePrompt', { songs: number(stats.songs) }) }}
              </p>
              <small v-if="singer">{{ t('singerScope') }}</small>
            </template>
            <template v-else-if="isVideo(index)">
              <h1>
                {{ t(byViews ? 'viewOrder' : 'monthOrder') }}
                <br />
                <em>{{ t(chapter === 'original' ? 'originalTitle' : 'coverTitle') }}</em>
              </h1>
              <div class="recap-sort" role="group" :aria-label="t('sort')">
                <Button
                  :variant="byViews ? 'outline' : 'default'"
                  :aria-pressed="!byViews"
                  @click="filter('sort', '')"
                >
                  <CalendarDays data-icon="inline-start" />
                  {{ t('byMonth') }}
                </Button>
                <Button
                  :variant="byViews ? 'default' : 'outline'"
                  :aria-pressed="byViews"
                  @click="filter('sort', 'views')"
                >
                  <TrendingUp data-icon="inline-start" />
                  {{ t('byViews') }}
                </Button>
              </div>
              <div class="recap-video-filters">
                <NativeSelect
                  :aria-label="t('selectArtist')"
                  :model-value="String(artist?.id || '')"
                  @update:model-value="filter('artist', String($event))"
                >
                  <NativeSelectOption value="">{{ t('allRK') }}</NativeSelectOption>
                  <NativeSelectOption v-for="a in videos.artists" :key="a.id" :value="String(a.id)">
                    {{ a.name }}
                  </NativeSelectOption>
                </NativeSelect>
                <NativeSelect
                  :aria-label="t('selectMonth')"
                  :model-value="String(videoMonth || '')"
                  @update:model-value="filter('month', String($event))"
                >
                  <NativeSelectOption value="">{{ t('allMonths') }}</NativeSelectOption>
                  <NativeSelectOption v-for="m in 12" :key="m" :value="String(13 - m)">
                    {{ monthLabel(13 - m) }} ·
                    {{ t('videoCount', { count: number(monthCounts[13 - m]) }) }}
                  </NativeSelectOption>
                </NativeSelect>
              </div>
              <p>
                {{
                  t('videoPeriod', {
                    period: videoMonth
                      ? t('inMonth', { month: monthLabel(videoMonth) })
                      : t('thisYear'),
                    count: number(published.length),
                  })
                }}
              </p>
              <small>{{ t(byViews ? 'viewHint' : 'monthHint') }}</small>
            </template>
            <template v-else>
              <h1>
                {{ t('peakLead') }}
                <br />
                <em>
                  {{ t('peakTitle', { month: monthLabel(peakIndex + 1), count: number(peak) }) }}
                </em>
              </h1>
              <p>{{ t('peakPrompt') }}</p>
              <Button variant="outline" @click="move(at('releases'))">
                <ArrowRight data-icon="inline-start" />
                {{ t('seeReleases') }}
              </Button>
            </template>
          </div>
          <div class="recap-side t-stagger-line t-stagger-line--2">
            <dl v-if="chapter === 'summary'">
              <div v-for="[value, unit, label] in metrics" :key="label" class="recap-row">
                <dt>{{ t(label) }}</dt>
                <dd>
                  {{ number(value) }}
                  <small v-if="t(unit)">{{ t(unit) }}</small>
                </dd>
              </div>
            </dl>
            <div
              v-else-if="chapter === 'live' || isVideo(index)"
              class="recap-scroll recap-ranking"
              ref="list"
              @scroll.passive="onChartScroll"
              tabindex="0"
              :aria-label="
                chapter === 'live'
                  ? t('liveRanking')
                  : t('videoRanking', { chapter: chapters[index] })
              "
            >
              <ol>
                <li
                  v-for="(row, i) in chart.slice(0, limit)"
                  :key="row.video + ':' + i"
                  v-memo="[
                    row,
                    artist?.id,
                    singer?.id,
                    videoMonth,
                    byViews,
                    bySingers,
                    language,
                    singerCounts,
                  ]"
                >
                  <h2
                    v-if="'month' in row && !byViews && published[i - 1]?.month !== row.month"
                    class="recap-video-month"
                  >
                    {{ monthLabel(row.month) }}
                    <span>{{ t('videoCount', { count: number(monthCounts[row.month]) }) }}</span>
                  </h2>
                  <component
                    :is="'songId' in row ? RouterLink : 'a'"
                    class="recap-row"
                    v-bind="rowLink(row)"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <time
                      v-if="'month' in row && !byViews"
                      :datetime="row.date"
                      class="recap-video-date"
                    >
                      {{ row.month }}.{{ row.date.slice(8) }}
                    </time>
                    <b v-else>{{ pad(i + 1) }}</b>
                    <ArchiveThumbnail :video-id="row.video" />
                    <div class="min-w-0 flex-1">
                      <strong>
                        {{
                          'views' in row && chapter === 'cover'
                            ? row.title.split(' - ')[0]
                            : row.title
                        }}
                      </strong>
                      <small :title="row.artist">
                        {{
                          'artists' in row && row.artists.length > 6 ? t('groupVocals') : row.artist
                        }}
                        <template v-if="!('views' in row) || byViews">
                          · {{ day(row.date) }}
                        </template>
                      </small>
                    </div>
                    <span
                      v-if="'views' in row"
                      class="recap-video-views"
                      :title="t('captured', { date: day(row.captured) })"
                    >
                      {{ t('views', { count: number(row.views) }) }}
                    </span>
                    <span
                      v-else-if="'songId' in row && songAvatars(row.songId).length"
                      class="recap-live-singers"
                      :title="avatarTitle(row.songId)"
                      aria-hidden="true"
                    >
                      <template v-for="({ artist: a }, j) in songAvatars(row.songId)" :key="a.id">
                        <img
                          v-if="a.image"
                          :src="a.image"
                          :style="{ zIndex: avatarLimit - j }"
                          alt=""
                          loading="lazy"
                          decoding="async"
                        />
                        <i v-else :style="{ zIndex: avatarLimit - j }">{{ a.name.slice(0, 1) }}</i>
                      </template>
                    </span>
                    <div
                      v-if="!('views' in row)"
                      class="recap-live-counts"
                      :class="{ 'by-singers': bySingers }"
                    >
                      <span>{{ t('times', { count: number(row.count) }) }}</span>
                      <span v-if="liveCharts">{{ singerCountLabel(row.songId) }}</span>
                    </div>
                    <ArrowUpRight />
                  </component>
                </li>
              </ol>
              <div class="recap-list-end">
                <template v-if="chapter === 'live' && !liveCharts">
                  <Button v-if="liveError" variant="outline" @click="loadLive()">
                    {{ t('retryChart') }}
                  </Button>
                  <span v-else>{{ t('loadingChart') }}</span>
                </template>
                <div v-else-if="limit < chart.length">
                  <Button variant="ghost" @click="nextPage">
                    {{ t('more') }} · {{ number(limit) }} / {{ number(chart.length) }}
                  </Button>
                </div>
                <span v-else-if="chapter === 'live'">
                  {{ t('lastRank', { count: number(chart.length) }) }}
                </span>
                <span v-else-if="chart.length">
                  {{ t('endVideos', { count: number(chart.length) }) }}
                </span>
                <template v-else>
                  <p>{{ t('emptyVideos', { chapter: chapters[index] }) }}</p>
                  <Button
                    v-if="videoMonth"
                    class="mt-3"
                    variant="outline"
                    @click="filter('month', '')"
                  >
                    {{ t('seeAllMonths') }}
                  </Button>
                </template>
              </div>
            </div>
            <template v-else>
              <div class="recap-bars" role="group" :aria-label="t('monthlyChart')">
                <button
                  v-for="(m, i) in recap.months"
                  :key="i"
                  :aria-pressed="month === i"
                  :aria-label="
                    monthLabel(i + 1) + ' ' + t('times', { count: number(m.performances) })
                  "
                  @click="filter('month', i + 1)"
                >
                  <i :style="{ height: (m.performances / peak) * 82 + '%' }"></i>
                  {{ monthLabel(i + 1) }}
                </button>
              </div>
              <p class="mt-6">
                {{
                  t('monthlyTotal', {
                    month: monthLabel(month + 1),
                    streams: number(monthly.archives),
                    count: number(monthly.performances),
                  })
                }}
              </p>
              <a
                v-for="row in monthly.top"
                :key="row.video"
                class="recap-row"
                :href="videoUrl(row)"
                target="_blank"
                rel="noopener noreferrer"
              >
                <div class="min-w-0 flex-1">
                  <strong>{{ row.title }}</strong>
                  <small>{{ row.artist }} · {{ day(row.date) }}</small>
                </div>
                <span>{{ t('times', { count: number(row.count) }) }}</span>
                <ArrowUpRight />
              </a>
            </template>
          </div>
        </template>
      </section>
      <nav class="recap-nav" :aria-label="t('chapters')">
        <div class="recap-progress" aria-live="polite">
          <b>{{ pad(index + 1) }}</b>
          / {{ pad(chapters.length) }}
          <span class="sr-only">{{ chapters[index] }}</span>
        </div>
        <NativeSelect
          class="recap-jump"
          :aria-label="t('selectChapter')"
          :model-value="String(index)"
          @update:model-value="move(Number($event))"
        >
          <NativeSelectOption v-for="(title, i) in chapters" :key="ids[i]" :value="String(i)">
            {{ title }}
          </NativeSelectOption>
        </NativeSelect>
        <div class="recap-tracks">
          <button
            v-for="(label, i) in chapters"
            :key="ids[i]"
            :aria-current="index === i ? 'step' : undefined"
            :aria-label="label"
            @click="move(i)"
          >
            <span>{{ label }}</span>
          </button>
        </div>
        <div class="flex gap-2">
          <Button
            size="icon-lg"
            variant="outline"
            :aria-label="t('previous')"
            :disabled="index === 0"
            @click="move(index - 1)"
          >
            <ArrowLeft />
          </Button>
          <Button
            size="icon-lg"
            variant="outline"
            :aria-label="t(index === chapters.length - 1 ? 'backToStart' : 'next')"
            @click="move((index + 1) % chapters.length)"
          >
            <RotateCcw v-if="index === chapters.length - 1" />
            <ArrowRight v-else />
          </Button>
        </div>
      </nav>
    </div>
    <RecapMusic ref="music" />
  </div>
</template>
