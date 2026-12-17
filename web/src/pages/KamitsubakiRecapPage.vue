<script setup lang="ts">
import { computed, ref, watch, watchPostEffect } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useEventListener, useSwipe } from '@vueuse/core'
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  AudioLines,
  CalendarDays,
  Play,
  RotateCcw,
  TrendingUp,
} from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import KtPicks from '@/components/KtPicks.vue'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogTrigger,
} from '@/components/ui/dialog'
import ArchiveThumbnail from '@/components/ArchiveThumbnail.vue'
import recap from '@/data/kamitsubaki-recap-2026.json'

// Local review only (see router): this page and its data stay out of production builds.
type Member = (typeof recap.members)[number]

const route = useRoute()
const router = useRouter()
const ids = [
  'intro',
  'summary',
  'timeline',
  'releases',
  'mv',
  'cover',
  'voices',
  'channel',
  'collabs',
  'units',
  'concerts',
  'utawaku',
  'awards',
  'picks',
  'credits',
] as const
type ChapterId = (typeof ids)[number]
const labels: Record<ChapterId, string> = {
  intro: '시작',
  credits: '엔딩',
  picks: '내 결산',
  awards: '어워즈',
  units: '유닛',
  voices: '목소리',
  timeline: '타임라인',
  summary: '한눈에 보기',
  releases: '발매',
  mv: 'MV',
  cover: '커버',
  channel: '채널 활동',
  collabs: '콜라보',
  concerts: '공연',
  utawaku: '우타와꾸',
}
const pad = (n: number) => String(n).padStart(2, '0')
const number = (n: number) => n.toLocaleString('ko-KR')
const day = (iso: string) => iso.slice(0, 10).replaceAll('-', '.')
const monthOf = (iso: string) => Number(iso.slice(5, 7))
const hours = (seconds: number) => Math.round(seconds / 3600)

const index = computed(() => {
  const n = Number(route.query.track)
  return Number.isInteger(n) && n >= 1 && n <= ids.length ? n - 1 : 0
})
const chapter = computed(() => ids[index.value]!)
const stage = ref<HTMLElement>()
const shell = ref<HTMLElement>()
const list = ref<HTMLElement>()

const members = new Map(recap.members.map((m) => [m.id, m]))
const name = (id: number) => members.get(id)?.name ?? 'KAMITSUBAKI'
const names = (artists: number[]) => artists.map(name).join(' · ') || 'KAMITSUBAKI STUDIO'
// Units (V.W.P, 空爽 …) credit their members, so pairs and avatars use individuals only.
const isUnit = (id: number) => (members.get(id)?.unit.length ?? 0) > 0
const solo = recap.members.filter((m) => !isUnit(m.id))
const selected = computed(() => members.get(Number(route.query.artist)))
const query = (key: string) => (typeof route.query[key] === 'string' ? route.query[key] : '')

function involves(artists: number[], id: number) {
  return artists.includes(id) || artists.some((a) => members.get(a)?.unit.includes(id))
}

/* 02 Summary */
const kind = (k: string) => recap.videos.filter((v) => v.kind === k)
const channelTotals = recap.channels.reduce(
  (sum, c) => ({
    uploads: sum.uploads + c.uploads,
    streams: sum.streams + c.streams,
    seconds: sum.seconds + c.streamSeconds,
    shorts: sum.shorts + c.shorts,
  }),
  { uploads: 0, streams: 0, seconds: 0, shorts: 0 },
)
const trackTotal = recap.releases.reduce((sum, r) => sum + r.tracks, 0)
const metrics = [
  ['활동 아티스트', solo.length, '명'],
  ['발매 작품', recap.releases.length, '작'],
  ['발매 수록곡', trackTotal, '곡'],
  ['MV', kind('mv').length, '편'],
  ['커버', kind('cover').length, '곡'],
  ['방송', channelTotals.streams, '회'],
  ['공연·이벤트', recap.concerts.length, '건'],
] as const

/* Releases */
const releases = computed(() =>
  recap.releases.filter((r) => !selected.value || involves(r.artists, selected.value.id)),
)
const originalRanking = [...recap.members]
  .filter((m) => m.originals)
  .sort((a, b) => b.originals - a.originals)
const missing = ref(new Set<string>())

/* Videos */
const isVideo = computed(() => chapter.value === 'mv' || chapter.value === 'cover')
const byViews = computed(() => isVideo.value && query('sort') === 'views')
const videoMonth = computed(() => {
  const m = Number(route.query.month)
  return isVideo.value && Number.isInteger(m) && m >= 1 && m <= 12 ? m : 0
})
const videoArtists = computed(() => {
  const counts = new Map<number, number>()
  for (const v of kind(chapter.value))
    for (const a of v.artists) counts.set(a, (counts.get(a) ?? 0) + 1)
  return recap.members.filter((m) => counts.has(m.id))
})
const videos = computed(() =>
  kind(chapter.value)
    .filter((v) => !selected.value || involves(v.artists, selected.value.id))
    .sort((a, b) => (byViews.value ? b.views - a.views || b.date.localeCompare(a.date) : 0)),
)
const monthCounts = computed(() => {
  const counts = Array<number>(13).fill(0)
  for (const v of videos.value) counts[monthOf(v.date)]!++
  return counts
})
const shown = computed(() =>
  videos.value.filter((v) => !videoMonth.value || monthOf(v.date) === videoMonth.value),
)
const pageSize = 20
const limit = ref(pageSize)
watch([index, () => route.query.artist, videoMonth, byViews], () => {
  limit.value = pageSize
  list.value?.scrollTo(0, 0)
})
function onScroll() {
  const el = list.value
  if (
    el &&
    limit.value < shown.value.length &&
    el.scrollHeight - el.clientHeight - el.scrollTop <= 220
  )
    limit.value += pageSize
}
const watchUrl = (v: { video: string; seconds?: number | null }) =>
  'https://www.youtube.com/watch?v=' + v.video + (v.seconds ? '&t=' + v.seconds + 's' : '')

/* Channel */
const channelSort = computed(() =>
  ['streams', 'hours', 'shorts'].includes(query('sort')) ? query('sort') : 'uploads',
)
const channelRows = computed(() => {
  const value = (c: (typeof recap.channels)[number]) =>
    ({
      uploads: c.uploads,
      streams: c.streams,
      hours: c.streamSeconds,
      shorts: c.shorts,
    })[channelSort.value]!
  return recap.channels.filter((c) => members.has(c.id)).sort((a, b) => value(b) - value(a))
})
const monthlyUploads = Array.from({ length: 12 }, (_, i) =>
  recap.channels.reduce((sum, c) => sum + c.months[i]!, 0),
)
const uploadPeak = Math.max(...monthlyUploads)
const uploadPeakMonth = monthlyUploads.indexOf(uploadPeak) + 1

/* Collabs: works credited to two or more individual members */
type Work = {
  title: string
  date: string
  artists: number[]
  kind: string
  href?: string
  video?: string
}
const works: Work[] = [
  ...recap.videos.map((v) => ({ ...v, href: watchUrl(v) })),
  ...recap.releases.map((r) => ({
    title: r.title,
    date: r.date,
    artists: r.artists,
    kind: r.type,
    href: r.url ?? undefined,
  })),
]
function individuals(artists: number[]) {
  const ids = new Set<number>()
  for (const a of artists) {
    const unit = members.get(a)?.unit ?? []
    if (!unit.length) ids.add(a)
  }
  return [...ids]
}
const collabWorks = works.filter((w) => individuals(w.artists).length > 1)
const pairs = (() => {
  const map = new Map<string, { ids: [number, number]; works: Work[] }>()
  for (const w of collabWorks) {
    const people = individuals(w.artists).sort((a, b) => a - b)
    for (let i = 0; i < people.length; i++)
      for (let j = i + 1; j < people.length; j++) {
        const key = people[i] + '-' + people[j]
        const entry = map.get(key) ?? { ids: [people[i]!, people[j]!], works: [] }
        entry.works.push(w)
        map.set(key, entry)
      }
  }
  return [...map.values()].sort((a, b) => b.works.length - a.works.length)
})()
const pair = computed(() => pairs.find((p) => p.ids.join('-') === query('pair')))
const visiblePairs = computed(() =>
  pairs.filter((p) => !selected.value || p.ids.includes(selected.value.id)).slice(0, 12),
)
const collabList = computed(() =>
  (pair.value?.works ?? collabWorks)
    .filter((w) => !selected.value || individuals(w.artists).includes(selected.value.id))
    .sort((a, b) => b.date.localeCompare(a.date)),
)
const collabMembers = solo.filter((m) => pairs.some((p) => p.ids.includes(m.id)))

/* Concerts: the stored event format is unreliable, so only upcoming dates are marked. */
const asOfDay = recap.asOf.slice(0, 10)

/* Utawaku */
const utawaku = recap.utawaku
const profileOpen = ref(false)
const person = ref(solo[0]!)
function profile(m: Member) {
  person.value = m
  profileOpen.value = true
}
const personal = computed(() => {
  const id = person.value.id
  const list = works.filter((w) => involves(w.artists, id))
  const channel = recap.channels.find((c) => c.id === id)
  return {
    list: list.sort((a, b) => b.date.localeCompare(a.date)),
    stats: [
      ['발매곡', person.value.originals],
      ['MV', list.filter((w) => w.kind === 'mv').length],
      ['커버', list.filter((w) => w.kind === 'cover').length],
      ['방송', channel?.streams ?? 0],
      ['우타와꾸 가창', utawaku.singers.find((s) => s.id === id)?.performances ?? 0],
      ['공연·이벤트', recap.concerts.filter((c) => involves(c.artists, id)).length],
    ],
  }
})
const units = recap.members.filter((m) => isUnit(m.id))
const unit = computed(() => units.find((u) => u.id === selected.value?.id) ?? units[0]!)
const unitWorks = computed(() =>
  works
    .filter((w) => w.artists.includes(unit.value.id))
    .sort((a, b) => b.date.localeCompare(a.date)),
)
const completed = recap.concerts.filter((c) => c.date <= asOfDay)
const events = [...works, ...completed.map((c) => ({ ...c, kind: '공연' }))]
const calendar = monthlyUploads.map((uploads, i) => {
  const rows = events
    .filter((w) => monthOf(w.date) === i + 1)
    .sort((a, b) => a.date.localeCompare(b.date))
  const jacket = recap.releases.find((r) => monthOf(r.date) === i + 1)?.image
  const video = recap.videos
    .filter((v) => monthOf(v.date) === i + 1)
    .sort((a, b) => b.views - a.views)[0]
  return {
    month: i + 1,
    uploads,
    rows,
    image: jacket || (video && 'https://i.ytimg.com/vi/' + video.video + '/mqdefault.jpg'),
    highlight: rows.find((w) => w.kind === '공연') ?? rows.find((w) => !('video' in w)) ?? video,
  }
})
// Video IDs reviewed against the catalog song and original artist.
const coverIds: Record<number, string[]> = {
  115: ['dnGrfIv3wO4', 'WYuR9OheF5s'],
  1293: ['9oM8Y0Zkmns'],
}
const voices = recap.voices
  .map((s) => ({
    ...s,
    covers: kind('cover').filter((v) => coverIds[s.songId]?.includes(v.video)),
  }))
  .sort((a, b) => b.covers.length - a.covers.length)
const tributes = kind('cover').filter((v) =>
  [
    'RTbwAHf7hJU',
    'JktzAMa_dXw',
    'Byr091EJ6sY',
    '-mt8ATfkhb8',
    'IqVylkoPClw',
    'E4r8CKMy8kk',
  ].includes(v.video),
)
const nodes = collabMembers.map((m, i) => {
  const angle = (i * 2 * Math.PI) / collabMembers.length
  return { ...m, x: 50 + 39 * Math.sin(angle), y: 50 - 39 * Math.cos(angle) }
})
const edges = pairs.map((p) => ({
  ...p,
  a: nodes.find((n) => n.id === p.ids[0])!,
  b: nodes.find((n) => n.id === p.ids[1])!,
  internal: units.some((u) => p.ids.every((id) => u.unit.includes(id))),
}))
function winners<T>(items: T[], score: (v: T) => number, label: (v: T) => string, suffix: string) {
  const high = Math.max(...items.map(score))
  return {
    names: items
      .filter((x) => score(x) === high)
      .map(label)
      .join(' · '),
    value:
      suffix === '초'
        ? Math.floor(high / 3600) + '시간 ' + Math.floor((high % 3600) / 60) + '분'
        : number(high) + suffix,
  }
}
const dates = new Map<string, number>()
for (const w of events) dates.set(w.date, (dates.get(w.date) ?? 0) + 1)
const awards = [
  ...['mv', 'cover'].map((k) => ({
    title: k === 'mv' ? '올해의 MV' : '올해의 커버',
    ...winners(
      kind(k),
      (v) => v.views,
      (v) => v.title,
      '회 조회',
    ),
  })),
  {
    title: '올해의 듀오',
    ...winners(
      pairs,
      (p) => p.works.length,
      (p) => p.ids.map(name).join(' × '),
      '작품',
    ),
  },
  {
    title: '최다 발매곡',
    ...winners(
      solo,
      (m) => m.originals,
      (m) => m.name,
      '곡',
    ),
  },
  {
    title: '최다 누적 방송 시간',
    ...winners(
      recap.channels.filter((c) => solo.some((m) => m.id === c.id)),
      (c) => c.streamSeconds,
      (c) => name(c.id),
      '초',
    ),
  },
  {
    title: '우타와꾸 최다 가창',
    ...winners(
      utawaku.singers,
      (s) => s.performances,
      (s) => name(s.id),
      '회',
    ),
  },
  {
    title: '가장 바빴던 하루',
    ...winners(
      [...dates],
      (d) => d[1],
      (d) => day(d[0]),
      '건',
    ),
  },
  {
    title: '가장 많은 협업 상대',
    ...winners(
      solo,
      (m) => pairs.filter((p) => p.ids.includes(m.id)).length,
      (m) => m.name,
      '명',
    ),
  },
]
const stories = {
  timeline: [
    '열두 달의',
    '하이라이트',
    '월별 대표 공연이나 작품을 골랐어요. 각 달을 열어 발매와 영상, 공연을 날짜순으로 만나 보세요.',
  ],
  voices: [
    '같은 노래,',
    '다른 목소리',
    '같은 곡을 부른 서로 다른 멤버의 솔로 무대예요. 이름을 누르면 그 소절부터 재생돼요.',
  ],
  units: ['함께 만든', unit.value.name, '유닛 이름으로 크레딧된 발매작과 영상만 모았어요.'],
  awards: [
    '올해의',
    '神椿 어워즈',
    '영상은 수집 당시 조회수로, 협업은 함께 이름을 올린 작품으로 선정했어요. 가장 바빴던 날은 발매·MV·커버·공연을 합산했어요.',
  ],
  picks: [
    '내가 고른',
    '神椿 2026',
    '기억에 남은 여섯 가지를 골라 한 장의 이미지로 간직하세요. 선택은 이 브라우저에만 저장돼요.',
  ],
  credits: [
    '함께해 줘서',
    '고마워요',
    '올해의 목소리를 다시 만나 보세요. 이름을 누르면 멤버별 기록이 열려요.',
  ],
} as const
const story = computed(() => stories[chapter.value as keyof typeof stories])

function move(next: number) {
  if (next < 0 || next >= ids.length || next === index.value) return
  router.replace({ query: { track: next ? next + 1 : undefined } })
  window.scrollTo({ top: 0, behavior: 'instant' })
  shell.value?.scrollTo(0, 0)
}
function filter(key: string, value: string | number) {
  router.replace({ query: { ...route.query, [key]: value || undefined } })
}
const at = (id: ChapterId) => ids.indexOf(id)
watchPostEffect(() => {
  const el = stage.value
  if (!el) return
  el.classList.remove('is-shown')
  void el.offsetHeight
  el.classList.add('is-shown')
})
useEventListener('keydown', (e) => {
  if (
    profileOpen.value ||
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
    if ((event.target as HTMLElement)?.closest('.recap-scroll')) return
    if (direction === 'left') move(index.value + 1)
    if (direction === 'right') move(index.value - 1)
  },
})
const failedPortraits = ref(new Set<number>())
const mosaic = solo.filter((m) => m.image)
function avatars(artists: number[]): Member[] {
  return individuals(artists.length ? artists : [])
    .map((id) => members.get(id))
    .filter((m): m is Member => !!m)
    .slice(0, 5)
}
</script>

<template>
  <div class="recap kt-recap dark" :class="{ 'recap-intro': !index }" lang="ko">
    <div ref="shell" class="recap-shell">
      <header class="recap-header">
        <RouterLink to="/" class="brand" aria-label="UtaMowa 홈">
          <AudioLines :stroke-width="2.8" />
          UtaMowa
        </RouterLink>
        <div class="flex items-center gap-3">
          <Dialog v-model:open="profileOpen">
            <DialogTrigger as-child>
              <Button variant="outline" size="sm">멤버별 리캡</Button>
            </DialogTrigger>
            <DialogContent class="dark max-h-[85svh] overflow-auto" close-label="닫기">
              <DialogHeader>
                <DialogTitle>{{ person.name }} · 2026</DialogTitle>
                <DialogDescription>유닛 참여작을 포함한 멤버별 기록</DialogDescription>
              </DialogHeader>
              <NativeSelect
                aria-label="멤버 선택"
                :model-value="String(person.id)"
                @update:model-value="person = members.get(Number($event))!"
              >
                <NativeSelectOption v-for="m in solo" :key="m.id" :value="String(m.id)">
                  {{ m.name }}
                </NativeSelectOption>
              </NativeSelect>
              <dl class="grid grid-cols-3 gap-3">
                <div v-for="[label, n] in personal.stats" :key="label">
                  <dt class="text-muted-foreground text-xs">{{ label }}</dt>
                  <dd class="text-xl font-bold">{{ n }}</dd>
                </div>
              </dl>
              <component
                :is="w.href ? 'a' : 'div'"
                v-for="(w, i) in personal.list"
                :key="i"
                :href="w.href"
                target="_blank"
                rel="noopener"
                class="text-sm hover:underline"
              >
                <small class="block text-muted-foreground">{{ day(w.date) }} · {{ w.kind }}</small>
                {{ w.title }}
              </component>
            </DialogContent>
          </Dialog>
          <small class="kt-asof">2026.01.01 – {{ day(recap.asOf) }} (KST) · 로컬 미리보기</small>
        </div>
      </header>
      <section ref="stage" :key="index" class="recap-stage t-stagger" :aria-label="labels[chapter]">
        <div v-if="chapter === 'intro'" class="recap-hero">
          <div class="recap-copy t-stagger-line t-stagger-line--1">
            <div class="recap-kicker">YEAR IN REVIEW</div>
            <h1>
              KAMITSUBAKI
              <br />
              <em>2026 Recap</em>
            </h1>
            <p>
              작품 {{ number(recap.releases.length) }}개, MV {{ number(kind('mv').length) }}편, 커버
              {{ number(kind('cover').length) }}곡, 방송 {{ number(channelTotals.streams) }}회.
              <br />
              神椿의 한 해를 {{ ids.length }}개 장면으로 돌아봐요.
            </p>
            <div class="recap-start">
              <Button size="lg" @click="move(1)">
                <Play fill="currentColor" data-icon="inline-start" />
                시작하기
              </Button>
            </div>
          </div>
          <div class="kt-mosaic t-stagger-line t-stagger-line--2">
            <button
              v-for="m in mosaic"
              :key="m.id"
              :aria-label="m.name + ' 리캡'"
              @click="profile(m)"
            >
              <img
                v-if="!failedPortraits.has(m.id)"
                @error="failedPortraits.add(m.id)"
                :src="m.image!"
                :alt="m.name"
                decoding="async"
              />
              <span v-else class="kt-initial">{{ m.name.slice(0, 1) }}</span>
            </button>
          </div>
        </div>
        <template v-else>
          <div class="recap-lead t-stagger-line t-stagger-line--1">
            <div class="recap-kicker">
              KAMITSUBAKI 2026
              <span>/</span>
              {{ pad(index + 1) }}
            </div>
            <template v-if="story">
              <h1>
                {{ story[0] }}
                <br />
                <em>{{ chapter === 'units' ? unit.name : story[1] }}</em>
              </h1>
              <p>{{ story[2] }}</p>
              <NativeSelect
                v-if="chapter === 'units'"
                aria-label="유닛 선택"
                :model-value="String(unit.id)"
                @update:model-value="filter('artist', String($event))"
              >
                <NativeSelectOption v-for="u in units" :key="u.id" :value="String(u.id)">
                  {{ u.name }}
                </NativeSelectOption>
              </NativeSelect>
              <small v-if="chapter === 'voices'">
                곡 ID가 연결된 {{ voices.length }}곡과 확인한 커버 영상 · 멤버당 최근 가창 1회
              </small>
              <Button v-if="chapter === 'credits'" @click="move(at('picks'))">
                내 결산 카드로 돌아가기
              </Button>
            </template>
            <template v-else-if="chapter === 'summary'">
              <h1>
                올해 神椿이 올린 영상
                <br />
                <em>{{ number(channelTotals.uploads) }}개</em>
              </h1>
              <p>
                그중 방송이 {{ number(channelTotals.streams) }}회(약
                {{ number(hours(channelTotals.seconds)) }}시간), 쇼츠가
                {{ number(channelTotals.shorts) }}개예요.
              </p>
            </template>
            <template v-else-if="chapter === 'releases'">
              <h1>
                새로 나온
                <br />
                <em>{{ number(releases.length) }}개의 작품</em>
              </h1>
              <NativeSelect
                aria-label="아티스트 선택"
                :model-value="String(selected?.id || '')"
                @update:model-value="filter('artist', String($event))"
              >
                <NativeSelectOption value="">神椿 전체</NativeSelectOption>
                <NativeSelectOption v-for="m in recap.members" :key="m.id" :value="String(m.id)">
                  {{ m.name }}
                </NativeSelectOption>
              </NativeSelect>
              <div class="recap-partners kt-chips">
                <h2>아티스트별 발매곡</h2>
                <ol>
                  <li v-for="m in originalRanking.slice(0, 8)" :key="m.id">
                    <button
                      type="button"
                      :aria-pressed="selected?.id === m.id"
                      @click="filter('artist', selected?.id === m.id ? '' : m.id)"
                    >
                      {{ m.name }}
                      <b>{{ m.originals }}</b>
                    </button>
                  </li>
                </ol>
              </div>
              <small>유닛 명의 곡은 멤버에게도 포함해요. 앨범 수록곡은 곡마다 셉니다.</small>
            </template>
            <template v-else-if="isVideo">
              <h1>
                {{ byViews ? '조회수로 본' : '달마다 공개된' }}
                <br />
                <em>{{ chapter === 'mv' ? 'MV' : '커버' }}</em>
              </h1>
              <div class="recap-sort" role="group" aria-label="정렬">
                <Button
                  :variant="byViews ? 'outline' : 'default'"
                  :aria-pressed="!byViews"
                  @click="filter('sort', '')"
                >
                  <CalendarDays data-icon="inline-start" />
                  월별
                </Button>
                <Button
                  :variant="byViews ? 'default' : 'outline'"
                  :aria-pressed="byViews"
                  @click="filter('sort', 'views')"
                >
                  <TrendingUp data-icon="inline-start" />
                  조회수순
                </Button>
              </div>
              <div class="recap-video-filters">
                <NativeSelect
                  aria-label="아티스트 선택"
                  :model-value="String(selected?.id || '')"
                  @update:model-value="filter('artist', String($event))"
                >
                  <NativeSelectOption value="">神椿 전체</NativeSelectOption>
                  <NativeSelectOption v-for="m in videoArtists" :key="m.id" :value="String(m.id)">
                    {{ m.name }}
                  </NativeSelectOption>
                </NativeSelect>
                <NativeSelect
                  aria-label="월 선택"
                  :model-value="String(videoMonth || '')"
                  @update:model-value="filter('month', String($event))"
                >
                  <NativeSelectOption value="">전체 월</NativeSelectOption>
                  <NativeSelectOption v-for="m in 12" :key="m" :value="String(13 - m)">
                    {{ 13 - m }}월 · {{ monthCounts[13 - m] }}편
                  </NativeSelectOption>
                </NativeSelect>
              </div>
              <p>
                {{ videoMonth ? videoMonth + '월에' : '올해' }} {{ number(shown.length) }}편이
                공개됐어요.
              </p>
              <small v-if="chapter === 'cover'">
                90초 이하 쇼츠는 빼고 셌어요(쇼츠 {{ number(channelTotals.shorts) }}개는 채널 활동에
                포함).
              </small>
              <small v-else>라이브 MV와 공식 오디오 영상도 포함해요.</small>
            </template>
            <template v-else-if="chapter === 'channel'">
              <h1>
                가장 바빴던 달은
                <br />
                <em>{{ uploadPeakMonth }}월 · {{ number(uploadPeak) }}개</em>
              </h1>
              <div class="recap-bars kt-bars" role="img" aria-label="월별 업로드 수">
                <span v-for="(count, i) in monthlyUploads" :key="i">
                  <i :style="{ height: (count / uploadPeak) * 82 + '%' }"></i>
                  {{ i + 1 }}
                </span>
              </div>
              <div class="recap-sort" role="group" aria-label="정렬">
                <Button
                  v-for="[key, label] in [
                    ['uploads', '업로드'],
                    ['streams', '방송'],
                    ['hours', '방송 시간'],
                    ['shorts', '쇼츠'],
                  ]"
                  :key="key"
                  :variant="channelSort === key ? 'default' : 'outline'"
                  :aria-pressed="channelSort === key"
                  @click="filter('sort', key === 'uploads' ? '' : key!)"
                >
                  {{ label }}
                </Button>
              </div>
              <small>각 아티스트의 공식·서브 채널 공개 업로드를 합쳤어요.</small>
            </template>
            <template v-else-if="chapter === 'collabs'">
              <h1>
                함께 부른
                <br />
                <em>{{ number(collabWorks.length) }}개의 작품</em>
              </h1>
              <NativeSelect
                aria-label="아티스트 선택"
                :model-value="String(selected?.id || '')"
                @update:model-value="
                  router.replace({
                    query: { ...route.query, artist: String($event) || undefined, pair: undefined },
                  })
                "
              >
                <NativeSelectOption value="">神椿 전체</NativeSelectOption>
                <NativeSelectOption v-for="m in collabMembers" :key="m.id" :value="String(m.id)">
                  {{ m.name }}
                </NativeSelectOption>
              </NativeSelect>
              <p>神椿 멤버 두 명 이상이 크레딧된 커버·MV·발매작이에요.</p>
              <small>
                유닛 명의만 있는 곡은 제외하고, 커버는 제목의 "covered by" 뒤 이름으로 찾았어요.
              </small>
            </template>
            <template v-else-if="chapter === 'concerts'">
              <h1>
                무대에서 만난
                <br />
                <em>{{ number(recap.concerts.length) }}번의 순간</em>
              </h1>
              <p>공식 공지에서 모은 공연·이벤트 일정이에요. 취소된 일정은 뺐어요.</p>
              <small>같은 공연도 날짜별로 따로 셉니다.</small>
            </template>
            <template v-else>
              <h1>
                노래 방송에서 부른
                <br />
                <em>{{ number(utawaku.performances) }}곡</em>
              </h1>
              <p>
                세트리스트가 정리된 방송 {{ number(utawaku.archives) }}회에서
                {{ number(utawaku.songs) }}곡이 나왔어요.
              </p>
              <small>세트리스트가 등록된 방송만 집계해요.</small>
              <Button variant="outline" @click="move(at('mv'))">
                <ArrowRight data-icon="inline-start" />
                MV 다시 보기
              </Button>
            </template>
          </div>

          <div class="recap-side t-stagger-line t-stagger-line--2">
            <KtPicks v-if="chapter === 'picks'" :collabs="collabWorks" />
            <div
              v-else-if="story"
              class="recap-scroll recap-ranking kt-story"
              tabindex="0"
              :aria-label="labels[chapter]"
            >
              <template v-if="chapter === 'timeline'">
                <details v-for="m in calendar" :key="m.month">
                  <summary class="flex items-center gap-3 cursor-pointer">
                    <b>{{ pad(m.month) }}월</b>
                    <img v-if="m.image" class="kt-jacket" :src="m.image" alt="" loading="lazy" />
                    <div class="min-w-0 flex-1">
                      <small>업로드 {{ m.uploads }}개 · 주요 기록 {{ m.rows.length }}건</small>
                      <strong class="line-clamp-2">{{ m.highlight?.title }}</strong>
                    </div>
                    <span>＋</span>
                  </summary>
                  <component
                    v-for="(w, i) in m.rows"
                    :key="i"
                    :is="'href' in w && w.href ? 'a' : 'div'"
                    :href="'href' in w ? w.href : undefined"
                    target="_blank"
                    rel="noopener"
                  >
                    <small>{{ day(w.date) }} · {{ w.kind }} · {{ names(w.artists) }}</small>
                    {{ w.title }}
                  </component>
                </details>
              </template>
              <template v-else-if="chapter === 'voices'">
                <article v-for="s in voices" :key="s.songId">
                  <strong>{{ s.title }}</strong>
                  <div class="flex flex-wrap gap-3 mt-3">
                    <a
                      v-for="t in s.takes"
                      :key="t.video + t.seconds"
                      class="kt-listen"
                      :href="watchUrl(t)"
                      target="_blank"
                      rel="noopener"
                    >
                      <Play class="size-4" />
                      {{ name(t.singer) }}
                      <small>{{ t.date.slice(5) }} 라이브</small>
                    </a>
                    <a
                      v-for="v in s.covers"
                      :key="v.video"
                      class="kt-listen"
                      :href="watchUrl(v)"
                      target="_blank"
                      rel="noopener"
                    >
                      <Play class="size-4" />
                      {{ names(v.artists) }}
                      <small>{{ v.date.slice(5) }} 커버</small>
                    </a>
                  </div>
                </article>
                <article>
                  <b>멤버의 곡을 다시 부르다</b>
                  <a
                    v-for="v in tributes"
                    :key="v.video"
                    :href="watchUrl(v)"
                    target="_blank"
                    rel="noopener"
                  >
                    {{ v.title }}
                  </a>
                </article>
              </template>
              <template v-else-if="chapter === 'units'">
                <article>
                  <b>{{ unitWorks.length }}작품</b>
                  <div class="flex flex-wrap gap-2 mt-2">
                    <Button
                      v-for="m in solo.filter((x) => unit.unit.includes(x.id))"
                      :key="m.id"
                      variant="outline"
                      size="sm"
                      @click="profile(m)"
                    >
                      {{ m.name }}
                    </Button>
                  </div>
                </article>
                <component
                  v-for="(w, i) in unitWorks"
                  :is="w.href ? 'a' : 'div'"
                  :key="i"
                  :href="w.href"
                  target="_blank"
                  rel="noopener"
                  class="flex items-center gap-3"
                >
                  <img
                    v-if="w.video"
                    :src="'https://i.ytimg.com/vi/' + w.video + '/mqdefault.jpg'"
                    alt=""
                    loading="lazy"
                    class="w-1/4 rounded-lg"
                  />
                  <div>
                    <small>{{ day(w.date) }} · {{ w.kind }}</small>
                    {{ w.title }}
                  </div>
                </component>
              </template>
              <template v-else-if="chapter === 'awards'">
                <article v-for="(a, i) in awards" :key="a.title">
                  <b>{{ pad(i + 1) }} / {{ a.title }}</b>
                  <strong class="block mt-2">{{ a.names }}</strong>
                  <small>{{ a.value }}</small>
                </article>
              </template>
              <template v-else-if="chapter === 'credits'">
                <div class="grid grid-cols-3 sm:grid-cols-4 gap-4">
                  <button v-for="m in solo" :key="m.id" @click="profile(m)">
                    <img
                      v-if="m.image && !failedPortraits.has(m.id)"
                      @error="failedPortraits.add(m.id)"
                      class="kt-avatar mx-auto mb-2"
                      :src="m.image"
                      alt=""
                    />
                    {{ m.name }}
                  </button>
                </div>
                <article>
                  <b>KAMITSUBAKI STUDIO</b>
                  <p>{{ units.map((u) => u.name).join(' · ') }}</p>
                  <small>
                    음악과 영상 · Spotify / YouTube
                    <br />
                    공연과 세트리스트 · UtaMowa
                    <br />
                    {{ day(recap.asOf) }} KST 기준
                  </small>
                </article>
              </template>
            </div>
            <dl v-else-if="chapter === 'summary'">
              <div v-for="[label, value, unit] in metrics" :key="label" class="recap-row">
                <dt>{{ label }}</dt>
                <dd>
                  {{ number(value) }}
                  <small>{{ unit }}</small>
                </dd>
              </div>
            </dl>

            <div
              v-else-if="chapter === 'releases'"
              class="recap-scroll recap-ranking"
              tabindex="0"
              aria-label="발매 목록"
            >
              <ol>
                <li v-for="(r, i) in releases" :key="r.title + r.date + i">
                  <h2
                    v-if="releases[i - 1]?.date.slice(5, 7) !== r.date.slice(5, 7)"
                    class="recap-video-month"
                  >
                    {{ monthOf(r.date) }}월
                  </h2>
                  <component
                    :is="r.url ? 'a' : 'div'"
                    class="recap-row"
                    :href="r.url ?? undefined"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <time class="recap-video-date" :datetime="r.date">
                      {{ monthOf(r.date) }}.{{ r.date.slice(8) }}
                    </time>
                    <img
                      v-if="r.image && !missing.has(r.image)"
                      class="kt-jacket"
                      :src="r.image"
                      alt=""
                      loading="lazy"
                      @error="missing.add(r.image)"
                    />
                    <div class="min-w-0 flex-1">
                      <strong>{{ r.title }}</strong>
                      <small>
                        {{ names(r.artists) }} · {{ r.type === 'album' ? '앨범' : '싱글' }}
                        {{ r.tracks > 1 ? '· ' + r.tracks + '곡' : '' }}
                      </small>
                    </div>
                    <ArrowUpRight v-if="r.url" />
                  </component>
                </li>
              </ol>
              <div class="recap-list-end">
                {{ releases.length ? `${releases.length}개 작품` : '올해 발매 기록이 없어요.' }}
              </div>
            </div>

            <div
              v-else-if="isVideo"
              ref="list"
              class="recap-scroll recap-ranking"
              tabindex="0"
              :aria-label="labels[chapter] + ' 목록'"
              @scroll.passive="onScroll"
            >
              <ol>
                <li v-for="(v, i) in shown.slice(0, limit)" :key="v.video">
                  <h2
                    v-if="!byViews && monthOf(shown[i - 1]?.date ?? '0000-00') !== monthOf(v.date)"
                    class="recap-video-month"
                  >
                    {{ monthOf(v.date) }}월
                    <span>{{ monthCounts[monthOf(v.date)] }}편</span>
                  </h2>
                  <a
                    class="recap-row"
                    :href="watchUrl(v)"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <time v-if="!byViews" class="recap-video-date" :datetime="v.date">
                      {{ monthOf(v.date) }}.{{ v.date.slice(8) }}
                    </time>
                    <b v-else>{{ pad(i + 1) }}</b>
                    <ArchiveThumbnail :video-id="v.video" />
                    <div class="min-w-0 flex-1">
                      <strong>{{ v.title }}</strong>
                      <small>
                        {{ names(v.artists) }}
                        <template v-if="byViews">· {{ day(v.date) }}</template>
                      </small>
                    </div>
                    <span class="recap-video-views" :title="day(v.captured) + ' 기준'">
                      {{ number(v.views) }}회
                    </span>
                    <ArrowUpRight />
                  </a>
                </li>
              </ol>
              <div class="recap-list-end">
                <Button v-if="limit < shown.length" variant="ghost" @click="limit += pageSize">
                  더 보기 · {{ number(limit) }} / {{ number(shown.length) }}
                </Button>
                <span v-else-if="shown.length">{{ number(shown.length) }}편 모두 봤어요</span>
                <span v-else>이 조건의 영상이 없어요.</span>
              </div>
            </div>

            <div
              v-else-if="chapter === 'channel'"
              class="recap-scroll recap-ranking"
              tabindex="0"
              aria-label="아티스트별 채널 활동"
            >
              <ol>
                <li v-for="(c, i) in channelRows" :key="c.id">
                  <div class="recap-row">
                    <b>{{ pad(i + 1) }}</b>
                    <img
                      v-if="members.get(c.id)?.image"
                      class="kt-avatar"
                      :src="members.get(c.id)!.image!"
                      alt=""
                      loading="lazy"
                    />
                    <div class="min-w-0 flex-1">
                      <strong>{{ name(c.id) }}</strong>
                      <small>
                        방송 {{ c.streams }}회 · 영상 {{ c.videos }}개 · 쇼츠 {{ c.shorts }}개
                      </small>
                    </div>
                    <div class="recap-live-counts">
                      <span>
                        {{
                          channelSort === 'hours'
                            ? hours(c.streamSeconds) + '시간'
                            : channelSort === 'streams'
                              ? c.streams + '회'
                              : channelSort === 'shorts'
                                ? c.shorts + '개'
                                : c.uploads + '개'
                        }}
                      </span>
                      <span v-if="channelSort !== 'hours'">
                        방송 {{ hours(c.streamSeconds) }}시간
                      </span>
                      <span v-else>{{ c.streams }}회</span>
                    </div>
                  </div>
                </li>
              </ol>
            </div>

            <div
              v-else-if="chapter === 'collabs'"
              class="recap-scroll recap-ranking kt-collabs"
              tabindex="0"
              aria-label="콜라보 목록"
            >
              <div class="kt-network">
                <svg viewBox="0 0 100 100" aria-hidden="true">
                  <line
                    v-for="e in edges"
                    :key="e.ids.join()"
                    :x1="e.a.x"
                    :y1="e.a.y"
                    :x2="e.b.x"
                    :y2="e.b.y"
                    :stroke="e.internal ? 'var(--primary)' : 'var(--muted-foreground)'"
                    :stroke-dasharray="e.internal ? undefined : '1 1'"
                    :stroke-width="Math.min(2, 0.22 + e.works.length * 0.14)"
                    :opacity="
                      pair
                        ? pair.ids === e.ids
                          ? 1
                          : 0.08
                        : !selected || e.ids.includes(selected.id)
                          ? 0.8
                          : 0.08
                    "
                  />
                </svg>
                <button
                  v-for="n in nodes"
                  :key="n.id"
                  :style="{ left: n.x + '%', top: n.y + '%' }"
                  :aria-pressed="selected?.id === n.id"
                  @click="
                    router.replace({
                      query: { track: index + 1, artist: selected?.id === n.id ? undefined : n.id },
                    })
                  "
                >
                  <img
                    v-if="n.image && !failedPortraits.has(n.id)"
                    @error="failedPortraits.add(n.id)"
                    class="kt-avatar mx-auto"
                    :src="n.image"
                    alt=""
                  />
                  <span v-else class="kt-initial kt-avatar mx-auto">{{ n.name.slice(0, 1) }}</span>
                  {{ n.name }}
                </button>
              </div>
              <small>
                멤버를 눌러 협업을 모아 보세요. 실선은 같은 유닛, 점선은 그 외 조합이며 굵을수록
                함께한 작품이 많아요.
              </small>
              <section class="recap-partners">
                <h2>{{ selected ? selected.name + '와 많이 함께한 멤버' : '자주 함께한 조합' }}</h2>
                <ol>
                  <li v-for="p in visiblePairs" :key="p.ids.join()">
                    <button
                      type="button"
                      :aria-pressed="pair === p"
                      @click="filter('pair', pair === p ? '' : p.ids.join('-'))"
                    >
                      {{ name(p.ids[0]) }} × {{ name(p.ids[1]) }}
                      <b>{{ p.works.length }}</b>
                    </button>
                  </li>
                </ol>
              </section>
              <ol>
                <li v-for="(w, i) in collabList" :key="w.title + w.date + i">
                  <component
                    :is="w.href ? 'a' : 'div'"
                    class="recap-row"
                    :href="w.href"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <time class="recap-video-date" :datetime="w.date">
                      {{ monthOf(w.date) }}.{{ w.date.slice(8) }}
                    </time>
                    <div class="min-w-0 flex-1">
                      <strong>{{ w.title }}</strong>
                      <small>
                        {{ { cover: '커버', mv: 'MV', album: '앨범', single: '싱글' }[w.kind] }} ·
                        {{ names(individuals(w.artists)) }}
                      </small>
                    </div>
                    <span class="recap-live-singers" aria-hidden="true">
                      <img
                        v-for="(m, j) in avatars(w.artists)"
                        :key="m.id"
                        :src="m.image ?? ''"
                        :style="{ zIndex: 5 - j }"
                        alt=""
                        loading="lazy"
                      />
                    </span>
                    <ArrowUpRight v-if="w.href" />
                  </component>
                </li>
              </ol>
            </div>

            <div
              v-else-if="chapter === 'concerts'"
              class="recap-scroll recap-ranking"
              tabindex="0"
              aria-label="공연 목록"
            >
              <ol>
                <li v-for="(c, i) in recap.concerts" :key="c.title + c.date + i">
                  <h2
                    v-if="recap.concerts[i - 1]?.date.slice(5, 7) !== c.date.slice(5, 7)"
                    class="recap-video-month"
                  >
                    {{ monthOf(c.date) }}월
                  </h2>
                  <div class="recap-row">
                    <time class="recap-video-date" :datetime="c.date">
                      {{ monthOf(c.date) }}.{{ c.date.slice(8) }}
                    </time>
                    <div class="min-w-0 flex-1">
                      <strong>{{ c.title }}</strong>
                      <small>
                        {{ names(c.artists) }}
                        <template v-if="c.venue || c.city">
                          · {{ [c.venue, c.city].filter(Boolean).join(', ') }}
                        </template>
                      </small>
                    </div>
                    <span class="recap-live-singers" aria-hidden="true">
                      <img
                        v-for="(m, j) in avatars(c.artists)"
                        :key="m.id"
                        :src="m.image ?? ''"
                        :style="{ zIndex: 5 - j }"
                        alt=""
                        loading="lazy"
                      />
                    </span>
                    <span v-if="c.date > asOfDay" class="kt-format">예정</span>
                  </div>
                </li>
              </ol>
            </div>

            <div v-else class="recap-scroll recap-ranking" tabindex="0" aria-label="우타와꾸 기록">
              <section class="recap-partners">
                <h2>멤버별 가창 수</h2>
                <ol>
                  <li v-for="s in utawaku.singers" :key="s.id">
                    <button type="button" disabled>
                      {{ name(s.id) }}
                      <b>{{ s.performances }}</b>
                      <small>{{ s.archives }}회</small>
                    </button>
                  </li>
                </ol>
              </section>
              <ol>
                <li v-for="(row, i) in utawaku.top" :key="row.songId">
                  <a
                    class="recap-row"
                    :href="watchUrl(row)"
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <b>{{ pad(i + 1) }}</b>
                    <div class="min-w-0 flex-1">
                      <strong>{{ row.title }}</strong>
                      <small>{{ row.artist }} · {{ day(row.date) }}</small>
                    </div>
                    <span>{{ row.count }}회</span>
                    <ArrowUpRight />
                  </a>
                </li>
              </ol>
            </div>
          </div>
        </template>
      </section>
      <nav class="recap-nav" aria-label="챕터">
        <div class="recap-progress" aria-live="polite">
          <b>{{ pad(index + 1) }}</b>
          / {{ pad(ids.length) }}
          <span class="sr-only">{{ labels[chapter] }}</span>
        </div>
        <NativeSelect
          class="recap-jump"
          aria-label="챕터 선택"
          :model-value="String(index)"
          @update:model-value="move(Number($event))"
        >
          <NativeSelectOption v-for="(id, i) in ids" :key="id" :value="String(i)">
            {{ labels[id] }}
          </NativeSelectOption>
        </NativeSelect>
        <div class="recap-tracks">
          <button
            v-for="(id, i) in ids"
            :key="id"
            :aria-current="index === i ? 'step' : undefined"
            :aria-label="labels[id]"
            @click="move(i)"
          >
            <span>{{ labels[id] }}</span>
          </button>
        </div>
        <div class="flex gap-2">
          <Button
            size="icon-lg"
            variant="outline"
            aria-label="이전"
            :disabled="index === 0"
            @click="move(index - 1)"
          >
            <ArrowLeft />
          </Button>
          <Button
            size="icon-lg"
            variant="outline"
            :aria-label="index === ids.length - 1 ? '처음으로' : '다음'"
            @click="move((index + 1) % ids.length)"
          >
            <RotateCcw v-if="index === ids.length - 1" />
            <ArrowRight v-else />
          </Button>
        </div>
      </nav>
    </div>
  </div>
</template>

<style>
/* Unscoped: these rules extend the shared recap classes and ship only with this dev-only page. */
.recap.kt-recap {
  --background: #120a10;
  --muted-foreground: #cdb5bf;
  --primary: #ff9fb0;
  --primary-foreground: #2a0d16;
  --ring: #ffb3c1;
  --border: #f4bacb3b;
  --input: #e0a9b83d;
  --recap-glow: linear-gradient(105deg, #ff8aa0 2%, #ffb38a 54%, #ffe1b0);
  background:
    radial-gradient(ellipse 55% 70% at 78% 42%, #3d1626, transparent),
    radial-gradient(ellipse 70% 80% at 0 18%, #24101c, transparent), var(--background);
}
.recap.kt-recap.recap-intro {
  background:
    radial-gradient(ellipse 28% 40% at 72% 46%, #b2324f, transparent),
    radial-gradient(ellipse 45% 50% at 83% 38%, #5a1d33, transparent),
    radial-gradient(ellipse 50% 34% at 0 78%, #2a1020, transparent),
    linear-gradient(120deg, #120a10, #1d0d18 65%, #120a10);
}
.recap.kt-recap .recap-shell {
  width: min(90%, 1420px);
  margin-inline: auto;
  height: auto;
  min-height: 100svh;
  overflow: visible;
  padding-inline: 0;
}
.recap.kt-recap .recap-header small {
  color: var(--muted-foreground);
  font-size: 12px;
}
.kt-mosaic {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: clamp(6px, 0.8vw, 14px);
  width: min(100%, 62svh);
  justify-self: center;
  rotate: -6deg;
}
.kt-initial {
  display: grid;
  place-items: center;
  aspect-ratio: 1;
  background: var(--primary);
  color: var(--primary-foreground);
  border-radius: 50%;
  font-weight: 700;
}
.kt-mosaic img {
  aspect-ratio: 1;
  width: 100%;
  border-radius: 50%;
  object-fit: cover;
  border: 2px solid color-mix(in srgb, var(--primary) 45%, transparent);
  box-shadow: 0 6px 24px rgb(0 0 0 / 35%);
}
.kt-mosaic button:nth-child(odd) {
  translate: 0 18%;
}
.kt-jacket {
  width: 56px;
  aspect-ratio: 1;
  flex-shrink: 0;
  border-radius: var(--radius);
  object-fit: cover;
  background: var(--muted);
}
.kt-avatar {
  width: 40px;
  height: 40px;
  flex-shrink: 0;
  border-radius: 50%;
  object-fit: cover;
}
.kt-chips {
  padding: 0;
  border: 0;
  margin-top: 8px;
}
.kt-recap .recap-partners li {
  border: 0;
}
.kt-collabs .recap-partners {
  padding-inline: 0;
}
.recap-partners button:disabled {
  cursor: default;
  opacity: 1;
}
.kt-bars {
  height: clamp(110px, 18vh, 200px);
  margin-bottom: 20px;
}
.kt-bars span {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  font-size: 12px;
  color: var(--muted-foreground);
}
.kt-bars i {
  display: block;
  width: 58%;
  border-radius: 10px;
  background: var(--recap-glow);
  opacity: 0.8;
}
.kt-format {
  color: var(--primary);
}
@media (max-width: 760px) {
  .recap.kt-recap .recap-header small {
    display: none;
  }
  .kt-mosaic {
    order: -1;
    width: min(80%, 30svh);
  }
  .kt-jacket {
    width: 44px;
  }
  .kt-avatar {
    width: 30px;
    height: 30px;
  }
  .kt-bars {
    height: 100px;
  }
}

.kt-story {
  overflow-wrap: anywhere;
}
.kt-story > * {
  padding-block: 18px;
}
.kt-story > * + * {
  border-top: 1px solid var(--border);
}
.kt-story b,
.kt-story a:hover,
.kt-network button[aria-pressed='true'],
.kt-story button:hover {
  color: var(--primary);
}
.kt-story strong {
  font-size: clamp(16px, 1.3vw, 22px);
}
.kt-story summary b {
  white-space: nowrap;
}
.kt-story details > :not(summary),
.kt-story article > a {
  display: block;
  margin-top: 14px;
}
.kt-listen {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
  border: 1px solid var(--border);
  padding: 8px 12px;
  border-radius: var(--radius);
}
.kt-story .kt-listen small {
  margin: 0;
}
.kt-network {
  position: relative;
  aspect-ratio: 1;
  width: min(100%, 420px);
  margin: auto;
}
.kt-network button {
  position: absolute;
  translate: -50% -50%;
  font-size: 12px;
  white-space: nowrap;
  text-shadow: 0 1px 3px var(--background);
}
.kt-network img {
  background: var(--background);
  border: 2px solid var(--border);
}
.kt-network button[aria-pressed='true'] img,
.kt-mosaic button:hover img {
  border-color: var(--primary);
}
.kt-recap button {
  cursor: pointer;
}
.kt-recap .recap-tracks {
  gap: 6px;
}
.kt-recap .recap-tracks button {
  font-size: 12px;
}
.kt-recap .recap-lead {
  min-width: 0;
  overflow-wrap: anywhere;
}
</style>
