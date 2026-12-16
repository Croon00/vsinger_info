import { test, expect } from '@playwright/test'
import recap from '../../src/data/kamitsubaki-recap-2026.json' with { type: 'json' }

test('KAMITSUBAKI 리캡은 RK 리캡과 다른 주소이며 메뉴에 노출되지 않는다', async ({ page }) => {
  await page.route('https://**/*', (route) => route.abort())
  await page.goto('/')
  await expect(page.locator('a[href="/kamitsubaki-recap"]')).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Recap', exact: true })).toHaveAttribute(
    'href',
    '/recap',
  )
  await page.goto('/kamitsubaki-recap')
  await expect(page).toHaveTitle(/KAMITSUBAKI 2026 Recap/)
  await expect(page.locator('h1')).toContainText('KAMITSUBAKI')
  await page.goto('/recap')
  await expect(page).toHaveTitle(/RK Music 2026 Recap/)
})

test('KAMITSUBAKI 리캡의 챕터 이동과 발매·영상·콜라보 필터', async ({ page }) => {
  await page.route('https://**/*', (route) => route.abort())
  await page.goto('/kamitsubaki-recap')
  await page.getByRole('button', { name: '시작하기' }).click()
  await expect(page).toHaveURL(/track=2/)
  const uploads = recap.channels.reduce((sum, c) => sum + c.uploads, 0)
  await expect(page.locator('h1')).toContainText(uploads.toLocaleString('ko-KR'))

  // Releases: an artist chip narrows the list to that artist's works, units included.
  await page.getByRole('button', { name: '다음', exact: true }).click()
  await expect(page.locator('h1')).toContainText(`${recap.releases.length}개의 작품`)
  const kaf = recap.members.find((m) => m.name === '花譜')!
  await page.locator('.kt-chips button', { hasText: '花譜' }).click()
  await expect(page).toHaveURL(new RegExp(`artist=${kaf.id}`))
  const kafReleases = recap.releases.filter((r) => r.artists.includes(kaf.id)).length
  await expect(page.locator('h1')).toContainText(`${kafReleases}개의 작품`)

  // Covers by views: the first row is the most viewed cover.
  await page.goto('/kamitsubaki-recap?track=5&sort=views')
  const covers = recap.videos.filter((v) => v.kind === 'cover').sort((a, b) => b.views - a.views)
  const first = page.locator('.recap-ranking .recap-row').first()
  await expect(first).toHaveAttribute('href', new RegExp(covers[0]!.video))
  await page.getByLabel('월 선택').selectOption('3')
  const march = covers.filter((v) => v.date.slice(5, 7) === '03')
  await expect(page.locator('.recap-lead p')).toContainText(`3월에 ${march.length}편`)

  // Collabs: a pair chip keeps only the works both members are credited on.
  await page.goto('/kamitsubaki-recap?track=7')
  const pair = page.locator('.recap-partners button').first()
  const count = Number(await pair.locator('b').innerText())
  await pair.click()
  await expect(pair).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.kt-collabs > ol > li')).toHaveCount(count)

  // Last chapter loops back to the start.
  await page.goto('/kamitsubaki-recap?track=9')
  await expect(page.locator('h1')).toContainText(
    `${recap.utawaku.performances.toLocaleString('ko-KR')}곡`,
  )
  await page.getByRole('button', { name: '처음으로' }).click()
  await expect(page).not.toHaveURL(/track=/)
})
