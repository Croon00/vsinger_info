<script setup lang="ts">
import { computed, defineAsyncComponent, watchEffect } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ArrowLeft } from '@lucide/vue'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import SingerQuiz from '@/components/SingerQuiz.vue'
import TasteQuiz from '@/components/TasteQuiz.vue'

const props = defineProps<{
  game: 'singer' | 'taste' | 'room'
}>()

const router = useRouter()
const roomsEnabled = import.meta.env.DEV
const QuizRoom = roomsEnabled
  ? defineAsyncComponent(() => import('@/components/QuizRoom.vue'))
  : null

watchEffect(() => {
  if (props.game === 'room' && !roomsEnabled) router.replace('/games')
})

const title = computed(() => {
  if (props.game === 'singer') return '누가 불렀게?'
  if (props.game === 'room') return '같이 맞추기'
  return '취향 유형 테스트'
})
</script>

<template>
  <div class="page-container page-enter quiz-page">
    <Button as-child variant="ghost" class="back-link">
      <RouterLink to="/games">
        <ArrowLeft data-icon="inline-start" />
        게임 목록
      </RouterLink>
    </Button>
    <div class="page-heading">
      <div class="flex flex-wrap items-center gap-2.5">
        <h1>{{ title }}</h1>
        <Badge v-if="game === 'room'" variant="outline">로컬 베타</Badge>
      </div>
    </div>
    <SingerQuiz v-if="game === 'singer'" />
    <TasteQuiz v-else-if="game === 'taste'" />
    <component :is="QuizRoom" v-else-if="game === 'room' && QuizRoom" />
  </div>
</template>
