<script setup lang="ts">
import { computed, nextTick, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter, RouterLink } from 'vue-router'
import { Search, ChevronDown, ArrowUpRight, Music2 } from '@lucide/vue'
import { api } from '@/api/client'
import type { ExploredSong, SongKind } from '@/api/types'
import { useResource } from '@/composables/useResource'
import { formatSubscribers } from '@/lib/subscribers'
import { formatDate } from '@/lib/dates'
import { displayName } from '@/lib/display-name'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { InputGroup, InputGroupInput, InputGroupAddon } from '@/components/ui/input-group'
import ResourceState from '@/components/ResourceState.vue'
import SongVideoDialog from '@/components/SongVideoDialog.vue'
import ViewModeToggle from '@/components/ViewModeToggle.vue'
import { listView } from '@/composables/preferences'
import OriginalLyricsPanel from '@/components/OriginalLyricsPanel.vue'
import CoverSiblingsPanel from '@/components/CoverSiblingsPanel.vue'
import LiveSetlistPanel from '@/components/LiveSetlistPanel.vue'
import PlaylistControls from '@/components/PlaylistControls.vue'
import { usePlaylist } from '@/composables/usePlaylist'
import StarButton from '@/components/StarButton.vue'
import { isStarred, setStars } from '@/composables/preferences'
import OriginalLyricsEditor from '@/components/OriginalLyricsEditor.vue'
import { useOriginalLyricsEditor } from '@/composables/useOriginalLyricsEditor'
import BroadcastPeriodFilter from '@/components/BroadcastPeriodFilter.vue'
const route = useRoute()
const router = useRouter()
const kind = computed<SongKind>(() =>
  ['utawaku', 'cover', 'original', 'acoustic'].includes(String(route.query.kind))
    ? (route.query.kind as SongKind)
    : 'utawaku',
)
const agency = computed(() => String(route.query.song_agency ?? 'all'))
const order = computed(() =>
  ['high', 'low', 'latest', 'name'].includes(String(route.query.song_order)) ||
  (kind.value === 'utawaku' &&
    ['artists_high', 'artists_low'].includes(String(route.query.song_order)))
    ? String(route.query.song_order)
    : kind.value === 'acoustic'
      ? 'latest'
      : 'high',
)
const query = ref(String(route.query.song_q ?? ''))
const period = computed(() =>
  kind.value === 'utawaku'
    ? {}
    : {
        start: typeof route.query.song_start === 'string' ? route.query.song_start : undefined,
        end: typeof route.query.song_end === 'string' ? route.query.song_end : undefined,
      },
)
function applyPeriod(value: { start: string; end: string }) {
  const next = { ...route.query }
  if (value.start) next.song_start = value.start
  else delete next.song_start
  if (value.end) next.song_end = value.end
  else delete next.song_end
  router.replace({ query: next })
}
function update(key: string, value: string | number) {
  const next = { ...route.query, [key]: value }
  if (key === 'song_agency' || key === 'kind') delete next.song_artists
  if (key === 'kind') {
    // The stream tab sorts newest first by default; a sort picked there (or elsewhere) does not carry over.
    if (value === 'acoustic' || kind.value === 'acoustic') delete next.song_order
    delete next.song_genres
    delete next.song_moods
  }
  router.replace({ query: next })
}
const selectedArtists = computed(() => [
  ...new Set(
    (Array.isArray(route.query.song_artists)
      ? route.query.song_artists
      : [route.query.song_artists]
    ).filter((id): id is string => typeof id === 'string' && /^[1-9]\d*$/.test(id)),
  ),
])
const {
  data: tagOptions,
  error: tagsError,
  reload: reloadTags,
} = useResource((signal) => api.musicTags(signal))
function selectedTags(key: string) {
  if (kind.value !== 'original') return []
  const value = route.query[key]
  return [
    ...new Set(
      (Array.isArray(value) ? value : [value]).filter(
        (tag): tag is string => typeof tag === 'string' && /^[a-z-]+$/.test(tag),
      ),
    ),
  ].sort()
}
// Songs only one artist has sung (utawaku) or covered (cover), across every agency.
const singleArtist = computed(
  () => ['utawaku', 'cover'].includes(kind.value) && route.query.song_single === '1',
)
// 弾き語り/アカペラ/sleep-inducing/アニソン縛り/ボカロ縛り streams: all of them, or one kind.
const STREAM_STYLES = ['hikigatari', 'acapella', 'sleep', 'anisong', 'vocaloid', 'piano', 'unplugged'] as const
type StreamStyle = (typeof STREAM_STYLES)[number]
const isStreamStyle = (value: unknown): value is StreamStyle =>
  STREAM_STYLES.includes(value as StreamStyle)
const style = computed(() =>
  kind.value === 'acoustic' && isStreamStyle(route.query.song_style)
    ? route.query.song_style
    : 'all',
)
function selectStyle(value: unknown) {
  const next = { ...route.query }
  if (isStreamStyle(value)) next.song_style = value
  else delete next.song_style
  router.replace({ query: next })
}
function selectSingleArtist(value: unknown) {
  const next = { ...route.query }
  if (value === 'single') next.song_single = '1'
  else delete next.song_single
  router.replace({ query: next })
}
const musicFilters = computed(() => ({
  genres: selectedTags('song_genres'),
  moods: selectedTags('song_moods'),
}))
function selectTags(key: string, value: unknown) {
  const tags = Array.isArray(value) ? value.map(String) : []
  const next = { ...route.query }
  if (!tags.length || tags.includes('all')) delete next[key]
  else next[key] = [...new Set(tags)].sort()
  router.replace({ query: next })
}
function tagLabel(dimension: 'genres' | 'moods', value: string) {
  return tagOptions.value?.[dimension].find((option) => option.value === value)?.label ?? value
}
function selectArtists(value: unknown) {
  const ids = Array.isArray(value) ? value.map(String) : []
  const next = { ...route.query }
  if (!ids.length || ids.includes('all')) delete next.song_artists
  else next.song_artists = ids
  router.replace({ query: next })
}
const {
  data: artistCatalog,
  error: artistsError,
  reload: reloadArtists,
} = useResource((signal) => api.artists(signal))
const artistOptions = computed(() =>
  [
    ...new Map(
      (artistCatalog.value ?? []).map((artist) => {
        const group = kind.value === 'original' ? artist.original_song_group : null
        const option = group
          ? {
              ...artist,
              id: group.id,
              name: group.name,
              display_name: '',
              agency: group.agency ?? '',
            }
          : artist
        return [option.id, option] as const
      }),
    ).values(),
  ]
    .filter(
      (a) =>
        agency.value === 'all' ||
        (agency.value === 'independent' ? !a.agency : a.agency === agency.value),
    )
    .slice()
    .sort((a, b) =>
      displayName(a.name, a.display_name).localeCompare(displayName(b.name, b.display_name), 'ko'),
    ),
)
let timer: ReturnType<typeof setTimeout> | undefined
watch(query, (value) => {
  clearTimeout(timer)
  timer = setTimeout(() => update('song_q', value), 250)
})
watch(
  () => route.query.song_q,
  (value) => {
    query.value = String(value ?? '')
  },
)
const extra = ref<ExploredSong[]>([])
const moreLoading = ref(false)
const moreError = ref('')
let moreController: AbortController | undefined
const { data, loading, error, reload } = useResource(
  async (signal) => {
    const page = await api.songPage(
      kind.value,
      agency.value,
      String(route.query.song_q ?? ''),
      order.value,
      0,
      signal,
      selectedArtists.value.map(Number),
      period.value,
      musicFilters.value,
      { singleArtist: singleArtist.value, style: style.value },
    )
    return { page }
  },
  [
    kind,
    agency,
    order,
    () => route.query.song_q,
    selectedArtists,
    period,
    musicFilters,
    singleArtist,
    style,
  ],
)
watch(data, () => {
  moreController?.abort()
  extra.value = []
  moreError.value = ''
  moreLoading.value = false
})
onScopeDispose(() => {
  clearTimeout(timer)
  moreController?.abort()
})
const agencies = computed(() =>
  [...new Set((artistCatalog.value ?? []).map((a) => a.agency).filter(Boolean))].sort(),
)
const { editingSong, openEditor, closeEditor, onLyricsSaved, saveStatus, withLyrics } =
  useOriginalLyricsEditor()
const songs = computed(() => [...(data.value?.page.items ?? []), ...extra.value].map(withLyrics))
// Originals and covers open docked beside the list (player + lyrics for originals, player + other
// covers of the same song for covers), like the artist page; the panel can expand into the large
// player and come back, keeping the playback second.
const docked = shallowRef<ExploredSong | null>(null)
const dockedStart = ref(0)
const playingSong = shallowRef<ExploredSong | null>(null)
const playingStart = ref(0)
let playerTrigger: HTMLElement | null = null
function dock(song: ExploredSong, event: MouseEvent) {
  playerTrigger = event.currentTarget as HTMLElement
  playingSong.value = null
  dockedStart.value = 0
  docked.value = song
}
function openPlayer(song: ExploredSong, event: MouseEvent) {
  if (!videoUrl(song)) return
  dock(song, event)
}
const openLyrics = dock
// A plain click on an original's or cover's thumbnail docks it; modified/middle clicks still open
// YouTube.
function thumbClick(song: ExploredSong, event: MouseEvent) {
  if (kind.value === 'utawaku' || event.button !== 0) return
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  dock(song, event)
}
function expand(seconds: number) {
  playingStart.value = seconds
  playingSong.value = docked.value
  docked.value = null
}
function minimize(seconds: number) {
  dockedStart.value = seconds
  docked.value = playingSong.value
  playingSong.value = null
}
// Continuous playback (originals and covers) over the list as currently filtered and sorted:
// originals and covers continue in the docked panel or the large player.
const playlist = usePlaylist(
  () => songs.value.filter((song) => videoUrl(song)),
  (song) => song.key,
)
// Korean title beside the song name: the quiz translation/reading for originals, the matched
// song's Korean title for covers. Values the card already shows are left out.
function titleGloss(song: ExploredSong) {
  const shown = new Set([song.title, song.title_ko].filter(Boolean))
  const values =
    kind.value === 'cover'
      ? [song.song_title_ko]
      : [song.title_translation_ko, song.title_reading_ko]
  return values
    .filter((v, i, all): v is string => !!v && !shown.has(v) && all.indexOf(v) === i)
    .join(' · ')
}
const playableIds = computed(() =>
  songs.value.filter((song) => videoUrl(song)).map((song) => song.youtube_video_id!),
)
const starredCount = computed(() => playableIds.value.filter(isStarred).length)
const starredOnly = (song: ExploredSong) => isStarred(song.youtube_video_id)
function startPlaylist(filter: ((song: ExploredSong) => boolean) | null = null) {
  const first = playlist.start(filter)
  if (!first) return
  if (kind.value !== 'utawaku') {
    playingSong.value = null
    dockedStart.value = 0
    docked.value = first
  } else {
    playingStart.value = 0
    playingSong.value = first
  }
}
async function playNext() {
  const current = (docked.value ?? playingSong.value)?.key ?? null
  let next = playlist.next(current)
  if (
    !next &&
    playlist.active.value &&
    playlist.mode.value === 'order' &&
    (data.value?.page.total ?? 0) > songs.value.length
  ) {
    await loadMore()
    next = playlist.next(current)
  }
  if (!next) return playlist.stop()
  if (playingSong.value) {
    playingStart.value = 0
    playingSong.value = next
  } else {
    dockedStart.value = 0
    docked.value = next
  }
}
// Another cover of the same song picked in the side list plays from the start where it was picked.
function selectSibling(song: ExploredSong) {
  if (playingSong.value) {
    playingStart.value = 0
    playingSong.value = song
  } else {
    dockedStart.value = 0
    docked.value = song
  }
}
function closeDocked() {
  docked.value = null
  playlist.stop()
}
function closePlayer() {
  playingSong.value = null
  playlist.stop()
  nextTick(() => {
    if (playerTrigger?.isConnected) playerTrigger.focus()
  })
}
watch(
  [
    kind,
    agency,
    order,
    () => route.query.song_q,
    selectedArtists,
    period,
    musicFilters,
    singleArtist,
    style,
  ],
  () => {
    playingSong.value = null
    docked.value = null
    playlist.stop()
  },
)
async function loadMore() {
  if (moreLoading.value) return
  const current = data.value
  const controller = new AbortController()
  moreController = controller
  moreLoading.value = true
  moreError.value = ''
  try {
    const page = await api.songPage(
      kind.value,
      agency.value,
      String(route.query.song_q ?? ''),
      order.value,
      songs.value.length,
      controller.signal,
      selectedArtists.value.map(Number),
      period.value,
      musicFilters.value,
      { singleArtist: singleArtist.value, style: style.value },
    )
    if (!controller.signal.aborted && data.value === current) extra.value.push(...page.items)
  } catch (e) {
    if (!controller.signal.aborted)
      moreError.value = e instanceof Error ? e.message : '곡을 불러오지 못했어요.'
  } finally {
    if (controller === moreController) moreLoading.value = false
  }
}
// Utawaku cards show the original's image when the song master has one, else the music-note placeholder.
const artworkLabel = { mv: '원곡 MV', album: '원곡 앨범 커버' } as const
function videoUrl(song: ExploredSong) {
  return /^[A-Za-z0-9_-]{11}$/.test(song.youtube_video_id ?? '')
    ? `https://www.youtube.com/watch?v=${song.youtube_video_id}`
    : undefined
}
</script>
<template>
  <section aria-label="곡 탐색 목록">
    <Tabs :model-value="kind" @update:model-value="(value) => update('kind', value)">
      <TabsList variant="line" class="mb-6 max-w-full justify-start overflow-x-auto">
        <TabsTrigger value="utawaku">우타와꾸 곡</TabsTrigger>
        <TabsTrigger value="cover">커버 곡</TabsTrigger>
        <TabsTrigger value="original">오리지널 곡</TabsTrigger>
        <TabsTrigger value="acoustic">테마 방송</TabsTrigger>
      </TabsList>
    </Tabs>
    <div class="explore-toolbar">
      <div class="explore-filters song-explore-filters">
        <Select :model-value="agency" @update:model-value="(v) => update('song_agency', String(v))">
          <SelectTrigger class="explore-filter" aria-label="곡 소속사 필터">
            <SelectValue placeholder="소속사 전체" />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">소속사 전체</SelectItem>
              <SelectItem value="independent">개인세</SelectItem>
              <SelectItem v-for="name in agencies" :key="name" :value="name">{{ name }}</SelectItem>
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select :model-value="selectedArtists" multiple @update:model-value="selectArtists">
          <SelectTrigger class="explore-filter" aria-label="곡 아티스트 필터">
            <SelectValue>
              {{
                selectedArtists.length
                  ? `아티스트 ${selectedArtists.length}명 선택`
                  : '아티스트 전체'
              }}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">아티스트 전체</SelectItem>
              <SelectItem
                v-for="artist in artistOptions"
                :key="artist.id"
                :value="String(artist.id)"
              >
                {{ displayName(artist.name, artist.display_name) }}
              </SelectItem>
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select
          :key="kind"
          :model-value="order"
          @update:model-value="(v) => update('song_order', String(v))"
        >
          <SelectTrigger class="explore-filter" aria-label="곡 정렬 기준">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="high">
                {{
                  kind === 'utawaku'
                    ? '부른 횟수 높은 순'
                    : kind === 'acoustic'
                      ? '곡 많은 순'
                      : '조회수 높은 순'
                }}
              </SelectItem>
              <SelectItem value="low">
                {{
                  kind === 'utawaku'
                    ? '부른 횟수 낮은 순'
                    : kind === 'acoustic'
                      ? '곡 적은 순'
                      : '조회수 낮은 순'
                }}
              </SelectItem>
              <SelectItem value="latest">
                {{
                  kind === 'utawaku'
                    ? '최근 부른 순'
                    : kind === 'acoustic'
                      ? '최근 방송 순'
                      : '최신 영상 순'
                }}
              </SelectItem>
              <template v-if="kind === 'utawaku'">
                <SelectItem value="artists_high">부른 아티스트 수 많은 순</SelectItem>
                <SelectItem value="artists_low">부른 아티스트 수 적은 순</SelectItem>
              </template>
              <SelectItem value="name">
                {{ kind === 'acoustic' ? '방송 제목 순' : '곡 이름 순' }}
              </SelectItem>
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select
          v-if="kind === 'utawaku' || kind === 'cover'"
          :model-value="singleArtist ? 'single' : 'all'"
          @update:model-value="selectSingleArtist"
        >
          <SelectTrigger class="explore-filter" aria-label="부른 아티스트 수 필터">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">부른 아티스트 전체</SelectItem>
              <SelectItem value="single">
                {{ kind === 'utawaku' ? '한 명만 부른 곡' : '한 명만 커버한 곡' }}
              </SelectItem>
            </SelectGroup>
          </SelectContent>
        </Select>
        <Select v-if="kind === 'acoustic'" :model-value="style" @update:model-value="selectStyle">
          <SelectTrigger class="explore-filter" aria-label="테마 방송 구분">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="all">방송 분류 전체</SelectItem>
              <SelectItem value="hikigatari">히키가타리</SelectItem>
              <SelectItem value="acapella">아카펠라</SelectItem>
              <SelectItem value="sleep">수면 도입</SelectItem>
              <SelectItem value="anisong">애니송</SelectItem>
              <SelectItem value="vocaloid">보카로</SelectItem>
              <SelectItem value="piano">피아노</SelectItem>
              <SelectItem value="unplugged">어쿠스틱</SelectItem>
            </SelectGroup>
          </SelectContent>
        </Select>
        <BroadcastPeriodFilter
          v-if="kind !== 'utawaku'"
          :title="kind === 'acoustic' ? '방송 기간' : '영상 등록 기간'"
          :start="period.start"
          :end="period.end"
          @apply="applyPeriod"
        />
        <template v-if="kind === 'original'">
          <Select
            v-for="dimension in ['genres', 'moods'] as const"
            :key="dimension"
            multiple
            :model-value="musicFilters[dimension]"
            @update:model-value="(value) => selectTags(`song_${dimension}`, value)"
          >
            <SelectTrigger
              class="explore-filter"
              :aria-label="dimension === 'genres' ? '장르 분류' : '분위기 분류'"
            >
              <SelectValue>
                {{ dimension === 'genres' ? '장르' : '분위기' }}
                {{
                  musicFilters[dimension].length
                    ? `${musicFilters[dimension].length}개 선택`
                    : '전체'
                }}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">전체 · 선택 해제</SelectItem>
                <SelectItem
                  v-for="option in tagOptions?.[dimension] ?? []"
                  :key="option.value"
                  :value="option.value"
                >
                  {{ option.label }}
                </SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </template>
      </div>
      <form
        class="explore-search"
        role="search"
        aria-label="곡 검색"
        @submit.prevent="update('song_q', query)"
      >
        <InputGroup class="h-11">
          <InputGroupAddon><Search /></InputGroupAddon>
          <InputGroupInput
            v-model="query"
            aria-label="곡 또는 아티스트 이름"
            :placeholder="
              kind === 'acoustic'
                ? '방송 제목, 아티스트, 부른 곡으로 찾기'
                : '곡 또는 아티스트 이름으로 찾기'
            "
          />
        </InputGroup>
      </form>
      <div class="result-count">
        <p aria-live="polite">
          {{ data?.page.total.toLocaleString('ko-KR') ?? '…'
          }}{{
            kind === 'cover' ? '개의 커버 영상' : kind === 'acoustic' ? '개의 방송' : '개의 곡'
          }}
          ·
          {{
            kind === 'utawaku'
              ? '수집된 세트리스트 기준'
              : kind === 'acoustic'
                ? '방송 제목 기준'
                : 'YouTube 조회수 · 미확인은 마지막'
          }}
        </p>
        <div class="result-count-tools">
          <PlaylistControls
            v-if="kind === 'cover' || kind === 'original'"
            v-model:mode="playlist.mode.value"
            :active="playlist.active.value"
            :disabled="!songs.some((song) => videoUrl(song))"
            :starred="starredCount"
            :total="playableIds.length"
            @play="startPlaylist()"
            @play-starred="startPlaylist(starredOnly)"
            @stop="playlist.stop"
            @star-all="setStars(playableIds, true)"
            @clear-stars="setStars(playableIds, false)"
          />
          <ViewModeToggle :section="`explore-${kind}`" label="곡 목록 보기 방식" />
        </div>
      </div>
    </div>
    <p v-if="artistsError" role="alert" class="mb-4 text-sm text-destructive">
      아티스트 목록을 불러오지 못했어요.
      <Button variant="ghost" size="sm" @click="reloadArtists">다시 시도</Button>
    </p>
    <p v-if="kind === 'original' && tagsError" role="alert" class="mb-4 text-sm text-destructive">
      분류 목록을 불러오지 못했어요.
      <Button variant="ghost" size="sm" @click="reloadTags">다시 시도</Button>
    </p>
    <p v-if="kind === 'cover'" class="mb-5 text-xs text-muted-foreground">
      Shorts 제외 · 짧은 영상은 일반 영상으로 확인된 뒤 표시됩니다.
      <template v-if="singleArtist">
        한 명만 커버한 곡은 영상 제목에서 곡이 확인된 커버 중 다른 아티스트의 커버가 없는 곡이에요.
      </template>
    </p>
    <p v-if="kind === 'utawaku' && singleArtist" class="mb-5 text-xs text-muted-foreground">
      소속사·아티스트 필터와 관계없이 우타와꾸에서 이 곡을 부른 아티스트가 한 명뿐인 곡이에요. 괄호
      부제나 원곡 가수 표기만 다른 같은 제목은 함께 세요.
    </p>
    <p v-if="kind === 'acoustic'" class="mb-5 text-xs text-muted-foreground">
      방송 제목에 弾き語り(히키가타리), アカペラ(아카펠라), 睡眠導入·安眠·寝落ち 같은 수면 도입
      표현, アニソン縛り·アニソン歌枠 같은 애니송이나 ボカロ縛り·ボカロ歌枠 같은 보카로,
      ピアノ(피아노)나 アコースティック·アコギ·ギター 같은 어쿠스틱 표현이 들어간 우타와꾸예요. 제목에 적지 않은 방송은 빠지고, 일부만 그렇게 부른 방송도
      포함돼요. 검색은 방송에서 부른 곡도 찾아요.
    </p>
    <p v-if="kind === 'original'" class="mb-5 text-xs text-muted-foreground">
      등록된 발매곡 기준이며, 커버 여부가 확인되지 않은 곡이 포함될 수 있어요. 장르·분위기는 공식
      소개에서 확인된 곡부터 표시합니다. 각 분류 안에서는 하나라도 일치하는 곡을 찾습니다.
    </p>
    <div class="original-songs-layout" :class="{ docked: !!docked }">
      <div class="original-songs-list">
        <ResourceState
          :loading="loading"
          :error="error"
          :empty="!songs.length"
          title="조건에 맞는 곡이 없습니다"
          @retry="reload"
        >
          <div
            class="song-explore-list"
            :class="{ 'as-cards': listView(`explore-${kind}`) === 'card' }"
          >
            <article v-for="(song, index) in songs" :key="song.key" class="song-explore-row">
              <span class="song-rank">{{ index + 1 }}</span>
              <a
                v-if="videoUrl(song)"
                :href="videoUrl(song)"
                target="_blank"
                rel="noopener noreferrer"
                class="song-explore-thumb"
                :aria-label="`${song.title} YouTube에서 보기`"
                @click="thumbClick(song, $event)"
              >
                <img
                  :src="`https://i.ytimg.com/vi/${song.youtube_video_id}/mqdefault.jpg`"
                  alt=""
                  loading="lazy"
                  width="320"
                  height="180"
                />
              </a>
              <div
                v-else-if="song.image_url"
                :class="['song-explore-thumb', `song-explore-art-${song.image_source}`]"
                :title="artworkLabel[song.image_source ?? 'album']"
              >
                <img
                  :src="song.image_url"
                  :alt="artworkLabel[song.image_source ?? 'album']"
                  loading="lazy"
                  width="320"
                  height="180"
                />
              </div>
              <div v-else class="song-explore-thumb song-explore-placeholder">
                <Music2 aria-hidden="true" />
              </div>
              <div class="song-explore-copy">
                <h3>
                  <button
                    v-if="kind !== 'utawaku' && videoUrl(song)"
                    type="button"
                    class="song-title-button"
                    @click="openPlayer(song, $event)"
                  >
                    {{ song.title }}
                  </button>
                  <template v-else>{{ song.title }}</template>
                  <span v-if="titleGloss(song)" class="original-song-gloss">
                    {{ titleGloss(song) }}
                  </span>
                </h3>
                <p v-if="song.title_ko && song.title_ko !== song.title">{{ song.title_ko }}</p>
                <div v-if="kind === 'acoustic'" class="mt-1 flex flex-wrap gap-1.5">
                  <Badge v-if="song.hikigatari" variant="secondary">히키가타리</Badge>
                  <Badge v-if="song.acapella" variant="outline">아카펠라</Badge>
                  <Badge v-if="song.sleep" variant="outline">수면 도입</Badge>
                  <Badge v-if="song.anisong" variant="outline">애니송</Badge>
                  <Badge v-if="song.vocaloid" variant="outline">보카로</Badge>
                  <Badge v-if="song.piano" variant="outline">피아노</Badge>
                  <Badge v-if="song.unplugged" variant="outline">어쿠스틱</Badge>
                </div>
                <p>
                  {{ song.artist_name || '아티스트 미확인' }}
                  <template v-if="song.artist_name_ko && song.artist_name_ko !== song.artist_name">
                    ({{ song.artist_name_ko }})
                  </template>
                </p>
                <div v-if="kind === 'original'" class="mt-2 flex flex-wrap items-center gap-1.5">
                  <Badge
                    v-for="tag in song.genres ?? []"
                    :key="`genre-${tag}`"
                    variant="secondary"
                    aria-label="장르"
                  >
                    {{ tagLabel('genres', tag) }}
                  </Badge>
                  <Badge
                    v-for="tag in song.moods ?? []"
                    :key="`mood-${tag}`"
                    variant="outline"
                    aria-label="분위기"
                  >
                    {{ tagLabel('moods', tag) }}
                  </Badge>
                  <span
                    v-if="!song.genres?.length && !song.moods?.length"
                    class="text-xs text-muted-foreground"
                  >
                    미분류
                  </span>
                  <a
                    v-if="song.music_tag_sources?.length"
                    :href="song.music_tag_sources[0]?.source_url"
                    :title="song.music_tag_sources[0]?.excerpt"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="text-xs text-muted-foreground underline"
                  >
                    {{
                      song.music_tag_sources[0]?.basis === 'audio_analysis'
                        ? '음원 분석 근거'
                        : '분류 근거'
                    }}
                  </a>
                </div>
              </div>
              <div class="song-explore-metric">
                <strong>
                  {{
                    kind === 'utawaku'
                      ? `${song.performance_count?.toLocaleString('ko-KR')}회`
                      : kind === 'acoustic'
                        ? `${song.performance_count?.toLocaleString('ko-KR')}곡`
                        : song.view_count == null
                          ? '—'
                          : `${formatSubscribers(song.view_count)}회`
                  }}
                </strong>
                <span>
                  {{
                    kind === 'utawaku'
                      ? `${song.artist_count}명의 아티스트`
                      : kind === 'acoustic'
                        ? '세트리스트'
                        : 'YouTube 조회수'
                  }}
                </span>
                <span v-if="kind === 'utawaku' && song.singer_name" class="song-explore-singer">
                  {{ displayName(song.singer_name, song.singer_name_ko) }}
                </span>
                <span v-if="kind !== 'utawaku' && song.published_at" :title="song.published_at">
                  {{ formatDate(song.published_at) }} {{ kind === 'acoustic' ? '방송' : '등록' }}
                </span>
                <div v-if="kind === 'original'" class="flex flex-wrap justify-end gap-1">
                  <Button
                    v-if="song.lyrics_recording_id"
                    size="sm"
                    variant="outline"
                    aria-haspopup="dialog"
                    @click="openLyrics(song, $event)"
                  >
                    가사
                  </Button>
                  <Button
                    v-if="song.recording_id || song.lyrics_recording_id"
                    size="sm"
                    variant="ghost"
                    aria-haspopup="dialog"
                    @click="openEditor(song, $event)"
                  >
                    {{ song.lyrics_recording_id ? '가사 수정' : '가사 등록' }}
                  </Button>
                </div>
              </div>
              <Button v-if="kind === 'utawaku'" as-child variant="outline" size="sm">
                <RouterLink
                  :to="{
                    path: '/search',
                    query: {
                      q: song.title,
                      song_key: song.key,
                      agency,
                      artist_ids: selectedArtists.length ? selectedArtists : undefined,
                    },
                  }"
                >
                  리스트 열기
                </RouterLink>
              </Button>
              <div v-else-if="videoUrl(song)" class="song-explore-foot">
                <StarButton
                  v-if="kind !== 'acoustic'"
                  :video-id="song.youtube_video_id!"
                  :title="song.title"
                />
                <Button v-else as-child variant="ghost" size="sm">
                  <RouterLink :to="`/lives/${song.archive_id}`">방송 페이지</RouterLink>
                </Button>
                <Button as-child variant="ghost" size="icon-sm">
                  <a
                    :href="videoUrl(song)"
                    target="_blank"
                    rel="noopener noreferrer"
                    :aria-label="`${song.title} YouTube에서 보기`"
                  >
                    <ArrowUpRight />
                  </a>
                </Button>
              </div>
            </article>
          </div>
          <Button
            v-if="(data?.page.total ?? 0) > songs.length"
            class="mx-auto mt-8 flex"
            variant="outline"
            :disabled="moreLoading"
            @click="loadMore"
          >
            더보기
            <ChevronDown data-icon="inline-end" />
          </Button>
          <p v-if="moreError" role="alert" class="mt-3 text-sm text-destructive">{{ moreError }}</p>
        </ResourceState>
      </div>
      <LiveSetlistPanel
        v-if="docked && kind === 'acoustic'"
        :key="docked.key"
        :song="docked"
        :start="dockedStart"
        @close="closeDocked"
        @expand="expand"
      />
      <CoverSiblingsPanel
        v-else-if="docked && kind === 'cover'"
        :key="docked.key"
        :song="docked"
        :start="dockedStart"
        @close="closeDocked"
        @ended="playNext"
        @expand="expand"
        @select="selectSibling"
      />
      <OriginalLyricsPanel
        v-else-if="docked"
        :key="docked.key"
        :song="withLyrics(docked)"
        :start="dockedStart"
        @close="closeDocked"
        @ended="playNext"
        @expand="expand"
      />
    </div>
    <SongVideoDialog
      :song="playingSong && withLyrics(playingSong)"
      :start="playingStart"
      :minimizable="kind !== 'utawaku'"
      :lyrics-open="kind === 'original'"
      :cover-siblings="kind === 'cover'"
      @select="selectSibling"
      @close="closePlayer"
      @minimize="minimize"
      @ended="playNext"
    />
    <OriginalLyricsEditor :song="editingSong" @close="closeEditor" @saved="onLyricsSaved" />
    <p role="status" class="sr-only">{{ saveStatus }}</p>
  </section>
</template>
