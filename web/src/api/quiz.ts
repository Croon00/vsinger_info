// Quizzes: taste-type result and "who sang it" rounds. Read-only; nothing is stored on the server.
import { isMock } from './config'
import { ApiError, request } from './http'

export interface QuizArtist {
  id: number
  name: string
  name_ko: string | null
  avatar_url: string | null
  agency: string | null
}
export interface QuizClip {
  archive_id: number
  video_id: string
  start_seconds: number
  artist_id: number
  artist_name: string | null
  artist_name_ko: string | null
  /** The stream title says 弾き語り */
  hikigatari: boolean
}
export interface AxisScores {
  energy: number
  mood: number
  origin: number
  sound: number
}
export type TasteStyle = 'rock' | 'ballad' | 'synth-pop' | 'dance-pop' | 'style-jazz-jazz'

export interface TasteSong {
  song_id: number
  title: string
  title_ko: string | null
  original_artist: string | null
  type: string
  matched_axes: number
  performance_count: number
  singer_count: number
  clip: QuizClip | null
  styles?: string[]
}

export interface TasteOriginalSong {
  recording_id: number
  title: string
  title_ko: string | null
  artist_name: string
  video_id: string
  matched_axes: ('energy' | 'mood' | 'sound')[]
  styles?: string[]
}
export interface TasteOriginalArtistMatch extends QuizArtist {
  similarity: number
  songs: TasteOriginalSong[]
  styles?: string[]
}

export interface TasteArtistMatch extends QuizArtist {
  similarity: number
  profile: AxisScores
  labeled_performances: number
  /** Feature tags from the recommendation (labels), e.g. '보카로' */
  feature_tags: string[]
  styles?: string[]
  /** Hikigatari badge from the recommendation */
  hikigatari: boolean
  hikigatari_share: number
  /** First of `songs` */
  song: TasteSong | null
  /** Up to 3 representative songs, ones with a public archive of this singer first */
  songs: TasteSong[]
}
export interface TasteResult {
  type_code: string
  scores: AxisScores
  hikigatari: number
  artists: TasteArtistMatch[]
  songs: TasteSong[]
  original_artists?: TasteOriginalArtistMatch[]
  original_songs?: TasteOriginalSong[]
  preferred_styles?: { value: TasteStyle; label: string }[]
  analyzed_artists: number
  analyzed_songs: number
}
export type SingerDifficulty = 'easy' | 'normal' | 'hard'
/** utawaku: setlist rows of singing streams, cover: the singers' own cover videos */
export type SingerSource = 'utawaku' | 'cover'
export interface SingerQuestion {
  source?: SingerSource
  /** Utawaku questions */
  performance_id?: number | null
  archive_id?: number | null
  /** Cover questions */
  cover_id?: number | null
  /** Cover video title; it names the singer, so show it only after answering */
  video_title?: string | null
  video_id: string
  start_seconds: number
  end_seconds: number | null
  clip_start_seconds?: number | null
  playback_end_seconds?: number | null
  /** Listening time before answering (120/60/30 s by difficulty, shorter for short songs) */
  listen_seconds?: number | null
  /** Stream time, or the cover's publish time */
  broadcast_at: string | null
  /** null for covers whose title is not linked to a song */
  song: {
    id: number
    title: string
    title_ko: string | null
    original_artist: string | null
  } | null
  choices: QuizArtist[]
  answer_id: number
}
export interface SingerRound {
  difficulty: SingerDifficulty
  source?: SingerSource
  questions: SingerQuestion[]
}
export interface SingerPool {
  artist_count: number
  min_performances: number
  agencies: { name: string; artist_count: number }[]
}

const mockError = () => new ApiError(503, '목업 모드에서는 퀴즈 데이터를 불러오지 않아요.')

/** `hikigatari`: preference for 弾き語り streams in [-1, 1]; it only reweights the singer ranking. */
export function tasteResult(
  scores: AxisScores,
  hikigatari: number,
  styles: TasteStyle[],
  signal?: AbortSignal,
) {
  if (isMock) return Promise.reject(mockError())
  const params = new URLSearchParams(
    Object.entries({ ...scores, hikigatari }).map(([key, value]) => [key, value.toFixed(3)]),
  )
  for (const style of styles) params.append('style', style)
  return request<TasteResult>(`/api/quiz/taste/result?${params}`, signal)
}

export function singerPool(source: SingerSource, signal?: AbortSignal) {
  if (isMock) return Promise.reject(mockError())
  return request<SingerPool>(`/api/quiz/singer/pool?source=${source}`, signal)
}

export async function singerRound(
  options: {
    difficulty: SingerDifficulty
    agencies: string[]
    count?: number
    source?: SingerSource
  },
  signal?: AbortSignal,
) {
  if (isMock) throw mockError()
  const params = new URLSearchParams({
    difficulty: options.difficulty,
    count: String(options.count ?? 10),
    source: options.source ?? 'utawaku',
  })
  for (const agency of options.agencies) params.append('agency', agency)
  try {
    return await request<SingerRound>(`/api/quiz/singer/round?${params}`, signal)
  } catch (error) {
    if (error instanceof ApiError && error.status === 422)
      throw new ApiError(422, '고른 범위에 VTuber가 4명 이상 있어야 문제를 낼 수 있어요.')
    throw error
  }
}

/** Embed URL for a short listening window; the browser plays only that part. */
export function clipEmbedUrl(videoId: string, start: number, seconds?: number) {
  const params = new URLSearchParams({
    autoplay: '1',
    playsinline: '1',
    rel: '0',
    start: String(Math.max(0, Math.floor(start))),
    origin: window.location.origin,
  })
  if (seconds) params.set('end', String(Math.floor(start + seconds)))
  return `https://www.youtube.com/embed/${videoId}?${params}`
}
