<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useEventListener, useIntersectionObserver } from '@vueuse/core'
import { Pause, Play, RotateCcw } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { useRecapLanguage } from '@/composables/useRecapLanguage'
import { loadYouTube, type YouTubePlayer } from '@/lib/youtube'

const { t } = useRecapLanguage()
const videoId = '0jNRwkn-VyA' // HACHI — 透明軌道
const host = ref<HTMLElement>()
const state = ref<'loading' | 'paused' | 'playing' | 'failed'>('loading')
const action = computed(() => {
  if (state.value === 'failed') return t('retryMusic')
  if (state.value === 'loading') return t('musicLoading')
  return t(state.value === 'playing' ? 'pauseMusic' : 'playMusic')
})
let player: YouTubePlayer | undefined
let generation = 0
let timeout: ReturnType<typeof setTimeout>
let visible = false
let autoStart = true
let blocked = false

function dispose() {
  generation++
  clearTimeout(timeout)
  player?.destroy()
  player = undefined
}

function fail() {
  dispose()
  state.value = 'failed'
}

function playWhenVisible() {
  if (!visible || document.hidden) return
  if (autoStart && state.value === 'paused') {
    autoStart = false
    player?.playVideo()
  }
}
function start() {
  if (blocked) toggle()
}
defineExpose({ start })

useIntersectionObserver(
  host,
  ([entry]) => {
    visible = entry.intersectionRatio > 0.5
    playWhenVisible()
  },
  { threshold: [0, 0.51, 1] },
)

async function setup() {
  dispose()
  state.value = 'loading'
  autoStart = true
  blocked = false
  const current = generation
  await nextTick()
  try {
    const yt = await loadYouTube()
    if (current !== generation || !host.value) return
    const target = document.createElement('div')
    host.value.replaceChildren(target)
    timeout = setTimeout(fail, 15000)
    player = new yt.Player(target, {
      width: '100%',
      height: '100%',
      videoId,
      playerVars: { playsinline: 1, rel: 0, loop: 1, playlist: videoId, origin: location.origin },
      events: {
        onReady() {
          if (current !== generation) return
          clearTimeout(timeout)
          player?.setVolume?.(25)
          state.value = 'paused'
          playWhenVisible()
        },
        onAutoplayBlocked() {
          if (current !== generation) return
          clearTimeout(timeout)
          autoStart = false
          blocked = true
          state.value = 'paused'
        },
        onStateChange({ data }) {
          if (current !== generation) return
          if (data === 1) {
            clearTimeout(timeout)
            blocked = false
            autoStart = false
            state.value = 'playing'
            if (document.hidden) player?.pauseVideo()
          } else if (data === 2) {
            clearTimeout(timeout)
            state.value = 'paused'
          } else if (data === 0) {
            state.value = 'paused'
            autoStart = true
            playWhenVisible()
          }
        },
        onError() {
          if (current !== generation) return
          fail()
        },
      },
    })
  } catch {
    if (current === generation) fail()
  }
}

function toggle() {
  if (state.value === 'failed') return void setup()
  autoStart = false
  blocked = false
  if (state.value === 'playing') player?.pauseVideo()
  else player?.playVideo()
}

useEventListener(document, 'visibilitychange', () => {
  if (document.hidden) {
    if (state.value === 'playing') {
      autoStart = true
      player?.pauseVideo()
    }
  } else {
    playWhenVisible()
  }
})
onMounted(setup)
onBeforeUnmount(dispose)
</script>

<template>
  <aside class="recap-music" :aria-label="t('soundtrack')">
    <div v-show="state !== 'failed'" ref="host" class="recap-music-video" />
    <div class="recap-music-info">
      <div>
        <strong class="block text-sm" lang="ja">透明軌道</strong>
        <span class="block text-xs text-muted-foreground">HACHI</span>
        <span v-if="state === 'failed'" class="text-xs">{{ t('musicUnavailable') }}</span>
      </div>
      <Button size="icon-lg" :disabled="state === 'loading'" :aria-label="action" :title="action" @click="toggle">
        <RotateCcw v-if="state === 'failed'" />
        <Pause v-else-if="state === 'playing'" />
        <Play v-else />
      </Button>
    </div>
  </aside>
</template>
