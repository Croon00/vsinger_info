<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import type { RecommendOptions, RecommendTag, TagGroup } from '@/api/recommend'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'

// One multi-select row per tag group (장르·사운드·에너지·감정·연주). Same group = OR, across groups = AND.
// 연주(히키가타리) matches performances in 弾き語り streams rather than a song tag.
const props = defineProps<{
  options: RecommendOptions
  size?: 'default' | 'sm'
}>()
const model = defineModel<RecommendTag[]>({ required: true })
const showDetails = ref(false)
const panelId = useId()
const detailFamily = ref('all')
const detailQuery = ref<string | number>('')
const families = [
  { value: 'rock', label: '록·메탈' },
  { value: 'electronic', label: '전자음악' },
  { value: 'pop', label: '팝' },
  { value: 'jazz', label: '재즈' },
  { value: 'funk', label: 'R&B·소울·펑크' },
  { value: 'hiphop', label: '힙합' },
  { value: 'folk', label: '포크·월드' },
  { value: 'latin', label: '라틴' },
  { value: 'classical', label: '클래식' },
  { value: 'stage', label: '사운드트랙' },
] as const

type TagOption = RecommendOptions['tags'][number]
const availableTags = computed(() => props.options.tags.filter((tag) => tag.song_count > 0))
const detailTags = computed(() =>
  availableTags.value
    .filter((tag) => tag.value.startsWith('style-'))
    .sort((a, b) => b.song_count - a.song_count || a.label.localeCompare(b.label, 'ko')),
)
const availableFamilies = computed(() =>
  families.filter(({ value }) =>
    detailTags.value.some((tag) => tag.value.startsWith(`style-${value}-`)),
  ),
)

function searchKey(value: string) {
  return value.toLowerCase().replace(/[^\p{L}\p{N}]/gu, '')
}

const detailMatches = computed(() => {
  const query = searchKey(String(detailQuery.value))
  return detailTags.value.filter(
    ({ label, value }) =>
      (detailFamily.value === 'all' || value.startsWith(`style-${detailFamily.value}-`)) &&
      (searchKey(label).includes(query) ||
        searchKey(value.split('-').slice(2).join('')).includes(query)),
  )
})

const shownDetails = computed(
  () => new Set(showDetails.value ? detailMatches.value.map((tag) => tag.value) : []),
)

function visibleTags(group: TagGroup) {
  return availableTags.value.filter(
    (tag) =>
      tag.group === group &&
      (!tag.value.startsWith('style-') ||
        (model.value.includes(tag.value) && !shownDetails.value.has(tag.value))),
  )
}

function selected(options: TagOption[]) {
  return options.filter((tag) => model.value.includes(tag.value)).map((tag) => tag.value)
}

function update(options: TagOption[], values: unknown) {
  const editable = new Set(options.map((tag) => tag.value))
  model.value = [...model.value.filter((tag) => !editable.has(tag)), ...(values as RecommendTag[])]
}
</script>

<template>
  <div class="tag-picker">
    <div
      v-for="group in options.groups"
      :key="group.value"
      class="tag-picker-row"
      :data-recommend-tone="group.value"
    >
      <span class="tag-picker-label recommend-tone-label">{{ group.label }}</span>
      <div class="min-w-0">
        <ToggleGroup
          type="multiple"
          variant="outline"
          :spacing="1.5"
          :size="size"
          class="tag-picker-items"
          :model-value="selected(visibleTags(group.value))"
          :aria-label="group.label"
          @update:model-value="(values) => update(visibleTags(group.value), values)"
        >
          <ToggleGroupItem
            v-for="tag in visibleTags(group.value)"
            :key="tag.value"
            :value="tag.value"
            class="recommend-choice px-2"
          >
            {{ tag.label }}
          </ToggleGroupItem>
        </ToggleGroup>
        <Button
          v-if="group.value === 'style' && detailTags.length"
          type="button"
          variant="ghost"
          size="sm"
          class="mt-1"
          :aria-expanded="showDetails"
          :aria-controls="panelId"
          @click="showDetails = !showDetails"
        >
          {{ showDetails ? '세부 스타일 접기' : '세부 스타일 보기' }}
        </Button>
        <div
          v-if="group.value === 'style' && detailTags.length"
          v-show="showDetails"
          :id="panelId"
          class="mt-2 grid gap-2"
        >
          <div class="flex flex-wrap gap-2">
            <NativeSelect v-model="detailFamily" aria-label="세부 스타일 계열" class="min-w-28">
              <NativeSelectOption value="all">전체 계열</NativeSelectOption>
              <NativeSelectOption
                v-for="family in availableFamilies"
                :key="family.value"
                :value="family.value"
              >
                {{ family.label }}
              </NativeSelectOption>
            </NativeSelect>
            <Input
              v-model="detailQuery"
              type="search"
              aria-label="세부 스타일 이름 검색"
              placeholder="세부 스타일 검색"
              class="min-w-36 flex-1"
            />
          </div>
          <p role="status" class="text-xs text-muted-foreground">
            {{
              detailMatches.length
                ? `${detailMatches.length}개 스타일`
                : '일치하는 세부 스타일이 없습니다'
            }}
          </p>
          <div v-if="detailMatches.length" class="max-h-44 overflow-y-auto p-1">
            <ToggleGroup
              type="multiple"
              variant="outline"
              :spacing="1.5"
              :size="size"
              class="tag-picker-items"
              :model-value="selected(detailMatches)"
              aria-label="세부 스타일"
              @update:model-value="(values) => update(detailMatches, values)"
            >
              <ToggleGroupItem
                v-for="tag in detailMatches"
                :key="tag.value"
                :value="tag.value"
                class="recommend-choice whitespace-normal px-2"
              >
                {{ tag.label }}
              </ToggleGroupItem>
            </ToggleGroup>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tag-picker {
  display: grid;
  gap: 12px;
}
.tag-picker-row {
  display: grid;
  grid-template-columns: 42px minmax(0, 1fr);
  align-items: start;
  gap: 8px;
}
.tag-picker-label {
  padding-block: 6px;
  font-size: 12px;
  font-weight: 500;
}
.tag-picker-items {
  flex-wrap: wrap;
  justify-content: flex-start;
}
</style>
