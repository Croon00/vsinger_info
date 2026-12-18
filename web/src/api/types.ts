export interface StreamGroup {
  key: string
  name: string
  kind: 'agency' | 'group'
  account_ids: number[]
}

export interface LiveStream {
  account_id: number
  channel_id: string
  artist_id: number
  artist_name: string
  video_id: string
  title: string
  status?: 'live' | 'upcoming'
  started_at: string | null
  scheduled_at?: string | null
  avatar_url?: string
  avatar_variants?: Record<string, string>
  checked_at: string
}

export interface SearchOptions {
  artistId?: number
  artistIds?: number[]
  songKey?: string
  agency?: string
  start?: string
  end?: string
}
export interface Link {
  label: string
  url: string
}
export interface Artist {
  original_song_group?: { id: number; name: string; agency: string | null } | null
  theme_color?: string
  id: number
  name: string
  display_name: string
  aliases?: string[]
  related_artist_ids?: number[]
  member_birthdays?: { name: string; date: string }[]
  roman: string
  agency: string
  image: string
  image_source: string
  image_variants?: Record<string, string>
  image_position?: string
  official_url: string
  links: Link[]
  birthday: string | null
  debut_date?: string | null
  youtube_subscriber_count?: number | null
  youtube_channel_created_at?: string | null
  youtube_statistics_updated_at?: string | null
  youtube_statistics_source?: string | null
  spotify_genres?: string[]
  intro: string
}
export interface Performance {
  id: number
  song_title: string
  song_title_ko?: string
  original_artist: string
  original_artist_ko?: string
  start_seconds: number
}
export interface Live {
  is_sample?: boolean
  id: number
  artist_id: number | null
  title: string
  title_ko: string
  video_id: string
  broadcast_at: string
  duration_seconds: number
  performance_count?: number | null
  performances: Performance[]
  source_url: string
  metadata_note?: string
}
export interface SearchPerformance extends Performance {
  live: Live
  artist: Pick<Artist, 'name' | 'display_name'> & { id: number | null }
}
export interface SearchResults {
  total?: number
  limited?: boolean
  artists: Artist[]
  performances: SearchPerformance[]
}
export interface Page<T> {
  items: T[]
  total: number
  offset: number
  limit: number
}
/** `acoustic`: utawaku streams titled 弾き語り/アカペラ, one entry per stream. */
export type SongKind = 'utawaku' | 'cover' | 'original' | 'acoustic'
export interface MusicTagOptions {
  genres: { value: string; label: string }[]
  moods: { value: string; label: string }[]
}
export interface ExploredSong {
  genres?: string[]
  moods?: string[]
  audio_tags?: { value: string; label: string }[]
  music_tag_sources?: {
    dimension: string
    tag: string
    source_url: string
    excerpt: string
    basis?: 'audio_analysis' | null
  }[]
  key: string
  title: string
  title_ko: string | null
  artist_name: string
  youtube_video_id: string | null
  view_count: number | null
  views_updated_at: string | null
  performance_count: number | null
  artist_count: number | null
  archive_id: number | null
  start_seconds: number | null
  published_at: string | null
  recording_id?: number | null
  /** Originals: recording whose lyrics are registered, if any. */
  lyrics_recording_id?: number | null
  lyrics_version?: number
  /** Originals: title quiz translation and Korean reading (unreviewed file data or edits). */
  title_translation_ko?: string | null
  title_reading_ko?: string | null
  /** Covers and originals: singers' Korean names; utawaku: original artists' (original name where none) */
  artist_name_ko?: string | null
  /** Acoustic streams: the title says 弾き語り / アカペラ */
  hikigatari?: boolean | null
  acapella?: boolean | null
  sleep?: boolean | null
  anisong?: boolean | null
  vocaloid?: boolean | null
  piano?: boolean | null
  unplugged?: boolean | null
  /** Utawaku: original MV thumbnail, else album cover; null keeps the music-note placeholder. */
  image_url?: string | null
  image_source?: 'mv' | 'album' | null
  /** Utawaku: the one artist who sang it in the current scope */
  singer_name?: string | null
  singer_name_ko?: string | null
  /** Covers: Korean title of the song matched from the video title */
  song_title_ko?: string | null
}
export interface CoverSiblings {
  /** Song matched from the cover's video title; null (and no items) when none matched */
  song_id: number | null
  song_title: string | null
  song_title_ko: string | null
  items: ExploredSong[]
}
export interface Statistics extends ReturnType<
  typeof import('@/lib/artist-statistics').artistStatistics
> {
  activity: { month: string; count: number }[]
}
export interface Track {
  youtube_url?: string
  lyrics_id?: number
  id: number | string
  song_id?: number
  title: string
  title_ko: string
  duration: string
  duration_ms?: number
  disc_number?: number
  track_number?: number
  has_lyrics: boolean
  // Track performers; empty means no known performer.
  artists?: { id?: number; name: string; name_ko: string }[]
}
export interface Album {
  id: string
  artist_id: number
  name: string
  album_type: 'album' | 'single' | 'ep' | 'compilation' | 'other'
  release_date: string
  image_url: string
  total_tracks?: number
  // Artist listings only: false when the artist is credited on tracks only (appears on).
  is_primary?: boolean
  tracks_loaded?: boolean
  tracks: Track[]
  source_url: string
  is_sample: boolean
}
export interface Lyrics {
  recording_id?: number
  needs_review?: boolean
  lyrics_source_url?: string | null
  lyrics_source_type?: string
  song_id: number | null
  original_title: string
  artist_name: string
  original_lyrics: string
  translation_ko: string
  pronunciation_ko: string
  is_sample: boolean
}
export interface ConcertTicketWindow {
  label: string
  opens_at: string
  closes_at: string
  url: string
  price_text: string
}
export interface Concert {
  title_ko?: string | null
  venue_ko?: string | null
  key_visual_url?: string | null
  stream_url?: string | null
  /** 'announcement' when the entry comes from an official X post (spec 024). */
  source_kind?: string
  ticket_windows?: ConcertTicketWindow[]
  artist_ids?: number[]
  ticket_url?: string
  id: number
  artist_id: number
  title: string
  starts_at: string
  venue: string
  city: string
  price_text: string
  source_url: string
  is_sample: boolean
  event_format: 'onsite' | 'hybrid' | 'online'
}
export interface CalendarEvent {
  id: string
  artist_id: number
  title: string
  date: string
  kind: 'concert' | 'birthday'
  concert?: Concert
  person?: string
}
export interface Cover {
  id: number
  youtube_video_id: string
  youtube_url: string
  title: string
  published_at: string | null
  duration_seconds: number | null
  view_count?: number | null
}
export type CoverOrder = 'latest' | 'oldest' | 'views'
