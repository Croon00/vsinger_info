<script setup lang="ts">
import { computed, ref, watchPostEffect } from 'vue'
import { useStorage } from '@vueuse/core'
import { Download, Share2 } from '@lucide/vue'
import { Button } from '@/components/ui/button'
import { FieldGroup, Field, FieldLabel } from '@/components/ui/field'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import data from '@/data/kamitsubaki-recap-2026.json'

const props = defineProps<{ collabs: { title: string; artists: number[] }[] }>()
const picks = useStorage<Record<string, string>>('utamowa:kt:2026:picks', {})
const label = (w: { title: string; artists: number[] }) =>
  w.artists
    .map((id) => data.members.find((m) => m.id === id)?.name)
    .filter(Boolean)
    .join(' × ') +
  '  /  ' +
  w.title
const categories = [
  { name: '최애 멤버', options: data.members.filter((m) => !m.unit.length).map((m) => m.name) },
  { name: '발매곡', options: data.recordings.map(label) },
  { name: '커버', options: data.videos.filter((v) => v.kind === 'cover').map(label) },
  { name: 'MV', options: data.videos.filter((v) => v.kind === 'mv').map(label) },
  { name: '콜라보', options: props.collabs.map(label) },
  {
    name: '공연',
    options: data.concerts.filter((c) => c.date <= data.asOf.slice(0, 10)).map((c) => c.title),
  },
]
const selected = computed(() =>
  categories.map((c) => (c.options.includes(picks.value[c.name] ?? '') ? picks.value[c.name] : '')),
)
const ready = computed(() => selected.value.some(Boolean))
const canvas = ref<HTMLCanvasElement>()
const status = ref('')
const canShare = typeof navigator.canShare === 'function'
watchPostEffect(() => {
  const ctx = canvas.value?.getContext('2d')
  if (!ctx) return
  const bg = ctx.createRadialGradient(960, 0, 30, 900, 320, 1160)
  bg.addColorStop(0, '#983352')
  bg.addColorStop(1, '#160b15')
  ctx.fillStyle = bg
  ctx.fillRect(0, 0, 1080, 1350)
  ctx.strokeStyle = '#ffb3c155'
  for (let i = 0; i < 14; i++) {
    ctx.beginPath()
    ctx.arc(1000, 60, 100 + i * 15, 0, 2 * Math.PI)
    ctx.stroke()
  }
  const draw = (s: string, y: number, size: number, color = '#fff4ee') => {
    ctx.font = 'bold ' + size + 'px sans-serif'
    ctx.fillStyle = color
    ctx.fillText(s, 68, y, 944)
  }
  draw('MY YEAR IN MUSIC    /    2026', 84, 28, '#ffb3c1')
  draw('KAMITSUBAKI', 187, 88)
  categories.forEach((c, i) => {
    const y = 250 + i * 167
    ctx.fillStyle = '#ffb3c155'
    ctx.fillRect(68, y, 944, 2)
    draw('0' + (i + 1) + '    ' + c.name, y + 47, 28, '#ffb3c1')
    const value = selected.value[i] || '—'
    ctx.font = 'bold 38px sans-serif'
    let line = '',
      row = 0
    for (const char of value) {
      if (!row && ctx.measureText(line + char).width > 940) {
        draw(line, y + 98, 38)
        row++
        line = ''
      }
      line += char
    }
    draw(line, y + 98 + row * 46, 38)
  })
  draw('UtaMowa    /    2026 RECAP', 1300, 27, '#ffb3c1')
  status.value = ''
})
async function save(share = false) {
  const blob = await new Promise<Blob | null>((resolve) => canvas.value!.toBlob(resolve))
  if (!blob) {
    status.value = '이미지를 만들 수 없어요.'
    return
  }
  const file = new File([blob], 'kamitsubaki-2026.png', { type: 'image/png' })
  if (share && navigator.canShare?.({ files: [file] })) {
    try {
      await navigator.share({ files: [file] })
      return
    } catch (e) {
      if (e instanceof Error && e.name === 'AbortError') return
    }
  }
  const link = document.createElement('a')
  link.download = file.name
  link.href = URL.createObjectURL(file)
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 30000)
  if (share) status.value = '파일 공유를 사용할 수 없어 PNG로 저장했어요.'
}
</script>
<template>
  <div class="recap-scroll recap-ranking">
    <div class="kt-picks">
      <FieldGroup class="min-w-0 gap-2">
        <Field v-for="(c, i) in categories" :key="c.name" class="gap-1 min-w-0">
          <FieldLabel :for="'kt-pick-' + i">{{ c.name }}</FieldLabel>
          <NativeSelect
            :id="'kt-pick-' + i"
            class="w-full min-w-0"
            :model-value="selected[i]"
            @update:model-value="picks[c.name] = String($event)"
          >
            <NativeSelectOption value="">선택하기</NativeSelectOption>
            <NativeSelectOption v-for="(v, j) in c.options" :key="j" :value="v">
              {{ v }}
            </NativeSelectOption>
          </NativeSelect>
        </Field>
      </FieldGroup>
      <div class="flex flex-col gap-3">
        <canvas
          ref="canvas"
          width="1080"
          height="1350"
          class="w-full rounded-lg"
          aria-label="내 결산 카드 미리보기"
        />
        <div class="flex flex-wrap justify-center gap-2">
          <Button :disabled="!ready" @click="save()">
            <Download />
            PNG 저장
          </Button>
          <Button v-if="canShare" variant="outline" :disabled="!ready" @click="save(true)">
            <Share2 />
            공유
          </Button>
        </div>
        <small v-if="status" role="status">{{ status }}</small>
      </div>
    </div>
  </div>
</template>
<style scoped>
.kt-picks {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 24px;
  align-items: center;
  padding-block: 12px;
}
.kt-picks canvas {
  max-width: min(30svh, 320px);
  margin-inline: auto;
}
@media (max-width: 980px) {
  .kt-picks {
    grid-template-columns: 100%;
  }
}
</style>
