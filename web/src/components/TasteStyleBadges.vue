<script setup lang="ts">
import { Badge } from '@/components/ui/badge'

defineProps<{ styles?: string[]; label: string }>()
</script>

<template>
  <div v-if="styles?.length" class="flex flex-wrap gap-1" role="group" :aria-label="label">
    <Badge v-for="style in styles" :key="style" variant="outline">{{ style }}</Badge>
  </div>
</template>
