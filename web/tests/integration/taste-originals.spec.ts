import { expect, test } from '@playwright/test'

test('taste results switch between setlist and original recommendations', async ({ page }) => {
  await page.addInitScript(() =>
    localStorage.setItem(
      'utamowa-taste-quiz',
      JSON.stringify({ started: true, answers: Array(13).fill(0) }),
    ),
  )
  await page.route('**/api/quiz/taste/result?*', (route) => {
    expect(new URL(route.request().url()).searchParams.getAll('style')).toEqual([
      'rock',
      'style-jazz-jazz',
    ])
    return route.fulfill({
      json: {
        type_code: 'CBAR',
        scores: { energy: -1, mood: -1, origin: -1, sound: -1 },
        hikigatari: 0,
        preferred_styles: [
          { value: 'rock', label: '록' },
          { value: 'style-jazz-jazz', label: '재즈' },
        ],
        artists: [],
        songs: [
          {
            song_id: 7,
            title: 'Setlist song',
            type: 'CBAR',
            matched_axes: 4,
            performance_count: 10,
            singer_count: 2,
            styles: ['록'],
          },
        ],
        original_artists: [
          {
            id: 12,
            name: 'Original VTuber',
            similarity: 0.9,
            styles: ['록', '신스팝'],
            songs: [
              {
                recording_id: 22,
                title: 'Artist release',
                artist_name: 'Original VTuber',
                video_id: 'Video000002',
                matched_axes: ['sound'],
                styles: ['신스팝'],
              },
            ],
          },
        ],
        original_songs: [
          {
            recording_id: 21,
            title: 'Original title',
            artist_name: 'Release artist',
            video_id: 'Video000001',
            matched_axes: ['energy', 'sound'],
            styles: ['재즈'],
          },
        ],
        analyzed_artists: 0,
        analyzed_songs: 1,
      },
    })
  })
  await page.route('https://www.youtube.com/**', (route) => route.fulfill({ body: '' }))

  await page.goto('/games/taste')
  await page.getByRole('button', { name: /기타 리프가 귀에 걸리고/ }).click()
  await page.getByRole('button', { name: /리듬이 살짝 비켜 가고/ }).click()
  const preferred = page.getByRole('group', { name: '선호 스타일' })
  await expect(preferred).toContainText('록')
  await expect(preferred).toContainText('재즈')
  const utawakuTab = page.getByRole('tab', { name: '우타와꾸', exact: true })
  const originalTab = page.getByRole('tab', { name: '오리지널', exact: true })
  await expect(utawakuTab).toHaveAttribute('aria-selected', 'true')
  await expect(page.getByText('Setlist song', { exact: true })).toBeVisible()
  await expect(page.getByRole('group', { name: '곡 스타일' })).toContainText('록')
  await originalTab.click()
  await expect(page.getByText('Setlist song', { exact: true })).toBeHidden()
  await expect(page.getByRole('heading', { name: '이 취향의 오리지널 대표곡' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Original VTuber' })).toHaveAttribute(
    'href',
    '/artists/12?tab=originals',
  )
  await expect(
    page.getByRole('button', { name: 'Original VTuber의 Artist release 듣기' }),
  ).toBeVisible()
  await expect(page.getByRole('group', { name: '발매곡 주요 스타일' })).toContainText('신스팝')
  const original = page.getByRole('listitem').filter({ hasText: 'Original title' })
  await expect(original).toContainText('Release artist')
  await expect(original.getByRole('group', { name: '곡 스타일' })).toContainText('재즈')
  await expect(original.getByRole('button', { name: 'Original title 오리지널 듣기' })).toBeVisible()
  await original.getByRole('button', { name: 'Original title 오리지널 듣기' }).click()
  const dialog = page.getByRole('dialog', { name: 'Original title' })
  await expect(dialog.locator('iframe')).toHaveAttribute('src', /\/embed\/Video000001/)
  await expect(dialog.getByRole('link', { name: '이 방송 세트리스트' })).toHaveCount(0)
  await page.keyboard.press('Escape')
  await utawakuTab.click()
  await expect(page.getByText('Setlist song', { exact: true })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Original VTuber' })).toBeHidden()
})
