import { test, expect } from '@playwright/test'
import recap from '../../src/data/rk-recap-2026.json' with { type: 'json' }
import catalog from '../../src/data/rk-catalog-2026.json' with { type: 'json' }

test('리캡 우측 하단에서 HACHI 透明軌道 한 곡 반복과 재시도', async ({ page }) => {
  await page.route('https://**/*', (route) => route.abort())
  await page.route('https://www.youtube.com/iframe_api', (route) =>
    route.fulfill({
      contentType: 'application/javascript',
      body: `
        window.YT = { Player: class {
          constructor(target, { videoId, events, playerVars }) {
            this.events = events
            this.blocked = true
            document.body.dataset.loop = playerVars.loop + ':' + playerVars.playlist
            document.body.dataset.song = videoId
            window.onTestEnd = () => events.onStateChange({ data: 0 })
            window.onTestError = () => events.onError({ data: 101 })
            queueMicrotask(events.onReady)
          }
          playVideo() {
            if (this.blocked) {
              this.blocked = false
              this.events.onAutoplayBlocked()
              document.body.dataset.blocked = 'true'
            } else this.events.onStateChange({ data: 1 })
          }
          pauseVideo() { this.events.onStateChange({ data: 2 }) }
          destroy() { delete document.body.dataset.song }
        }}
        window.onYouTubeIframeAPIReady()
      `,
    }),
  )
  await page.goto('/recap')
  const body = page.locator('body')
  const song = () => body.getAttribute('data-song')
  const pause = page.getByRole('button', { name: '음악 일시정지' })
  const play = page.getByRole('button', { name: '음악 재생' })
  await expect(body).toHaveAttribute('data-blocked', 'true')
  const first = await song()
  expect(first).toBe('0jNRwkn-VyA')
  await expect(body).toHaveAttribute('data-loop', '1:0jNRwkn-VyA')
  const player = page.locator('.recap-music')
  await expect(player).toContainText('透明軌道')
  await expect(player).toContainText('HACHI')
  await expect(player).toBeInViewport({ ratio: 1 })
  const bounds = await player.boundingBox()
  expect(page.viewportSize()!.width - bounds!.x - bounds!.width).toBeLessThan(32)
  expect(page.viewportSize()!.height - bounds!.y - bounds!.height).toBeLessThan(32)
  await play.click()
  await expect(pause).toBeVisible()
  await page.getByRole('button', { name: '리캡 시작하기' }).click()
  await expect(page).toHaveURL(/track=2/)
  expect(await song()).toBe(first)
  await pause.click()
  await expect(play).toBeVisible()
  await play.click()
  await page.evaluate('window.onTestEnd()')
  await expect(pause).toBeVisible()
  expect(await song()).toBe(first)
  await page.evaluate('window.onTestError()')
  await page.getByRole('button', { name: '음악 다시 연결' }).click()
  await expect(body).toHaveAttribute('data-song', '0jNRwkn-VyA')
  await page.getByRole('link', { name: 'UtaMowa 홈' }).click()
  await expect(body).not.toHaveAttribute('data-song')
})

test('라이브 차트에서 곡별 가창자 수와 순위, 개인 필터 유지', async ({ page }) => {
  await page.route('https://**/*', (route) => route.abort())
  await page.goto('/recap?track=5')
  const rows = page.locator('.recap-ranking li')
  await expect(rows.first()).toContainText('JANE DOE')
  await expect(rows.first()).toContainText('125회')
  await expect(rows.first()).toContainText('18명')
  await page.getByRole('button', { name: '가창자 수순' }).click()
  await expect(rows.first()).toContainText('からくりピエロ')
  await expect(rows.first()).toContainText('20명')
  await expect(rows.first()).toContainText('59회')
  await expect(rows.nth(2)).toContainText('JANE DOE')
  await page.getByLabel('가창자 선택').selectOption({ label: 'HACHI' })
  await expect(page).toHaveURL(/artist=12/)
  await page.reload()
  await expect(page.getByRole('button', { name: '가창자 수순' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await expect(page.getByLabel('가창자 선택')).toHaveValue('12')
  await expect(rows.first().locator('a')).toHaveAttribute('href', /artist_ids=12/)
  await expect(rows.first().locator('.recap-live-counts')).toContainText(/\d{2}명/)
  // Songs with many singers show at most five small avatars, most frequent first.
  const avatars = rows.first().locator('.recap-live-singers img')
  await expect(avatars).toHaveCount(5)
  await expect(avatars.first()).toHaveAttribute('src', /\/128\.webp$/)
  await page.getByRole('button', { name: '가창 횟수순' }).click()
  await expect(rows.first()).toContainText(recap.singers.find((s) => s.id === 12)!.top[0].title)
})

test('전체 순위의 연속 로드와 아티스트별 순위 및 신곡 표지', async ({ page }) => {
  await page.route('https://**/*', (route) => route.abort())
  const artist = page.getByLabel('아티스트 선택')
  const list = page.locator('.recap-ranking')
  const entries = list.locator('li')
  for (const [track, total] of [
    [6, recap.original.measured],
    [7, recap.cover.measured],
    [5, recap.overall.songs],
  ]) {
    await page.goto('/recap?track=' + track + (track === 5 ? '' : '&sort=views'))
    await expect(entries).toHaveCount(20)
    // Scroll the list itself so no mouse wheel or button is required.
    await list.evaluate(async (el, count) => {
      for (let i = 0; i < count && el.querySelectorAll('li').length < count; i++) {
        el.scrollTop = el.scrollHeight
        await new Promise(requestAnimationFrame)
      }
    }, total)
    await expect(entries).toHaveCount(total)
    await expect(entries.last().locator('b')).toHaveText(String(total))
    if (track === 5) {
      await page.getByLabel('가창자 선택').selectOption({ label: 'LITA' })
      await expect(entries).toHaveCount(recap.singers.find((s) => s.name === 'LITA')!.songs)
    } else {
      await artist.selectOption({ label: 'HACHI' })
      await expect(entries).toHaveCount(track === 6 ? 5 : 3)
      const best = recap[track === 6 ? 'original' : 'cover'].top
        .filter((row) => row.artists.includes(12))
        .sort((a, b) => b.views - a.views)[0]
      await expect(entries.first()).toContainText(best.title.split(' - ')[0])
      await page.reload()
      await expect(artist).toHaveValue('12')
      await expect(page.getByRole('button', { name: '조회수순' })).toHaveAttribute(
        'aria-pressed',
        'true',
      )
      await expect(entries.first()).toContainText('HACHI')
    }
    await expect.poll(() => list.evaluate((el) => el.scrollTop)).toEqual(0)
  }
  await page.goto('/recap?track=9')
  const jacket = page.locator('.recap-jacket img').first()
  await expect
    .poll(() => jacket.evaluate((el) => (el as HTMLImageElement).naturalWidth))
    .toBeGreaterThan(0)
  await artist.selectOption({ label: 'HACHI' })
  await expect(page.locator('.recap-release').first()).toContainText('透明軌道')
  await expect(page.locator('.recap-jacket').first().locator('svg')).toBeVisible()
  await expect(
    page.locator('.recap-release').first().getByLabel('透明軌道 YouTube'),
  ).toHaveAttribute('href', /0jNRwkn-VyA/)
})

test('RK Music 리캡의 챕터, 가창자, 월별 기록과 영상 링크', async ({ page }) => {
  await page.route('https://**/*', (route) => route.abort())
  await page.goto('/')
  const entry = page.getByRole('link', { name: 'Recap', exact: true })
  await expect(entry).toBeInViewport({ ratio: 1 })
  await entry.click()
  await expect(page).toHaveURL(/\/recap$/)
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await button('집계 기준').click()
  await expect(page.getByRole('dialog')).toContainText('2026.01.01')
  await page.keyboard.press('Escape')
  await button('리캡 시작하기').click()
  await expect(page.locator('h1')).toContainText(recap.overall.performances.toLocaleString('ko-KR'))
  // Broadcast stats come right before the live chart.
  await button('다음 챕터').click()
  const artist = page.getByLabel('아티스트 선택')
  await artist.selectOption({ label: 'HACHI' })
  await expect(page.locator('tbody tr')).toHaveCount(1)
  const total = page.locator('tbody button').first()
  await expect(page.locator('tbody')).toContainText('44:00:14')
  await expect(page.locator('tbody')).toContainText('01:13:20')
  const singing = Number(await total.innerText())
  await page.getByLabel('방송 유형').selectOption('all')
  await expect.poll(async () => Number(await total.innerText())).toBeGreaterThan(singing)
  await expect(page.locator('tbody')).toContainText('98:18:09')
  const month = page.locator('tbody button').nth(1)
  const count = Number(await month.innerText())
  await month.click()
  await expect(page.getByRole('dialog').getByRole('link')).toHaveCount(count)
  await page.keyboard.press('Escape')
  // Collabs: pair ranking, then one member's partners narrowing the list.
  await button('다음 챕터').click()
  await expect(page.locator('h1')).toContainText('콜라보 방송')
  const collabs = catalog.collabs
  await expect(page.locator('.recap-collab')).toHaveCount(collabs.length)
  await artist.selectOption({ label: '水瀬凪' })
  const nagi = collabs.filter((c) => c.artists.includes(38))
  await expect(page.locator('.recap-collab')).toHaveCount(nagi.length)
  const partner = page.locator('.recap-partners button').first()
  await expect(partner).toContainText('焔魔るり')
  await partner.click()
  await expect(partner).toHaveAttribute('aria-pressed', 'true')
  const pair = nagi.filter((c) => c.artists.includes(36))
  await expect(page.locator('.recap-collab')).toHaveCount(pair.length)
  await expect(partner).toContainText(pair.length + '회')
  await button('노래 방송만').click()
  await expect(page.locator('.recap-collab')).toHaveCount(pair.filter((c) => c.singing).length)
  await expect(page.locator('.recap-scroll')).not.toContainText('BD 3DLIVE')
  await button('다음 챕터').click()
  const first = page.locator('ol a').first()
  const expectSearch = async (songId: number, title: string, singerId?: number) => {
    const href = new URL((await first.getAttribute('href'))!, 'http://x')
    expect(href.pathname).toBe('/search')
    expect(Object.fromEntries(href.searchParams)).toEqual({
      q: title,
      song_key: 'song:' + songId,
      agency: 'RK Music',
      start: '2026-01-01',
      end: recap.asOf.slice(0, 10),
      ...(singerId ? { artist_ids: String(singerId) } : {}),
    })
  }
  const hit = recap.overall.top[0]
  await expect(first).toContainText(hit.title)
  await expectSearch(hit.songId, hit.title)
  const singer = recap.singers.find((s) => s.name === 'HACHI')!
  await page.getByLabel('가창자 선택').selectOption({ label: singer.name })
  await expect(first).toContainText(singer.top[0].title)
  await page.reload()
  await expect(page.getByLabel('가창자 선택')).toHaveValue(String(singer.id))
  const top = singer.top[0]
  await expect(first).toContainText(top.title)
  await expectSearch(top.songId, top.title, singer.id)
  const recapUrl = page.url()
  const popup = page.waitForEvent('popup')
  await first.click()
  const search = await popup
  await expect(search).toHaveURL(/\/search\?/)
  expect(new URL(search.url()).searchParams.get('song_key')).toBe('song:' + top.songId)
  await search.close()
  await expect(page).toHaveURL(recapUrl)
  await expect(page.getByLabel('가창자 선택')).toHaveValue(String(singer.id))
  await page.keyboard.press('ArrowRight')
  await expect(button('월별')).toHaveAttribute('aria-pressed', 'true')
  await expect(page.locator('.recap-video-month').first()).toBeVisible()
  await button('조회수순').click()
  await expect(page.locator('.recap-video-month')).toHaveCount(0)
  await expect(first).toContainText(recap.original.top[0].title)
  await button('다음 챕터').click()
  await expect(first).toContainText(recap.cover.top[0].artist)
  await button('다음 챕터').click()
  await page.locator('.recap-bars button').first().click()
  await expect(page.locator('.recap-side')).toContainText(recap.months[0].top[0].title)
  await button('올해의 신곡 보기').click()
  await artist.selectOption({ label: 'MOCO' })
  await expect(page.locator('.recap-scroll')).toContainText('NO LEASH')
  await expect(page.locator('.recap-scroll')).not.toContainText('Revealia')
  await button('다음 챕터').click()
  await expect(page.locator('.recap-debut')).toHaveCount(4)
  await expect(page.locator('.recap-debut').last()).toContainText('5월 16일')
  await button('다음 챕터').click()
  await expect(page.locator('.recap-scroll')).not.toContainText('YouTube 온라인 공연')
  await button('RK Music Fes.').click()
  await expect(page.locator('.recap-entry')).toHaveCount(2)
  // External key visuals are blocked here, so each card must fall back to the icon.
  await expect(page.locator('.recap-visual svg')).toHaveCount(2)
  await artist.selectOption({ label: 'MOCO' })
  await expect(page.locator('.recap-entry')).toHaveCount(1)
  await expect(page.locator('.recap-entry')).toContainText('13:30')
  await button('다음 챕터').click()
  await expect(page.locator('h1')).toContainText('최장 라이브')
  const records = page.locator('.recap-entry')
  await expect(records).toHaveCount(25)
  await expect(records.first()).toContainText('09:28:52')
  await artist.selectOption({ label: 'HACHI' })
  await expect(records).toHaveCount(1)
  await expect(records.locator('time')).toHaveAttribute('datetime', '2026-05-05')
  await expect(records).toContainText('04:53:42')
  await page.getByLabel('방송 유형').selectOption('singing')
  await expect(records.locator('time')).toHaveAttribute('datetime', '2026-06-13')
  await expect(records).toContainText('02:09:16')
  await button('처음으로').click()
  await expect(page).toHaveURL(/\/recap$/)
  await expect(button('리캡 시작하기')).toBeVisible()
})

test('공유 채널의 멤버별 게임 방송과 콜라보 시점', async ({ page }) => {
  await page.route('https://**/*', (route) => route.abort())
  await page.goto('/recap?track=4&artist=15')
  const artist = page.getByLabel('아티스트 선택')
  const list = page.locator('.recap-collab')
  const minecraft = list.filter({ has: page.locator('a[href*="6RF3J5s0rjg"]') })
  await expect(minecraft).toHaveCount(1)
  await expect(minecraft.locator('a[href*="0x6XifhWJvo"]')).toBeVisible()
  await artist.selectOption({ label: 'カスカ' })
  await expect(minecraft).toHaveCount(0)
  await expect(list.filter({ has: page.locator('a[href*="meGBIl5rSgE"]') })).toHaveCount(1)
  await artist.selectOption({ label: 'VESPERBELL' })
  await expect(minecraft).toHaveCount(1)
  await page.goto('/recap?track=3&artist=14&kind=all')
  await page.locator('tbody button').first().click()
  await expect(page.getByRole('dialog').locator('a[href*="EA3BcwSst-I"]')).toHaveCount(1)
})

test('리캡 언어 전환, 공유 주소와 저장된 기본값', async ({ page }) => {
  await page.route('https://**/*', (route) => route.abort())
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: async (value: string) => sessionStorage.setItem('copied-link', value) },
    })
  })
  await page.goto('/recap?track=6&artist=12&sort=views')
  const language = page.locator('.recap-header select')
  const heading = page.locator('.recap h1')
  const ranking = page.locator('.recap-ranking li').first()
  await expect(language).toHaveValue('ko')
  await expect(ranking).toContainText('조회수')

  await language.selectOption('en')
  await expect(language).toHaveAccessibleName('Recap language')
  await expect(heading).toContainText('This year’s originals')
  await expect(ranking).toContainText('views')
  await expect(page.getByLabel('Choose an artist')).toHaveValue('12')
  await expect(page.getByRole('button', { name: 'By views' })).toHaveAttribute(
    'aria-pressed',
    'true',
  )
  await page.getByRole('button', { name: 'Methodology' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toHaveAttribute('lang', 'en')
  await expect(dialog).toContainText('This unofficial recap')
  await dialog.getByRole('button', { name: 'Close', exact: true }).click()
  await page.getByRole('button', { name: 'Copy link' }).click()
  await expect(page.getByRole('status')).toHaveText('Link copied')
  const copied = new URL((await page.evaluate(() => sessionStorage.getItem('copied-link')))!)
  expect(Object.fromEntries(copied.searchParams)).toEqual({
    track: '6',
    artist: '12',
    sort: 'views',
    lang: 'en',
  })

  await page.getByRole('button', { name: 'Next chapter' }).click()
  await expect(heading).toContainText('This year’s covers')
  await expect(page).toHaveURL(/lang=en/)
  await page.reload()
  await expect(language).toHaveValue('en')
  await page.goto('/recap?track=11&lang=ja')
  await expect(language).toHaveValue('ja')
  await expect(page.locator('.recap')).toHaveAttribute('lang', 'ja')
  await expect(heading).toContainText('ステージの')
  await expect(page.locator('.recap-show-body small').first()).toContainText('ワンマン')
  await page.goto('/recap?track=11&lang=en')
  await expect(page.locator('.recap-show-body small').first()).toContainText('Solo show')
  await page.goto('/recap?track=3&lang=ja')
  await page.getByLabel('アーティストを選択').selectOption({ label: 'HACHI' })
  await page.locator('tbody button').first().click()
  await expect(dialog).toContainText('公開配信')
  await expect(dialog).toHaveAttribute('lang', 'ja')
  await dialog.getByRole('button', { name: '閉じる', exact: true }).click()
  await page.goto('/recap?lang=unsupported')
  await expect(language).toHaveValue('en')
  await expect(page.getByRole('button', { name: 'Start the recap' })).toBeVisible()
  await language.selectOption('ko')
  await page.goto('/recap')
  await expect(page.getByRole('button', { name: '리캡 시작하기' })).toBeVisible()
})
