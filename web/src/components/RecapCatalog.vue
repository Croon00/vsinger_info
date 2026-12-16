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

defineProps<{
  kind: 'releases' | 'debuts' | 'shows' | 'stats' | 'collabs'
  track: number
  asOf: string
}>()
const route = useRoute()
const router = useRouter()
const artistById = new Map(catalog.artists.map((a) => [a.id, a]))
const name = (id: number) => artistById.get(id)!.name
const names = (ids: number[]) => ids.map(name).join(' · ')
const date = (iso: string) => Number(iso.slice(5, 7)) + '월 ' + Number(iso.slice(8, 10)) + '일'
const selected = computed(() => artistById.get(Number(route.query.artist)))
const statsKind = computed(() => (route.query.kind === 'all' ? 'all' : 'singing'))
const label = computed(() => (statsKind.value === 'all' ? '전체 방송' : '우타와꾸'))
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
  catalog.collabs.filter((c) => matches(c) && (!singingOnly.value || c.singing)),
)
const collabs = computed(() =>
  collabPool.value.filter(
    (c) => !partnerId.value || c.artists.some((i) => i === partnerId.value || act(i) === partnerId.value),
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
  () => route.fullPath,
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
          올해의
          <em>오리지널 신곡</em>
        </h1>
        <h1 v-else-if="kind === 'debuts'">
          올해 처음 만난
          <em>여섯 명</em>
        </h1>
        <h1 v-else-if="kind === 'shows'">
          무대 위의
          <em>RK Music</em>
        </h1>
        <h1 v-else-if="kind === 'collabs'">
          함께해서 더 즐거웠던
          <em>콜라보 방송</em>
        </h1>
        <h1 v-else>
          아티스트별
          <em>월간 방송 기록</em>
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
          노래 방송만
        </Button>
        <NativeSelect
          v-if="kind === 'stats'"
          aria-label="방송 유형"
          :model-value="statsKind"
          @update:model-value="update('kind', String($event))"
        >
          <NativeSelectOption value="singing">우타와꾸</NativeSelectOption>
          <NativeSelectOption value="all">전체 방송</NativeSelectOption>
        </NativeSelect>
        <NativeSelect
          aria-label="아티스트 선택"
          :model-value="String(selected?.id || '')"
          @update:model-value="update('artist', String($event))"
        >
          <NativeSelectOption value="">전체 아티스트</NativeSelectOption>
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
      총 {{ songs.length }}곡 · 발매일순으로 정리했어요. 멤버를 고르면 소속 유닛의 곡도 함께 보여요.
    </p>
    <p v-else-if="kind === 'debuts'">
      공식 프로필의 데뷔일 기준이에요. 듀오 멤버는 팀 데뷔일을 표시했어요.
    </p>
    <p v-else-if="kind === 'shows'">
      공연장에서 함께한 무대 {{ shows.length }}건 · 멤버를 고르면 소속 유닛 공연도 함께 보여요.
      시간은 한국 기준이에요.
    </p>
    <p v-else-if="kind === 'collabs'">
      서로 다른 RK Music 아티스트가 함께한 공개 방송 {{ collabPool.length }}건 · 같은 콜라보의 각자
      시점 방송은 하나로 묶었어요. 공연과 게스트 출연은 제외했어요.
    </p>
    <p v-else>
      숫자를 누르면 방송 목록이 열려요. 팀 방송과 진행자 미확인 방송은 그룹 행에 표시해요. 0은
      확인된 기록이 없다는 뜻이에요.
    </p>
    <div ref="list" class="recap-scroll" :key="statsKind" tabindex="0" aria-label="기록 목록">
      <template v-if="kind === 'releases'">
        <div v-if="!songs.length" class="p-6">이 명의로 확인된 올해 신곡이 없어요.</div>
        <div
          v-for="song in songs"
          :key="(song.url || song.video) + song.title"
          class="recap-entry recap-release"
        >
          <time :datetime="song.date">
            {{ date(song.date) }}
            <small v-if="song.mvOnly">MV 공개</small>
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
              영상
            </a>
            <a
              v-if="song.url"
              :href="song.url"
              target="_blank"
              rel="noopener noreferrer"
              :aria-label="
                song.title + (song.url.includes('spotify.com') ? ' Spotify' : ' 공식 링크')
              "
            >
              {{ song.url.includes('spotify.com') ? 'Spotify' : '공식' }}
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
                  .map((i) =>
                    item.id === i
                      ? artistById.get(i)?.ko
                      : name(i) + ' (' + artistById.get(i)?.ko + ')',
                  )
                  .join(' · ')
              }}
            </small>
          </div>
          <a :href="item.url" target="_blank" rel="noopener noreferrer">
            프로필
            <ArrowUpRight />
          </a>
        </div>
      </template>
      <template v-else-if="kind === 'collabs'">
        <section class="recap-partners" aria-labelledby="recap-partners-title">
          <h2 id="recap-partners-title">
            {{ selected ? selected.name + ' · 가장 많이 함께한 멤버' : '가장 자주 함께한 조합' }}
          </h2>
          <p v-if="!partners.length">확인된 콜라보가 없어요.</p>
          <ol>
            <li v-for="(p, i) in partners" :key="p.ids.join()">
              <button
                type="button"
                :aria-pressed="p.ids.length === 1 && partnerId === p.ids[0]"
                @click="pickPartner(p.ids)"
              >
                <b>{{ i + 1 }}</b>
                <span>{{ p.ids.map(name).join(' × ') }}</span>
                <small>{{ p.count }}회</small>
              </button>
            </li>
          </ol>
        </section>
        <div v-if="!collabs.length" class="p-6">선택한 조건에 맞는 콜라보 방송이 없어요.</div>
        <article v-for="c in collabs" :key="c.streams[0].video" class="recap-entry recap-collab">
          <time :datetime="c.date">
            {{ date(c.date) }}
            <small v-if="c.singing">노래</small>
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
                {{ c.streams.length > 1 ? names(s.artists) + ' 시점' : '방송 보기' }}
              </a>
            </div>
          </div>
        </article>
      </template>
      <template v-else-if="kind === 'shows'">
        <div v-if="!shows.length" class="p-6">선택한 조건에 맞는 공연 기록이 없어요.</div>
        <article
          v-for="show in shows"
          :key="show.date + show.title + show.url"
          class="recap-entry recap-show"
          :class="{ 'recap-fes': festival(show.title) }"
        >
          <time :datetime="show.date">
            {{ date(show.date) }}
            <small v-if="show.date > asOf.slice(0, 10)">예정</small>
          </time>
          <div class="recap-visual">
            <img
              v-if="show.image && !missingCovers.has(show.image)"
              :src="show.image"
              :alt="show.title + ' 키비주얼'"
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
            <small>{{ show.detail }}</small>
            <a v-if="show.note" :href="show.note" target="_blank" rel="noopener noreferrer">
              X 출연 공지
              <ArrowUpRight />
            </a>
            <a
              v-if="show.digest"
              :href="'https://www.youtube.com/watch?v=' + show.digest"
              target="_blank"
              rel="noopener noreferrer"
            >
              <Play />
              공식 하이라이트
            </a>
          </div>
          <a class="recap-show-source" :href="show.url" target="_blank" rel="noopener noreferrer">
            {{ show.url.includes('youtube') ? '영상' : show.url.includes('x.com/') ? 'X' : '출처' }}
            <ArrowUpRight />
          </a>
        </article>
      </template>
      <Table v-else>
        <TableHeader>
          <TableRow>
            <TableHead>아티스트</TableHead>
            <TableHead>연간</TableHead>
            <TableHead v-for="m in 12" :key="m">{{ m }}월</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-for="a in rows" :key="a.id">
            <TableCell>{{ a.name }}</TableCell>
            <TableCell v-for="(count, m) in [a.total, ...a.months]" :key="m">
              <button
                v-if="count"
                :aria-label="
                  a.name + ' ' + (m ? m + '월' : '연간') + ' ' + label + ' ' + count + '회'
                "
                @click="open(a.id, m)"
                :style="{ '--intensity': Math.min(48, count * 1.8 + 5) + '%' }"
              >
                {{ count }}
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
      <DialogContent class="sm:max-w-xl">
        <DialogHeader v-if="drill">
          <DialogTitle>
            {{ name(drill.id) }} · {{ drill.month ? drill.month + '월' : '연간' }} {{ label }}
          </DialogTitle>
          <DialogDescription>
            공개 방송 {{ matchingStreams?.length ?? '…' }}회 · 최근 방송부터 표시합니다.
          </DialogDescription>
        </DialogHeader>
        <div class="grid max-h-[58svh] gap-4 overflow-auto">
          <p v-if="loadFailed">방송 목록을 불러오지 못했어요. 닫은 뒤 다시 시도해 주세요.</p>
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
                {{ date(s.date) }} {{ s.singing ? ' · 우타와꾸' : '' }}
              </small>
              <p class="line-clamp-2">{{ s.title }}</p>
            </div>
          </a>
        </div>
      </DialogContent>
    </Dialog>
  </div>
</template>
