<script setup lang="ts">
import { computed, type Component } from 'vue'
import { RouterLink } from 'vue-router'
import {
  Headphones,
  Sparkles,
  Trophy,
  Users,
} from '@lucide/vue'
import { Badge } from '@/components/ui/badge'
import { Card } from '@/components/ui/card'
import { Separator } from '@/components/ui/separator'
import {
  isFinished as isWorldcupFinished,
  load as loadWorldcup,
  progress as worldcupProgress,
} from '@/lib/worldcup'
import { QUESTIONS as TASTE_QUESTIONS, scoreAnswers, typeCode } from '@/lib/taste-quiz'

type GameId = 'singer' | 'worldcup' | 'taste'

interface GameProgress {
  badge: string
}

interface GameEntry {
  id: GameId
  category: string
  title: string
  description: string
  to: string
  icon: Component
  progress: GameProgress | null
}

const roomsEnabled = import.meta.env.DEV

function readSingerProgress(): GameProgress | null {
  try {
    const saved = JSON.parse(localStorage.getItem('utamowa-singer-quiz') ?? 'null') as {
      round?: { questions?: unknown[] }
      answers?: (number | null)[]
    } | null
    const total = saved?.round?.questions?.length ?? 0
    if (!total || !Array.isArray(saved?.answers) || saved.answers.length !== total) return null
    const answered = saved.answers.filter((value) => value != null).length
    if (answered >= total) return { badge: '결과 저장됨' }
    return { badge: `진행 중 · ${answered}/${total}문제` }
  } catch {
    return null
  }
}

function readWorldcupProgress(): GameProgress | null {
  const saved = loadWorldcup()
  if (!saved) return null
  if (isWorldcupFinished(saved)) return { badge: '우승 결과 저장됨' }
  const step = worldcupProgress(saved)
  return { badge: `진행 중 · ${step.round}` }
}

function readTasteProgress(): GameProgress | null {
  try {
    const saved = JSON.parse(localStorage.getItem('utamowa-taste-quiz') ?? 'null') as {
      started?: boolean
      answers?: (number | null)[]
    } | null
    if (
      !saved?.started ||
      !Array.isArray(saved.answers) ||
      saved.answers.length !== TASTE_QUESTIONS.length
    )
      return null
    const answered = saved.answers.filter((value) => value != null).length
    if (answered >= TASTE_QUESTIONS.length) {
      const code = typeCode(scoreAnswers(saved.answers))
      return { badge: `내 유형 · ${code}` }
    }
    return { badge: `진행 중 · ${answered}/${TASTE_QUESTIONS.length}문항` }
  } catch {
    return null
  }
}

const games = computed<GameEntry[]>(() => [
  {
    id: 'singer',
    category: '목소리 맞추기',
    title: '누가 불렀게?',
    description: '노래를 듣고 어떤 VTuber의 목소리인지 맞혀 보세요.',
    to: '/games/singer',
    icon: Headphones,
    progress: readSingerProgress(),
  },
  {
    id: 'worldcup',
    category: '이상형 토너먼트',
    title: '월드컵',
    description: '두 곡씩 비교하며 가장 좋아하는 노래를 뽑아 보세요.',
    to: '/games/worldcup',
    icon: Trophy,
    progress: readWorldcupProgress(),
  },
  {
    id: 'taste',
    category: '취향 분석',
    title: '취향 유형 테스트',
    description: '간단한 질문으로 노래 취향 유형과 닮은 VTuber를 알아보세요.',
    to: '/games/taste',
    icon: Sparkles,
    progress: readTasteProgress(),
  },
])
</script>

<template>
  <div class="page-container page-enter games-page">
    <div class="page-heading">
      <h1>게임</h1>
    </div>

    <ul class="games-list" aria-label="게임 목록">
      <li v-for="game in games" :key="game.id" class="games-list-item">
        <Card class="game-entry-card t-learn" :data-game="game.id">
          <div class="game-entry-icon" aria-hidden="true">
            <component :is="game.icon" />
          </div>

          <div class="game-entry-body">
            <div class="game-entry-meta">
              <span class="game-entry-category">{{ game.category }}</span>
              <Badge v-if="game.progress" variant="outline" class="game-entry-progress">
                {{ game.progress.badge }}
              </Badge>
            </div>
            <h2 class="game-entry-title">
              <RouterLink :to="game.to" class="game-entry-link">
                {{ game.title }}
              </RouterLink>
            </h2>
            <p class="game-entry-description">{{ game.description }}</p>
          </div>

          <span class="game-entry-chevron t-learn-chevron" aria-hidden="true">
            <svg viewBox="0 0 16 16" width="16" height="16" fill="none">
              <path
                class="t-learn-arm t-learn-arm-top"
                d="M6 4L10 8"
                stroke="currentColor"
                stroke-width="1.75"
                stroke-linecap="round"
              />
              <path
                class="t-learn-arm t-learn-arm-bot"
                d="M10 8L6 12"
                stroke="currentColor"
                stroke-width="1.75"
                stroke-linecap="round"
              />
            </svg>
          </span>
        </Card>
      </li>
    </ul>

    <section v-if="roomsEnabled" class="games-beta-section" aria-label="로컬 개발 베타 게임">
      <Separator class="my-6" />
      <Card class="game-entry-card game-entry-card--beta t-learn" data-game="room">
        <div class="game-entry-icon" aria-hidden="true">
          <Users />
        </div>

        <div class="game-entry-body">
          <div class="game-entry-meta">
            <span class="game-entry-category">멀티플레이</span>
            <Badge variant="outline" class="game-entry-progress">로컬 베타</Badge>
          </div>
          <h2 class="game-entry-title">
            <RouterLink to="/games/room" class="game-entry-link">같이 맞추기</RouterLink>
          </h2>
          <p class="game-entry-description">
            방 코드를 공유해 친구와 함께 오리지널 곡 제목을 맞혀 보세요.
          </p>
        </div>

        <span class="game-entry-chevron t-learn-chevron" aria-hidden="true">
          <svg viewBox="0 0 16 16" width="16" height="16" fill="none">
            <path
              class="t-learn-arm t-learn-arm-top"
              d="M6 4L10 8"
              stroke="currentColor"
              stroke-width="1.75"
              stroke-linecap="round"
            />
            <path
              class="t-learn-arm t-learn-arm-bot"
              d="M10 8L6 12"
              stroke="currentColor"
              stroke-width="1.75"
              stroke-linecap="round"
            />
          </svg>
        </span>
      </Card>
    </section>
  </div>
</template>
