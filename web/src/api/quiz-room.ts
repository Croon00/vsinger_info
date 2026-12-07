// Multiplayer title quiz rooms (beta): original MVs, covers or utawaku. Rooms live in the API process only.
import { isMock } from './config'
import { request } from './http'

/** 10..100 by tens */
export const ROOM_COUNTS = Array.from({ length: 10 }, (_, i) => (i + 1) * 10)
export const ROOM_LISTEN_SECONDS = [10, 15, 20, 30] as const
/** Too short to type a title: offered in the choice mode only */
export const ROOM_CHOICE_ONLY_LISTEN: readonly number[] = [10]
export const ROOM_AGENCIES = ['KAMITSUBAKI', 'RK Music', 'RIOT MUSIC', 'Re:AcT'] as const
/** Pickable groups: the four agencies, then every other singer (other agencies and independents) */
export const ROOM_OTHER_GROUP = 'others'
export const ROOM_GROUPS = [
  ...ROOM_AGENCIES.map((value) => ({ value, label: value })),
  { value: ROOM_OTHER_GROUP, label: '그 외·개인' },
] as const
/** Most single singers one room can mix in (server limit) */
export const ROOM_MAX_ARTISTS = 500
export const ROOM_MAX_PLAYERS = 8
export const ROOM_NAME_MAX = 12
export const ROOM_CHAT_MAX = 50
/** chat: first to type the title scores (faster = more) · choice: four options, scored when time runs out */
export const ROOM_MODES = [
  { value: 'chat', label: '채팅으로 맞히기' },
  { value: 'choice', label: '4지선다' },
] as const
export type RoomMode = (typeof ROOM_MODES)[number]['value']
/** What is played: original MVs, singers' cover videos or songs from singing streams */
export const ROOM_SOURCES = [
  { value: 'original', label: '오리지널 MV', year: 'MV 공개 연도', unit: '곡' },
  { value: 'cover', label: '커버', year: '영상 올라온 연도', unit: '곡' },
  { value: 'utawaku', label: '우타와꾸', year: '방송 연도', unit: '곡' },
] as const
export type RoomSource = (typeof ROOM_SOURCES)[number]['value']
/** What players name; the singer only for covers and utawaku (many singers sing the same song) */
export const ROOM_TARGETS = [
  { value: 'title', label: '곡 제목' },
  { value: 'singer', label: '부른 사람' },
] as const
export type RoomTarget = (typeof ROOM_TARGETS)[number]['value']
/** Song genres for covers and utawaku (several can be picked; none means every song). An anime tie-in or
 * vocaloid song is not counted as J-POP. */
export const ROOM_GENRES = [
  { value: 'anime', label: '애니송' },
  { value: 'jpop', label: 'J-POP' },
  { value: 'vocaloid', label: '보카로' },
] as const
export type RoomGenre = (typeof ROOM_GENRES)[number]['value']
/** Covers and utawaku: how many singers sang the song. Bounds per source match the server's
 * `quiz_room_pool.DIFFICULTY_SINGERS`. */
export const ROOM_DIFFICULTIES = [
  { value: 'random', label: '무작위' },
  { value: 'easy', label: '쉬움' },
  { value: 'normal', label: '중간' },
  { value: 'hard', label: '어려움' },
] as const
export type RoomDifficulty = (typeof ROOM_DIFFICULTIES)[number]['value']
export const ROOM_DIFFICULTY_HINTS: Record<'cover' | 'utawaku', Record<RoomDifficulty, string>> = {
  cover: {
    random: '쉬운 곡부터 어려운 곡까지 섞여요.',
    easy: '4명 이상이 커버한 곡만 나와요.',
    normal: '2~3명이 커버한 곡만 나와요.',
    hard: '한 명만 커버한 곡만 나와요.',
  },
  utawaku: {
    random: '쉬운 곡부터 어려운 곡까지 섞여요.',
    easy: '우타와꾸에서 10명 이상이 부른 곡만 나와요.',
    normal: '우타와꾸에서 3~9명이 부른 곡만 나와요.',
    hard: '우타와꾸에서 1~2명만 부른 곡만 나와요.',
  },
}
export function roomSource(value: RoomSource | undefined) {
  return ROOM_SOURCES.find((s) => s.value === value) ?? ROOM_SOURCES[0]
}

export interface RoomPool {
  total: number
  min_songs: number
  /** Title counts per group of ROOM_GROUPS */
  agencies: { name: string; count: number }[]
  /** Singers with at least one askable title, most titles first */
  artists: RoomPoolArtist[]
  /** Covers and utawaku: askable titles per difficulty (easy, normal, hard) within the genre pick */
  difficulties?: { name: Exclude<RoomDifficulty, 'random'>; count: number }[]
}
export interface RoomPoolArtist {
  id: number
  name: string
  name_ko: string | null
  /** One of ROOM_GROUPS */
  group: string
  agency: string | null
  count: number
}
export interface RoomSettings {
  count: number
  listen_seconds: number
  /** Whole groups (ROOM_GROUPS values); nothing picked in both lists means every song */
  agencies: string[]
  /** Single singers mixed in with the groups */
  artists: number[]
  /** Song genres (covers and utawaku only); missing or empty means every song */
  genres?: RoomGenre[]
  /** Covers and utawaku only; missing means 'random' */
  difficulty?: RoomDifficulty
  mode: RoomMode
  source: RoomSource
  target: RoomTarget
}
export interface RoomPlayer {
  id: string
  name: string
  score: number
  connected: boolean
  /** 0..7, lowest free slot when joining; picks the player's name color */
  color: number
  /** Answered the current question (choice mode pick, or solved it in the chat mode) */
  answered: boolean
}
export interface RoomOption {
  title: string
  title_ko: string | null
  artist: string
  /** Korean name(s) of the singers */
  artist_ko?: string | null
  /** Saved Korean translation and reading of the title (answer data) */
  ko_translation?: string | null
  ko_reading?: string | null
  /** covers and utawaku, title target: who released the song */
  original_artist?: string | null
  /** singer target: the singer's profile image */
  avatar_url?: string | null
}
export interface RoomChatMessage {
  id: number
  /** chat: anyone's line (wrong guesses stay visible) · correct: "OO님 정답!" · system: room notice */
  kind: 'chat' | 'correct' | 'part' | 'system'
  text: string
  at: number
  player: string | null
  name: string | null
}
export interface RoomQuestion {
  index: number
  video_id: string
  clip_start: number
  listen_seconds: number
  /** Server epoch milliseconds when everyone starts playing */
  play_at: number
  /** chat mode: first consonants of the Korean reading, sent when 5 seconds are left and nobody has it */
  hint?: { label: string; text: string }[]
  /** choice mode only */
  options?: RoomOption[]
  my_choice?: number | null
  /** title: name the song · singer: name who sings it (singer options in `options[].title`) */
  target?: RoomTarget
  /** singer target: the song, shown while answering */
  prompt?: {
    title: string
    ko_translation: string | null
    ko_reading: string | null
    original_artist: string | null
  }
  /** chat mode: answers this question has (no year when the clip's year is unknown) */
  kinds?: RoomFoundKind[]
  /** chat mode: answers found so far, shown to everyone as soon as someone types them */
  found?: RoomFound[]
}
export type RoomFoundKind = 'title' | 'artist' | 'year'
export interface RoomFound {
  kind: RoomFoundKind
  player: string
  name: string
  points: number
  /** clean title, singer name or "2024년" */
  value: string
  /** title only */
  ko_translation?: string | null
  ko_reading?: string | null
}
export interface RoomSong {
  title: string
  clean_title: string
  title_ko: string | null
  ko_translation: string | null
  ko_reading: string | null
  artist: string
  artist_ko?: string | null
  /** covers and utawaku: who released the song */
  original_artist?: string | null
  /** chat mode partial answer: MV/cover publish year, or the stream's broadcast year for utawaku */
  year: number | null
  video_id: string
}
export type RoomPartKind = 'artist' | 'year'
/** Chat mode points for the first to name a singer / the year, before or after the title */
export const ROOM_PART_POINTS: Record<RoomPartKind, number> = { artist: 300, year: 100 }
export const ROOM_PART_LABELS: Record<RoomPartKind, string> = { artist: '가수', year: '연도' }
export interface RoomReveal {
  song: RoomSong
  /** First player who typed the title, or null when nobody did in time */
  winner: { player: string; name: string; points: number; seconds: number } | null
  /** chat mode: who named the singer / the MV year first (partial points) */
  parts?: { kind: RoomPartKind; player: string; name: string; points: number }[]
  /** choice mode only: the right option and every player's pick */
  correct?: number
  results?: { player: string; choice: number; correct: boolean; points: number }[]
}
export interface RoomRank {
  player: string
  name: string
  score: number
  correct: number
}
export type RoomState = 'lobby' | 'loading' | 'question' | 'reveal' | 'finished'
export interface RoomSnapshot {
  code: string
  state: RoomState
  host: string
  settings: RoomSettings
  index: number
  total: number
  server_now: number
  players: RoomPlayer[]
  /** Recent chat (last 30), so a reconnecting player sees the conversation */
  chat: RoomChatMessage[]
  question?: RoomQuestion
  reveal?: RoomReveal
  ranking?: RoomRank[]
}
export type RoomServerMessage =
  | { type: 'welcome'; you: { id: string; token: string }; room: RoomSnapshot }
  | { type: 'room'; room: RoomSnapshot }
  | { type: 'chat'; message: RoomChatMessage }
  | { type: 'pong'; server_now: number }
  | { type: 'error'; code: string; message: string }
export type RoomClientMessage =
  | { type: 'create'; name: string }
  | { type: 'join'; code: string; name: string; token?: string | null }
  | { type: 'settings'; settings: Partial<RoomSettings> }
  | { type: 'start' }
  | { type: 'chat'; text: string }
  | { type: 'answer'; index: number; choice: number }
  | { type: 'next' }
  | { type: 'lobby' }
  | { type: 'ping' }

export function roomPool(
  source: RoomSource = 'original',
  genres: RoomGenre[] = [],
  signal?: AbortSignal,
  difficulty: RoomDifficulty = 'random',
): Promise<RoomPool> {
  if (isMock)
    return Promise.resolve({
      total: 0,
      min_songs: 4,
      agencies: ROOM_GROUPS.map((g) => ({ name: g.value, count: 0 })),
      artists: [],
    })
  const params = new URLSearchParams({ source })
  if (source !== 'original') {
    for (const genre of genres) params.append('genre', genre)
    if (difficulty !== 'random') params.set('difficulty', difficulty)
  }
  return request<RoomPool>(`/api/quiz/rooms/pool?${params}`, signal)
}

export function roomSocketUrl(location: Pick<Location, 'protocol' | 'host'> = window.location) {
  return `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/quiz/rooms/ws`
}

export function roomInviteUrl(code: string, location: Pick<Location, 'origin'> = window.location) {
  return `${location.origin}/quiz?view=room&room=${encodeURIComponent(code)}`
}

/** Points for a correct answer: 500 plus up to 500 for speed (same rule as the server). */
export const ROOM_BASE_POINTS = 500
