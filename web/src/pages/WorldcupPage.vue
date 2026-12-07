<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft,
  ArrowUpRight,
  ChartNoAxesColumnIncreasing,
  Play,
  RotateCcw,
  Search,
  Shuffle,
  Trophy,
  Undo2,
  X,
} from '@lucide/vue'
import { api } from '@/api/client'
import type { Artist, ExploredSong, SongKind as ApiSongKind } from '@/api/types'
import {
  coverSongBracket,
  coverSongs,
  percent,
  submitWorldcup,
  utawakuBracket,
  utawakuSongs,
  worldcupStats,
  WorldcupApiError,
  worldcupPoolSummary,
  type WorldcupSongStat,
} from '@/api/worldcup'
import { useResource } from '@/composables/useResource'
import { displayName } from '@/lib/display-name'
import { formatSubscribers } from '@/lib/subscribers'
import {
  availableSizes,
  choose,
  clientId,
  currentPair,
  drawSongs,
  isFinished,
  isOneSongKind,
  load,
  progress,
  ranking,
  save,
  start,
  submission,
  shuffle,
  toCandidates,
  toCoverSongCandidates,
  toUtawakuCandidates,
  undo,
  utawakuSizes,
  WORLDCUP_SIZES,
  type WorldcupDraw,
  type WorldcupKind,
  type WorldcupMode,
  type WorldcupSize,
  type WorldcupSong,
  type WorldcupState,
} from '@/lib/worldcup'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Field, FieldGroup, FieldLabel } from '@/components/ui/field'
import { InputGroup, InputGroupAddon, InputGroupInput } from '@/components/ui/input-group'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import ResourceState from '@/components/ResourceState.vue'
import WorldcupRanking from '@/components/WorldcupRanking.vue'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

type PoolKind = Extract<ApiSongKind, 'original' | 'cover'>
type SongKind = WorldcupKind
const MODES: { value: WorldcupMode; label: string }[] = [
  { value: 'agency', label: '소속사' },
  { value: 'artists', label: '아티스트 선택' },
  { value: 'random', label: '무작위 섞기' },
]
const KINDS: { value: SongKind; label: string }[] = [
  { value: 'original', label: '오리지널' },
  { value: 'cover', label: '커버' },
  { value: 'utawaku', label: '우타와꾸' },
]
// Covers: many songs at once (agency, artists, random) or one song, every singer's cover of it.
type CoverStyle = 'pool' | 'song'
const COVER_STYLES: { value: CoverStyle; label: string }[] = [
  { value: 'pool', label: '여러 곡 겨루기' },
  { value: 'song', label: '같은 곡 겨루기' },
]
const VIDEO_SCOPES = [
  { value: 'all', label: '전체 (음원 포함)' },
  { value: 'mv', label: 'MV만' },
] as const
const songKind = ref<SongKind>('original')
const coverStyle = ref<CoverStyle>('pool')
const isUtawaku = computed(() => songKind.value === 'utawaku')
// One song, many singers: utawaku takes or same-song covers share the song picker below.
const oneSongKind = computed<'utawaku' | 'cover_song' | null>(() =>
  isUtawaku.value
    ? 'utawaku'
    : songKind.value === 'cover' && coverStyle.value === 'song'
      ? 'cover_song'
      : null,
)
const isOneSong = computed(() => oneSongKind.value != null)
const isCoverSong = computed(() => oneSongKind.value === 'cover_song')
// Original and cover pools (one-song runs have their own song picker below).
const poolKind = computed<PoolKind | null>(() =>
  isOneSong.value ? null : (songKind.value as PoolKind),
)
// Originals only: official-channel uploads (MVs) vs. also Topic distribution audio.
const mvOnly = ref(false)
const onlyMv = computed(() => songKind.value === 'original' && mvOnly.value)
const mode = ref<WorldcupMode>('agency')
const agencyNames = ref<string[]>([])
const artistIds = ref<string[]>([])
const size = ref<WorldcupSize>(32)
const draw = ref<WorldcupDraw>('random')
const run = ref<WorldcupState | null>(load())
const playing = ref<string | null>(null)
const lowRes = ref(new Set<string>())
// A missing HD thumbnail is answered with a 120px grey placeholder, not an error.
function checkThumb(event: Event, videoId: string) {
  if ((event.target as HTMLImageElement).naturalWidth <= 120) lowRes.value.add(videoId)
}
const route = useRoute()
const router = useRouter()
const view = computed(() => (route.query.view === 'ranking' ? 'ranking' : 'play'))
function changeView(value: string | number) {
  router.replace({ query: { ...route.query, view: value === 'ranking' ? 'ranking' : undefined } })
}

const {
  data: artists,
  loading: artistsLoading,
  error: artistsError,
  reload: reloadArtists,
} = useResource((signal) => api.artists(signal))
const agencies = computed(() => {
  const counts = new Map<string, number>()
  for (const artist of artists.value ?? [])
    if (artist.agency) counts.set(artist.agency, (counts.get(artist.agency) ?? 0) + 1)
  return [...counts.keys()].sort().sort((a, b) => counts.get(b)! - counts.get(a)!)
})
// Agencies and artists are offered with their playable song counts (one cached API call).
const MIN_POOL = WORLDCUP_SIZES[0]
const {
  data: summary,
  loading: summaryLoading,
  error: summaryError,
  reload: reloadSummary,
} = useResource(
  async (signal) =>
    poolKind.value ? worldcupPoolSummary(poolKind.value, signal, onlyMv.value) : null,
  [poolKind, onlyMv],
)
const eligibleAgencies = computed(() =>
  (summary.value?.agencies ?? [])
    .filter((option) => option.count > 0)
    .sort((a, b) => b.count - a.count),
)
watch(eligibleAgencies, (options) => {
  if (!summary.value) return
  const selected = agencyNames.value.filter((name) =>
    options.some((option) => option.name === name),
  )
  agencyNames.value = selected.length ? selected : options.slice(0, 1).map((option) => option.name)
})
// Originals credit approved groups (VESPERBELL, KMNZ, ...) as one artist, like the song tab;
// covers are credited to each member.
const artistOptions = computed(() =>
  [
    ...new Map(
      (artists.value ?? []).map((artist: Artist) => {
        const group = songKind.value === 'original' ? artist.original_song_group : null
        const option = group
          ? { id: group.id, name: group.name, display_name: '' }
          : { id: artist.id, name: artist.name, display_name: artist.display_name }
        return [option.id, option] as const
      }),
    ).values(),
  ].sort((a, b) =>
    (a.display_name || a.name).localeCompare(b.display_name || b.name, 'ko', { numeric: true }),
  ),
)
const pickableArtists = computed(() => {
  const counts = new Map((summary.value?.artists ?? []).map((item) => [item.id, item.count]))
  return artistOptions.value
    .map((option) => ({ ...option, count: counts.get(option.id) ?? 0 }))
    .filter((option) => option.count > 0)
})
watch(songKind, () => {
  artistIds.value = []
})

const headingKind = computed(() => {
  const kind = run.value ? (run.value.songKind ?? 'original') : songKind.value
  return kind === 'cover' || kind === 'cover_song'
    ? '커버'
    : kind === 'utawaku'
      ? '우타와꾸'
      : '오리지널'
})
const runIsOneSong = computed(() => isOneSongKind(run.value?.songKind))
const poolNoun = computed(() =>
  songKind.value === 'cover'
    ? '커버 영상'
    : onlyMv.value
      ? 'MV가 있는 오리지널 곡'
      : '영상이 있는 오리지널 곡',
)
const PAGE = 100
const MAX_PAGES = 20
// Large pools (thousands of covers) are sampled from random pages instead of read in full.
async function fetchPool(names: string[], ids: number[], signal: AbortSignal) {
  const kind = poolKind.value!
  const mv = onlyMv.value
  const read = (offset: number) =>
    api.songPage(
      kind,
      'all',
      '',
      'high',
      offset,
      signal,
      ids,
      {},
      {},
      {
        limit: PAGE,
        publishedOnly: true,
        agencyNames: names,
        mvOnly: mv,
      },
    )
  const first = await read(0)
  const pages = Math.ceil(first.total / PAGE)
  const offsets =
    pages <= MAX_PAGES
      ? Array.from({ length: pages - 1 }, (_, i) => (i + 1) * PAGE)
      : shuffle(Array.from({ length: pages - 1 }, (_, i) => (i + 1) * PAGE)).slice(0, MAX_PAGES - 1)
  const rest = await Promise.all(offsets.map(read))
  return {
    songs: toCandidates([first, ...rest].flatMap((page) => page.items as ExploredSong[])),
    total: first.total,
  }
}
const {
  data: poolData,
  loading: poolLoading,
  error: poolError,
  reload: reloadPool,
} = useResource(
  async (signal) => {
    if (!poolKind.value) return null
    if (mode.value === 'agency')
      return summary.value?.song_kind === songKind.value &&
        Boolean(summary.value?.mv_only) === onlyMv.value &&
        agencyNames.value.length
        ? fetchPool(agencyNames.value, [], signal)
        : null
    if (mode.value === 'artists')
      return artistIds.value.length ? fetchPool([], artistIds.value.map(Number), signal) : null
    return fetchPool([], [], signal)
  },
  [songKind, onlyMv, mode, agencyNames, artistIds],
)
const pool = computed(() => poolData.value?.songs)
const sampled = computed(() => {
  const total = poolData.value?.total
  return total != null && total > PAGE * MAX_PAGES ? total : null
})
const sizes = computed(() => availableSizes(pool.value?.length ?? 0))
watch(sizes, (options) => {
  if (options.length && !options.includes(size.value))
    size.value = options.includes(32) ? 32 : options[options.length - 1]
})
const poolArtists = computed(() => new Set((pool.value ?? []).map((song) => song.artist)).size)
const canStart = computed(() => !poolLoading.value && sizes.value.includes(size.value))
const label = computed(() => {
  if (mode.value === 'agency')
    return agencyNames.value.length > 2
      ? `${agencyNames.value.slice(0, 2).join(', ')} 외 ${agencyNames.value.length - 2}곳`
      : agencyNames.value.join(', ')
  if (mode.value === 'random') return '무작위 아티스트'
  const names = artistOptions.value
    .filter((option) => artistIds.value.includes(String(option.id)))
    .map((option) => option.display_name || option.name)
  return names.length > 2
    ? `${names.slice(0, 2).join(', ')} 외 ${names.length - 2}명`
    : names.join(', ')
})

// One song: every singer's latest utawaku take of it, or every singer's cover video of it, competes.
const UTAWAKU_RANDOM_MIN = 4
const utawakuList = ref<HTMLElement | null>(null)
const utawakuQuery = ref('')
const utawakuSongId = ref<number | null>(null)
const utawakuSize = ref(16)
// 'recent': the API's order (utawaku: latest broadcast first; covers: most viewed first).
const utawakuDraw = ref<'random' | 'recent'>('random')
const {
  data: utawakuOptions,
  loading: utawakuOptionsLoading,
  error: utawakuOptionsError,
  reload: reloadUtawakuOptions,
} = useResource(
  async (signal) =>
    oneSongKind.value === 'utawaku'
      ? utawakuSongs(signal)
      : oneSongKind.value === 'cover_song'
        ? coverSongs(signal)
        : null,
  [oneSongKind],
)
watch(oneSongKind, () => {
  utawakuSongId.value = null
  utawakuQuery.value = ''
})
const fold = (value: string | null) => (value ?? '').normalize('NFKC').toLocaleLowerCase()
const utawakuMatches = computed(() => {
  const needle = fold(utawakuQuery.value.trim())
  const options = utawakuOptions.value ?? []
  const matched = needle
    ? options.filter((option) =>
        [option.title, option.title_ko, option.original_artist].some((field) =>
          fold(field).includes(needle),
        ),
      )
    : options
  return { items: matched, total: matched.length }
})
function songName(option: { title: string; title_ko: string | null }) {
  return option.title_ko && option.title_ko !== option.title
    ? `${option.title_ko} (${option.title})`
    : option.title
}
function randomUtawakuSong() {
  const others = (utawakuOptions.value ?? []).filter(
    (option) => option.song_id !== utawakuSongId.value,
  )
  const popular = others.filter((option) => option.singers >= UTAWAKU_RANDOM_MIN)
  const options = popular.length ? popular : others
  if (!options.length) return
  utawakuQuery.value = ''
  utawakuSongId.value = options[Math.floor(Math.random() * options.length)].song_id
  // Show the drawn song in the (scrolling) list.
  nextTick(() =>
    utawakuList.value
      ?.querySelector('.worldcup-song-option.active')
      ?.scrollIntoView({ block: 'nearest' }),
  )
}
const {
  data: utawakuData,
  loading: utawakuLoading,
  error: utawakuError,
  reload: reloadUtawaku,
} = useResource(
  async (signal) => {
    const id = utawakuSongId.value
    if (id == null) return null
    if (oneSongKind.value === 'utawaku')
      return { kind: 'utawaku' as const, ...(await utawakuBracket(id, signal)) }
    if (oneSongKind.value === 'cover_song')
      return { kind: 'cover_song' as const, ...(await coverSongBracket(id, signal)) }
    return null
  },
  [oneSongKind, utawakuSongId],
)
const utawakuTakes = computed(() => {
  const data = utawakuData.value
  if (!data || data.kind !== oneSongKind.value) return []
  return data.kind === 'utawaku'
    ? toUtawakuCandidates(data.entries)
    : toCoverSongCandidates(data.entries)
})
const utawakuSizeOptions = computed(() => utawakuSizes(utawakuTakes.value.length))
watch(utawakuSizeOptions, (options) => {
  if (options.length && !options.includes(utawakuSize.value))
    utawakuSize.value = options.includes(16) ? 16 : options[options.length - 1]
})
const canStartUtawaku = computed(
  () => !utawakuLoading.value && utawakuSizeOptions.value.includes(utawakuSize.value),
)

function beginUtawaku() {
  const bracket = utawakuData.value
  if (!canStartUtawaku.value || !bracket) return
  const takes = utawakuTakes.value
  const songs =
    utawakuDraw.value === 'recent'
      ? takes.slice(0, utawakuSize.value)
      : drawSongs(takes, utawakuSize.value, 'random')
  run.value = start(
    `${songName(bracket)} ${bracket.kind === 'utawaku' ? '우타와꾸' : '커버'} · ${songs.length}명`,
    songs,
    Math.random,
    'artists',
    Date.now(),
    bracket.kind,
  )
}

function begin() {
  if (isOneSong.value) return beginUtawaku()
  if (!canStart.value || !pool.value) return
  // Random mixes cap each artist so one prolific singer cannot fill the bracket.
  const cap = mode.value === 'random' ? Math.max(2, Math.ceil(size.value / 8)) : undefined
  const songs = drawSongs(pool.value, size.value, draw.value, Math.random, cap)
  const kindLabel = songKind.value === 'cover' ? '커버' : onlyMv.value ? '오리지널 MV' : '오리지널'
  run.value = start(
    `${label.value} ${kindLabel} · ${size.value}강`,
    songs,
    Math.random,
    mode.value,
    Date.now(),
    poolKind.value!,
  )
}
const pair = computed(() => (run.value ? currentPair(run.value) : null))
const step = computed(() => (run.value ? progress(run.value) : null))
const result = computed(() => (run.value && isFinished(run.value) ? ranking(run.value) : null))
watch(run, (value) => save(value), { deep: false })
watch(pair, () => {
  playing.value = null
})

function pick(side: 0 | 1) {
  if (run.value) run.value = choose(run.value, side)
}
function back() {
  if (run.value) run.value = undo(run.value)
}
function quit() {
  run.value = null
  playing.value = null
  winnerStat.value = null
  submitError.value = ''
}

// Finished runs are sent once (the server de-duplicates retries by submission ID).
const winnerStat = ref<WorldcupSongStat | null>(null)
const submitting = ref(false)
const submitError = ref('')
async function send() {
  const state = run.value
  // One-song runs stay in the browser: utawaku stream videos hold many songs, and same-song cover runs
  // are not one of the stored scopes (agency, artists, random).
  if (!state || !isFinished(state) || submitting.value || isOneSongKind(state.songKind)) return
  submitting.value = true
  submitError.value = ''
  try {
    if (!state.submitted) {
      const saved = await submitWorldcup(submission(state, clientId()))
      if (run.value?.submissionId === state.submissionId) run.value = { ...state, submitted: true }
      winnerStat.value = saved.winner
    } else {
      const winner = ranking(state)!.winner.videoId
      winnerStat.value =
        (
          await worldcupStats({
            songKind: state.songKind as PoolKind,
            videoIds: [winner],
            limit: 1,
          })
        ).items[0] ?? null
    }
  } catch (e) {
    submitError.value = e instanceof Error ? e.message : '결과를 저장하지 못했어요.'
    // An invalid bracket will never be accepted; stop retrying it.
    if (e instanceof WorldcupApiError && e.status === 422 && run.value)
      run.value = { ...run.value, submitted: true }
  } finally {
    submitting.value = false
  }
}
watch(
  () => run.value && isFinished(run.value) && run.value.submissionId,
  (finished) => {
    if (finished) send()
  },
  { immediate: true },
)
function embedUrl(song: WorldcupSong) {
  const params = new URLSearchParams({
    autoplay: '1',
    playsinline: '1',
    rel: '0',
    origin: window.location.origin,
  })
  if (song.start != null) params.set('start', String(song.start))
  if (song.end != null) params.set('end', String(song.end))
  return `https://www.youtube.com/embed/${song.videoId}?${params}`
}
function watchUrl(song: WorldcupSong) {
  return `https://www.youtube.com/watch?v=${song.videoId}${song.start ? `&t=${song.start}s` : ''}`
}
function sizeLabel(size: number) {
  return size === utawakuTakes.value.length ? `전체 ${size}명` : `${size}강`
}
function byline(song: WorldcupSong) {
  return song.subtitle ?? song.artist
}
function views(song: WorldcupSong) {
  return song.viewCount == null ? '' : `조회수 ${formatSubscribers(song.viewCount)}회`
}
</script>

<template>
  <div class="page-container page-enter worldcup-page">
    <Button as-child variant="ghost" class="back-link">
      <RouterLink to="/games">
        <ArrowLeft data-icon="inline-start" />
        게임 목록
      </RouterLink>
    </Button>
    <div class="page-heading">
      <h1>{{ headingKind }} 곡 월드컵</h1>
    </div>
    <Tabs :model-value="view" @update:model-value="changeView">
      <TabsList variant="line" class="mb-6">
        <TabsTrigger value="play">
          <Trophy />
          월드컵
        </TabsTrigger>
        <TabsTrigger value="ranking">
          <ChartNoAxesColumnIncreasing />
          랭킹
        </TabsTrigger>
      </TabsList>
      <TabsContent value="ranking">
        <WorldcupRanking :agencies="agencies" />
      </TabsContent>
      <TabsContent value="play">
        <section v-if="!run" class="worldcup-setup" aria-label="월드컵 설정">
          <p v-if="isCoverSong" class="worldcup-intro">
            한 곡을 고르면 그 곡을 커버한 사람들의 커버 영상이 겨뤄요. 둘씩 듣고 더 좋은 쪽을 골라
            보세요. 진행 상황은 이 브라우저에 저장돼요.
          </p>
          <p v-else-if="isUtawaku" class="worldcup-intro">
            한 곡을 고르면 그 곡을 우타와꾸에서 부른 사람들이 겨뤄요. 사람마다 가장 최근에 부른
            방송을 틀어 주니 둘씩 듣고 더 좋은 쪽을 골라 보세요. 진행 상황은 이 브라우저에 저장돼요.
          </p>
          <p v-else class="worldcup-intro">
            {{ poolNoun }} 중에서 두 곡씩 듣고 더 좋은 곡을 골라 보세요. 진행 상황은 이 브라우저에
            저장돼요.
          </p>
          <FieldGroup class="worldcup-fields">
            <Field>
              <FieldLabel>곡 종류</FieldLabel>
              <ToggleGroup
                type="single"
                variant="outline"
                :model-value="songKind"
                aria-label="곡 종류"
                @update:model-value="(value) => value && (songKind = value as SongKind)"
              >
                <ToggleGroupItem v-for="option in KINDS" :key="option.value" :value="option.value">
                  {{ option.label }}
                </ToggleGroupItem>
              </ToggleGroup>
            </Field>
            <Field v-if="songKind === 'cover'">
              <FieldLabel>방식</FieldLabel>
              <ToggleGroup
                type="single"
                variant="outline"
                :model-value="coverStyle"
                aria-label="커버 월드컵 방식"
                @update:model-value="(value) => value && (coverStyle = value as CoverStyle)"
              >
                <ToggleGroupItem
                  v-for="option in COVER_STYLES"
                  :key="option.value"
                  :value="option.value"
                >
                  {{ option.label }}
                </ToggleGroupItem>
              </ToggleGroup>
              <p class="worldcup-hint">
                같은 곡 겨루기는 한 곡을 골라 아티스트마다 올린 커버 영상끼리 대결해요.
              </p>
            </Field>
            <template v-if="isOneSong">
              <Field>
                <FieldLabel for="worldcup-utawaku-search">곡</FieldLabel>
                <div class="worldcup-song-search">
                  <InputGroup>
                    <InputGroupAddon><Search /></InputGroupAddon>
                    <InputGroupInput
                      id="worldcup-utawaku-search"
                      v-model="utawakuQuery"
                      placeholder="곡 제목이나 원곡 가수로 찾기"
                      autocomplete="off"
                    />
                  </InputGroup>
                  <Button
                    variant="outline"
                    :disabled="!utawakuOptions?.length"
                    @click="randomUtawakuSong"
                  >
                    <Shuffle data-icon="inline-start" />
                    무작위 곡
                  </Button>
                </div>
                <ResourceState
                  :loading="utawakuOptionsLoading"
                  :error="utawakuOptionsError"
                  :empty="!utawakuMatches.total"
                  :title="utawakuQuery ? '찾는 곡이 없어요' : '여러 명이 부른 곡이 없어요'"
                  :description="
                    isCoverSong
                      ? '두 명 이상이 커버 영상을 올린 곡만 보여요.'
                      : '두 명 이상이 우타와꾸에서 부른 곡만 보여요.'
                  "
                  @retry="reloadUtawakuOptions"
                >
                  <ul ref="utawakuList" class="worldcup-song-list" aria-label="곡 목록">
                    <li v-for="option in utawakuMatches.items" :key="option.song_id">
                      <button
                        type="button"
                        :class="[
                          'worldcup-song-option',
                          { active: option.song_id === utawakuSongId },
                        ]"
                        :aria-pressed="option.song_id === utawakuSongId"
                        @click="utawakuSongId = option.song_id"
                      >
                        <span class="worldcup-song-name">{{ songName(option) }}</span>
                        <span class="worldcup-song-meta">
                          <template v-if="option.original_artist">
                            {{ option.original_artist }} ·
                          </template>
                          {{ option.singers }}명
                        </span>
                      </button>
                    </li>
                  </ul>
                  <p class="worldcup-hint">
                    {{ utawakuMatches.total.toLocaleString('ko-KR') }}곡 · 부른 사람이 많은
                    순서예요. 목록을 스크롤하거나 검색해서 고르세요. 무작위 곡은
                    {{ UTAWAKU_RANDOM_MIN }}명 이상이 부른 곡에서 골라요.
                  </p>
                </ResourceState>
              </Field>
              <Field>
                <FieldLabel>규모</FieldLabel>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  :model-value="String(utawakuSize)"
                  aria-label="월드컵 규모"
                  @update:model-value="(value) => value && (utawakuSize = Number(value))"
                >
                  <ToggleGroupItem
                    v-for="option in utawakuSizeOptions"
                    :key="option"
                    :value="String(option)"
                  >
                    {{ sizeLabel(option) }}
                  </ToggleGroupItem>
                </ToggleGroup>
                <p v-if="!utawakuSizeOptions.length" class="worldcup-hint">
                  곡을 고르면 부른 사람 수에 맞춰 규모를 고를 수 있어요.
                </p>
              </Field>
              <Field v-if="utawakuSize < utawakuTakes.length">
                <FieldLabel>참가자 뽑기</FieldLabel>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  :model-value="utawakuDraw"
                  aria-label="참가자 뽑기"
                  @update:model-value="
                    (value) => value && (utawakuDraw = value as 'random' | 'recent')
                  "
                >
                  <ToggleGroupItem value="random">무작위</ToggleGroupItem>
                  <ToggleGroupItem value="recent">
                    {{ isCoverSong ? '조회수 상위' : '최근에 부른 순' }}
                  </ToggleGroupItem>
                </ToggleGroup>
              </Field>
            </template>
            <template v-else>
              <Field v-if="songKind === 'original'">
                <FieldLabel>영상 범위</FieldLabel>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  :model-value="mvOnly ? 'mv' : 'all'"
                  aria-label="영상 범위"
                  @update:model-value="(value) => value && (mvOnly = value === 'mv')"
                >
                  <ToggleGroupItem
                    v-for="option in VIDEO_SCOPES"
                    :key="option.value"
                    :value="option.value"
                  >
                    {{ option.label }}
                  </ToggleGroupItem>
                </ToggleGroup>
                <p class="worldcup-hint">
                  MV만 고르면 아티스트 공식 채널 영상만 쓰고, 음원(Topic) 영상은 빼요.
                </p>
              </Field>
              <Field>
                <FieldLabel>후보 범위</FieldLabel>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  :model-value="mode"
                  aria-label="후보 범위"
                  @update:model-value="(value) => value && (mode = value as WorldcupMode)"
                >
                  <ToggleGroupItem
                    v-for="option in MODES"
                    :key="option.value"
                    :value="option.value"
                  >
                    {{ option.label }}
                  </ToggleGroupItem>
                </ToggleGroup>
              </Field>

              <ResourceState
                v-if="mode !== 'random'"
                :loading="artistsLoading || summaryLoading"
                :error="artistsError || summaryError"
                :empty="mode === 'agency' ? !eligibleAgencies.length : !pickableArtists.length"
                :title="
                  mode === 'agency'
                    ? '월드컵을 열 수 있는 소속사가 없어요'
                    : `${poolNoun}을 가진 아티스트가 없어요`
                "
                :description="mode === 'agency' ? `${poolNoun}이 있는 소속사만 보여요.` : ''"
                @retry="artistsError ? reloadArtists() : reloadSummary()"
              >
                <Field v-if="mode === 'agency'">
                  <FieldLabel for="worldcup-agency">소속사</FieldLabel>
                  <Select v-model="agencyNames" multiple>
                    <SelectTrigger id="worldcup-agency" class="worldcup-select" aria-label="소속사">
                      <SelectValue>
                        {{
                          agencyNames.length > 1
                            ? `소속사 ${agencyNames.length}곳 선택`
                            : agencyNames[0] || '소속사 선택'
                        }}
                      </SelectValue>
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        <SelectItem
                          v-for="option in eligibleAgencies"
                          :key="option.name"
                          :value="option.name"
                        >
                          {{ option.name }} · {{ option.count.toLocaleString('ko-KR') }}곡
                        </SelectItem>
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                  <p class="worldcup-hint">
                    소속사를 여러 곳 고를 수 있어요. 합쳐서 {{ MIN_POOL }}곡 이상이면 시작할 수
                    있어요.
                  </p>
                </Field>
                <Field v-else>
                  <FieldLabel for="worldcup-artists">아티스트</FieldLabel>
                  <Select v-model="artistIds" multiple>
                    <SelectTrigger
                      id="worldcup-artists"
                      class="worldcup-select"
                      aria-label="아티스트"
                    >
                      <SelectValue>
                        {{
                          artistIds.length ? `아티스트 ${artistIds.length}명 선택` : '아티스트 선택'
                        }}
                      </SelectValue>
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        <SelectItem
                          v-for="artist in pickableArtists"
                          :key="artist.id"
                          :value="String(artist.id)"
                        >
                          {{ displayName(artist.name, artist.display_name) }} · {{ artist.count }}곡
                        </SelectItem>
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                  <p class="worldcup-hint">
                    {{ poolNoun }}이 있는 아티스트만 보여요. 합쳐서 {{ MIN_POOL }}곡 이상이면 시작할
                    수 있어요.
                  </p>
                </Field>
              </ResourceState>

              <Field>
                <FieldLabel>규모</FieldLabel>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  :model-value="String(size)"
                  aria-label="월드컵 규모"
                  @update:model-value="(value) => value && (size = Number(value) as WorldcupSize)"
                >
                  <ToggleGroupItem
                    v-for="option in WORLDCUP_SIZES"
                    :key="option"
                    :value="String(option)"
                    :disabled="!sizes.includes(option)"
                  >
                    {{ option }}강
                  </ToggleGroupItem>
                </ToggleGroup>
              </Field>
              <Field>
                <FieldLabel>후보 뽑기</FieldLabel>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  :model-value="draw"
                  aria-label="후보 뽑기"
                  @update:model-value="(value) => value && (draw = value as WorldcupDraw)"
                >
                  <ToggleGroupItem value="random">무작위</ToggleGroupItem>
                  <ToggleGroupItem value="popular">조회수 상위</ToggleGroupItem>
                </ToggleGroup>
              </Field>
            </template>
          </FieldGroup>

          <div v-if="isOneSong" class="worldcup-start">
            <p class="worldcup-pool" role="status" aria-live="polite">
              <template v-if="utawakuSongId == null">곡을 골라 주세요.</template>
              <template v-else-if="utawakuLoading">부른 사람들을 불러오는 중…</template>
              <template v-else-if="utawakuError">
                {{ utawakuError }}
                <Button variant="link" size="sm" @click="reloadUtawaku">다시 시도</Button>
              </template>
              <template v-else-if="utawakuData">
                {{ songName(utawakuData) }} · 부른 사람 {{ utawakuTakes.length }}명
              </template>
            </p>
            <Button size="lg" :disabled="!canStartUtawaku" @click="begin">
              <Trophy data-icon="inline-start" />
              {{ sizeLabel(utawakuSize) }} 시작하기
            </Button>
          </div>
          <div v-else class="worldcup-start">
            <p class="worldcup-pool" role="status" aria-live="polite">
              <template v-if="poolLoading">후보 곡을 불러오는 중…</template>
              <template v-else-if="poolError">
                후보 곡을 불러오지 못했어요.
                <Button variant="link" size="sm" @click="reloadPool">다시 시도</Button>
              </template>
              <template v-else-if="mode === 'artists' && !artistIds.length">
                아티스트를 한 명 이상 골라 주세요.
              </template>
              <template v-else-if="mode === 'agency' && !agencyNames.length">
                소속사를 한 곳 이상 골라 주세요.
              </template>
              <template v-else>
                {{ poolNoun }} {{ (pool?.length ?? 0).toLocaleString('ko-KR') }}곡 · 아티스트
                {{ poolArtists }}명
                <template v-if="sampled">
                  (전체 {{ sampled.toLocaleString('ko-KR') }}곡 중 무작위 표본)
                </template>
                <span v-if="(pool?.length ?? 0) < MIN_POOL">
                  —
                  {{
                    mode === 'artists'
                      ? `${MIN_POOL}곡 이상이 되도록 아티스트를 더 골라 주세요.`
                      : `${MIN_POOL}곡 이상이어야 시작할 수 있어요.`
                  }}
                </span>
              </template>
            </p>
            <Button size="lg" :disabled="!canStart" @click="begin">
              <Trophy data-icon="inline-start" />
              {{ size }}강 시작하기
            </Button>
          </div>
        </section>

        <section v-else-if="pair && step" class="worldcup-play" aria-label="월드컵 대결">
          <div class="worldcup-status">
            <div>
              <p class="worldcup-label">{{ run.label }}</p>
              <h2 class="worldcup-round">
                {{ step.round }}
                <span>{{ step.match }} / {{ step.matches }}</span>
              </h2>
            </div>
            <div class="worldcup-actions">
              <Button variant="outline" size="sm" :disabled="!run.history.length" @click="back">
                <Undo2 data-icon="inline-start" />
                되돌리기
              </Button>
              <Button variant="ghost" size="sm" @click="quit">
                <X data-icon="inline-start" />
                그만두기
              </Button>
            </div>
          </div>
          <div
            class="worldcup-progress"
            role="progressbar"
            :aria-valuenow="step.done"
            :aria-valuemin="0"
            :aria-valuemax="step.total"
            :aria-label="`전체 ${step.total}경기 중 ${step.done}경기 완료`"
          >
            <span :style="{ width: `${(step.done / step.total) * 100}%` }" />
          </div>
          <div class="worldcup-match">
            <template v-for="(song, side) in pair" :key="song.key">
              <div v-if="side === 1" class="worldcup-vs" aria-hidden="true">VS</div>
              <article :class="['worldcup-card', side === 0 ? 'worldcup-left' : 'worldcup-right']">
                <div class="worldcup-media">
                  <iframe
                    v-if="playing === song.key"
                    :src="embedUrl(song)"
                    :title="`${song.title} YouTube 재생`"
                    allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
                    allowfullscreen
                    referrerpolicy="strict-origin-when-cross-origin"
                  />
                  <button
                    v-else
                    type="button"
                    class="worldcup-thumb"
                    :aria-label="`${song.title} 듣기`"
                    @click="playing = song.key"
                  >
                    <!-- Large cards want the HD thumbnail; older videos only have hqdefault. -->
                    <img
                      :src="`https://i.ytimg.com/vi/${song.videoId}/${lowRes.has(song.videoId) ? 'hqdefault' : 'maxresdefault'}.jpg`"
                      alt=""
                      width="1280"
                      height="720"
                      @load="checkThumb($event, song.videoId)"
                      @error="lowRes.add(song.videoId)"
                    />
                    <span class="live-play" aria-hidden="true"><Play fill="currentColor" /></span>
                  </button>
                </div>
                <div class="worldcup-card-body">
                  <div class="worldcup-card-heading">
                    <img
                      v-if="song.avatarUrl"
                      :src="song.avatarUrl"
                      alt=""
                      class="worldcup-avatar"
                      width="40"
                      height="40"
                      loading="lazy"
                    />
                    <div>
                      <h3 class="worldcup-title">{{ song.title }}</h3>
                      <p v-if="byline(song)" class="worldcup-artist">{{ byline(song) }}</p>
                    </div>
                  </div>
                  <p v-if="song.detail" class="worldcup-views" :title="song.detail">
                    {{ song.detail }}
                  </p>
                  <p v-if="views(song)" class="worldcup-views">{{ views(song) }}</p>
                </div>
                <Button
                  size="lg"
                  class="worldcup-pick"
                  :aria-label="`${song.title} 선택`"
                  @click="pick(side as 0 | 1)"
                >
                  선택
                </Button>
              </article>
            </template>
          </div>
        </section>

        <section v-else-if="result" class="worldcup-result" aria-label="월드컵 결과">
          <p class="worldcup-label">{{ run.label }}</p>
          <article class="worldcup-winner">
            <div class="worldcup-media">
              <iframe
                v-if="playing === result.winner.key"
                :src="embedUrl(result.winner)"
                :title="`${result.winner.title} YouTube 재생`"
                allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
                allowfullscreen
                referrerpolicy="strict-origin-when-cross-origin"
              />
              <button
                v-else
                type="button"
                class="worldcup-thumb"
                :aria-label="`${result.winner.title} 듣기`"
                @click="playing = result.winner.key"
              >
                <img
                  :src="`https://i.ytimg.com/vi/${result.winner.videoId}/hqdefault.jpg`"
                  alt=""
                  width="480"
                  height="360"
                />
                <span class="live-play" aria-hidden="true"><Play fill="currentColor" /></span>
              </button>
            </div>
            <div class="worldcup-card-body">
              <Badge class="worldcup-badge">
                <Trophy data-icon="inline-start" />
                우승
              </Badge>
              <h2 class="worldcup-title">{{ result.winner.title }}</h2>
              <p v-if="byline(result.winner)" class="worldcup-artist">
                {{ byline(result.winner) }}
              </p>
              <p v-if="result.winner.detail" class="worldcup-views">{{ result.winner.detail }}</p>
              <p v-if="views(result.winner)" class="worldcup-views">{{ views(result.winner) }}</p>
              <p v-if="runIsOneSong" class="worldcup-winner-stats">
                {{ run.songKind === 'utawaku' ? '우타와꾸' : '같은 곡 커버' }} 월드컵 결과는 랭킹에
                집계하지 않고 이 브라우저에만 남아요.
              </p>
              <p v-else-if="winnerStat" class="worldcup-winner-stats">
                전체 {{ winnerStat.appearances.toLocaleString('ko-KR') }}판 출전 · 우승
                {{ winnerStat.championships.toLocaleString('ko-KR') }}회 ({{
                  percent(winnerStat.championship_rate)
                }}) · 1:1 승률 {{ percent(winnerStat.match_win_rate) }} ({{
                  winnerStat.match_wins
                }}승 {{ winnerStat.match_losses }}패)
              </p>
              <p v-else-if="submitting" class="worldcup-winner-stats" role="status">
                결과를 집계하는 중…
              </p>
              <p v-else-if="submitError" class="worldcup-winner-stats" role="alert">
                {{ submitError }}
                <Button variant="link" size="sm" @click="send">다시 시도</Button>
              </p>
              <Button as-child variant="outline" size="sm">
                <a :href="watchUrl(result.winner)" target="_blank" rel="noopener noreferrer">
                  YouTube에서 보기
                  <ArrowUpRight data-icon="inline-end" />
                </a>
              </Button>
            </div>
          </article>
          <div class="worldcup-ranks">
            <div v-if="result.runnerUp">
              <h3>준우승</h3>
              <p>
                {{ result.runnerUp.title }}
                <span>{{ byline(result.runnerUp) }}</span>
              </p>
            </div>
            <div v-if="result.semifinal.length">
              <h3>4강</h3>
              <p v-for="song in result.semifinal" :key="song.key">
                {{ song.title }}
                <span>{{ byline(song) }}</span>
              </p>
            </div>
            <div v-if="result.quarterfinal.length">
              <h3>8강</h3>
              <p v-for="song in result.quarterfinal" :key="song.key">
                {{ song.title }}
                <span>{{ byline(song) }}</span>
              </p>
            </div>
          </div>
          <div class="worldcup-result-actions">
            <Button size="lg" @click="quit">
              <RotateCcw data-icon="inline-start" />
              새 월드컵
            </Button>
            <Button v-if="!runIsOneSong" size="lg" variant="outline" @click="changeView('ranking')">
              <ChartNoAxesColumnIncreasing data-icon="inline-start" />
              랭킹 보기
            </Button>
          </div>
        </section>
      </TabsContent>
    </Tabs>
  </div>
</template>
