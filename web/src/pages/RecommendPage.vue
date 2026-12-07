<script setup lang="ts">
import { computed, onScopeDispose, ref, useTemplateRef, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { refDebounced } from '@vueuse/core'
import {
  ArrowDown,
  ArrowUpRight,
  Check,
  ChevronDown,
  ListMusic,
  Play,
  Search,
  Tags,
  X,
} from '@lucide/vue'
import { api } from '@/api/client'
import type { Artist } from '@/api/types'
import {
  recommendApi,
  type RecommendedArtist,
  type RecommendMode,
  type RecommendSong,
  type RecommendSource,
  type RecommendTag,
} from '@/api/recommend'
import { useResource } from '@/composables/useResource'
import { displayName } from '@/lib/display-name'
import ArtistAvatar from '@/components/ArtistAvatar.vue'
import ResourceState from '@/components/ResourceState.vue'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldGroup, FieldLabel } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Progress } from '@/components/ui/progress'
import { Separator } from '@/components/ui/separator'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import QuizClipDialog, { type QuizClipTarget } from '@/components/QuizClipDialog.vue'
import RecommendTagPicker from '@/components/RecommendTagPicker.vue'
import UtawakuTraits from '@/components/UtawakuTraits.vue'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'

const MAX_SONGS = 30
const PAGE = 24
const route = useRoute()
const router = useRouter()
const view = computed(() => (route.query.view === 'songs' ? 'songs' : 'tags'))
function changeView(value: string | number) {
  router.replace({ query: { ...route.query, view: value === 'songs' ? 'songs' : undefined } })
}

const SOURCES: { value: RecommendSource; label: string; unit: string }[] = [
  {
    value: 'utawaku',
    label: '우타와꾸',
    unit: '가창',
  },
  {
    value: 'cover',
    label: '커버곡',
    unit: '커버',
  },
  {
    value: 'original',
    label: '오리지널곡',
    unit: '오리지널곡',
  },
]
const source = computed<RecommendSource>(() =>
  route.query.source === 'cover' || route.query.source === 'original'
    ? route.query.source
    : 'utawaku',
)
const sourceInfo = computed(() => SOURCES.find((item) => item.value === source.value)!)
function changeSource(value: unknown) {
  if (value !== 'cover' && value !== 'original' && value !== 'utawaku') return
  router.replace({ query: { ...route.query, source: value === 'utawaku' ? undefined : value } })
}
const {
  data: options,
  loading: optionsLoading,
  error: optionsError,
  reload: reloadOptions,
} = useResource((signal) => recommendApi.options(source.value, signal), [source])
const { data: artists } = useResource((signal) => api.artists(signal))
const artistById = computed(() => new Map((artists.value ?? []).map((a: Artist) => [a.id, a])))
const tagLabel = computed(
  () => new Map((options.value?.tags ?? []).map((tag) => [tag.value, tag.label])),
)

const agency = ref('all')
const tags = ref<RecommendTag[]>(source.value === 'original' ? ['vsinger-original'] : [])
const picked = ref<RecommendSong[]>([])
const pickedIds = computed(() => new Set(picked.value.map((song) => song.song_id)))

// Song picker: popular songs first, optional search and tag narrowing.
const q = ref('')
const debouncedQ = refDebounced(q, 300)
const pickerTags = ref<RecommendTag[]>([])
const songItems = ref<RecommendSong[]>([])
const songTotal = ref(0)
const songsLoading = ref(false)
const songsError = ref('')
let songsRequest: AbortController | undefined
onScopeDispose(() => songsRequest?.abort())
async function loadSongs(reset: boolean) {
  songsRequest?.abort()
  const request = new AbortController()
  songsRequest = request
  songsLoading.value = true
  songsError.value = ''
  try {
    const page = await recommendApi.songs(
      source.value,
      debouncedQ.value.trim(),
      pickerTags.value,
      reset ? 0 : songItems.value.length,
      PAGE,
      request.signal,
    )
    songItems.value = reset ? page.items : [...songItems.value, ...page.items]
    songTotal.value = page.total
  } catch (e) {
    if (!request.signal.aborted)
      songsError.value = e instanceof Error ? e.message : '곡을 불러오지 못했어요.'
  } finally {
    if (songsRequest === request) songsLoading.value = false
  }
}
watch([debouncedQ, pickerTags, source], () => loadSongs(true), { immediate: true })
watch(
  source,
  () => {
    agency.value = 'all'
    tags.value = source.value === 'original' ? ['vsinger-original'] : []
    picked.value = []
    pickerTags.value = []
    songItems.value = []
  },
  { flush: 'sync' },
)
function toggleSong(song: RecommendSong) {
  if (pickedIds.value.has(song.song_id))
    picked.value = picked.value.filter((item) => item.song_id !== song.song_id)
  else if (picked.value.length < MAX_SONGS) picked.value = [...picked.value, song]
}

// 전문형: share of the chosen tags. 다재다능형: also rewards repertoires close to the overall mix;
// with no tag chosen it lists the most evenly spread singers.
const mode = ref<RecommendMode>('specialist')
const MODES: { value: RecommendMode; label: string; hint: string }[] = [
  { value: 'specialist', label: '전문형', hint: '고른 태그의 곡을 유독 많이 부르는 아티스트' },
  {
    value: 'versatile',
    label: '다재다능형',
    hint: '고른 태그도 부르면서 여러 장르를 고르게 부르는 아티스트',
  },
]
const activeInput = computed(() =>
  view.value === 'songs'
    ? {
        songIds: picked.value.map((song) => song.song_id),
        agency: agency.value,
        source: source.value,
      }
    : { tags: tags.value, agency: agency.value, mode: mode.value, source: source.value },
)
const hasInput = computed(() =>
  view.value === 'songs'
    ? picked.value.length > 0
    : tags.value.length > 0 || mode.value === 'versatile',
)
const versatilityOnly = computed(
  () => view.value === 'tags' && mode.value === 'versatile' && !tags.value.length,
)
const {
  data: result,
  loading: resultLoading,
  error: resultError,
  reload: reloadResult,
} = useResource(
  (signal) =>
    hasInput.value ? recommendApi.artists(activeInput.value, signal) : Promise.resolve(null),
  [() => JSON.stringify(activeInput.value)],
)
const percent = (value: number) => `${Math.round(value * 100)}%`
const countUnit = computed(() => ({ utawaku: '회', cover: '개', original: '곡' })[source.value])
// Matched songs: utawaku links to the setlist search; a cover with a video plays in a dialog.
type SongUse = RecommendedArtist['top_songs'][number]
const coverClip = ref<QuizClipTarget | null>(null)
// Utawaku: the singer's most recent public stream of the song plays in place (search when none is
// playable); covers: the newest cover video.
function songUseTag(song: SongUse) {
  if (song.video_id) return 'button'
  return source.value === 'utawaku' ? RouterLink : 'span'
}
function songUseProps(song: SongUse, item: RecommendedArtist) {
  if (!song.video_id) {
    return source.value === 'utawaku'
      ? { to: songSearchTarget(song.song_id, song.title, item.artist_id) }
      : {}
  }
  const utawaku = source.value === 'utawaku'
  return {
    type: 'button',
    'aria-label': `${displayName(item.name, item.name_ko)}의 ${song.title} ${sourceInfo.value.label} 재생`,
    onClick: () => {
      coverClip.value = {
        title: displayName(song.title, song.title_ko),
        subtitle: [
          displayName(item.name, item.name_ko),
          song.artist_name && `원곡 ${song.artist_name}`,
        ]
          .filter(Boolean)
          .join(' · '),
        archiveId: utawaku ? (song.archive_id ?? null) : null,
        videoId: song.video_id!,
        start: utawaku ? (song.start_seconds ?? 0) : 0,
      }
    },
  }
}
const resultsTitle = useTemplateRef('resultsTitle')
function goToResults() {
  resultsTitle.value?.focus({ preventScroll: true })
  resultsTitle.value?.scrollIntoView({ block: 'start', behavior: 'instant' })
}
function songSearchTarget(songId: number, title: string, artistId: number) {
  return source.value === 'utawaku'
    ? {
        path: '/search',
        query: { q: title.slice(0, 200), song_key: `song:${songId}`, artist_ids: String(artistId) },
      }
    : undefined
}
</script>

<template>
  <div class="page-container page-enter recommend-page">
    <header class="page-heading">
      <div class="recommend-title">
        <h1>아티스트 추천</h1>
      </div>
      <p>좋아하는 장르나 곡으로 아티스트를 찾아보세요.</p>
    </header>

    <ResourceState
      v-if="!options"
      :loading="optionsLoading"
      :error="optionsError"
      @retry="reloadOptions"
    />
    <div class="recommend-layout">
      <section aria-labelledby="recommend-filters-title">
        <Card size="sm">
          <CardHeader>
            <CardTitle><h2 id="recommend-filters-title">추천 필터</h2></CardTitle>
            <CardAction v-if="options && hasInput" class="lg:hidden">
              <Button
                size="sm"
                variant="secondary"
                class="recommend-choice"
                data-recommend-tone="songs"
                @click="goToResults"
              >
                결과 보기
                <ArrowDown data-icon="inline-end" />
              </Button>
            </CardAction>
          </CardHeader>
          <CardContent class="flex flex-col gap-4">
            <FieldGroup class="recommend-controls">
              <Field>
                <FieldLabel>추천 기록</FieldLabel>
                <ToggleGroup
                  type="single"
                  variant="outline"
                  size="sm"
                  :model-value="source"
                  aria-label="추천 기록"
                  @update:model-value="changeSource"
                >
                  <ToggleGroupItem
                    v-for="item in SOURCES"
                    :key="item.value"
                    :value="item.value"
                    class="recommend-choice"
                    :data-recommend-tone="item.value"
                  >
                    {{ item.label }}
                  </ToggleGroupItem>
                </ToggleGroup>
              </Field>
              <Field v-if="options">
                <FieldLabel for="recommend-agency">소속사</FieldLabel>
                <NativeSelect id="recommend-agency" v-model="agency" size="sm" class="w-full">
                  <NativeSelectOption value="all">전체</NativeSelectOption>
                  <NativeSelectOption value="independent">개인세</NativeSelectOption>
                  <NativeSelectOption v-for="name in options.agencies" :key="name" :value="name">
                    {{ name }}
                  </NativeSelectOption>
                </NativeSelect>
              </Field>
            </FieldGroup>

            <Tabs v-if="options" :model-value="view" @update:model-value="changeView">
              <TabsList variant="line" class="mb-2 w-full" aria-label="추천 방식">
                <TabsTrigger value="tags" class="recommend-choice" data-recommend-tone="genre">
                  <Tags />
                  장르로 추천
                </TabsTrigger>
                <TabsTrigger value="songs" class="recommend-choice" data-recommend-tone="songs">
                  <ListMusic />
                  곡으로 추천
                </TabsTrigger>
              </TabsList>

              <TabsContent value="tags" class="flex flex-col gap-4">
                <RecommendTagPicker v-model="tags" :options="options" size="sm" />
                <Separator />
                <FieldGroup>
                  <Field>
                    <FieldLabel>추천 기준</FieldLabel>
                    <ToggleGroup
                      type="single"
                      variant="outline"
                      size="sm"
                      :model-value="mode"
                      aria-label="추천 기준"
                      @update:model-value="(value) => value && (mode = value as RecommendMode)"
                    >
                      <ToggleGroupItem
                        v-for="option in MODES"
                        :key="option.value"
                        :value="option.value"
                        class="recommend-choice"
                        :data-recommend-tone="option.value"
                      >
                        {{ option.label }}
                      </ToggleGroupItem>
                    </ToggleGroup>
                    <Button
                      v-if="tags.length"
                      size="sm"
                      variant="ghost"
                      class="recommend-choice self-start"
                      data-recommend-tone="emotion"
                      @click="tags = []"
                    >
                      태그 초기화
                    </Button>
                  </Field>
                </FieldGroup>
              </TabsContent>

              <TabsContent value="songs">
                <div v-if="picked.length" class="recommend-picked" aria-label="선택한 곡">
                  <Button
                    v-for="song in picked"
                    :key="song.song_id"
                    size="sm"
                    variant="secondary"
                    class="recommend-choice max-w-full"
                    data-recommend-tone="songs"
                    @click="toggleSong(song)"
                  >
                    <span class="truncate">{{ displayName(song.title, song.title_ko) }}</span>
                    <X data-icon="inline-end" />
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    class="recommend-choice"
                    data-recommend-tone="emotion"
                    @click="picked = []"
                  >
                    모두 해제
                  </Button>
                </div>
                <div class="recommend-search">
                  <Search class="size-4 text-muted-foreground" />
                  <Input v-model="q" placeholder="곡명·원곡 가수 검색" aria-label="곡 검색" />
                </div>
                <details class="recommend-disclosure">
                  <summary>
                    곡 태그 필터
                    <span v-if="pickerTags.length">· {{ pickerTags.length }}개</span>
                    <ChevronDown />
                  </summary>
                  <RecommendTagPicker v-model="pickerTags" :options="options" size="sm" />
                </details>
                <p class="recommend-note" aria-live="polite">
                  {{ picked.length }}/{{ MAX_SONGS }}곡 선택
                </p>
                <p v-if="songsError" class="text-destructive text-sm">{{ songsError }}</p>
                <ul v-if="songItems.length" aria-label="검색한 곡" class="recommend-song-list">
                  <li v-for="song in songItems" :key="song.song_id">
                    <button
                      type="button"
                      class="recommend-song recommend-choice"
                      data-recommend-tone="songs"
                      :aria-pressed="pickedIds.has(song.song_id)"
                      :disabled="!pickedIds.has(song.song_id) && picked.length >= MAX_SONGS"
                      @click="toggleSong(song)"
                    >
                      <span class="recommend-check">
                        <Check v-if="pickedIds.has(song.song_id)" />
                      </span>
                      <span class="min-w-0 flex-1">
                        <span class="recommend-song-title truncate">
                          {{ displayName(song.title, song.title_ko) }}
                        </span>
                        <span class="recommend-song-meta">
                          {{ song.artist_name || '원곡 가수 미상' }}
                          <template v-if="source !== 'original'">
                            · {{ sourceInfo.unit }} {{ song.performance_count }}{{ countUnit }} ·
                            {{ song.singer_count }}명
                          </template>
                        </span>
                        <span v-if="pickerTags.length" class="recommend-song-tags">
                          <Badge
                            v-for="tag in song.tags.filter((value) => pickerTags.includes(value))"
                            :key="tag"
                            variant="outline"
                          >
                            {{ tagLabel.get(tag) }}
                          </Badge>
                          <Badge
                            v-if="pickerTags.includes('hikigatari') && song.hikigatari_count"
                            variant="outline"
                          >
                            히키가타리 {{ song.hikigatari_count }}{{ countUnit }}
                          </Badge>
                        </span>
                      </span>
                    </button>
                  </li>
                </ul>
                <Button
                  v-if="songItems.length < songTotal"
                  variant="outline"
                  class="recommend-choice mt-4"
                  data-recommend-tone="songs"
                  :disabled="songsLoading"
                  @click="loadSongs(false)"
                >
                  곡 더 보기 ({{ songItems.length }}/{{ songTotal }})
                </Button>
                <p
                  v-else-if="!songsLoading && !songsError && !songItems.length"
                  class="recommend-note"
                >
                  검색 결과가 없어요.
                </p>
              </TabsContent>
            </Tabs>

            <details v-if="options" class="recommend-disclosure">
              <summary>
                추천 기준과 데이터
                <ChevronDown />
              </summary>
              <div class="recommend-explanation">
                <p v-if="source === 'original'">
                  공개 YouTube 오리지널곡이 {{ options.min_count }}곡 이상인 아티스트
                  {{ options.candidate_count }}명을 대상으로 해요.
                </p>
                <p v-else>
                  곡을 찾은 {{ sourceInfo.unit }} {{ options.min_count }}{{ countUnit }} 이상인
                  아티스트 {{ options.candidate_count }}명을 대상으로 해요.
                </p>
                <p v-if="source === 'original'">{{ options.tag_source }}</p>
                <p v-if="source === 'cover' && options.covers">
                  공식 커버 {{ options.covers }}개 중 {{ options.matched_covers }}개의 곡을 제목으로
                  찾았어요.
                </p>
                <template v-if="view === 'tags'">
                  <p v-if="source === 'original'">
                    스타일이나 분위기를 고르면 해당 특징이 있는 곡을 기준으로 추천해요.
                  </p>
                  <p v-else>
                    같은 그룹에서는 하나만 맞아도 돼요. 여러 그룹을 고르면 더 많은 그룹에 맞는 곡이
                    크게 반영돼요.
                  </p>
                  <p>
                    {{
                      source === 'original'
                        ? mode === 'specialist'
                          ? '고른 태그에 해당하는 오리지널곡을 많이 발표한 아티스트'
                          : '다양한 스타일의 오리지널곡을 발표한 아티스트'
                        : MODES.find((option) => option.value === mode)?.hint
                    }}를 추천해요.
                    <template v-if="mode === 'versatile'">태그 없이도 볼 수 있어요.</template>
                  </p>
                </template>
                <p v-else-if="source === 'original'">최대 {{ MAX_SONGS }}곡을 고를 수 있어요.</p>
                <p v-else>
                  최대 {{ MAX_SONGS }}곡을 고를 수 있어요. 드물게 불리는 곡일수록 일치 점수에 더
                  크게 반영돼요.
                </p>
              </div>
            </details>
          </CardContent>
        </Card>
      </section>

      <section v-if="options" class="recommend-results" aria-labelledby="recommend-results-title">
        <header class="recommend-results-header">
          <h2 id="recommend-results-title" ref="resultsTitle" tabindex="-1">추천 아티스트</h2>
          <span v-if="hasInput && result" class="recommend-note" aria-live="polite">
            {{ result.items.length }}명
          </span>
        </header>
        <ResourceState
          :loading="hasInput && resultLoading"
          :error="hasInput ? resultError : ''"
          :empty="!hasInput || (!!result && !result.items.length)"
          :title="
            hasInput
              ? '조건에 맞는 아티스트가 없어요'
              : view === 'songs'
                ? '좋아하는 곡을 골라 주세요'
                : '좋아하는 태그를 골라 주세요'
          "
          :description="hasInput ? '다른 장르나 곡을 골라 보세요.' : undefined"
          @retry="reloadResult"
        >
          <ol v-if="result?.items.length" class="recommend-grid">
            <li v-for="(item, index) in result.items" :key="item.artist_id" class="min-w-0">
              <Card size="sm" class="recommend-card">
                <CardHeader>
                  <RouterLink :to="`/artists/${item.artist_id}`" class="recommend-artist">
                    <ArtistAvatar
                      class="size-11 shrink-0"
                      aria-hidden="true"
                      :artist="
                        artistById.get(item.artist_id) ?? { name: item.name, image: '', roman: '' }
                      "
                    />
                    <div class="min-w-0">
                      <CardTitle>
                        <h3 class="truncate" :title="displayName(item.name, item.name_ko)">
                          {{ displayName(item.name, item.name_ko) }}
                        </h3>
                      </CardTitle>
                      <p class="recommend-note truncate">
                        <span class="tabular-nums">{{ index + 1 }}위</span>
                        · {{ item.agency ?? '개인세' }}
                      </p>
                    </div>
                    <ArrowUpRight class="recommend-artist-arrow" aria-hidden="true" />
                  </RouterLink>
                </CardHeader>
                <CardContent class="flex flex-col gap-3">
                  <div class="recommend-score">
                    <span class="recommend-note">{{ versatilityOnly ? '다양성' : '일치도' }}</span>
                    <Progress
                      :model-value="Math.round(item.score * 100)"
                      aria-hidden="true"
                      class="h-1.5 motion-reduce:[&>div]:transition-none"
                    />
                    <strong class="tabular-nums">{{ percent(item.score) }}</strong>
                  </div>
                  <UtawakuTraits
                    :feature-tags="item.feature_tags"
                    :balanced="item.balanced"
                    :hikigatari="item.hikigatari"
                    :hikigatari-share="item.hikigatari_share"
                    :original="source === 'original'"
                    hide-label
                  />
                  <Separator />
                  <p v-if="item.top_songs.length" class="recommend-note">
                    {{
                      versatilityOnly
                        ? '대표곡'
                        : source !== 'utawaku'
                          ? `일치한 ${sourceInfo.label}`
                          : '자주 부른 일치 곡'
                    }}
                  </p>
                  <ul v-if="item.top_songs.length" class="recommend-uses">
                    <li v-for="song in item.top_songs.slice(0, 2)" :key="song.song_id">
                      <component
                        :is="songUseTag(song)"
                        v-bind="songUseProps(song, item)"
                        class="recommend-song-use"
                        :title="
                          [displayName(song.title, song.title_ko), song.artist_name]
                            .filter(Boolean)
                            .join(' · ')
                        "
                      >
                        <span class="truncate">{{ displayName(song.title, song.title_ko) }}</span>
                        <Play v-if="song.video_id" aria-hidden="true" />
                        <ArrowUpRight v-else-if="source === 'utawaku'" aria-hidden="true" />
                      </component>
                      <span v-if="source === 'utawaku'" class="recommend-count">
                        {{ song.count }}{{ countUnit }}
                      </span>
                      <RouterLink
                        v-if="source === 'utawaku'"
                        :to="songSearchTarget(song.song_id, song.title, item.artist_id)!"
                        class="recommend-song-search"
                        :aria-label="`${displayName(song.title, song.title_ko)} 우타와꾸 검색`"
                        title="검색"
                      >
                        <Search aria-hidden="true" />
                      </RouterLink>
                    </li>
                  </ul>
                  <details class="recommend-disclosure">
                    <summary>
                      추천 근거
                      <ChevronDown />
                    </summary>
                    <p class="recommend-note">
                      <template v-if="source !== 'original'">곡을 찾은</template>
                      {{ sourceInfo.unit }} {{ item.total_performances }}{{ countUnit }}
                      <template v-if="!versatilityOnly">
                        중 {{ item.matched_performances }}{{ countUnit }} 일치 ({{
                          percent(item.match_share)
                        }})
                      </template>
                    </p>
                    <ul v-if="item.top_songs.length > 2" class="recommend-uses">
                      <li v-for="song in item.top_songs.slice(2)" :key="song.song_id">
                        <component
                          :is="songUseTag(song)"
                          v-bind="songUseProps(song, item)"
                          class="recommend-song-use"
                          :title="
                            [displayName(song.title, song.title_ko), song.artist_name]
                              .filter(Boolean)
                              .join(' · ')
                          "
                        >
                          <span class="truncate">{{ displayName(song.title, song.title_ko) }}</span>
                          <Play v-if="song.video_id" aria-hidden="true" />
                          <ArrowUpRight v-else-if="source === 'utawaku'" aria-hidden="true" />
                        </component>
                        <span v-if="source === 'utawaku'" class="recommend-count">
                          {{ song.count }}{{ countUnit }}
                        </span>
                        <RouterLink
                          v-if="source === 'utawaku'"
                          :to="songSearchTarget(song.song_id, song.title, item.artist_id)!"
                          class="recommend-song-search"
                          :aria-label="`${displayName(song.title, song.title_ko)} 우타와꾸 검색`"
                          title="검색"
                        >
                          <Search aria-hidden="true" />
                        </RouterLink>
                      </li>
                    </ul>
                  </details>
                </CardContent>
              </Card>
            </li>
          </ol>
        </ResourceState>
      </section>
    </div>
    <QuizClipDialog :clip="coverClip" @close="coverClip = null" />
  </div>
</template>

<style scoped>
.recommend-title {
  display: flex;
  align-items: center;
  gap: 10px;
}
.recommend-layout {
  display: grid;
  align-items: start;
  gap: 24px;
}
.recommend-layout > * {
  min-width: 0;
}
.recommend-controls {
  display: flex;
  flex-flow: row wrap;
  align-items: start;
  gap: 12px;
}
.recommend-controls :deep([data-slot='field']) {
  width: auto;
  min-width: 0;
  gap: 6px;
}
.recommend-controls :deep([data-slot='field']:nth-child(2)) {
  flex: 1 1 7rem;
}
.recommend-note,
.recommend-explanation {
  color: var(--muted-foreground);
  font-size: 12px;
}
.recommend-explanation {
  display: grid;
  gap: 8px;
  overflow-wrap: anywhere;
}
.recommend-disclosure > summary {
  display: flex;
  width: fit-content;
  align-items: center;
  gap: 6px;
  border-radius: var(--radius);
  color: var(--muted-foreground);
  cursor: pointer;
  font-size: 12px;
  list-style: none;
}
.recommend-disclosure > summary::-webkit-details-marker {
  display: none;
}
.recommend-disclosure > summary:hover {
  color: var(--foreground);
}
.recommend-disclosure > summary:focus-visible,
.recommend-artist:focus-visible,
.recommend-song-use:focus-visible,
.recommend-song:focus-visible {
  outline: 2px solid var(--ring);
  outline-offset: 2px;
}
.recommend-disclosure > summary svg {
  width: 14px;
  height: 14px;
  transition: transform var(--duration-fast) var(--ease-in-out);
}
.recommend-disclosure[open] > summary svg {
  transform: rotate(180deg);
}
.recommend-disclosure > :not(summary) {
  margin-top: 8px;
}
.recommend-picked,
.recommend-search {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}
.recommend-picked {
  flex-wrap: wrap;
}
.recommend-search ~ .recommend-note {
  margin-top: 12px;
}
.recommend-song-list {
  display: grid;
  gap: 6px;
  max-height: 340px;
  overflow-y: auto;
  margin-top: 8px;
  padding: 4px;
}
.recommend-song {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 8px;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  text-align: left;
}
.recommend-song:disabled {
  opacity: 0.5;
}
.recommend-check {
  display: grid;
  place-items: center;
  flex: none;
  width: 18px;
  height: 18px;
  border: 1px solid var(--border);
  border-radius: 6px;
}
.recommend-check svg {
  width: 14px;
  height: 14px;
}
.recommend-song[aria-pressed='true'] .recommend-check {
  border-color: var(--recommend-tone);
}
.recommend-song-title,
.recommend-song-meta {
  display: block;
}
.recommend-song-title {
  font-weight: 500;
}
.recommend-song-meta {
  color: var(--muted-foreground);
  font-size: 12px;
}
.recommend-song-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 4px;
}
.recommend-results-header {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 14px;
}
.recommend-results-header h2 {
  font-size: 20px;
  font-weight: 600;
  scroll-margin-top: 16px;
}
.recommend-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 290px), 1fr));
  gap: 16px;
  align-items: start;
}
.recommend-artist {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  border-radius: var(--radius);
}
.recommend-artist:hover h3 {
  text-decoration: underline;
  text-underline-offset: 3px;
}
.recommend-artist-arrow {
  width: 16px;
  height: 16px;
  color: var(--muted-foreground);
  transition: transform var(--duration-fast) var(--ease-smooth-out);
}
@media (hover: hover) and (prefers-reduced-motion: no-preference) {
  .recommend-artist:hover .recommend-artist-arrow {
    transform: translate(2px, -2px);
  }
}
@media (prefers-reduced-motion: reduce) {
  .recommend-disclosure > summary svg,
  .recommend-artist-arrow {
    transition: none;
  }
}
.recommend-score {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) 4ch;
  align-items: center;
  gap: 8px;
}
.recommend-score strong {
  text-align: right;
}
.recommend-uses {
  display: grid;
  gap: 5px;
  font-size: 13px;
}
.recommend-uses li {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto auto;
  align-items: baseline;
  gap: 8px;
}
.recommend-song-use {
  display: flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  width: fit-content;
  max-width: 100%;
  border-radius: var(--radius);
}
button.recommend-song-use {
  cursor: pointer;
  text-align: left;
}
.recommend-song-use:is(:hover, :focus-visible):is(:any-link, button) {
  text-decoration: underline;
  text-underline-offset: 3px;
}
.recommend-song-use svg {
  width: 12px;
  height: 12px;
  flex: none;
  color: var(--muted-foreground);
}
.recommend-song-search {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  align-self: center;
  border-radius: var(--radius);
  color: var(--muted-foreground);
}
.recommend-song-search:is(:hover, :focus-visible) {
  background: var(--muted);
  color: var(--foreground);
}
.recommend-song-search svg {
  width: 13px;
  height: 13px;
}
.recommend-count {
  color: var(--muted-foreground);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
@media (min-width: 1024px) {
  .recommend-layout {
    grid-template-columns: minmax(0, 328px) minmax(0, 1fr);
  }
}
</style>
