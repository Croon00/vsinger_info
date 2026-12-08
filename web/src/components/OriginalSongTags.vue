<script setup lang="ts">
import { computed } from 'vue'
import type { ExploredSong, MusicTagOptions } from '@/api/types'
import { Badge } from '@/components/ui/badge'

const props = defineProps<{ song: ExploredSong; options?: MusicTagOptions | null }>()
const source = computed(() => props.song.music_tag_sources?.[0])

function tagLabel(dimension: 'genres' | 'moods', value: string) {
  return props.options?.[dimension]?.find((option) => option.value === value)?.label ?? value
}
</script>

<template>
  <div role="group" aria-label="곡 분류 태그" class="flex flex-wrap items-center gap-1.5">
    <Badge v-for="tag in song.genres" :key="`genre-${tag}`" variant="secondary">
      <span class="sr-only">장르</span>
      {{ tagLabel('genres', tag) }}
    </Badge>
    <Badge v-for="tag in song.moods" :key="`mood-${tag}`" variant="outline">
      <span class="sr-only">분위기</span>
      {{ tagLabel('moods', tag) }}
    </Badge>
    <template v-if="song.audio_tags?.length">
      <span class="text-xs text-muted-foreground">음원 분석 추정</span>
      <Badge
        v-for="tag in song.audio_tags"
        :key="`audio-${tag.value}`"
        variant="outline"
        class="max-w-full whitespace-normal wrap-break-word"
      >
        {{ tag.label }}
      </Badge>
    </template>
    <span
      v-if="!song.genres?.length && !song.moods?.length && !song.audio_tags?.length"
      class="text-xs text-muted-foreground"
    >
      미분류
    </span>
    <a
      v-if="source"
      :href="source.source_url"
      :title="source.excerpt"
      target="_blank"
      rel="noopener noreferrer"
      class="text-xs text-muted-foreground underline"
    >
      {{ source.basis === 'audio_analysis' ? '음원 분석 근거' : '분류 근거' }}
    </a>
  </div>
</template>
