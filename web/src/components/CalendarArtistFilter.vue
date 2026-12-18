<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, ChevronDown, ListFilter, Minus } from '@lucide/vue'
import ArtistAvatar from '@/components/ArtistAvatar.vue'
import { Separator } from '@/components/ui/separator'
import type { Artist } from '@/api/types'
import { calendarArtistIds, calendarScope } from '@/composables/preferences'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Field, FieldGroup } from '@/components/ui/field'

const props = defineProps<{ artists: Artist[]; mobile: boolean }>()
const open = ref(false)
const expanded = ref<string | null>(null)
const query = ref('')
const draft = ref(new Set<number>())
const active = computed(() => calendarScope.value === 'custom')
const groups = computed(() => {
  const map = new Map<string, Artist[]>()
  for (const artist of props.artists) {
    const agency = artist.agency.trim()
    if (!map.has(agency)) map.set(agency, [])
    map.get(agency)!.push(artist)
  }
  return Array.from(map, ([agency, members]) => ({ agency, members })).sort(
    (a, b) => Number(!a.agency) - Number(!b.agency) || a.agency.localeCompare(b.agency, 'ko'),
  )
})
function normalize(text: string) {
  return text.normalize('NFKC').toLowerCase().replace(/\s/g, '')
}
const results = computed(() => {
  const term = normalize(query.value)
  return groups.value.flatMap(({ agency, members }) => {
    const label = agency || '소속사 미등록'
    const rows = normalize(label).includes(term)
      ? members
      : members.filter((a) =>
          [a.name, a.display_name, a.roman, ...(a.aliases ?? [])].some((name) =>
            normalize(name).includes(term),
          ),
        )
    return rows.length
      ? [{ label, members, rows, count: members.filter((a) => draft.value.has(a.id)).length }]
      : []
  })
})
function onOpen(value: boolean) {
  open.value = value
  if (!value) return
  expanded.value = null
  query.value = ''
  const saved = new Set(calendarArtistIds.value)
  draft.value = new Set(props.artists.filter((a) => saved.has(a.id)).map((a) => a.id))
}
function select(members: Artist[], checked: boolean) {
  for (const { id } of members) {
    if (checked) draft.value.add(id)
    else draft.value.delete(id)
  }
}
function toggleGroup(label: string) {
  expanded.value = query.value.trim() || expanded.value === label ? null : label
  query.value = ''
}
function apply() {
  calendarArtistIds.value = [...draft.value]
  calendarScope.value = 'custom'
  open.value = false
}
</script>

<template>
  <Dialog :open="open" @update:open="onOpen">
    <DialogTrigger as-child>
      <Button
        :variant="active ? 'default' : 'outline'"
        :disabled="!artists.length"
        aria-label="소속사 및 아티스트 선택"
        :aria-pressed="active"
      >
        <ListFilter :data-icon="mobile ? undefined : 'inline-start'" />
        <span v-if="!mobile">소속사 · 아티스트</span>
        <span v-if="active">{{ calendarArtistIds.length }}</span>
      </Button>
    </DialogTrigger>
    <DialogContent class="flex max-h-[85dvh] flex-col gap-3 sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>소속사 · 아티스트 선택</DialogTitle>
        <DialogDescription>소속사를 펼쳐 아티스트를 골라보세요.</DialogDescription>
      </DialogHeader>
      <FieldGroup>
        <Field>
          <Input
            v-model="query"
            type="search"
            placeholder="소속사 또는 아티스트 검색"
            aria-label="소속사 또는 아티스트 검색"
          />
        </Field>
      </FieldGroup>
      <div class="min-h-0 overflow-y-auto overscroll-contain">
        <section v-for="group in results" :key="group.label">
          <div class="flex items-center gap-1 py-1">
            <Button
              variant="ghost"
              size="icon"
              :aria-label="group.label + ' 전체 선택'"
              :aria-pressed="
                group.count === group.members.length ? true : group.count ? 'mixed' : false
              "
              @click="select(group.members, group.count !== group.members.length)"
            >
              <span
                class="grid size-5 place-items-center rounded-md border"
                :class="group.count > 0 && 'bg-primary text-primary-foreground'"
              >
                <Check v-if="group.count === group.members.length" />
                <Minus v-else-if="group.count" />
              </span>
            </Button>
            <Button
              variant="ghost"
              class="min-w-0 flex-1 justify-start"
              :aria-expanded="!!query.trim() || expanded === group.label"
              @click="toggleGroup(group.label)"
            >
              <span class="truncate">{{ group.label }}</span>
              <span class="ml-auto text-xs tabular-nums text-muted-foreground">
                {{ group.count ? group.count + ' / ' : '' }}{{ group.members.length }}명
              </span>
              <ChevronDown
                data-icon="inline-end"
                :class="(query.trim() || expanded === group.label) && 'rotate-180'"
              />
            </Button>
          </div>
          <div v-if="query.trim() || expanded === group.label" class="grid grid-cols-1 gap-1 pb-2">
            <Button
              v-for="a in group.rows"
              :key="a.id"
              :variant="draft.has(a.id) ? 'secondary' : 'ghost'"
              class="h-auto w-full min-w-0 justify-start gap-3 py-2"
              :aria-pressed="draft.has(a.id)"
              @click="select([a], !draft.has(a.id))"
            >
              <ArtistAvatar :artist="a" class="size-8 shrink-0" />
              <span class="flex min-w-0 flex-col items-start">
                <span class="max-w-full truncate">{{ a.name }}</span>
                <small
                  v-if="a.display_name && a.display_name !== a.name"
                  class="max-w-full truncate text-muted-foreground"
                >
                  {{ a.display_name }}
                </small>
              </span>
              <Check v-if="draft.has(a.id)" class="ml-auto" data-icon="inline-end" />
            </Button>
          </div>
          <Separator />
        </section>
        <p v-if="!results.length" class="py-6 text-center text-muted-foreground">
          검색 결과가 없습니다.
        </p>
      </div>
      <div class="flex items-center justify-between">
        <Button variant="ghost" :disabled="!draft.size" @click="draft.clear()">선택 초기화</Button>
        <Button :disabled="!draft.size" @click="apply">{{ draft.size }}명 적용</Button>
      </div>
    </DialogContent>
  </Dialog>
</template>
