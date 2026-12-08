import { expect, test } from '@playwright/test'

test('original recommendation narrows detailed styles and keeps selections across filters', async ({
  page,
}) => {
  const requests: URL[] = []
  await page.route('**/api/recommend/utawaku/**', (route) => {
    const url = new URL(route.request().url())
    if (url.pathname.endsWith('/options')) {
      return route.fulfill({
        json: {
          source: 'original',
          groups: [{ value: 'style', label: '스타일' }],
          tags: [
            { value: 'rock', label: '록', group: 'style', song_count: 20 },
            { value: 'style-rock-gothic-metal', label: '고딕 메탈', group: 'style', song_count: 3 },
            { value: 'style-rock-hard-rock', label: '하드 록', group: 'style', song_count: 6 },
            { value: 'style-electronic-trance', label: '트랜스', group: 'style', song_count: 8 },
          ],
          agencies: [],
          candidate_count: 0,
          tagged_song_count: 20,
          min_count: 1,
        },
      })
    }
    if (url.pathname.endsWith('/artists')) requests.push(url)
    return route.fulfill({ json: { items: [], total: 0, candidate_count: 0 } })
  })

  await page.goto('/recommend?source=original')
  const button = page.getByRole('button', { name: '세부 스타일 보기' })
  await expect(page.getByText('고딕 메탈', { exact: true })).toBeHidden()
  await button.click()
  const family = page.getByRole('combobox', { name: '세부 스타일 계열' })
  const search = page.getByRole('searchbox', { name: '세부 스타일 이름 검색' })
  await family.selectOption('rock')
  await expect(page.getByText('트랜스', { exact: true })).toHaveCount(0)
  await search.fill('gothic metal')
  await expect(page.getByText('하드 록', { exact: true })).toHaveCount(0)
  await page.getByText('고딕 메탈', { exact: true }).click()

  await family.selectOption('electronic')
  await expect(page.getByText('일치하는 세부 스타일이 없습니다')).toBeVisible()
  await search.fill('트랜스')
  await page.getByText('트랜스', { exact: true }).click()
  await expect
    .poll(() => requests.at(-1)?.searchParams.getAll('tags'))
    .toEqual(['vsinger-original', 'style-rock-gothic-metal', 'style-electronic-trance'])
  await page.getByRole('button', { name: '세부 스타일 접기' }).click()
  await expect(search).toBeHidden()
  await expect(page.getByRole('button', { name: '고딕 메탈', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await expect(page.getByRole('button', { name: '트랜스', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  )

  await page.getByText('고딕 메탈', { exact: true }).click()
  await expect
    .poll(() => requests.at(-1)?.searchParams.getAll('tags'))
    .toEqual(['vsinger-original', 'style-electronic-trance'])
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
})
