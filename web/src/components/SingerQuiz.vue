<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  Headphones,
  Play,
  RotateCcw,
  Settings2,
  SkipForward,
  X,
} from '@lucide/vue'
import {
  clipEmbedUrl,
  singerPool,
  singerRound,
  type SingerDifficulty,
  type SingerQuestion,
  type SingerRound,
  type SingerSource,
} from '@/api/quiz'
import { useResource } from '@/composables/useResource'
import { displayName } from '@/lib/display-name'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import { Field, FieldGroup, FieldLabel } from '@/components/ui/field'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import QuizClipDialog, { type QuizClipTarget } from '@/components/QuizClipDialog.vue'

// Listening time before answering; the server sends the same per question (shorter for short songs).
const LISTEN_SECONDS: Record<SingerDifficulty, number> = { easy: 120, normal: 60, hard: 30 }
const SKIP_SECONDS = 30
const QUESTION_COUNTS = [10, 20, 30] as const
const DIFFICULTIES: { value: SingerDifficulty; label: string; hint: string }[] = [
  { value: 'easy', label: '쉬움', hint: '2분 동안 들려줘요. 보기는 아무 VTuber나 섞여요.' },
  {
    value: 'normal',
    label: '보통',
    hint: '1분 동안 들려줘요. 가능하면 같은 소속사 VTuber끼리 보기로 나와요.',
  },
  {
    value: 'hard',
    label: '어려움',
    hint: '30초만 들려줘요. 같은 곡을 부른 적 있는 VTuber가 보기로 나와요.',
  },
]
const SOURCES: { value: SingerSource; label: string; hint: string }[] = [
  { value: 'utawaku', label: '우타와꾸', hint: '노래 방송(우타와꾸)에서 부른 노래로 문제를 내요.' },
  {
    value: 'cover',
    label: '커버곡',
    hint: '본인 채널에 올린 커버 영상으로 문제를 내요. 인트로는 건너뛰고 들려줘요.',
  },
]
function questionKey(q: SingerQuestion) {
  return q.cover_id != null ? `cover-${q.cover_id}` : `performance-${q.performance_id}`
}
function songTitle(q: SingerQuestion) {
  return q.song ? q.song.title_ko || q.song.title : (q.video_title ?? '')
}
function listenLabel(seconds: number) {
  return seconds >= 60 && seconds % 60 === 0 ? `${seconds / 60}분` : `${seconds}초`
}
const GRADES = [
  { min: 10, name: '우타와꾸 고인물', text: '목소리만 듣고 다 맞혔어요. 진짜 고인물!' },
  { min: 8, name: '목소리 감별사', text: '거의 다 맞혔어요. 귀가 정말 좋네요.' },
  { min: 6, name: '열혈 리스너', text: '우타와꾸를 꽤 챙겨 듣는 편이네요.' },
  { min: 4, name: '우타와꾸 단골', text: '아는 목소리가 제법 있어요.' },
  { min: 0, name: '이제 막 입문', text: '새로 알게 된 VTuber의 방송을 들어 보세요.' },
]

const STORAGE_KEY = 'utamowa-singer-quiz'
interface Saved {
  round: SingerRound
  answers: (number | null)[]
  agencies: string[]
}
function load(): Saved | null {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as Saved | null
    if (saved?.round?.questions?.length && saved.answers.length === saved.round.questions.length)
      return saved
  } catch {
    /* start fresh */
  }
  return null
}
const run = ref<Saved | null>(load())
watch(
  run,
  (value) => {
    try {
      if (value) localStorage.setItem(STORAGE_KEY, JSON.stringify(value))
      else localStorage.removeItem(STORAGE_KEY)
    } catch {
      /* progress just is not remembered */
    }
  },
  { deep: true },
)

// Setup
const source = ref<SingerSource>(run.value?.round.source ?? 'utawaku')
const difficulty = ref<SingerDifficulty>(run.value?.round.difficulty ?? 'normal')
const agencies = ref<string[]>(run.value?.agencies ?? [])
const questionCount = ref<number>(run.value?.round.questions.length ?? 10)
const {
  data: pool,
  loading: poolLoading,
  error: poolError,
  reload: reloadPool,
} = useResource((signal) => singerPool(source.value, signal), [source])
// Only these agencies can be picked on their own (2026-12-01 user request); everyone else, including
// independents and agencies with one or two singers, is still asked under "all".
const SELECTABLE_AGENCIES = ['KAMITSUBAKI', 'RK Music', 'RIOT MUSIC', 'Re:AcT']
const agencyOptions = computed(() =>
  SELECTABLE_AGENCIES.flatMap((name) => pool.value?.agencies.find((a) => a.name === name) ?? []),
)
// Covers and setlists have different agency lists: drop picks the new type does not have.
watch(agencyOptions, (options) => {
  if (pool.value)
    agencies.value = agencies.value.filter((name) => options.some((a) => a.name === name))
})
// Picking an agency leaves "all"; clearing the last pick goes back to "all".
function toggleAgency(name: string) {
  agencies.value = agencies.value.includes(name)
    ? agencies.value.filter((value) => value !== name)
    : [...agencies.value, name]
}
const selectedArtists = computed(() =>
  agencies.value.length
    ? (pool.value?.agencies ?? [])
        .filter((agency) => agencies.value.includes(agency.name))
        .reduce((sum, agency) => sum + agency.artist_count, 0)
    : (pool.value?.artist_count ?? 0),
)
const starting = ref(false)
const startError = ref('')
async function begin() {
  starting.value = true
  startError.value = ''
  try {
    const round = await singerRound({
      difficulty: difficulty.value,
      agencies: agencies.value,
      count: questionCount.value,
      source: source.value,
    })
    if (!round.questions.length) throw new Error('문제를 만들 수 있는 가창 기록이 없어요.')
    clip.value = null
    run.value = { round, answers: round.questions.map(() => null), agencies: [...agencies.value] }
    resetListening()
  } catch (e) {
    startError.value = e instanceof Error ? e.message : '문제를 불러오지 못했어요.'
  } finally {
    starting.value = false
  }
}
function quit() {
  clip.value = null
  run.value = null
}

// Play
const index = computed(() => run.value?.answers.findIndex((answer) => answer == null) ?? -1)
const reviewing = ref<number | null>(null) // index of the question whose answer is being shown
const current = computed(() => {
  if (!run.value) return null
  const at = reviewing.value ?? index.value
  return at >= 0 ? { at, question: run.value.round.questions[at]! } : null
})
const answered = computed(() =>
  current.value ? (run.value?.answers[current.value.at] ?? null) : null,
)
const correctCount = computed(
  () =>
    run.value?.answers.filter((answer, i) => answer === run.value!.round.questions[i]!.answer_id)
      .length ?? 0,
)
const finished = computed(() => Boolean(run.value) && index.value === -1 && reviewing.value == null)
const total = computed(() => run.value?.round.questions.length ?? 0)
const grade = computed(() => {
  const scaled = total.value ? Math.round((correctCount.value / total.value) * 10) : 0
  return GRADES.find((g) => scaled >= g.min)!
})

const listening = ref(false)
const offset = ref(0)
const replay = ref(0)
const showVideo = ref(false)
function resetListening() {
  listening.value = false
  offset.value = 0
  replay.value = 0
}
const listeningWindow = computed(() => {
  const q = current.value?.question
  if (!q) return null
  const length = q.listen_seconds ?? LISTEN_SECONDS[run.value?.round.difficulty ?? 'normal']
  const clipStart = q.clip_start_seconds ?? q.start_seconds
  const end = q.playback_end_seconds ?? q.end_seconds ?? clipStart + length
  const start = clipStart + offset.value
  return {
    start,
    seconds: Math.max(1, Math.min(length, end - start)),
    skip: Math.min(SKIP_SECONDS, Math.max(0, end - length - start)),
  }
})
const embed = computed(() => {
  const q = current.value?.question
  const clip = listeningWindow.value
  if (!q || !clip) return ''
  // After answering, keep playing freely; before, only the listening window.
  return clipEmbedUrl(q.video_id, clip.start, answered.value == null ? clip.seconds : undefined)
})
function listen() {
  listening.value = true
  replay.value++
}
function skipAhead() {
  const skip = listeningWindow.value?.skip
  if (!skip) return
  offset.value += skip
  listen()
}
function choose(artistId: number) {
  if (!run.value || !current.value || answered.value != null) return
  // Pin the question first: recording the answer moves `index` on to the next one.
  const at = current.value.at
  reviewing.value = at
  run.value.answers[at] = artistId
  listening.value = true
}
function next() {
  reviewing.value = null
  resetListening()
}
function choiceState(artistId: number) {
  if (answered.value == null || !current.value) return ''
  if (artistId === current.value.question.answer_id) return 'correct'
  return artistId === answered.value ? 'wrong' : 'dim'
}
function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleDateString('ko-KR') : ''
}
function answerName(i: number) {
  const q = run.value!.round.questions[i]!
  const artist = q.choices.find((c) => c.id === q.answer_id)!
  return displayName(artist.name, artist.name_ko)
}
const clip = ref<QuizClipTarget | null>(null)
function openClip(question: SingerQuestion, i: number) {
  clip.value = {
    title: songTitle(question),
    subtitle: [
      answerName(i),
      question.song?.original_artist ? `원곡 ${question.song.original_artist}` : '',
    ]
      .filter(Boolean)
      .join(' · '),
    archiveId: question.archive_id ?? null,
    videoId: question.video_id,
    start: question.start_seconds,
  }
}
</script>

<template>
  <section v-if="!run" class="quiz-intro" aria-label="누가 불렀게 설정">
    <p class="quiz-lead">
      {{ source === 'cover' ? '커버 영상' : '우타와꾸 방송' }}에서 노래의 앞·중간·끝부분 중 한 곳을
      난이도에 따라 2분·1분·30초 들려 드려요. 4명 중 누가 부른 건지 맞혀 보세요. 10·20·30문제 중
      골라 풀면 정답률로 등급이 나와요.
    </p>
    <FieldGroup class="worldcup-fields">
      <Field>
        <FieldLabel>문제 유형</FieldLabel>
        <ToggleGroup
          type="single"
          variant="outline"
          :model-value="source"
          aria-label="문제 유형"
          @update:model-value="(value) => value && (source = value as SingerSource)"
        >
          <ToggleGroupItem v-for="option in SOURCES" :key="option.value" :value="option.value">
            {{ option.label }}
          </ToggleGroupItem>
        </ToggleGroup>
        <p class="worldcup-hint">
          {{ SOURCES.find((option) => option.value === source)?.hint }}
        </p>
      </Field>
      <Field>
        <FieldLabel>난이도</FieldLabel>
        <ToggleGroup
          type="single"
          variant="outline"
          :model-value="difficulty"
          aria-label="난이도"
          @update:model-value="(value) => value && (difficulty = value as SingerDifficulty)"
        >
          <ToggleGroupItem v-for="option in DIFFICULTIES" :key="option.value" :value="option.value">
            {{ option.label }}
          </ToggleGroupItem>
        </ToggleGroup>
        <p class="worldcup-hint">
          {{ DIFFICULTIES.find((option) => option.value === difficulty)?.hint }}
        </p>
      </Field>
      <Field>
        <FieldLabel>문제 수</FieldLabel>
        <ToggleGroup
          type="single"
          variant="outline"
          :model-value="String(questionCount)"
          aria-label="문제 수"
          @update:model-value="(value) => value && (questionCount = Number(value))"
        >
          <ToggleGroupItem v-for="n in QUESTION_COUNTS" :key="n" :value="String(n)">
            {{ n }}문제
          </ToggleGroupItem>
        </ToggleGroup>
        <p v-if="!poolLoading && selectedArtists < questionCount" class="worldcup-hint">
          고른 범위의 VTuber가 {{ selectedArtists }}명이라 같은 VTuber가 여러 번 나올 수 있어요.
        </p>
      </Field>
      <Field>
        <FieldLabel id="singer-quiz-agency">출제 범위</FieldLabel>
        <div class="quiz-agency-chips" role="group" aria-labelledby="singer-quiz-agency">
          <button
            type="button"
            class="quiz-agency-chip"
            :aria-pressed="agencies.length === 0"
            :disabled="poolLoading || !!poolError"
            @click="agencies = []"
          >
            <Check v-if="agencies.length === 0" class="quiz-agency-check" aria-hidden="true" />
            전체
            <span class="quiz-agency-count">{{ pool?.artist_count ?? 0 }}명</span>
          </button>
          <button
            v-for="agency in agencyOptions"
            :key="agency.name"
            type="button"
            class="quiz-agency-chip"
            :aria-pressed="agencies.includes(agency.name)"
            @click="toggleAgency(agency.name)"
          >
            <Check
              v-if="agencies.includes(agency.name)"
              class="quiz-agency-check"
              aria-hidden="true"
            />
            {{ agency.name }}
            <span class="quiz-agency-count">{{ agency.artist_count }}명</span>
          </button>
        </div>
        <p class="worldcup-hint">
          <template v-if="poolLoading">출제할 수 있는 VTuber를 세는 중…</template>
          <template v-else-if="poolError">
            {{ poolError }}
            <Button variant="link" size="sm" @click="reloadPool">다시 시도</Button>
          </template>
          <template v-else>
            혼자 부른 공개 {{ source === 'cover' ? '커버 영상이' : '우타와꾸 기록이' }}
            {{ pool?.min_performances }}{{ source === 'cover' ? '개' : '곡' }} 이상인 VTuber
            {{ selectedArtists }}명 중에서 출제해요. 소속사를 여러 곳 고를 수 있어요.
          </template>
        </p>
      </Field>
    </FieldGroup>
    <div class="worldcup-start">
      <Button size="lg" :disabled="starting || poolLoading || selectedArtists < 4" @click="begin">
        <Headphones data-icon="inline-start" />
        {{ starting ? '문제 준비 중…' : `${questionCount}문제 시작하기` }}
      </Button>
      <p v-if="startError" class="worldcup-pool" role="alert">{{ startError }}</p>
      <p v-else-if="!poolLoading && selectedArtists < 4" class="worldcup-pool">
        VTuber가 4명 이상 되도록 범위를 넓혀 주세요.
      </p>
    </div>
  </section>

  <section v-else-if="current" class="quiz-play" aria-label="누가 불렀게 문제">
    <div class="quiz-status">
      <p class="quiz-label">Q{{ current.at + 1 }} / {{ total }} · 맞힌 문제 {{ correctCount }}</p>
      <Button variant="ghost" size="sm" @click="quit">
        <X data-icon="inline-start" />
        그만두기
      </Button>
    </div>
    <div
      class="worldcup-progress"
      role="progressbar"
      :aria-valuenow="current.at"
      :aria-valuemin="0"
      :aria-valuemax="total"
      :aria-label="`전체 ${total}문제 중 ${current.at}문제 완료`"
    >
      <span :style="{ width: `${((current.at + (answered != null ? 1 : 0)) / total) * 100}%` }" />
    </div>

    <h2 class="quiz-question">
      <template v-if="current.question.song">
        「{{ displayName(current.question.song.title, current.question.song.title_ko) }}」
      </template>
      <template v-else-if="answered != null">「{{ current.question.video_title }}」</template>
      <span>누가 불렀을까요?</span>
    </h2>
    <p class="quiz-muted">
      <template v-if="current.question.song">
        원곡 {{ current.question.song.original_artist ?? '미상' }}
      </template>
      <template v-else-if="answered == null">곡 제목은 답한 뒤 알려 드려요</template>
    </p>

    <div class="quiz-listen">
      <div class="quiz-listen-media">
        <iframe
          v-if="listening"
          :key="`${questionKey(current.question)}-${replay}`"
          :src="embed"
          title="노래 듣기"
          allow="autoplay; encrypted-media; picture-in-picture"
          referrerpolicy="strict-origin-when-cross-origin"
        />
        <div
          v-if="answered == null && !showVideo"
          class="quiz-listen-cover"
          :class="{ playing: listening }"
        >
          <Headphones class="size-10" aria-hidden="true" />
          <p v-if="listening">{{ listenLabel(listeningWindow?.seconds ?? 0) }} 동안 들어 보세요</p>
          <p v-else>버튼을 누르면 노래가 시작돼요</p>
          <span class="quiz-wave" aria-hidden="true">
            <i />
            <i />
            <i />
            <i />
            <i />
          </span>
        </div>
      </div>
      <div v-if="answered == null" class="quiz-listen-actions">
        <Button v-if="!listening" size="lg" @click="listen">
          <Play data-icon="inline-start" />
          듣기
        </Button>
        <template v-else>
          <Button variant="outline" size="sm" @click="listen">
            <RotateCcw data-icon="inline-start" />
            다시 듣기
          </Button>
          <Button variant="outline" size="sm" :disabled="!listeningWindow?.skip" @click="skipAhead">
            <SkipForward data-icon="inline-start" />
            뒤 구간 듣기
          </Button>
        </template>
        <Button variant="ghost" size="sm" @click="showVideo = !showVideo">
          <component :is="showVideo ? EyeOff : Eye" data-icon="inline-start" />
          {{ showVideo ? '화면 가리기' : '화면 보기 (재생이 안 될 때)' }}
        </Button>
      </div>
    </div>

    <div class="quiz-choices">
      <button
        v-for="choice in current.question.choices"
        :key="choice.id"
        type="button"
        class="quiz-choice"
        :class="choiceState(choice.id)"
        :disabled="answered != null"
        @click="choose(choice.id)"
      >
        <Avatar class="quiz-avatar">
          <AvatarImage v-if="choice.avatar_url" :src="choice.avatar_url" alt="" />
          <AvatarFallback>{{ choice.name.slice(0, 1) }}</AvatarFallback>
        </Avatar>
        <span class="min-w-0">
          <span class="quiz-choice-name">{{ displayName(choice.name, choice.name_ko) }}</span>
          <span v-if="choice.agency" class="quiz-muted">{{ choice.agency }}</span>
        </span>
        <Check v-if="choiceState(choice.id) === 'correct'" class="quiz-choice-mark" />
        <X v-else-if="choiceState(choice.id) === 'wrong'" class="quiz-choice-mark" />
      </button>
    </div>

    <div v-if="answered != null" class="quiz-feedback" role="status">
      <p :class="answered === current.question.answer_id ? 'quiz-correct' : 'quiz-wrong'">
        {{
          answered === current.question.answer_id
            ? '정답이에요!'
            : `아쉬워요. 정답은 ${answerName(current.at)}`
        }}
      </p>
      <p v-if="current.question.archive_id != null" class="quiz-muted">
        {{ formatDate(current.question.broadcast_at) }} 방송 ·
        <RouterLink :to="`/lives/${current.question.archive_id}`" class="underline">
          이 방송 세트리스트
        </RouterLink>
      </p>
      <p v-else class="quiz-muted">
        {{ formatDate(current.question.broadcast_at) }} 공개 ·
        <a
          :href="`https://www.youtube.com/watch?v=${current.question.video_id}`"
          target="_blank"
          rel="noopener noreferrer"
          class="underline"
        >
          이 커버 영상
        </a>
      </p>
      <Button size="lg" @click="next">
        {{ current.at + 1 < total ? '다음 문제' : '결과 보기' }}
        <ArrowRight data-icon="inline-end" />
      </Button>
    </div>
  </section>

  <section v-else-if="finished && run" class="quiz-result" aria-label="누가 불렀게 결과">
    <article class="quiz-type-card">
      <p class="quiz-label">
        {{ total }}문제 중 {{ correctCount }}문제 정답 · 정답률
        {{ Math.round((correctCount / total) * 100) }}%
      </p>
      <h2 class="quiz-type-code">{{ grade.name }}</h2>
      <p class="quiz-type-description">{{ grade.text }}</p>
    </article>
    <ol class="quiz-songs">
      <li
        v-for="(question, i) in run.round.questions"
        :key="questionKey(question)"
        class="quiz-song answer-row"
      >
        <span :class="run.answers[i] === question.answer_id ? 'quiz-correct' : 'quiz-wrong'">
          <Check v-if="run.answers[i] === question.answer_id" aria-label="정답" />
          <X v-else aria-label="오답" />
        </span>
        <div class="min-w-0">
          <p class="quiz-song-title">{{ songTitle(question) }}</p>
          <p class="quiz-muted">{{ answerName(i) }}</p>
        </div>
        <Button size="sm" variant="outline" @click="openClip(question, i)">
          <Play data-icon="inline-start" />
          다시 듣기
        </Button>
      </li>
    </ol>
    <div class="quiz-result-actions">
      <Button size="lg" :disabled="starting" @click="begin">
        <RotateCcw data-icon="inline-start" />
        다시 풀기
      </Button>
      <Button size="lg" variant="outline" @click="quit">
        <Settings2 data-icon="inline-start" />
        설정 바꾸기
      </Button>
    </div>
    <p v-if="startError" class="worldcup-pool" role="alert">{{ startError }}</p>
  </section>
  <QuizClipDialog :clip="clip" @close="clip = null" />
</template>
