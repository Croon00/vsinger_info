// Test stage: artist recommendation from utawaku (karaoke stream) song history.
import { request } from './http'

export type UtawakuTag =
  | 'anime'
  | 'jpop'
  | 'vocaloid'
  | 'western'
  | 'other'
  | 'vsinger-original'
  | 'band'
  | 'piano'
  | 'acoustic'
  | 'orchestral'
  | 'electronic'
  | 'rock'
  | 'ballad'
  | 'funk'
  | 'synth-pop'
  | 'dance-pop'
  | 'calm'
  | 'upbeat'
  | 'powerful'
  | 'grand'
  | 'bright'
  | 'warm'
  | 'healing'
  | 'melancholic'
  | 'dreamy'
  | 'dark'
  | 'high_notes'
  | 'fast_lyrics'
  | 'rap'
  | 'duet'
// Not a song tag: performances in streams titled 弾き語り (the singer plays their own accompaniment).
export type PerformTag = 'hikigatari'
type OriginalStyleFamily =
  | 'rock'
  | 'electronic'
  | 'pop'
  | 'jazz'
  | 'funk'
  | 'hiphop'
  | 'folk'
  | 'latin'
  | 'classical'
  | 'stage'
type OriginalStyleTag = `style-${OriginalStyleFamily}-${string}`
type SongTag = UtawakuTag | OriginalStyleTag
export type RecommendTag = SongTag | PerformTag
export type TagGroup = 'genre' | 'sound' | 'style' | 'energy' | 'emotion' | 'vocal' | 'perform'
export interface RecommendOptions {
  groups: { value: TagGroup; label: string }[]
  tags: { value: RecommendTag; label: string; group: TagGroup; song_count: number }[]
  tag_source: string
  tagged_song_count: number
  agencies: string[]
  source: RecommendSource
  min_count: number
  candidate_count: number
  covers?: number | null
  matched_covers?: number | null
}
export interface RecommendSong {
  song_id: number
  title: string
  title_ko: string | null
  artist_name: string
  performance_count: number
  singer_count: number
  tags: SongTag[]
  /** Times sung in streams titled 弾き語り */
  hikigatari_count: number
}
export type RecommendMode = 'specialist' | 'versatile'
// utawaku: live karaoke performances; cover: official cover videos matched to songs by title.
export type RecommendSource = 'utawaku' | 'cover' | 'original'
export interface FeatureTag {
  value: SongTag
  label: string
  share: number
  lift: number
}
export interface ArtistUtawakuProfile {
  artist_id: number
  available: boolean
  source: RecommendSource
  tagged_performances: number
  feature_tags: FeatureTag[]
  balanced: boolean
  versatility: number | null
  /** Hikigatari badge: enough of the singer's records are 弾き語り streams (or cover videos) */
  hikigatari: boolean
  hikigatari_share: number
  hikigatari_performances: number
}
export interface RecommendedArtist {
  artist_id: number
  name: string
  name_ko: string | null
  agency: string | null
  score: number
  total_performances: number
  matched_performances: number
  match_share: number
  matched_song_count: number
  top_songs: {
    song_id: number
    title: string
    title_ko?: string | null
    artist_name: string
    count: number
    /** Cover source: newest cover video. Utawaku source: most recent public stream of the song. */
    video_id?: string | null
    /** Utawaku source: that stream's archive and the song's start second */
    archive_id?: number | null
    start_seconds?: number | null
  }[]
  feature_tags: FeatureTag[]
  balanced: boolean
  versatility: number | null
  hikigatari: boolean
  hikigatari_share: number
  hikigatari_performances: number
}

function query(values: Record<string, string | number | (string | number)[] | undefined>) {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(values)) {
    if (Array.isArray(value)) value.forEach((item) => params.append(key, String(item)))
    else if (value !== undefined && value !== '') params.set(key, String(value))
  }
  return params.toString()
}

export const recommendApi = {
  options: (source: RecommendSource, signal?: AbortSignal) =>
    request<RecommendOptions>(`/api/recommend/utawaku/options?${query({ source })}`, signal),
  songs: (
    source: RecommendSource,
    q: string,
    tags: RecommendTag[],
    offset: number,
    limit: number,
    signal?: AbortSignal,
  ) =>
    request<{ items: RecommendSong[]; total: number }>(
      `/api/recommend/utawaku/songs?${query({ source, q, tags, offset, limit })}`,
      signal,
    ),
  artists: (
    input: {
      songIds?: number[]
      tags?: RecommendTag[]
      agency?: string
      mode?: RecommendMode
      source?: RecommendSource
    },
    signal?: AbortSignal,
  ) =>
    request<{ items: RecommendedArtist[]; candidate_count: number }>(
      `/api/recommend/utawaku/artists?${query({
        song_ids: input.songIds ?? [],
        tags: input.tags ?? [],
        agency: input.agency ?? 'all',
        mode: input.mode ?? 'specialist',
        source: input.source ?? 'utawaku',
        limit: 12,
      })}`,
      signal,
    ),
  profile: (artistId: number, signal?: AbortSignal) =>
    request<ArtistUtawakuProfile>(`/api/recommend/utawaku/artists/${artistId}/profile`, signal),
}
