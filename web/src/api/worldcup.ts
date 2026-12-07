// World cup results and statistics. Not cached: statistics change with every finished run.
import { isMock } from './config'

export interface WorldcupSongStat {
  video_id: string
  title: string
  title_ko: string | null
  artist_name: string
  appearances: number
  championships: number
  championship_rate: number | null
  match_wins: number
  match_losses: number
  match_win_rate: number | null
}
export interface WorldcupStatsPage {
  items: WorldcupSongStat[]
  total: number
  offset: number
  limit: number
  total_runs: number
}
export type WorldcupStatOrder = 'championships' | 'championship_rate' | 'match_win_rate'
export type WorldcupSongKind = 'original' | 'cover'
export interface WorldcupPoolSummary {
  song_kind: WorldcupSongKind
  mv_only?: boolean
  total: number
  agencies: { name: string; count: number }[]
  artists: { id: number; count: number }[]
}

export class WorldcupApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message)
  }
}

async function failure(response: Response) {
  if (response.status === 503) return new WorldcupApiError(503, '월드컵 통계를 아직 준비 중이에요.')
  if (response.status === 429)
    return new WorldcupApiError(429, '잠시 후 다시 시도해 주세요. 결과를 너무 자주 보냈어요.')
  return new WorldcupApiError(response.status, '월드컵 통계를 처리하지 못했어요.')
}

export async function submitWorldcup(
  body: unknown,
  signal?: AbortSignal,
): Promise<{ run_id: number; duplicate: boolean; winner: WorldcupSongStat | null }> {
  if (isMock) throw new WorldcupApiError(503, '목업 모드에서는 결과를 저장하지 않아요.')
  const response = await fetch('/api/worldcup/results', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  if (!response.ok) throw await failure(response)
  return response.json()
}

export async function worldcupStats(
  options: {
    songKind?: WorldcupSongKind
    agency?: string
    order?: WorldcupStatOrder
    minAppearances?: number
    videoIds?: string[]
    offset?: number
    limit?: number
  },
  signal?: AbortSignal,
): Promise<WorldcupStatsPage> {
  if (isMock) return { items: [], total: 0, offset: 0, limit: options.limit ?? 50, total_runs: 0 }
  const params = new URLSearchParams({
    song_kind: options.songKind ?? 'original',
    order: options.order ?? 'championships',
    min_appearances: String(options.minAppearances ?? 1),
    offset: String(options.offset ?? 0),
    limit: String(options.limit ?? 50),
  })
  if (options.agency) params.set('agency', options.agency)
  for (const id of options.videoIds ?? []) params.append('video_ids', id)
  const response = await fetch(`/api/worldcup/stats?${params}`, {
    headers: { Accept: 'application/json' },
    cache: 'no-store',
    signal,
  })
  if (!response.ok) throw await failure(response)
  return response.json()
}

/** Playable songs per agency and artist (cached by the server for a few minutes). */
export async function worldcupPoolSummary(
  songKind: WorldcupSongKind,
  signal?: AbortSignal,
  mvOnly = false,
): Promise<WorldcupPoolSummary> {
  const only = songKind === 'original' && mvOnly
  if (isMock) return { song_kind: songKind, mv_only: only, total: 0, agencies: [], artists: [] }
  const params = new URLSearchParams({ song_kind: songKind })
  if (only) params.set('mv_only', 'true')
  const response = await fetch(`/api/worldcup/pool-summary?${params}`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) throw await failure(response)
  return response.json()
}

export function percent(value: number | null) {
  return value == null ? '—' : `${(value * 100).toFixed(1)}%`
}

// Utawaku world cup: one song, every singer's latest singing-stream take (read-only).
export interface UtawakuSongOption {
  song_id: number
  title: string
  title_ko: string | null
  original_artist: string | null
  singers: number
}
export interface UtawakuEntry {
  artist_id: number
  name: string
  name_ko: string | null
  avatar_url: string | null
  agency: string | null
  video_id: string
  video_title: string
  start_seconds: number
  end_seconds: number | null
  broadcast_at: string | null
}
export interface UtawakuBracket {
  song_id: number
  title: string
  title_ko: string | null
  original_artist: string | null
  entries: UtawakuEntry[]
}

/** Every song sung by two or more singers, most singers first (about 1,300 on 2026-12-04). */
export async function utawakuSongs(signal?: AbortSignal): Promise<UtawakuSongOption[]> {
  if (isMock) return []
  const response = await fetch('/api/worldcup/utawaku/songs?limit=2000', {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) throw await failure(response)
  return (await response.json()).items
}

export async function utawakuBracket(
  songId: number,
  signal?: AbortSignal,
): Promise<UtawakuBracket> {
  if (isMock) throw new WorldcupApiError(503, '목업 모드에서는 우타와꾸 월드컵을 열 수 없어요.')
  const response = await fetch(`/api/worldcup/utawaku/songs/${songId}`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (response.status === 404)
    throw new WorldcupApiError(404, '이 곡은 두 명 이상이 부른 재생 가능한 우타와꾸가 없어요.')
  if (!response.ok) throw await failure(response)
  return response.json()
}

// Same-song cover world cup: one song, one cover video per singer (or duet) that covered it (read-only).
export interface CoverSongEntry {
  cover_id: number
  video_id: string
  video_title: string
  singers: string[]
  singers_ko: string[]
  avatar_url: string | null
  agency: string | null
  view_count: number | null
  published_at: string | null
}
export interface CoverSongBracket {
  song_id: number
  title: string
  title_ko: string | null
  original_artist: string | null
  entries: CoverSongEntry[]
}

/** Every song that two or more singers covered on video, most singers first. */
export async function coverSongs(signal?: AbortSignal): Promise<UtawakuSongOption[]> {
  if (isMock) return []
  const response = await fetch('/api/worldcup/cover-songs?limit=2000', {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok) throw await failure(response)
  return (await response.json()).items
}

export async function coverSongBracket(
  songId: number,
  signal?: AbortSignal,
): Promise<CoverSongBracket> {
  if (isMock) throw new WorldcupApiError(503, '목업 모드에서는 같은 곡 커버 월드컵을 열 수 없어요.')
  const response = await fetch(`/api/worldcup/cover-songs/${songId}`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (response.status === 404)
    throw new WorldcupApiError(404, '이 곡은 두 명 이상이 부른 커버 영상이 없어요.')
  if (!response.ok) throw await failure(response)
  return response.json()
}
