import { test, expect } from '@playwright/test'

test('calendar filters agencies and individual artists across views', async ({
  page,
  isMobile,
}) => {
  // Keep rolling mock concerts outside the fixed September schedule.
  await page.clock.setFixedTime(new Date('2026-06-01T12:00:00+09:00'))
  await page.goto('/calendar?month=2026-09-01', { waitUntil: 'domcontentloaded' })
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const filter = button('소속사 및 아티스트 선택')
  const day = (count: number) => button(`2026년 9월 20일, ${count}개 일정`)
  await expect(day(5)).toBeVisible()
  await filter.click()
  const agency = page.getByRole('dialog').getByRole('button', { name: /^RK Music .*명/ })
  await expect(agency).toHaveAttribute('aria-expanded', 'false')
  await agency.click()
  await expect(page.getByRole('dialog').getByRole('button', { name: /HACHI/ })).toBeVisible()
  await agency.click()
  await button('RK Music 전체 선택').click()
  await page.getByRole('searchbox').fill('hachi')
  await page.getByRole('dialog').getByRole('button', { name: /HACHI/ }).click()
  await button('5명 적용').click()
  await expect(day(2)).toBeVisible()
  await expect(button('2026년 9월 3일, 1개 일정')).toBeVisible()
  await filter.click()
  await button('선택 초기화').click()
  await page.getByRole('searchbox').fill('hachi')
  await page.getByRole('dialog').getByRole('button', { name: /HACHI/ }).click()
  await button('1명 적용').click()
  await expect(day(1)).toBeVisible()
  await page.reload({ waitUntil: 'domcontentloaded' })
  await expect(day(1)).toBeVisible()
  await button(isMobile ? '리스트' : '리스트 보기').click()
  const events = page.locator('.calendar-list-view .month-event')
  await expect(events).toHaveCount(1)
  await expect(events).toContainText('HACHI')
  await button('전체 아티스트').click()
  await expect(events).toHaveCount(7)
  await button('즐겨찾는 아티스트').click()
  await expect(events).toHaveCount(6)
  const concert = events.filter({ hasText: 'HACHI' })
  await expect(concert).toContainText('가을 공연')
  await expect(concert).toContainText('제프 신주쿠')
  await expect(concert).toContainText('6,000')
  await concert.click()
  const detail = page.getByRole('dialog')
  await expect(detail.getByRole('img', { name: /키비주얼/ })).toBeVisible()
  await expect(detail.getByRole('link', { name: '스트리밍 보기' })).toHaveAttribute(
    'href',
    'https://example.org/live/900',
  )
})
