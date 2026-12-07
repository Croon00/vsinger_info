<script setup lang="ts">
// "같이 맞추기": friends join a room by code or invite link and hear the same original-song MV
// clip at the same time. Chat mode: type the title; the first correct answer scores (faster scores
// more) and reveals it, wrong guesses stay in the chat. Choice mode: pick one of four titles; every
// correct pick scores when time runs out. Nothing is saved.
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowRight,
  Check,
  Copy,
  Crown,
  DoorOpen,
  Headphones,
  LogOut,
  Play,
  RotateCcw,
  Search,
  Send,
  SlidersHorizontal,
  Users,
  Volume2,
  VolumeX,
  WifiOff,
  X,
} from '@lucide/vue'
import {
  ROOM_CHAT_MAX,
  ROOM_DIFFICULTIES,
  ROOM_DIFFICULTY_HINTS,
  ROOM_GENRES,
  ROOM_GROUPS,
  ROOM_MAX_ARTISTS,
  ROOM_BASE_POINTS,
  ROOM_PART_LABELS,
  ROOM_PART_POINTS,
  ROOM_SOURCES,
  ROOM_TARGETS,
  roomSource,
  ROOM_COUNTS,
  ROOM_LISTEN_SECONDS,
  ROOM_CHOICE_ONLY_LISTEN,
  ROOM_MODES,
  ROOM_MAX_PLAYERS,
  ROOM_NAME_MAX,
  roomInviteUrl,
  roomPool,
  type RoomFoundKind,
  type RoomDifficulty,
  type RoomGenre,
  type RoomOption,
  type RoomPoolArtist,
  type RoomSettings,
} from '@/api/quiz-room'
import { displayName } from '@/lib/display-name'
import { playRoomSound } from '@/lib/room-sounds'
import {
  groupState,
  isArtistPicked,
  pickedInGroup,
  scopeTitleCount,
  toggleArtist as nextArtistScope,
  toggleGroup as nextGroupScope,
  type RoomScope,
} from '@/lib/quiz-room-scope'
import { isMock } from '@/api/config'
import { useResource } from '@/composables/useResource'
import { useQuizRoom } from '@/composables/useQuizRoom'
import RoomClipPlayer from '@/components/RoomClipPlayer.vue'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { Button } from '@/components/ui/button'
import { Field, FieldGroup, FieldLabel } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'

const NAME_KEY = 'utamowa-room-name'
const SOUND_KEY = 'utamowa-room-sound'
const route = useRoute()
const router = useRouter()
const { room, me, status, error, errorCode, chat, isHost, serverNow, create, join, leave, send } =
  useQuizRoom()
const source = computed(() => roomSource(room.value?.settings.source))
// Song genres apply to covers and utawaku only (original MVs carry no genre).
const genreSource = computed(() => source.value.value !== 'original')
const genres = computed<RoomGenre[]>(() =>
  genreSource.value ? (room.value?.settings.genres ?? []) : [],
)
// Difficulty (covers and utawaku): how many singers sang the song.
const difficulty = computed<RoomDifficulty>(() =>
  genreSource.value ? (room.value?.settings.difficulty ?? 'random') : 'random',
)
const difficultyHint = computed(() =>
  source.value.value === 'original'
    ? ''
    : ROOM_DIFFICULTY_HINTS[source.value.value as 'cover' | 'utawaku'][difficulty.value],
)
const { data: pool, error: poolError } = useResource(
  (signal) => roomPool(source.value.value, genres.value, signal, difficulty.value),
  [() => source.value.value, () => genres.value.join(','), difficulty],
)
function difficultyCount(value: RoomDifficulty) {
  if (value === 'random') return null
  return pool.value?.difficulties?.find((level) => level.name === value)?.count ?? null
}

function loadName() {
  try {
    return localStorage.getItem(NAME_KEY) ?? ''
  } catch {
    return ''
  }
}
const name = ref(loadName())
const code = ref(typeof route.query.room === 'string' ? route.query.room.toUpperCase() : '')
const invited = computed(() => typeof route.query.room === 'string' && !!route.query.room)
const trimmedName = computed(() => name.value.trim().slice(0, ROOM_NAME_MAX))
function remember() {
  try {
    localStorage.setItem(NAME_KEY, trimmedName.value)
  } catch {
    /* name is just not remembered */
  }
}
function createRoom() {
  if (!trimmedName.value) return
  remember()
  create(trimmedName.value)
}
function joinRoom() {
  if (!trimmedName.value || !code.value.trim()) return
  remember()
  join(code.value.trim(), trimmedName.value)
}
// Keep the room code in the address so a reload or a shared link comes back to the same room.
watch(
  () => room.value?.code,
  (value) => {
    if (value && route.query.room !== value)
      router.replace({ query: { ...route.query, room: value } })
  },
)
function exit() {
  leave()
  code.value = ''
  router.replace({ query: { ...route.query, room: undefined } })
}

// Lobby
const copied = ref(false)
async function copyInvite() {
  if (!room.value) return
  try {
    await navigator.clipboard.writeText(roomInviteUrl(room.value.code))
    copied.value = true
    setTimeout(() => (copied.value = false), 2000)
  } catch {
    copied.value = false
  }
}
function changeSettings(patch: Partial<RoomSettings>) {
  send({ type: 'settings', settings: patch })
}
function toggleGenre(value: RoomGenre) {
  const picked = genres.value.includes(value)
    ? genres.value.filter((genre) => genre !== value)
    : [...genres.value, value]
  changeSettings({ genres: ROOM_GENRES.map((g) => g.value).filter((g) => picked.includes(g)) })
}
// Scope: whole groups and single singers, mixed (see lib/quiz-room-scope.ts).
const scope = computed<RoomScope>(() => ({
  agencies: room.value?.settings.agencies ?? [],
  artists: room.value?.settings.artists ?? [],
}))
const poolArtists = computed<RoomPoolArtist[]>(() => pool.value?.artists ?? [])
function setScope(next: RoomScope) {
  if (next.artists.length > ROOM_MAX_ARTISTS) return
  changeSettings({ agencies: next.agencies, artists: next.artists })
}
function toggleGroup(group: string) {
  setScope(nextGroupScope(scope.value, group, poolArtists.value))
}
function toggleArtist(artist: RoomPoolArtist) {
  setScope(nextArtistScope(scope.value, artist, poolArtists.value))
}
function groupCount(group: string) {
  return pool.value?.agencies.find((a) => a.name === group)?.count ?? 0
}
function groupLabel(group: string) {
  return ROOM_GROUPS.find((g) => g.value === group)?.label ?? group
}
function groupPressed(group: string) {
  const state = groupState(scope.value, group, poolArtists.value)
  return state === 'all' ? 'true' : state === 'some' ? 'mixed' : 'false'
}
function groupSize(group: string) {
  return poolArtists.value.filter((a) => a.group === group).length
}
const scopeEmpty = computed(() => !scope.value.agencies.length && !scope.value.artists.length)
const scopeCount = computed(() =>
  pool.value
    ? scopeTitleCount(scope.value, pool.value.total, pool.value.agencies, poolArtists.value)
    : null,
)
// Singer picker: one group at a time, or matches from every group while searching.
const pickerOpen = ref(false)
const pickerGroup = ref<string>(ROOM_GROUPS[0].value)
const pickerQuery = ref('')
const searching = computed(() => !!pickerQuery.value.trim())
const pickerArtists = computed(() => {
  const q = pickerQuery.value.trim().toLowerCase()
  if (!q) return poolArtists.value.filter((a) => a.group === pickerGroup.value)
  return poolArtists.value.filter((a) =>
    [a.name, a.name_ko ?? ''].some((n) => n.toLowerCase().includes(q)),
  )
})
const pickedArtistCount = computed(
  () => poolArtists.value.filter((a) => isArtistPicked(scope.value, a)).length,
)
const hostName = computed(
  () => room.value?.players.find((p) => p.id === room.value?.host)?.name ?? '',
)

// Question
const question = computed(() => room.value?.question ?? null)
const reveal = computed(() => room.value?.reveal ?? null)
const now = ref(serverNow())
const clock = setInterval(() => (now.value = serverNow()), 200)
onBeforeUnmount(() => clearInterval(clock))
const countdown = computed(() => {
  const q = question.value
  if (!q) return null
  const untilStart = q.play_at - now.value
  if (untilStart > 0) return { phase: 'ready' as const, seconds: Math.ceil(untilStart / 1000) }
  const left = q.play_at + q.listen_seconds * 1000 - now.value
  return { phase: 'listen' as const, seconds: Math.max(0, Math.ceil(left / 1000)) }
})
/** Name color the server gave each player (same on every screen); departed players have none. */
function nameClass(playerId: string | null) {
  const color = room.value?.players.find((p) => p.id === playerId)?.color
  return color == null ? 'room-name' : `room-name room-name-${color}`
}
const scoreboard = computed(() =>
  [...(room.value?.players ?? [])].sort((a, b) => b.score - a.score),
)
const choiceMode = computed(() => room.value?.settings.mode === 'choice')
/** This question asks who sings (covers and utawaku); the song is shown instead */
const singerTarget = computed(() => question.value?.target === 'singer')
const prompt = computed(() => question.value?.prompt ?? null)
const promptKorean = computed(() =>
  [prompt.value?.ko_translation, prompt.value?.ko_reading]
    .filter((v, i, all) => v && v !== prompt.value?.title && all.indexOf(v) === i)
    .join(' · '),
)
const myChoice = computed(() => question.value?.my_choice ?? null)
// Choice mode: tap an option to select it (can change), then confirm; the pick is sent on confirm.
const selected = ref<number | null>(null)
watch(
  () => question.value?.index,
  () => (selected.value = null),
)
const listenOptions = computed(() =>
  ROOM_LISTEN_SECONDS.filter((n) => choiceMode.value || !ROOM_CHOICE_ONLY_LISTEN.includes(n)),
)
/** Translation · reading (or the Korean title), leaving out what repeats the title */
function optionKorean(option: RoomOption) {
  const seen = new Set([option.title.trim()])
  const parts: string[] = []
  for (const value of [option.ko_translation ?? option.title_ko, option.ko_reading]) {
    const text = value?.trim()
    if (text && !seen.has(text)) {
      seen.add(text)
      parts.push(text)
    }
  }
  return parts.join(' · ')
}
function select(choice: number) {
  if (!question.value || myChoice.value != null || room.value?.state !== 'question') return
  selected.value = choice
}
function confirmChoice() {
  if (!question.value || myChoice.value != null || selected.value == null) return
  if (room.value?.state !== 'question') return
  send({ type: 'answer', index: question.value.index, choice: selected.value })
}
const pickedCount = computed(
  () => (room.value?.players ?? []).filter((p) => p.connected && p.answered).length,
)
const connectedCount = computed(() => (room.value?.players ?? []).filter((p) => p.connected).length)
function optionState(index: number) {
  if (reveal.value?.correct != null) {
    if (index === reveal.value.correct) return 'correct'
    if (index === myChoice.value) return 'wrong'
    return 'dim'
  }
  if (myChoice.value != null) return index === myChoice.value ? 'picked' : ''
  return index === selected.value ? 'picked' : ''
}
function pickedBy(index: number) {
  return (reveal.value?.results ?? [])
    .filter((r) => r.choice === index)
    .map((r) => ({ id: r.player, name: room.value?.players.find((p) => p.id === r.player)?.name }))
    .filter((p) => p.name)
}
const myResult = computed(() => reveal.value?.results?.find((r) => r.player === me.value) ?? null)
const rightCount = computed(() => (reveal.value?.results ?? []).filter((r) => r.correct).length)
function pointsOf(playerId: string) {
  if (choiceMode.value) return reveal.value?.results?.find((r) => r.player === playerId)?.points
  const parts = (reveal.value?.parts ?? [])
    .filter((p) => p.player === playerId)
    .reduce((sum, p) => sum + p.points, 0)
  return (reveal.value?.winner?.player === playerId ? reveal.value.winner.points : 0) + parts
}
// Chat mode: title, singer and year slots fill in for everyone as soon as someone types them.
const FOUND_LABELS: Record<RoomFoundKind, string> = { title: '제목', artist: '가수', year: '' }
function foundLabel(kind: RoomFoundKind) {
  if (kind === 'title' && singerTarget.value) return '가수'
  return kind === 'year' ? source.value.year : FOUND_LABELS[kind]
}
const foundSlots = computed(() => {
  const q = question.value
  if (!q?.kinds) return []
  return q.kinds.map((kind) => ({ kind, found: q.found?.find((f) => f.kind === kind) ?? null }))
})

// Sound effects: each correct title/singer/year line, and the viewer's own pick in the choice mode.
function loadSound() {
  try {
    return localStorage.getItem(SOUND_KEY) !== 'off'
  } catch {
    return true
  }
}
const soundOn = ref(loadSound())
function toggleSound() {
  soundOn.value = !soundOn.value
  try {
    localStorage.setItem(SOUND_KEY, soundOn.value ? 'on' : 'off')
  } catch {
    /* the choice is just not remembered */
  }
  if (soundOn.value) playRoomSound('part')
}
// Lines already on screen when joining are not replayed.
let heardChat = Number.POSITIVE_INFINITY
watch(
  chat,
  (lines) => {
    const last = lines[lines.length - 1]?.id ?? 0
    if (!room.value) {
      heardChat = Number.POSITIVE_INFINITY
      return
    }
    if (heardChat === Number.POSITIVE_INFINITY) {
      heardChat = last
      return
    }
    for (const line of lines) {
      if (line.id <= heardChat) continue
      if (soundOn.value && (line.kind === 'correct' || line.kind === 'part'))
        playRoomSound(line.kind === 'correct' ? 'title' : 'part', line.player === me.value)
    }
    heardChat = Math.max(heardChat, last)
  },
  { immediate: true },
)
// Countdown beeps (5..1) and a higher beep when the clip starts; a fanfare when the game starts.
let fanfareAt = 0
watch(
  () => room.value?.state,
  (state, previous) => {
    if (state !== 'question' || room.value?.index !== 0) return
    if (previous !== 'loading' && previous !== 'lobby' && previous !== 'finished') return
    fanfareAt = Date.now()
    if (soundOn.value) playRoomSound('start')
  },
)
watch(
  () => (countdown.value?.phase === 'ready' ? countdown.value.seconds : null),
  (seconds, previous) => {
    if (!soundOn.value || seconds == null || seconds === previous || seconds > 5) return
    if (Date.now() - fanfareAt < 900) return // do not beep over the start fanfare
    playRoomSound('tick')
  },
)
watch(
  () => countdown.value?.phase,
  (phase, previous) => {
    if (soundOn.value && previous === 'ready' && phase === 'listen' && !reveal.value)
      playRoomSound('go')
  },
)
let heardReveal = -1
watch(
  () => (choiceMode.value && reveal.value ? room.value?.index : null),
  (index) => {
    if (index == null || index === heardReveal) return
    heardReveal = index
    if (soundOn.value && myResult.value)
      playRoomSound(myResult.value.correct ? 'title' : 'wrong', true)
  },
)

const revealExtras = computed(() => {
  const song = reveal.value?.song
  if (!song) return []
  return [
    { label: '원제', value: song.title !== song.clean_title ? song.title : null },
    { label: '번역', value: song.ko_translation },
    { label: '독음', value: song.ko_reading },
    { label: '원곡 가수', value: song.original_artist },
    { label: source.value.year, value: song.year ? `${song.year}년` : null },
  ].filter((row) => row.value)
})

// Chat: answers are typed here; the server judges them while the clip plays.
const CHAT_NOTICE_CODES = ['slow', 'too_early', 'spoiler', 'claimed']
const draft = ref('')
const chatLog = ref<HTMLElement>()
const chatNotice = computed(() => (CHAT_NOTICE_CODES.includes(errorCode.value) ? error.value : ''))
const roomError = computed(() => (chatNotice.value ? '' : error.value))
let noticeTimer: ReturnType<typeof setTimeout> | undefined
watch(chatNotice, (value) => {
  clearTimeout(noticeTimer)
  if (value) noticeTimer = setTimeout(() => (error.value = ''), 3000)
})
onBeforeUnmount(() => clearTimeout(noticeTimer))
const chatPlaceholder = computed(() => {
  if (room.value?.state === 'question' && !reveal.value && choiceMode.value)
    return '채팅 입력 (정답이 보이는 글은 보내지 않아요)'
  if (room.value?.state === 'question' && !reveal.value)
    return countdown.value?.phase === 'ready'
      ? '노래가 시작되면 제목을 입력하세요'
      : singerTarget.value
        ? '부른 사람·연도를 입력하고 엔터'
        : '제목·가수·연도를 입력하고 엔터'
  return '채팅 입력'
})
function sendChat() {
  const text = draft.value.trim()
  if (!text) return
  send({ type: 'chat', text: text.slice(0, ROOM_CHAT_MAX) })
  draft.value = ''
}
watch(
  () => chat.value[chat.value.length - 1]?.id,
  async () => {
    await nextTick()
    if (chatLog.value) chatLog.value.scrollTop = chatLog.value.scrollHeight
  },
)
</script>

<template>
  <section v-if="isMock" class="quiz-intro">
    <p class="quiz-muted">목업 모드에서는 같이 맞추기를 사용할 수 없어요.</p>
  </section>

  <!-- Entry -->
  <section v-else-if="!room" class="quiz-intro room-entry" aria-label="같이 맞추기 입장">
    <p class="quiz-lead">
      친구들과 같은 방에 들어가 오리지널 곡 MV·커버·우타와꾸를 같은 시간에 듣고 제목을 맞혀요.
      채팅에 제목을 먼저 치는 사람이 점수를 얻는 방식과, 4지선다로 고르고 시간이 끝나면 맞힌 사람
      모두 점수를 얻는 방식 중에서 방장이 골라요.
    </p>
    <FieldGroup>
      <Field>
        <FieldLabel for="room-name">닉네임</FieldLabel>
        <Input
          id="room-name"
          v-model="name"
          :maxlength="ROOM_NAME_MAX"
          autocomplete="nickname"
          placeholder="방에서 보일 이름"
          @keydown.enter="invited ? joinRoom() : createRoom()"
        />
      </Field>
      <Field>
        <FieldLabel for="room-code">방 코드</FieldLabel>
        <div class="room-join-row">
          <Input
            id="room-code"
            v-model="code"
            maxlength="5"
            autocapitalize="characters"
            placeholder="초대받은 방 코드 5자리"
            class="room-code-input"
            @keydown.enter="joinRoom"
          />
          <Button
            :variant="invited ? 'default' : 'outline'"
            :disabled="!trimmedName || code.trim().length < 5 || status === 'connecting'"
            @click="joinRoom"
          >
            <DoorOpen data-icon="inline-start" />
            입장
          </Button>
        </div>
      </Field>
    </FieldGroup>
    <div v-if="!invited" class="worldcup-start">
      <Button size="lg" :disabled="!trimmedName || status === 'connecting'" @click="createRoom">
        <Users data-icon="inline-start" />
        {{ status === 'connecting' ? '연결 중…' : '방 만들기' }}
      </Button>
    </div>
    <p v-if="error" class="worldcup-pool" role="alert">{{ error }}</p>
    <p class="worldcup-hint">
      방을 만들면 초대 링크를 복사해 친구에게 보낼 수 있어요. 최대 {{ ROOM_MAX_PLAYERS }}명까지
      들어올 수 있고, 기록은 저장하지 않아요. 휴대폰은 소리가 자동으로 나오지 않으면 '소리 켜고
      재생'을 눌러 주세요.
    </p>
  </section>

  <section v-else class="room" aria-label="같이 맞추기 방">
    <div class="quiz-status">
      <p class="quiz-label">
        방 코드
        <strong class="room-code">{{ room.code }}</strong>
        <template v-if="room.state === 'question' || room.state === 'reveal'">
          · Q{{ room.index + 1 }} / {{ room.total }}
        </template>
      </p>
      <div class="room-status-actions">
        <Button
          variant="ghost"
          size="sm"
          :aria-pressed="soundOn"
          :aria-label="soundOn ? '효과음 끄기' : '효과음 켜기'"
          :title="soundOn ? '효과음 끄기' : '효과음 켜기'"
          @click="toggleSound"
        >
          <Volume2 v-if="soundOn" aria-hidden="true" />
          <VolumeX v-else aria-hidden="true" />
        </Button>
        <span v-if="status === 'reconnecting'" class="room-offline" role="status">
          <WifiOff aria-hidden="true" />
          다시 연결 중…
        </span>
        <Button variant="ghost" size="sm" @click="exit">
          <LogOut data-icon="inline-start" />
          나가기
        </Button>
      </div>
    </div>
    <p v-if="roomError" class="worldcup-pool" role="alert">{{ roomError }}</p>
    <ol
      v-if="room.state === 'question' || room.state === 'reveal'"
      class="room-scorecards"
      aria-label="점수"
    >
      <li
        v-for="(player, rank) in scoreboard"
        :key="player.id"
        class="room-scorecard"
        :class="{
          me: player.id === me,
          confirmed: choiceMode && !reveal && player.answered,
          offline: !player.connected,
        }"
      >
        <span class="room-scorecard-rank" aria-hidden="true">{{ rank + 1 }}</span>
        <span class="room-scorecard-name">
          <Crown v-if="player.id === room.host" class="room-crown" aria-label="방장" />
          <span :class="nameClass(player.id)">{{ player.name }}</span>
          <span v-if="player.id === me" class="room-scorecard-me">나</span>
          <WifiOff v-if="!player.connected" class="room-offline-icon" aria-label="연결 끊김" />
        </span>
        <strong class="room-scorecard-score">
          {{ player.score.toLocaleString() }}
          <small>점</small>
        </strong>
        <span v-if="reveal && pointsOf(player.id)" class="room-scorecard-status gained">
          +{{ pointsOf(player.id) }}
        </span>
        <span v-else-if="reveal" class="room-scorecard-status">+0</span>
        <span v-else-if="choiceMode && player.answered" class="room-scorecard-status confirmed">
          <Check aria-hidden="true" />
          확정
        </span>
        <span v-else-if="choiceMode" class="room-scorecard-status waiting">고르는 중…</span>
      </li>
    </ol>

    <!-- Lobby -->
    <template v-if="room.state === 'lobby' || room.state === 'loading'">
      <div class="room-invite">
        <Button variant="outline" @click="copyInvite">
          <component :is="copied ? Check : Copy" data-icon="inline-start" />
          {{ copied ? '복사했어요' : '초대 링크 복사' }}
        </Button>
        <span class="quiz-muted">또는 방 코드 {{ room.code }}를 알려 주세요</span>
      </div>

      <h2 class="room-heading">참가자 {{ room.players.length }} / {{ ROOM_MAX_PLAYERS }}</h2>
      <ul class="room-players">
        <li v-for="player in room.players" :key="player.id" :class="{ me: player.id === me }">
          <Crown v-if="player.id === room.host" class="room-crown" aria-label="방장" />
          <span :class="nameClass(player.id)">{{ player.name }}</span>
          <span v-if="player.id === me" class="quiz-muted">(나)</span>
          <WifiOff v-if="!player.connected" class="room-offline-icon" aria-label="연결 끊김" />
        </li>
      </ul>

      <FieldGroup class="room-settings">
        <Field>
          <FieldLabel>문제 종류</FieldLabel>
          <ToggleGroup
            type="single"
            variant="outline"
            :model-value="room.settings.source"
            :disabled="!isHost"
            aria-label="문제 종류"
            @update:model-value="
              (v) => v && changeSettings({ source: v as RoomSettings['source'] })
            "
          >
            <ToggleGroupItem v-for="s in ROOM_SOURCES" :key="s.value" :value="s.value">
              {{ s.label }}
            </ToggleGroupItem>
          </ToggleGroup>
        </Field>
        <Field v-if="room.settings.source !== 'original'">
          <FieldLabel>맞힐 것</FieldLabel>
          <ToggleGroup
            type="single"
            variant="outline"
            :model-value="room.settings.target"
            :disabled="!isHost"
            aria-label="맞힐 것"
            @update:model-value="
              (v) => v && changeSettings({ target: v as RoomSettings['target'] })
            "
          >
            <ToggleGroupItem v-for="t in ROOM_TARGETS" :key="t.value" :value="t.value">
              {{ t.label }}
            </ToggleGroupItem>
          </ToggleGroup>
          <p class="worldcup-hint">
            <template v-if="room.settings.target === 'singer'">
              곡 제목을 보여 주고, 누가 부른 영상인지 맞혀요. 보기는 가능하면 같은 곡을 부른 다른
              가수로 채워요.
            </template>
            <template v-else>곡 제목을 맞혀요. 보기에는 원곡 가수를 함께 보여 줘요.</template>
          </p>
        </Field>
        <Field>
          <FieldLabel>맞히는 방식</FieldLabel>
          <ToggleGroup
            type="single"
            variant="outline"
            :model-value="room.settings.mode"
            :disabled="!isHost"
            aria-label="맞히는 방식"
            @update:model-value="(v) => v && changeSettings({ mode: v as RoomSettings['mode'] })"
          >
            <ToggleGroupItem v-for="m in ROOM_MODES" :key="m.value" :value="m.value">
              {{ m.label }}
            </ToggleGroupItem>
          </ToggleGroup>
          <p class="worldcup-hint">
            <template v-if="room.settings.mode === 'choice'">
              보기 4개 중 하나를 고르고 확정해요(확정 전에는 바꿀 수 있어요). 맞히면
              {{ ROOM_BASE_POINTS }}점에 빨리 확정할수록 최대 {{ ROOM_BASE_POINTS }}점을 더 얻어요.
              모두 확정하거나 시간이 끝나면 정답을 공개해요.
            </template>
            <template v-else>
              채팅에 제목·가수·{{ source.year }}를 쳐서 맞혀요. 각각 가장 먼저 친 사람만 점수를 얻고
              순서는 상관없어요. 제목 500~1000점(빨리 맞힐수록 높음), 가수 이름 +{{
                ROOM_PART_POINTS.artist
              }}점, {{ source.year }}(예: 2024) +{{ ROOM_PART_POINTS.year }}점. 셋 다 나오거나
              시간이 끝나면 정답을 공개해요.
            </template>
          </p>
        </Field>
        <Field>
          <FieldLabel for="room-count">문제 수</FieldLabel>
          <NativeSelect
            id="room-count"
            class="room-count"
            :model-value="String(room.settings.count)"
            :disabled="!isHost"
            @update:model-value="changeSettings({ count: Number($event) })"
          >
            <NativeSelectOption v-for="n in ROOM_COUNTS" :key="n" :value="String(n)">
              {{ n }}문제
            </NativeSelectOption>
          </NativeSelect>
          <p v-if="scopeCount != null && scopeCount < room.settings.count" class="worldcup-hint">
            고른 범위에 {{ scopeCount }}곡뿐이라 {{ scopeCount }}문제만 나와요.
          </p>
        </Field>
        <Field>
          <FieldLabel>듣는 시간</FieldLabel>
          <ToggleGroup
            type="single"
            variant="outline"
            :model-value="String(room.settings.listen_seconds)"
            :disabled="!isHost"
            aria-label="듣는 시간"
            @update:model-value="(v) => v && changeSettings({ listen_seconds: Number(v) })"
          >
            <ToggleGroupItem v-for="n in listenOptions" :key="n" :value="String(n)">
              {{ n }}초
            </ToggleGroupItem>
          </ToggleGroup>
        </Field>
        <Field v-if="genreSource">
          <FieldLabel id="room-genre">곡 분류</FieldLabel>
          <div class="quiz-agency-chips" role="group" aria-labelledby="room-genre">
            <button
              type="button"
              class="quiz-agency-chip"
              :aria-pressed="genres.length === 0"
              :disabled="!isHost"
              @click="changeSettings({ genres: [] })"
            >
              <Check v-if="genres.length === 0" class="quiz-agency-check" aria-hidden="true" />
              전체
            </button>
            <button
              v-for="genre in ROOM_GENRES"
              :key="genre.value"
              type="button"
              class="quiz-agency-chip"
              :aria-pressed="genres.includes(genre.value)"
              :disabled="!isHost"
              @click="toggleGenre(genre.value)"
            >
              <Check
                v-if="genres.includes(genre.value)"
                class="quiz-agency-check"
                aria-hidden="true"
              />
              {{ genre.label }}
            </button>
          </div>
          <p class="worldcup-hint">
            <template v-if="genres.length">
              고른 분류 중 하나에 해당하는 곡만 나와요. 애니송·보카로인 곡은 J-POP으로 치지 않고,
              분류가 확인되지 않은 곡은 빠져요.
            </template>
            <template v-else>분류를 여러 개 고를 수 있어요.</template>
          </p>
        </Field>
        <Field v-if="genreSource">
          <FieldLabel id="room-difficulty">난이도</FieldLabel>
          <ToggleGroup
            type="single"
            variant="outline"
            :model-value="difficulty"
            :disabled="!isHost"
            aria-labelledby="room-difficulty"
            @update:model-value="(v) => v && changeSettings({ difficulty: v as RoomDifficulty })"
          >
            <ToggleGroupItem
              v-for="level in ROOM_DIFFICULTIES"
              :key="level.value"
              :value="level.value"
            >
              {{ level.label }}
              <span v-if="difficultyCount(level.value) != null" class="quiz-agency-count">
                {{ difficultyCount(level.value) }}곡
              </span>
            </ToggleGroupItem>
          </ToggleGroup>
          <p class="worldcup-hint">{{ difficultyHint }} 여러 사람이 부른 곡일수록 쉬워요.</p>
        </Field>
        <Field>
          <FieldLabel id="room-agency">출제 범위</FieldLabel>
          <div class="quiz-agency-chips" role="group" aria-labelledby="room-agency">
            <button
              type="button"
              class="quiz-agency-chip"
              :aria-pressed="scopeEmpty"
              :disabled="!isHost"
              @click="setScope({ agencies: [], artists: [] })"
            >
              <Check v-if="scopeEmpty" class="quiz-agency-check" aria-hidden="true" />
              전체
              <span v-if="pool" class="quiz-agency-count">{{ pool.total }}곡</span>
            </button>
            <button
              v-for="group in ROOM_GROUPS"
              :key="group.value"
              type="button"
              class="quiz-agency-chip"
              :aria-pressed="groupPressed(group.value)"
              :disabled="!isHost"
              @click="toggleGroup(group.value)"
            >
              <Check
                v-if="groupPressed(group.value) === 'true'"
                class="quiz-agency-check"
                aria-hidden="true"
              />
              {{ group.label }}
              <span v-if="groupPressed(group.value) === 'mixed'" class="quiz-agency-count">
                {{ pickedInGroup(scope, group.value, poolArtists) }}/{{ groupSize(group.value) }}명
              </span>
              <span v-else-if="pool" class="quiz-agency-count">
                {{ groupCount(group.value) }}곡
              </span>
            </button>
          </div>
          <button
            type="button"
            class="room-artist-toggle"
            :aria-expanded="pickerOpen"
            aria-controls="room-artist-picker"
            :disabled="!pool || !poolArtists.length"
            @click="pickerOpen = !pickerOpen"
          >
            <SlidersHorizontal aria-hidden="true" />
            아티스트별로 고르기
            <span v-if="!scopeEmpty" class="quiz-agency-count">
              {{ pickedArtistCount }}명 선택됨
            </span>
          </button>
          <div v-if="pickerOpen && pool" id="room-artist-picker" class="room-artist-picker">
            <div class="room-artist-search">
              <Search aria-hidden="true" />
              <Input
                v-model="pickerQuery"
                type="search"
                placeholder="아티스트 이름 검색(모든 그룹)"
                aria-label="아티스트 이름 검색"
              />
            </div>
            <div v-if="!searching" class="room-artist-tabs" role="tablist" aria-label="그룹">
              <button
                v-for="group in ROOM_GROUPS"
                :key="group.value"
                type="button"
                role="tab"
                class="room-artist-tab"
                :aria-selected="pickerGroup === group.value"
                @click="pickerGroup = group.value"
              >
                {{ group.label }}
                <span class="quiz-agency-count">
                  {{ pickedInGroup(scope, group.value, poolArtists) }}/{{ groupSize(group.value) }}
                </span>
              </button>
            </div>
            <div class="quiz-agency-chips room-artist-chips" role="group" aria-label="아티스트">
              <button
                v-for="artist in pickerArtists"
                :key="artist.id"
                type="button"
                class="quiz-agency-chip"
                :aria-pressed="isArtistPicked(scope, artist)"
                :disabled="!isHost"
                :title="artist.agency ?? '소속 없음'"
                @click="toggleArtist(artist)"
              >
                <Check
                  v-if="isArtistPicked(scope, artist)"
                  class="quiz-agency-check"
                  aria-hidden="true"
                />
                {{ displayName(artist.name, artist.name_ko) }}
                <span v-if="searching" class="quiz-agency-count">
                  {{ groupLabel(artist.group) }}
                </span>
                <span class="quiz-agency-count">{{ artist.count }}곡</span>
              </button>
              <p v-if="!pickerArtists.length" class="worldcup-hint">맞는 아티스트가 없어요.</p>
            </div>
            <p class="worldcup-hint">
              그룹과 아티스트를 섞어서 고를 수 있어요. 그룹 전체를 고른 뒤 한 명을 빼면 나머지만
              남아요.
            </p>
          </div>
          <p class="worldcup-hint">
            <template v-if="poolError">{{ poolError }}</template>
            <template v-else>
              <template v-if="source.value === 'cover'">
                가수 본인 채널의 커버 영상(곡이 확인된 것)
              </template>
              <template v-else-if="source.value === 'utawaku'">
                공개 우타와꾸 아카이브에서 혼자 부른 곡(콜라보 방송 제외)
              </template>
              <template v-else>공식 채널 MV가 있는 오리지널 곡</template>
              <template v-if="scopeCount != null">{{ scopeCount }}곡</template>
              중에서 나와요.
              <template v-if="room.settings.mode === 'chat'">
                원제·한국어 제목·번역·독음 모두 정답이고 띄어쓰기와 대소문자는 상관없어요.
              </template>
              <template v-else>보기는 가능하면 같은 가수의 다른 곡으로 채워요.</template>
            </template>
          </p>
        </Field>
      </FieldGroup>

      <div class="worldcup-start">
        <Button
          v-if="isHost"
          size="lg"
          :disabled="room.state === 'loading' || status !== 'open'"
          @click="send({ type: 'start' })"
        >
          <Play data-icon="inline-start" />
          {{ room.state === 'loading' ? '문제 준비 중…' : `${room.settings.count}문제 시작하기` }}
        </Button>
        <p v-else class="quiz-muted">방장 {{ hostName }}님이 시작하기를 기다리고 있어요.</p>
      </div>
    </template>

    <!-- Question / reveal -->
    <template v-else-if="question && (room.state === 'question' || room.state === 'reveal')">
      <div
        class="worldcup-progress"
        role="progressbar"
        :aria-valuenow="room.index"
        :aria-valuemin="0"
        :aria-valuemax="room.total"
        :aria-label="`전체 ${room.total}문제 중 ${room.index}문제 완료`"
      >
        <span :style="{ width: `${((room.index + (reveal ? 1 : 0)) / room.total) * 100}%` }" />
      </div>

      <h2 class="quiz-question">
        <template v-if="reveal">
          「{{ reveal.song.clean_title }}」
          <span>{{ displayName(reveal.song.artist, reveal.song.artist_ko) }}</span>
        </template>
        <template v-else>
          {{ singerTarget ? '이 곡을 부른 사람은?' : '이 곡의 제목은?' }}
          <span v-if="countdown?.phase === 'ready'">{{ countdown.seconds }}초 뒤 시작해요</span>
          <span v-else-if="choiceMode">
            남은 시간 {{ countdown?.seconds }}초 · 보기에서 고르세요
          </span>
          <span v-else>
            남은 시간 {{ countdown?.seconds }}초 · 채팅으로
            {{ singerTarget ? '부른 사람 이름을' : '제목을' }} 입력하세요
          </span>
        </template>
      </h2>
      <p v-if="singerTarget && prompt && !reveal" class="room-prompt">
        <strong>「{{ prompt.title }}」</strong>
        <span v-if="promptKorean">{{ promptKorean }}</span>
        <span v-if="prompt.original_artist" class="quiz-muted">
          원곡 {{ prompt.original_artist }}
        </span>
      </p>
      <ul v-if="!reveal && foundSlots.length" class="room-found" aria-label="맞힌 답">
        <li
          v-for="slot in foundSlots"
          :key="slot.kind"
          class="room-found-slot"
          :class="{ 'room-found-done': slot.found }"
        >
          <span class="room-found-label">{{ foundLabel(slot.kind) }}</span>
          <template v-if="slot.found">
            <span class="room-found-value">
              <strong>{{ slot.found.value }}</strong>
              <span
                v-if="slot.kind === 'title' && (slot.found.ko_translation || slot.found.ko_reading)"
                class="quiz-muted"
              >
                {{ [slot.found.ko_translation, slot.found.ko_reading].filter(Boolean).join(' · ') }}
              </span>
            </span>
            <span class="room-found-by">
              <span :class="nameClass(slot.found.player)">{{ slot.found.name }}</span>
              +{{ slot.found.points }}
            </span>
          </template>
          <span v-else class="room-found-value room-found-empty" aria-label="아직 못 맞혔어요">
            ?
          </span>
        </li>
      </ul>
      <p v-if="question.hint?.length && !reveal" class="room-hint" role="status">
        초성 힌트
        <span v-for="row in question.hint" :key="row.label" class="room-hint-row">
          {{ row.label }}
          <strong>{{ row.text }}</strong>
        </span>
      </p>

      <div class="quiz-listen">
        <RoomClipPlayer
          :video-id="question.video_id"
          :clip-start="question.clip_start"
          :play-at="question.play_at"
          :listen-seconds="question.listen_seconds"
          :server-now="serverNow"
          :hidden="!reveal"
          :countdown="countdown?.phase === 'ready' ? countdown.seconds : null"
        />
      </div>

      <div v-if="choiceMode && question.options" class="quiz-choices room-choices">
        <button
          v-for="(option, index) in question.options"
          :key="index"
          type="button"
          class="quiz-choice"
          :class="optionState(index)"
          :aria-pressed="myChoice == null && !reveal ? selected === index : undefined"
          :disabled="myChoice != null || !!reveal || countdown?.phase === 'ready'"
          @click="select(index)"
        >
          <Avatar v-if="singerTarget" class="quiz-avatar">
            <AvatarImage v-if="option.avatar_url" :src="option.avatar_url" alt="" />
            <AvatarFallback>{{ option.title.slice(0, 1) }}</AvatarFallback>
          </Avatar>
          <span class="min-w-0">
            <template v-if="singerTarget">
              <span class="quiz-choice-name">{{ displayName(option.title, option.title_ko) }}</span>
            </template>
            <template v-else>
              <span class="quiz-choice-name">{{ option.title }}</span>
              <span v-if="optionKorean(option)" class="room-choice-korean">
                {{ optionKorean(option) }}
              </span>
              <span class="quiz-muted">
                <template v-if="option.original_artist">원곡 {{ option.original_artist }}</template>
                <template v-else>{{ displayName(option.artist, option.artist_ko) }}</template>
              </span>
            </template>
            <span v-if="pickedBy(index).length" class="room-picked">
              <span v-for="p in pickedBy(index)" :key="p.id" :class="nameClass(p.id)">
                {{ p.name }}
              </span>
            </span>
          </span>
          <Check v-if="optionState(index) === 'correct'" class="quiz-choice-mark" />
          <X v-else-if="optionState(index) === 'wrong'" class="quiz-choice-mark" />
        </button>
      </div>
      <div v-if="choiceMode && !reveal" class="room-confirm">
        <Button
          v-if="myChoice == null"
          size="lg"
          :disabled="selected == null || countdown?.phase === 'ready'"
          @click="confirmChoice"
        >
          <Check data-icon="inline-start" />
          확정
        </Button>
        <p class="quiz-muted" role="status">
          <template v-if="myChoice != null">
            확정했어요. 모두 확정하면 바로 정답을 공개해요.
          </template>
          <template v-else-if="selected == null">보기를 고른 뒤 확정을 눌러 주세요.</template>
          <template v-else>확정을 누르면 바꿀 수 없어요.</template>
          확정 {{ pickedCount }}/{{ connectedCount }}명
        </p>
      </div>

      <div v-if="reveal" class="quiz-feedback room-reveal" role="status">
        <dl v-if="revealExtras.length" class="room-reveal-meta">
          <template v-for="row in revealExtras" :key="row.label">
            <dt>{{ row.label }}</dt>
            <dd>{{ row.value }}</dd>
          </template>
        </dl>
        <p v-if="choiceMode" :class="myResult?.correct ? 'quiz-correct' : 'quiz-wrong'">
          <template v-if="myResult?.correct">정답! +{{ myResult.points }}점</template>
          <template v-else-if="myResult">아쉬워요. 0점</template>
          <template v-else>시간 안에 고르지 못했어요. 0점</template>
        </p>
        <p v-if="choiceMode" class="quiz-muted">
          {{ room.players.length }}명 중 {{ rightCount }}명 정답
        </p>
        <p
          v-else
          :class="reveal.winner?.player === me ? 'quiz-correct' : reveal.winner ? '' : 'quiz-wrong'"
        >
          <template v-if="reveal.winner?.player === me">
            정답! +{{ reveal.winner.points }}점 ({{ reveal.winner.seconds }}초)
          </template>
          <template v-else-if="reveal.winner">
            {{ reveal.winner.name }}님이 {{ reveal.winner.seconds }}초 만에 맞혔어요. +{{
              reveal.winner.points
            }}점
          </template>
          <template v-else>아무도 못 맞혔어요.</template>
        </p>
        <p v-if="!choiceMode && reveal.parts?.length" class="quiz-muted">
          <template v-for="(part, i) in reveal.parts" :key="part.kind">
            {{ i ? ' · ' : '' }}{{ ROOM_PART_LABELS[part.kind] }}
            <strong :class="nameClass(part.player)">{{ part.name }}</strong>
            +{{ part.points }}점
          </template>
        </p>
        <Button v-if="isHost" size="lg" @click="send({ type: 'next' })">
          {{ room.index + 1 < room.total ? '다음 문제' : '결과 보기' }}
          <ArrowRight data-icon="inline-end" />
        </Button>
        <p v-else class="quiz-muted">방장이 넘기거나 잠시 후 자동으로 넘어가요.</p>
      </div>
    </template>

    <!-- Finished -->
    <template v-else-if="room.state === 'finished' && room.ranking">
      <article class="quiz-type-card">
        <p class="quiz-label">{{ room.total }}문제 결과</p>
        <h2 class="quiz-type-code">{{ room.ranking[0]?.name }} 우승!</h2>
        <p class="quiz-type-description">
          {{ room.ranking[0]?.score }}점 · {{ room.ranking[0]?.correct }}문제 정답
        </p>
      </article>
      <ol class="room-scoreboard room-ranking">
        <li
          v-for="(rank, i) in room.ranking"
          :key="rank.player"
          :class="{ me: rank.player === me }"
        >
          <span class="room-score-name">{{ i + 1 }}. {{ rank.name }}</span>
          <span class="quiz-muted">{{ rank.correct }} / {{ room.total }} 정답</span>
          <strong>{{ rank.score }}점</strong>
        </li>
      </ol>
      <div class="quiz-result-actions">
        <template v-if="isHost">
          <Button size="lg" @click="send({ type: 'lobby' })">
            <SlidersHorizontal data-icon="inline-start" />
            설정 바꿔서 다시
          </Button>
          <Button size="lg" variant="outline" @click="send({ type: 'start' })">
            <RotateCcw data-icon="inline-start" />
            같은 설정으로 바로 다시
          </Button>
        </template>
        <p v-else class="quiz-muted">방장이 설정을 바꾸거나 바로 다시 시작할 수 있어요.</p>
        <Button size="lg" variant="outline" @click="exit">
          <LogOut data-icon="inline-start" />
          나가기
        </Button>
      </div>
    </template>
    <p v-else class="quiz-muted">
      <Headphones class="inline size-4" />
      준비 중…
    </p>

    <div class="room-chat" aria-label="채팅">
      <ol ref="chatLog" class="room-chat-log" aria-live="polite">
        <li
          v-for="message in chat"
          :key="message.id"
          class="room-chat-line"
          :class="[message.kind, { me: message.player === me }]"
        >
          <template v-if="message.kind === 'chat'">
            <strong :class="nameClass(message.player)">{{ message.name }}</strong>
            {{ message.text }}
          </template>
          <template v-else>{{ message.text }}</template>
        </li>
        <li v-if="!chat.length" class="room-chat-line system">
          <template v-if="choiceMode">채팅으로 이야기를 나눠 보세요.</template>
          <template v-else>
            노래가 시작되면 채팅에 제목·가수·연도를 쳐 보세요. 틀린 답도 모두에게 보여요.
          </template>
        </li>
      </ol>
      <form class="room-chat-form" @submit.prevent="sendChat">
        <Input
          v-model="draft"
          :maxlength="ROOM_CHAT_MAX"
          enterkeyhint="send"
          autocomplete="off"
          aria-label="채팅 입력"
          :placeholder="chatPlaceholder"
          :disabled="status !== 'open'"
        />
        <!-- mousedown.prevent keeps the phone keyboard open after sending -->
        <Button
          type="submit"
          size="icon"
          aria-label="보내기"
          :disabled="!draft.trim() || status !== 'open'"
          @mousedown.prevent
        >
          <Send />
        </Button>
      </form>
      <p v-if="chatNotice" class="room-chat-notice" role="status">{{ chatNotice }}</p>
    </div>
  </section>
</template>
