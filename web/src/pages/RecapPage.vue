<script setup lang="ts">
import { computed, ref, watch, watchPostEffect } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { useEventListener, useFetch, useSwipe } from '@vueuse/core'
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  AudioLines,
  CalendarDays,
  Check,
  ChevronRight,
  Info,
  Link2,
  Play,
  RotateCcw,
  TrendingUp,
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

const route = useRoute()
const router = useRouter()
// Chapter order lives here only: templates compare ids, never positions.
const chapterList = [
  ['intro', '인트로'],
  ['summary', '한 해의 기록'],
  ['stats', '방송 통계'],
  ['collabs', '콜라보'],
  ['live', '라이브 차트'],
  ['original', '오리지널'],
  ['cover', '커버'],
  ['monthly', '월별 기록'],
  ['releases', '신곡'],
  ['debuts', '데뷔'],
  ['shows', '공연'],
] as const
type ChapterId = (typeof chapterList)[number][0]
const ids = chapterList.map(([id]) => id)
const chapters = chapterList.map(([, label]) => label)
const at = (id: ChapterId) => ids.indexOf(id)
const pad = (n: number) => String(n).padStart(2, '0')
const index = computed(() => {
  const n = Number(route.query.track)
  return Number.isInteger(n) && n >= 1 && n <= chapters.length ? n - 1 : 0
})
const chapter = computed(() => ids[index.value])
const catalogKind = computed(() => {
  const id = chapter.value
  return id === 'stats' || id === 'collabs' || id === 'releases' || id === 'debuts' || id === 'shows'
    ? id
    : undefined
})
const info = ref(false)
const copyLabel = ref('링크 복사')
const stage = ref<HTMLElement>()
const number = (value: number) => value.toLocaleString('ko-KR')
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
const chart = computed(() =>
  chapter.value === 'live' ? (liveCharts.value?.[singer.value?.id ?? 0] ?? stats.value.top) : published.value,
)
const pageSize = 20
const limit = ref(pageSize)
const list = ref<HTMLElement>()
watch([index, () => route.query.artist, videoMonth, byViews], () => {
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
const month = computed(() =>
  recap.months[Number(route.query.month) - 1] ? Number(route.query.month) - 1 : peakIndex,
)
const monthly = computed(() => recap.months[month.value])
const metrics = [
  [recap.singers.length, '명', '라이브 가창자'],
  [live.archives, '건', '세트리스트가 있는 방송'],
  [live.songs, '곡', '서로 다른 노래'],
  [recap.original.total, '편', '오리지널 영상'],
  [recap.cover.total, '편', '커버 영상'],
]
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
      target: '_blank',
      rel: 'noopener noreferrer',
      title: row.title + ' · YouTube에서 열기',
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
    title: row.title + ' · 우타모와에서 올해 가창 기록 보기',
  }
}
function move(next: number) {
  if (next < 0 || next >= chapters.length || next === index.value) return
  const keepFilters = isVideo(index.value) && isVideo(next)
  router.replace({ query: next ? { ...(keepFilters ? route.query : {}), track: next + 1 } : {} })
  window.scrollTo({ top: 0, behavior: 'instant' })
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
    await navigator.clipboard.writeText(location.href)
    copyLabel.value = '복사 완료'
  } catch {
    copyLabel.value = '주소창에서 복사해 주세요'
  }
  window.setTimeout(() => {
    copyLabel.value = '링크 복사'
  }, 2200)
}
</script>
<template>
  <div class="recap dark" :class="{ 'recap-intro': !index }">
    <RecapArtwork :cover="false" />
    <div class="recap-shell">
      <header class="recap-header">
        <RouterLink to="/" class="brand" aria-label="UtaMowa 홈">
          <AudioLines :stroke-width="2.8" />
          UtaMowa
        </RouterLink>
        <div class="flex items-center gap-2">
          <Dialog v-model:open="info">
            <DialogTrigger as-child>
              <Button variant="ghost" aria-label="집계 기준">
                <Info data-icon="inline-start" />
                <span class="hidden sm:inline">집계 기준</span>
              </Button>
            </DialogTrigger>
            <DialogContent class="max-h-[85svh] overflow-y-auto">
              <DialogHeader>
                <DialogTitle>RK Music 2026 집계 기준</DialogTitle>
                <DialogDescription>
                  2026.01.01 – {{ day(recap.asOf) }} {{ recap.asOf.slice(11, 16) }} (KST)
                </DialogDescription>
              </DialogHeader>
              <div class="grid gap-4 leading-relaxed">
                <p>
                  우타모와에 저장된 RK Music 기록으로 만든 비공식 연말 결산입니다. 아직 수집되지
                  않은 활동은 빠질 수 있습니다.
                </p>
                <p>
                  <b>라이브</b>
                  · 세트리스트의 가창자 기준이며, 가창자 정보가 없으면 방송 대표 아티스트를
                  사용합니다. 합창은 전체에서 한 번, 참여자별로 각각 한 번 셉니다.
                </p>
                <p>
                  <b>곡 순위</b>
                  · 곡 ID가 확인된 노래를 가창 횟수 순으로 정렬합니다. 동률이면 ID가 작은 곡부터
                  표시합니다. 곡을 누르면 우타모와 검색에서 같은 곡의 올해 RK Music 가창 기록(가창자를
                  고른 경우 그 가창자만)을 보여줘요. 목록의 영상과 썸네일은 시작 시점이 있는 최신 가창
                  기준이에요.
                </p>
                <p>
                  <b>오리지널과 커버</b>
                  · YouTube 공개일을 한국 시간으로 환산해 월별로 묶어요. 같은 날에는 제목순으로 표시해요.
                  조회수순을 고르면 누적 조회수가 많은 영상부터 보여요.
                  조회수는 각 영상의 집계일 기준 누적 수치예요. 발매가 작년이어도
                  올해 공개한 MV는 포함하고, 자동 생성 음원은 제외해요. 합창은 전체에서 한 번,
                  참여자별로 각각 한 번 셉니다. 유닛 오리지널은 멤버별 순위에도 포함해요.
                </p>
                <p>
                  <b>신곡</b>
                  · 기존 음반에서 처음 확인한 발매일 기준으로 과거 작품의 재수록과 리믹스를
                  제외했어요. 날짜가 다르면 소속사 공지를 우선하고, MV만 확인된 경우 따로
                  표시합니다.
                </p>
                <p>
                  <b>공연</b>
                  · 공식 사이트·예매처·X에서 출연을 확인한, 공연장에서 열린 주요 무대입니다. 중계를
                  함께 한 공연은 포함하고 YouTube 3D 라이브 등 온라인 전용 공연은 제외해요. 이미지는
                  예매처나 공식 공지의 키비주얼이며, X로만 공지된 공연은 이미지가 없어요. 12월 남은
                  일정은 예정으로 표시합니다.
                </p>
                <p>
                  <b>콜라보</b>
                  · 제목에 다른 RK Music 아티스트 이름이 있는 공개 방송이에요. 같은 유닛 멤버끼리의 방송,
                  공연·생일 3D 라이브 게스트·동시 시청·노래 릴레이는 제외해요. 3시간 안에 시작해 서로의
                  이름이 있는 각자 시점 방송은 한 번으로 묶어요. 제목에 이름이 없는 콜라보는 빠질 수
                  있어요.
                </p>
                <p>
                  <b>방송 통계</b>
                  · 12월 16일 YouTube API에서 확인한 종료된 공개 방송 중 10분 이상이거나 제목에
                  歌枠이 있는 영상 기준입니다. 채널과 제목, 세트리스트로 진행자를 구분하고, 제목에
                  歌枠·歌練·카라오케 등 노래 방송 단서가 있는 회차를 우타와꾸로 셉니다. 공연
                  영상·다시보기 일부가 전체에 포함될 수 있고 비공개·삭제 방송은 제외됩니다. 가창
                  기록과는 범위가 다릅니다.
                </p>
                <p class="text-muted-foreground">
                  표지 이미지 ·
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
          <Button variant="outline" @click="copy" aria-live="polite">
            <Check v-if="copyLabel === '복사 완료'" data-icon="inline-start" />
            <Link2 v-else data-icon="inline-start" />
            {{ copyLabel }}
          </Button>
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
              {{ number(live.archives) }}개의 세트리스트, {{ number(live.performances) }}번의 노래.
              <br />
              RK Music과 함께한 한 해를 돌아보세요.
            </p>
            <div class="recap-start">
              <Button size="lg" @click="move(1)">
                <Play fill="currentColor" data-icon="inline-start" />
                리캡 시작하기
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
                올해 라이브에서
                <br />
                <em>{{ number(live.performances) }}번</em>
                불렀어요.
              </h1>
              <p>
                가창 기록이 가장 많았던 {{ peakIndex + 1 }}월에는
                <br />
                하루 평균 {{ Math.round(peak / new Date(2026, peakIndex + 1, 0).getDate()) }}번의
                노래가 울려 퍼졌어요.
              </p>
            </template>
            <template v-else-if="chapter === 'live'">
              <h1>
                라이브에서
                <br />
                <em>가장 많이 부른 곡</em>
              </h1>
              <NativeSelect
                aria-label="가창자 선택"
                :model-value="String(singer?.id || '')"
                @update:model-value="filter('artist', String($event))"
              >
                <NativeSelectOption value="">RK Music 전체</NativeSelectOption>
                <NativeSelectOption v-for="s in recap.singers" :key="s.id" :value="String(s.id)">
                  {{ s.name }}
                </NativeSelectOption>
              </NativeSelect>
              <p>
                {{ number(stats.archives) }}개 방송에서 {{ number(stats.performances) }}회 가창
                <br />
                총 {{ number(stats.songs) }}곡 · 곡을 누르면 올해 부른 기록을 모아 보여줘요.
              </p>
            </template>
            <template v-else-if="isVideo(index)">
              <h1>
                {{ byViews ? '조회수로' : '월별로' }} 보는
                <br />
                <em>올해의 {{ chapters[index] }}</em>
              </h1>
              <div class="recap-sort" role="group" aria-label="정렬 기준">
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
                :model-value="String(artist?.id || '')"
                @update:model-value="filter('artist', String($event))"
              >
                <NativeSelectOption value="">RK Music 전체</NativeSelectOption>
                <NativeSelectOption v-for="a in videos.artists" :key="a.id" :value="String(a.id)">
                  {{ a.name }}
                </NativeSelectOption>
              </NativeSelect>
              <NativeSelect aria-label="공개 월 선택" :model-value="String(videoMonth || '')"
                @update:model-value="filter('month', String($event))">
                <NativeSelectOption value="">전체 월</NativeSelectOption>
                <NativeSelectOption v-for="m in 12" :key="m" :value="String(13-m)">
                  {{ 13-m }}월 · {{ monthCounts[13-m] }}편
                </NativeSelectOption>
              </NativeSelect>
              </div>
              <p>
                {{ videoMonth ? videoMonth + '월' : '올해' }} 공개한 영상 {{ published.length }}편
              </p>
              <small>
                {{
                  byViews
                    ? '누적 조회수가 많은 영상부터 보여요.'
                    : 'YouTube 공개일 기준으로 최신 영상부터 보여요.'
                }}
              </small>
            </template>
            <template v-else>
              <h1>
                가장 많이 부른 달은
                <br />
                <em>{{ peakIndex + 1 }}월, {{ number(peak) }}회</em>
              </h1>
              <p>
                다른 달의 막대를 눌러
                <br />
                그달에 가장 많이 부른 곡을 들어보세요.
              </p>
              <Button variant="outline" @click="move(at('releases'))">
                <ArrowRight data-icon="inline-start" />
                올해의 신곡 보기
              </Button>
            </template>
          </div>
          <div class="recap-side t-stagger-line t-stagger-line--2">
            <dl v-if="chapter === 'summary'">
              <div v-for="[value, unit, label] in metrics" :key="label" class="recap-row">
                <dt>{{ label }}</dt>
                <dd>
                  {{ number(Number(value)) }}
                  <small>{{ unit }}</small>
                </dd>
              </div>
            </dl>
            <div
              v-else-if="chapter === 'live' || isVideo(index)"
              class="recap-scroll recap-ranking"
              ref="list"
              @scroll.passive="onChartScroll"
              tabindex="0"
              :aria-label="chapters[index] + (chapter === 'live' ? ' 순위' : ' 월별 공개 영상')"
            >
              <ol>
                <li
                  v-for="(row, i) in chart.slice(0, limit)"
                  :key="row.video + ':' + i"
                  v-memo="[row, artist?.id, videoMonth, byViews]"
                >
                  <h2
                    v-if="'month' in row && !byViews && published[i - 1]?.month !== row.month"
                      class="recap-video-month">
                    {{ row.month }}월 <span>{{ monthCounts[row.month] }}편</span>
                  </h2>
                  <component
                    :is="'songId' in row ? RouterLink : 'a'"
                    class="recap-row"
                    v-bind="rowLink(row)"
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
                        {{ 'views' in row && chapter === 'cover' ? row.title.split(' - ')[0] : row.title }}
                      </strong>
                      <small :title="row.artist">
                        {{
                          'artists' in row && row.artists.length > 6 ? 'RK Music 합창' : row.artist
                        }}
                        <template v-if="!('views' in row) || byViews"> · {{ day(row.date) }}</template>
                      </small>
                    </div>
                    <span v-if="'views' in row" class="recap-video-views" :title="day(row.captured) + ' 집계'">조회수 {{ number(row.views) }}회</span>
                    <span v-else>{{ number(row.count) }}회</span>
                    <ChevronRight v-if="'songId' in row" />
                    <ArrowUpRight v-else />
                  </component>
                </li>
              </ol>
              <div class="recap-list-end">
                <template v-if="chapter === 'live' && !liveCharts">
                  <Button v-if="liveError" variant="outline" @click="loadLive()">
                    전체 순위 다시 불러오기
                  </Button>
                  <span v-else>전체 순위를 불러오고 있어요.</span>
                </template>
                <div v-else-if="limit < chart.length">
                  <Button variant="ghost" @click="nextPage">
                    더 보기 · {{ number(limit) }} / {{ number(chart.length) }}
                  </Button>
                </div>
                <span v-else-if="chapter === 'live'">마지막 순위 · {{ number(chart.length) }}위</span>
                <span v-else-if="chart.length">영상 {{ chart.length }}편을 모두 봤어요.</span>
                <template v-else>
                  <p>선택한 기간에 공개된 {{ chapters[index] }} 영상이 없어요.</p>
                  <Button v-if="videoMonth" class="mt-3" variant="outline" @click="filter('month', '')">전체 월 보기</Button>
                </template>
              </div>
            </div>
            <template v-else>
              <div class="recap-bars" role="group" aria-label="월별 가창 횟수">
                <button
                  v-for="(m, i) in recap.months"
                  :key="i"
                  :aria-pressed="month === i"
                  :aria-label="i + 1 + '월 ' + m.performances + '회'"
                  @click="filter('month', i + 1)"
                >
                  <i :style="{ height: (m.performances / peak) * 82 + '%' }"></i>
                  {{ i + 1 }}월
                </button>
              </div>
              <p class="mt-6">
                {{ month + 1 }}월 · 방송 {{ monthly.archives }}건 · 가창
                {{ number(monthly.performances) }}회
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
                <span>{{ row.count }}회</span>
                <ArrowUpRight />
              </a>
            </template>
          </div>
        </template>
      </section>
      <nav class="recap-nav" aria-label="리캡 챕터">
        <div class="recap-progress" aria-live="polite">
          <b>{{ pad(index + 1) }}</b>
          / {{ pad(chapters.length) }}
          <span class="sr-only">{{ chapters[index] }}</span>
        </div>
        <NativeSelect
          class="recap-jump"
          aria-label="챕터 선택"
          :model-value="String(index)"
          @update:model-value="move(Number($event))"
        >
          <NativeSelectOption v-for="(title, i) in chapters" :key="title" :value="String(i)">
            {{ title }}
          </NativeSelectOption>
        </NativeSelect>
        <div class="recap-tracks">
          <button
            v-for="(label, i) in chapters"
            :key="label"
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
            aria-label="이전 챕터"
            :disabled="index === 0"
            @click="move(index - 1)"
          >
            <ArrowLeft />
          </Button>
          <Button
            size="icon-lg"
            variant="outline"
            :aria-label="index === chapters.length - 1 ? '처음으로' : '다음 챕터'"
            @click="move((index + 1) % chapters.length)"
          >
            <RotateCcw v-if="index === chapters.length - 1" />
            <ArrowRight v-else />
          </Button>
        </div>
      </nav>
    </div>
  </div>
</template>
