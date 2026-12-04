<script setup lang="ts">
import { computed, watch } from 'vue'
import type { ExploredSong } from '@/api/types'
import { api } from '@/api/client'
import { useResource } from '@/composables/useResource'
import { displayName } from '@/lib/display-name'
import { formatSubscribers } from '@/lib/subscribers'
import { formatDate } from '@/lib/dates'
import ResourceState from './ResourceState.vue'

// Covers of the same song as `songKey` (matched from video titles), most viewed first. The playing
// cover is highlighted; picking another emits `select`. `found` reports whether there is anything
// besides the current cover, so a parent can hide an empty column.
const props = defineProps<{ songKey: string; showEmpty?: boolean }>()
const emit = defineEmits<{ select: [song: ExploredSong]; found: [value: boolean] }>()
const { data, loading, error, reload } = useResource(
  (signal) => api.coverSiblings(props.songKey, signal),
  [() => props.songKey],
)
const hasOthers = computed(() => (data.value?.items.length ?? 0) > 1)
watch(hasOthers, (value) => emit('found', value), { immediate: true })
const songLabel = computed(() => {
  const value = data.value
  if (!value?.song_title) return ''
  return value.song_title_ko && value.song_title_ko !== value.song_title
    ? `${value.song_title} · ${value.song_title_ko}`
    : value.song_title
})
</script>

<template>
  <ResourceState
    :loading="loading"
    :error="error"
    :empty="showEmpty && !hasOthers"
    title="같은 곡의 다른 커버가 없어요"
    description="영상 제목에서 곡을 확인한 커버끼리 묶어 보여 줘요."
    @retry="reload"
  >
    <div v-if="data && hasOthers" class="cover-siblings">
      <h3 class="cover-siblings-title">
        같은 곡 커버 {{ data.items.length }}개
        <span v-if="songLabel">{{ songLabel }}</span>
      </h3>
      <ul>
        <li v-for="item in data.items" :key="item.key">
          <button
            type="button"
            :class="['cover-sibling', { active: item.key === songKey }]"
            :aria-current="item.key === songKey ? 'true' : undefined"
            :disabled="!item.youtube_video_id"
            @click="item.key !== songKey && emit('select', item)"
          >
            <img
              v-if="item.youtube_video_id"
              :src="`https://i.ytimg.com/vi/${item.youtube_video_id}/mqdefault.jpg`"
              alt=""
              loading="lazy"
              width="112"
              height="63"
            />
            <span class="cover-sibling-copy">
              <strong>{{ displayName(item.artist_name, item.artist_name_ko) }}</strong>
              <span class="cover-sibling-title">{{ item.title }}</span>
              <span>
                <template v-if="item.view_count != null">
                  {{ formatSubscribers(item.view_count) }}회
                </template>
                <template v-if="item.published_at">· {{ formatDate(item.published_at) }}</template>
              </span>
            </span>
          </button>
        </li>
      </ul>
    </div>
  </ResourceState>
</template>
