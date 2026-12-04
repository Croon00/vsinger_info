<script setup lang="ts">
import { computed, useTemplateRef } from 'vue'
import { Maximize2, X } from '@lucide/vue'
import type { ExploredSong } from '@/api/types'
import { useEmbedTime } from '@/composables/useEmbedTime'
import { displayName } from '@/lib/display-name'
import { Button } from '@/components/ui/button'
import CoverSiblingsList from './CoverSiblingsList.vue'

// Cover player docked beside the cover list, like the original-song lyrics panel: the other covers
// of the same song take the lyrics' place and scroll inside the panel. `start` continues a cover
// coming back from the large player, `expand` hands the current second to it and `select` plays
// another cover of the same song.
const props = defineProps<{ song: ExploredSong; start?: number }>()
const emit = defineEmits<{
  close: []
  expand: [seconds: number]
  ended: []
  select: [song: ExploredSong]
}>()
const player = useTemplateRef<HTMLIFrameElement>('player')
const { time } = useEmbedTime(player, () => emit('ended'))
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
  if (props.start && props.start >= 1) params.set('start', String(Math.floor(props.start)))
  return `https://www.youtube.com/embed/${videoId.value}?${params}`
})
</script>

<template>
  <aside class="original-lyrics-panel" aria-label="재생 중인 커버와 같은 곡의 다른 커버">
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
        <Button variant="ghost" size="icon" aria-label="커버 패널 닫기" @click="emit('close')">
          <X />
        </Button>
      </div>
    </header>
    <div v-if="videoId" class="original-lyrics-panel-player">
      <iframe
        ref="player"
        :key="videoId"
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
      <CoverSiblingsList :song-key="song.key" show-empty @select="(item) => emit('select', item)" />
    </div>
  </aside>
</template>
