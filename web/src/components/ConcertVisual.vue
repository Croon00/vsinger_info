<script setup lang="ts">
import { ref } from 'vue'
import type { Artist, Concert } from '@/api/types'
import ArtistAvatar from '@/components/ArtistAvatar.vue'
defineProps<{ concert: Concert; artist?: Artist; large?: boolean }>()
const failed = ref('')
</script>

<template>
  <img
    v-if="concert.key_visual_url && concert.key_visual_url !== failed"
    :src="concert.key_visual_url"
    :alt="large ? concert.title + ' 키비주얼' : ''"
    loading="lazy"
    referrerpolicy="no-referrer"
    :class="
      large
        ? 'max-h-[36dvh] w-full rounded-xl object-contain'
        : 'size-16 shrink-0 rounded-xl object-cover sm:w-28'
    "
    @error="failed = concert.key_visual_url ?? ''"
  />
  <ArtistAvatar v-else :artist="artist" class="size-9" />
</template>
