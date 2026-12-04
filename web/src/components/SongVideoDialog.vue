<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from 'vue'
import { ArrowUpRight, FileText, Minimize2 } from '@lucide/vue'
import type { ExploredSong } from '@/api/types'
import { api } from '@/api/client'
import { useResource } from '@/composables/useResource'
import { useEmbedTime } from '@/composables/useEmbedTime'
import { cn } from '@/lib/utils'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import LyricsLines from './LyricsLines.vue'
import ResourceState from './ResourceState.vue'
import CoverSiblingsList from './CoverSiblingsList.vue'

// `minimizable` shows a button that hands the song (and its current second) back to a docked
// player; `start` and `lyricsOpen` continue a song coming from there. `coverSiblings` lists the
// other covers of the same song beside the player; picking one emits `select`.
const props = defineProps<{
  song: ExploredSong | null
  start?: number
  minimizable?: boolean
  lyricsOpen?: boolean
  coverSiblings?: boolean
}>()
const emit = defineEmits<{
  close: []
  minimize: [seconds: number]
  ended: []
  select: [song: ExploredSong]
}>()
const player = useTemplateRef<HTMLIFrameElement>('player')
const { time } = useEmbedTime(player, () => emit('ended'))
const videoId = computed(() =>
  /^[A-Za-z0-9_-]{11}$/.test(props.song?.youtube_video_id ?? '')
    ? props.song!.youtube_video_id!
    : '',
)
const embedUrl = computed(() => {
  if (!videoId.value) return ''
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
// Lyrics open beside the player; they scroll on their own while the video keeps playing.
const recordingId = computed(() => props.song?.lyrics_recording_id ?? null)
const showLyrics = ref(false)
watch(
  () => props.song?.key,
  () => {
    showLyrics.value = Boolean(props.lyricsOpen && recordingId.value)
  },
  { immediate: true },
)
const siblingKey = computed(() =>
  props.coverSiblings && props.song?.key.startsWith('cover:') ? props.song.key : null,
)
const siblings = useResource(
  (signal) =>
    siblingKey.value ? api.coverSiblings(siblingKey.value, signal) : Promise.resolve(null),
  [siblingKey],
)
// Shown once the song is known and someone else (or another take) covered it too.
const showSiblings = computed(
  () => !showLyrics.value && !!siblingKey.value && (siblings.data.value?.items.length ?? 0) > 1,
)
const lyrics = useResource(
  (signal) =>
    showLyrics.value && recordingId.value
      ? api.lyrics(String(recordingId.value), signal)
      : Promise.resolve(null),
  [recordingId, showLyrics],
)
</script>
<template>
  <Dialog
    :open="Boolean(song && videoId)"
    @update:open="
      (open) => {
        if (!open) emit('close')
      }
    "
  >
    <DialogContent
      :class="
        cn(
          'song-video-dialog gap-0 overflow-hidden p-0 sm:max-w-[min(94vw,1200px)]',
          (showLyrics || showSiblings) && 'with-lyrics sm:max-w-[min(96vw,1600px)]',
        )
      "
    >
      <Button
        v-if="minimizable && videoId"
        variant="ghost"
        size="icon"
        class="absolute top-4 right-14 z-10"
        aria-label="옆에 작게 보기"
        title="옆에 작게 보기"
        @click="emit('minimize', time)"
      >
        <Minimize2 />
      </Button>
      <DialogHeader :class="cn('p-6', minimizable ? 'pr-28' : 'pr-16')">
        <DialogTitle>{{ song?.title_ko || song?.title || '영상 재생' }}</DialogTitle>
        <DialogDescription>{{ song?.artist_name }}</DialogDescription>
      </DialogHeader>
      <div class="song-video-body">
        <div v-if="song && embedUrl" class="song-video-player">
          <iframe
            ref="player"
            :key="videoId"
            :src="embedUrl"
            :title="`${song.title_ko || song.title} YouTube 재생`"
            class="block size-full"
            width="1280"
            height="720"
            allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
            allowfullscreen
            referrerpolicy="strict-origin-when-cross-origin"
          />
        </div>
        <section
          v-if="showSiblings && siblings.data.value"
          class="song-video-lyrics"
          aria-label="같은 곡의 다른 커버"
        >
          <div class="song-video-lyrics-scroll">
            <CoverSiblingsList :song-key="siblingKey!" @select="(item) => emit('select', item)" />
          </div>
        </section>
        <section v-if="showLyrics" class="song-video-lyrics" aria-label="가사">
          <div class="song-video-lyrics-scroll">
            <ResourceState
              :loading="lyrics.loading.value"
              :error="lyrics.error.value"
              @retry="lyrics.reload"
            >
              <div v-if="lyrics.data.value" class="lyrics-content">
                <LyricsLines :key="recordingId ?? ''" :lyrics="lyrics.data.value" />
              </div>
            </ResourceState>
          </div>
        </section>
      </div>
      <DialogFooter class="p-4">
        <Button
          v-if="recordingId"
          :variant="showLyrics ? 'secondary' : 'outline'"
          size="sm"
          :aria-pressed="showLyrics"
          @click="showLyrics = !showLyrics"
        >
          <FileText data-icon="inline-start" />
          {{ showLyrics ? '가사 닫기' : '가사 보기' }}
        </Button>
        <Button v-if="videoId" as-child variant="ghost" size="sm">
          <a
            :href="`https://www.youtube.com/watch?v=${videoId}`"
            target="_blank"
            rel="noopener noreferrer"
          >
            YouTube에서 보기
            <ArrowUpRight data-icon="inline-end" />
          </a>
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>
