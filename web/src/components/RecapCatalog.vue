<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useFetch } from '@vueuse/core'
import { ArrowUpRight, Disc3, Play, Ticket } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import {
  Table,
  TableHeader,
  TableRow,
  TableHead,
  TableBody,
  TableCell,
} from '@/components/ui/table'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from '@/components/ui/dialog'
import catalog from '@/data/rk-catalog-2026.json'
import streamsUrl from '@/data/rk-streams-2026.json?url'
import ArchiveThumbnail from '@/components/ArchiveThumbnail.vue'
import { useRecapLanguage } from '@/composables/useRecapLanguage'
import { recapShowDetail } from '@/lib/recap-show-details'

defineProps<{
  kind: 'releases' | 'debuts' | 'shows' | 'stats' | 'collabs'
  track: number
  asOf: string
}>()
const route = useRoute()
const router = useRouter()
const { language, t, date, monthLabel, number } = useRecapLanguage()
const artistById = new Map(catalog.artists.map((a) => [a.id, a]))
const name = (id: number) => artistById.get(id)!.name
const names = (ids: number[]) => ids.map(name).join(' · ')
function debutName(id: number, member: number) {
  const artist = artistById.get(member)!
  if (language.value !== 'ko' || !artist.ko) return id === member ? '' : artist.name
  return id === member ? artist.ko : artist.name + ' (' + artist.ko + ')'
}
const selected = computed(() => artistById.get(Number(route.query.artist)))
const statsKind = computed(() => (route.query.kind === 'all' ? 'all' : 'singing'))
const label = computed(() => t(statsKind.value === 'all' ? 'allStreams' : 'singingStreams'))
const matches = (item: { artists: number[] }) =>
  !selected.value ||
  item.artists.includes(selected.value.id) ||
  (!!selected.value.group && item.artists.includes(selected.value.group))
const songs = computed(() => catalog.releases.filter(matches))
const missingCovers = ref(new Set<string>())
const festival = (title: string) => title.startsWith('RK Music Fes.')
const shows = computed(() =>
  catalog.shows.filter(matches).filter((show) => route.query.fes !== '1' || festival(show.title)),
)
// Members of one act (KMNZ and LITA) never count as each other's collab partner.
const act = (id: number) => artistById.get(id)?.group ?? id
const partnerId = computed(() => {
  const id = Number(route.query.with)
  return artistById.has(id) ? id : undefined
})
const singingOnly = computed(() => route.query.sing === '1')
const collabPool = computed(() =>
  catalog.collabs.filter((c) => {
    if (singingOnly.value && !c.singing) return false
    const artist = selected.value
    return !artist || c.artists.some((id) => id === artist.id || act(id) === artist.id)
  }),
)
const collabs = computed(() =>
  collabPool.value.filter(
    (c) =>
      !partnerId.value ||
      c.artists.some((i) => i === partnerId.value || act(i) === partnerId.value),
  ),
)
// With an artist selected: who they collaborated with most. Otherwise: the most frequent pairs.
const partners = computed(() => {
  const counts = new Map<string, { ids: number[]; count: number }>()
  for (const c of collabPool.value) {
    const pairs: number[][] = []
    if (selected.value) {
      const own = act(selected.value.id)
      for (const i of new Set(c.artists.filter((i) => act(i) !== own))) pairs.push([i])
    } else {
      for (const a of c.artists)
        for (const b of c.artists) if (a < b && act(a) !== act(b)) pairs.push([a, b])
    }
    for (const ids of pairs) {
      const entry = counts.get(ids.join()) ?? { ids, count: 0 }
      entry.count++
      counts.set(ids.join(), entry)
    }
  }
  return [...counts.values()]
    .sort((a, b) => b.count - a.count || names(a.ids).localeCompare(names(b.ids), 'ja'))
    .slice(0, selected.value ? undefined : 10)
})
function pickPartner(ids: number[]) {
  const query = { ...route.query }
  if (ids.length === 2) {
    query.artist = String(ids[0])
    query.with = String(ids[1])
  } else if (partnerId.value === ids[0]) delete query.with
  else query.with = String(ids[0])
  router.replace({ query })
}
const sum = (values: number[]) => values.reduce((n, v) => n + v, 0)
const rows = computed(() =>
  catalog.artists
    .filter((a) => a.id !== 11 && (!selected.value || a.id === selected.value.id))
    .map((a) => ({
      ...a,
      months: a[statsKind.value],
      total: sum(a[statsKind.value]),
    }))
    .sort((a, b) => b.total - a.total),
)
const list = ref<HTMLElement>()
watch(
  [
    () => route.query.artist,
    () => route.query.with,
    () => route.query.sing,
    () => route.query.fes,
    statsKind,
  ],
  () => {
    list.value?.scrollTo(0, 0)
  },
)
function update(key: string, value: string) {
  router.replace({
    query: {
      ...route.query,
      [key]: value || undefined,
      // A partner filter belongs to the previously selected artist.
      ...(key === 'artist' ? { with: undefined } : {}),
    },
  })
}
const drill = ref<{ id: number; month: number }>()
type Stream = { artists: number[]; date: string; singing: boolean; video: string; title: string }
const {
  data: streams,
  error: loadFailed,
  execute: loadStreams,
  isFetching,
} = useFetch(streamsUrl, { immediate: false }).json<Stream[]>()
function open(id: number, month: number) {
  drill.value = { id, month }
  if (!streams.value && !isFetching.value) void loadStreams()
}
const matchingStreams = computed(() =>
  streams.value?.filter(
    (s) =>
      drill.value &&
      s.artists.includes(drill.value.id) &&
      (!drill.value.month || Number(s.date.slice(5, 7)) === drill.value.month) &&
      (statsKind.value === 'all' || s.singing),
  ),
)
</script>

<template>
  <div class="recap-catalog t-stagger-line t-stagger-line--1">
    <div class="flex flex-wrap items-end justify-between gap-4">
      <div>
        <div class="recap-kicker">RK Music 2026 / {{ String(track).padStart(2, '0') }}</div>
        <h1 v-if="kind === 'releases'">
          {{ t('releasesLead') }}
          <em>{{ t('releasesTitle') }}</em>
        </h1>
        <h1 v-else-if="kind === 'debuts'">
          {{ t('debutsLead') }}
          <em>{{ t('debutsTitle') }}</em>
        </h1>
        <h1 v-else-if="kind === 'shows'">
          {{ t('showsLead') }}
          <em>RK Music</em>
        </h1>
        <h1 v-else-if="kind === 'collabs'">
          {{ t('collabsLead') }}
          <em>{{ t('collabsTitle') }}</em>
        </h1>
        <h1 v-else>
          {{ t('statsLead') }}
          <em>{{ t('statsTitle') }}</em>
        </h1>
      </div>
      <div class="flex flex-wrap items-center gap-2" v-if="kind !== 'debuts'">
        <Button
          v-if="kind === 'shows'"
          :variant="route.query.fes === '1' ? 'default' : 'outline'"
          :aria-pressed="route.query.fes === '1'"
          @click="update('fes', route.query.fes === '1' ? '' : '1')"
        >
          RK Music Fes.
        </Button>
        <Button
          v-if="kind === 'collabs'"
          :variant="singingOnly ? 'default' : 'outline'"
          :aria-pressed="singingOnly"
          @click="update('sing', singingOnly ? '' : '1')"
        >
          {{ t('singingOnly') }}
        </Button>
        <NativeSelect
          v-if="kind === 'stats'"
          :aria-label="t('streamType')"
          :model-value="statsKind"
          @update:model-value="update('kind', String($event))"
        >
          <NativeSelectOption value="singing">{{ t('singingStreams') }}</NativeSelectOption>
          <NativeSelectOption value="all">{{ t('allStreams') }}</NativeSelectOption>
        </NativeSelect>
        <NativeSelect
          :aria-label="t('selectArtist')"
          :model-value="String(selected?.id || '')"
          @update:model-value="update('artist', String($event))"
        >
          <NativeSelectOption value="">{{ t('allArtists') }}</NativeSelectOption>
          <NativeSelectOption
            v-for="a in catalog.artists.filter((a) => a.id !== 11)"
            :key="a.id"
            :value="String(a.id)"
          >
            {{ a.name }}
          </NativeSelectOption>
        </NativeSelect>
      </div>
    </div>
    <p v-if="kind === 'releases'">
      {{ t('releasesHint', { count: number(songs.length) }) }}
    </p>
    <p v-else-if="kind === 'debuts'">
      {{ t('debutsHint') }}
    </p>
    <p v-else-if="kind === 'shows'">
      {{ t('showsHint', { count: number(shows.length) }) }}
    </p>
    <p v-else-if="kind === 'collabs'">
      {{ t('collabsHint', { count: number(collabPool.length) }) }}
    </p>
    <p v-else>
      {{ t('statsHint') }}
    </p>
    <div
      ref="list"
      class="recap-scroll"
      :key="statsKind"
      tabindex="0"
      :aria-label="t('recordList')"
    >
      <template v-if="kind === 'releases'">
        <div v-if="!songs.length" class="p-6">{{ t('noReleases') }}</div>
        <div
          v-for="song in songs"
          :key="(song.url || song.video) + song.title"
          class="recap-entry recap-release"
        >
          <time :datetime="song.date">
            {{ date(song.date) }}
            <small v-if="song.mvOnly">{{ t('mv') }}</small>
          </time>
          <div class="recap-jacket" aria-hidden="true">
            <img
              v-if="song.image && !missingCovers.has(song.image)"
              :src="song.image"
              alt=""
              width="144"
              height="144"
              loading="lazy"
              @error="missingCovers.add(song.image)"
            />
            <ArchiveThumbnail v-else-if="song.video" :video-id="song.video" />
            <Disc3 v-else />
          </div>
          <div class="recap-song min-w-0 flex-1">
            <strong>{{ song.title }}</strong>
            <small>{{ names(song.artists) }}</small>
          </div>
          <div class="recap-release-links">
            <a
              v-if="song.video"
              :href="'https://www.youtube.com/watch?v=' + song.video"
              target="_blank"
              rel="noopener noreferrer"
              :aria-label="song.title + ' YouTube'"
            >
              <Play />
              {{ t('video') }}
            </a>
            <a
              v-if="song.url"
              :href="song.url"
              target="_blank"
              rel="noopener noreferrer"
              :aria-label="
                song.title +
                ' ' +
                (song.url.includes('spotify.com') ? 'Spotify' : t('officialLink'))
              "
            >
              {{ song.url.includes('spotify.com') ? 'Spotify' : t('official') }}
              <ArrowUpRight />
            </a>
          </div>
        </div>
      </template>
      <template v-else-if="kind === 'debuts'">
        <div v-for="item in catalog.debuts" :key="item.id" class="recap-entry recap-debut">
          <time :datetime="item.date">{{ date(item.date) }}</time>
          <div class="flex-1">
            <strong>{{ name(item.id) }}</strong>
            <small>
              {{
                item.members
                  .map((id) => debutName(item.id, id))
                  .filter(Boolean)
                  .join(' · ')
              }}
            </small>
          </div>
          <a :href="item.url" target="_blank" rel="noopener noreferrer">
            {{ t('profile') }}
            <ArrowUpRight />
          </a>
        </div>
      </template>
      <template v-else-if="kind === 'collabs'">
        <section class="recap-partners" aria-labelledby="recap-partners-title">
          <h2 id="recap-partners-title">
            {{ selected ? t('topPartners', { artist: selected.name }) : t('topPairs') }}
          </h2>
          <p v-if="!partners.length">{{ t('noPartners') }}</p>
          <ol>
            <li v-for="(p, i) in partners" :key="p.ids.join()">
              <button
                type="button"
                :aria-pressed="p.ids.length === 1 && partnerId === p.ids[0]"
                @click="pickPartner(p.ids)"
              >
                <b>{{ i + 1 }}</b>
                <span>{{ p.ids.map(name).join(' × ') }}</span>
                <small>{{ t('times', { count: number(p.count) }) }}</small>
              </button>
            </li>
          </ol>
        </section>
        <div v-if="!collabs.length" class="p-6">{{ t('noCollabs') }}</div>
        <article v-for="c in collabs" :key="c.streams[0].video" class="recap-entry recap-collab">
          <time :datetime="c.date">
            {{ date(c.date) }}
            <small v-if="c.singing">{{ t('singing') }}</small>
          </time>
          <a
            class="recap-visual"
            :href="'https://www.youtube.com/watch?v=' + c.streams[0].video"
            target="_blank"
            rel="noopener noreferrer"
            :aria-label="c.streams[0].title + ' YouTube'"
          >
            <ArchiveThumbnail :video-id="c.streams[0].video" />
          </a>
          <div class="min-w-0 flex-1">
            <strong>{{ c.artists.map(name).join(' × ') }}</strong>
            <small class="line-clamp-2" :title="c.streams[0].title">{{ c.streams[0].title }}</small>
            <div class="recap-collab-links">
              <a
                v-for="s in c.streams"
                :key="s.video"
                :href="'https://www.youtube.com/watch?v=' + s.video"
                target="_blank"
                rel="noopener noreferrer"
                :title="s.title"
              >
                <Play />
                {{
                  c.streams.length > 1
                    ? t('viewpoint', { artist: names(s.artists) })
                    : t('watchStream')
                }}
              </a>
            </div>
          </div>
        </article>
      </template>
      <template v-else-if="kind === 'shows'">
        <div v-if="!shows.length" class="p-6">{{ t('noShows') }}</div>
        <article
          v-for="show in shows"
          :key="show.date + show.title + show.url"
          class="recap-entry recap-show"
          :class="{ 'recap-fes': festival(show.title) }"
        >
          <time :datetime="show.date">
            {{ date(show.date) }}
            <small v-if="show.date > asOf.slice(0, 10)">{{ t('upcoming') }}</small>
          </time>
          <div class="recap-visual">
            <img
              v-if="show.image && !missingCovers.has(show.image)"
              :src="show.image"
              :alt="show.title + ' ' + t('keyVisual')"
              width="320"
              height="180"
              loading="lazy"
              decoding="async"
              referrerpolicy="no-referrer"
              @error="missingCovers.add(show.image)"
            />
            <Ticket v-else aria-hidden="true" />
          </div>
          <div class="recap-show-body min-w-0 flex-1">
            <strong>{{ show.title }}</strong>
            <p>{{ names(show.artists) }}</p>
            <small>{{ recapShowDetail(show.detail, language) }}</small>
            <a v-if="show.note" :href="show.note" target="_blank" rel="noopener noreferrer">
              {{ t('announcement') }}
              <ArrowUpRight />
            </a>
            <a
              v-if="show.digest"
              :href="'https://www.youtube.com/watch?v=' + show.digest"
              target="_blank"
              rel="noopener noreferrer"
            >
              <Play />
              {{ t('highlights') }}
            </a>
          </div>
          <a class="recap-show-source" :href="show.url" target="_blank" rel="noopener noreferrer">
            {{
              show.url.includes('youtube')
                ? t('video')
                : show.url.includes('x.com/')
                  ? 'X'
                  : t('source')
            }}
            <ArrowUpRight />
          </a>
        </article>
      </template>
      <Table v-else>
        <TableHeader>
          <TableRow>
            <TableHead>{{ t('artist') }}</TableHead>
            <TableHead>{{ t('annual') }}</TableHead>
            <TableHead v-for="m in 12" :key="m">{{ monthLabel(m) }}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="a in rows" :key="a.id">
            <TableCell>{{ a.name }}</TableCell>
            <TableCell v-for="(count, m) in [a.total, ...a.months]" :key="m">
              <button
                v-if="count"
                :aria-label="
                  a.name +
                  ' ' +
                  (m ? monthLabel(m) : t('annual')) +
                  ' ' +
                  label +
                  ' ' +
                  t('times', { count: number(count) })
                "
                @click="open(a.id, m)"
                :style="{ '--intensity': Math.min(48, count * 1.8 + 5) + '%' }"
              >
                {{ number(count) }}
              </button>
              <span v-else>0</span>
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </div>
    <Dialog
      :open="!!drill"
      @update:open="
        (v) => {
          if (!v) drill = undefined
        }
      "
    >
      <DialogContent class="sm:max-w-xl" :lang="language" :close-label="t('close')">
        <DialogHeader v-if="drill">
          <DialogTitle>
            {{ name(drill.id) }} · {{ drill.month ? monthLabel(drill.month) : t('annual') }}
            {{ label }}
          </DialogTitle>
          <DialogDescription>
            {{
              t('publicStreamCount', {
                count: matchingStreams ? number(matchingStreams.length) : '…',
              })
            }}
          </DialogDescription>
        </DialogHeader>
        <div class="grid max-h-[58svh] gap-4 overflow-auto">
          <p v-if="loadFailed">{{ t('streamError') }}</p>
          <a
            v-for="s in matchingStreams"
            :key="s.video"
            class="flex items-center gap-3"
            :href="'https://www.youtube.com/watch?v=' + s.video"
            target="_blank"
            rel="noopener noreferrer"
          >
            <div class="w-24 shrink-0"><ArchiveThumbnail :video-id="s.video" /></div>
            <div class="min-w-0">
              <small class="text-muted-foreground">
                {{ date(s.date) }} {{ s.singing ? ' · ' + t('singingStreams') : '' }}
              </small>
              <p class="line-clamp-2">{{ s.title }}</p>
            </div>
          </a>
        </div>
      </DialogContent>
    </Dialog>
  </div>
</template>
