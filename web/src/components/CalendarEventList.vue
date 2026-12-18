<script setup lang="ts">
import { Cake, CalendarDays as CalendarIcon, ChevronRight } from '@lucide/vue'
import type { Artist, CalendarEvent } from '@/api/types'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import ConcertVisual from './ConcertVisual.vue'
import ArtistAvatar from '@/components/ArtistAvatar.vue'
import { formatDate } from '@/lib/dates'
import { cn } from '@/lib/utils'
const props = defineProps<{ events: CalendarEvent[]; artists: Artist[]; showDate?: boolean }>()
defineEmits<{ select: [event: CalendarEvent] }>()
const artist = (id: number) => props.artists.find((a) => a.id === id)
function subtitle(event: CalendarEvent) {
  const owner = artist(event.artist_id)
  if (event.kind === 'birthday' && owner?.display_name?.trim())
    return event.person
      ? `${owner.display_name} · ${event.person} 생일`
      : `${owner.display_name} 생일`
  return event.concert?.venue || owner?.name
}
</script>
<template>
  <div class="agenda-list">
    <template v-for="(event, index) in events" :key="event.id + event.date">
      <Separator v-if="index" />
      <Button
        variant="ghost"
        :class="cn('schedule-entry', showDate ? 'month-event' : 'agenda-item')"
        @click="$emit('select', event)"
      >
        <span v-if="showDate" class="entry-date">
          <strong>{{ Number(event.date.slice(-2)) }}</strong>
          <span>
            {{
              formatDate(event.date, {
                year: undefined,
                month: undefined,
                day: undefined,
                weekday: 'short',
              })
            }}
          </span>
        </span>
        <ConcertVisual
          v-if="event.concert"
          :concert="event.concert"
          :artist="artist(event.artist_id)"
        />
        <ArtistAvatar v-else :artist="artist(event.artist_id)" class="size-9" />
        <span class="entry-copy">
          <span class="entry-kind">
            <component :is="event.kind === 'birthday' ? Cake : CalendarIcon" />
            {{ event.kind === 'birthday' ? '생일' : '공연' }}
          </span>
          <span class="entry-title">
            {{ event.title }}
            <small v-if="event.concert?.title_ko" class="ml-1 text-muted-foreground" lang="ko">
              {{ event.concert.title_ko }}
            </small>
          </span>
          <span class="entry-place line-clamp-2 wrap-anywhere">
            {{ subtitle(event) }}
            <small v-if="event.concert?.venue_ko" class="ml-1">{{ event.concert.venue_ko }}</small>
            <span v-if="event.concert?.price_text" class="ml-1">
              · {{ event.concert.price_text }}
            </span>
          </span>
        </span>
        <ChevronRight data-icon="inline-end" />
      </Button>
    </template>
  </div>
</template>
