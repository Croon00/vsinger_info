<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from 'vue'
import { ArrowUpRight, Maximize2, X } from '@lucide/vue'
import type { ExploredSong } from '@/api/types'
import { api } from '@/api/client'
import { useResource } from '@/composables/useResource'
import { useEmbedTime } from '@/composables/useEmbedTime'
import { displayName } from '@/lib/display-name'
import { formatTime } from '@/lib/dates'
import { Button } from '@/components/ui/button'
import ResourceState from './ResourceState.vue'

// Utawaku stream docked beside the 弾き語り/アカペラ stream list, like the original-song lyrics
// panel: the stream's setlist takes the lyrics' place and scrolls inside the panel. Picking a song
// plays the stream from that song's start; `expand` hands the current second to the large player.
const props = defineProps<{ song: ExploredSong; start?: number }>()
const emit = defineEmits<{ close: []; expand: [seconds: number]; ended: [] }>()
const player = useTemplateRef<HTMLIFrameElement>('player')
const { time } = useEmbedTime(player, () => emit('ended'))
const seek = ref(props.start ?? 0)
// A new iframe per pick so the embed starts at that second.
const seekVersion = ref(0)
watch(
  () => props.song.key,
  () => {
    seek.value = props.start ?? 0
  },
)
const videoId = computed(() =>
  /^[A-Za-z0-9_-]{11}$/.test(props.song.youtube_video_id ?? '') ? props.song.youtube_video_id! : '',
)
const embedUrl = computed(() => {
  const params = new URLSearchParams({
    autoplay: '1',
    playsinline: '1',
    rel: '0',
    enablejsapi: '1',
    origin: window.location.origin,
  })
  if (seek.value >= 1) params.set('start', String(Math.floor(seek.value)))
  return `https://www.youtube.com/embed/${videoId.value}?${params}`
})
const archiveId = computed(() => props.song.archive_id)
const { data, loading, error, reload } = useResource(
  (signal) => (archiveId.value ? api.live(String(archiveId.value), signal) : Promise.resolve(null)),
  [archiveId],
)
// The song being played: the last one that started before the current second.
const current = computed(
  () =>
    data.value?.performances
      .slice()
      .reverse()
      .find((p) => p.start_seconds <= time.value)?.id,
)
function play(seconds: number) {
  seek.value = seconds
  seekVersion.value++
}
</script>

<template>
  <aside class="original-lyrics-panel" aria-label="재생 중인 방송과 세트리스트">
    <header class="original-lyrics-panel-head">
      <div class="min-w-0">
        <h3>{{ song.title }}</h3>
        <p>{{ displayName(song.artist_name, song.artist_name_ko) }}</p>
      </div>
      <div class="flex flex-none items-center">
        <Button
          v-if="videoId"
          variant="ghost"
          size="icon"
          aria-label="크게 보기"
          title="크게 보기"
          @click="emit('expand', time)"
        >
          <Maximize2 />
        </Button>
        <Button variant="ghost" size="icon" aria-label="방송 패널 닫기" @click="emit('close')">
          <X />
        </Button>
      </div>
    </header>
    <div v-if="videoId" class="original-lyrics-panel-player">
      <iframe
        ref="player"
        :key="`${videoId}-${seekVersion}`"
        :src="embedUrl"
        :title="`${song.title} YouTube 재생`"
        width="640"
        height="360"
        allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
        allowfullscreen
        referrerpolicy="strict-origin-when-cross-origin"
      />
    </div>
    <div class="original-lyrics-panel-body">
      <ResourceState
        :loading="loading"
        :error="error"
        :empty="!data?.performances.length"
        title="수집된 세트리스트가 없어요"
        description="방송은 위에서 처음부터 볼 수 있어요."
        @retry="reload"
      >
        <div v-if="data" class="live-setlist">
          <h3 class="cover-siblings-title">
            세트리스트 {{ data.performances.length }}곡
            <RouterLink :to="`/lives/${data.id}`" class="live-setlist-link">
              방송 페이지
              <ArrowUpRight aria-hidden="true" />
            </RouterLink>
          </h3>
          <ol>
            <li v-for="(performance, index) in data.performances" :key="performance.id">
              <button
                type="button"
                :class="['live-setlist-item', { active: performance.id === current }]"
                :aria-current="performance.id === current ? 'true' : undefined"
                @click="play(performance.start_seconds)"
              >
                <span class="live-setlist-index">{{ index + 1 }}</span>
                <span class="live-setlist-copy">
                  <strong>{{ performance.song_title }}</strong>
                  <span v-if="performance.original_artist">
                    {{ displayName(performance.original_artist, performance.original_artist_ko) }}
                  </span>
                </span>
                <span class="live-setlist-time">{{ formatTime(performance.start_seconds) }}</span>
              </button>
            </li>
          </ol>
        </div>
      </ResourceState>
    </div>
  </aside>
</template>
