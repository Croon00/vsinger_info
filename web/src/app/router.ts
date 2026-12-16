import { ref } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import HomePage from '@/pages/HomePage.vue'
const positions = new Map<string, number>()
const key = (path: string) => path.replace(/([?&])(event|lyrics)=\d+/g, '').replace(/[?&]$/, '')
export const pendingExploreScroll = ref<number | null>(null)
export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: HomePage },
    { path: '/recap', component: () => import('@/pages/RecapPage.vue') },
    // Local review only: production builds leave this page and its data out (404).
    ...(import.meta.env.DEV
      ? [
          {
            path: '/kamitsubaki-recap',
            component: () => import('@/pages/KamitsubakiRecapPage.vue'),
          },
        ]
      : []),
    { path: '/explore', component: () => import('@/pages/ExplorePage.vue') },
    { path: '/multiview', component: () => import('@/pages/MultiviewPage.vue') },
    { path: '/games', component: () => import('@/pages/GamesPage.vue') },
    {
      path: '/games/singer',
      component: () => import('@/pages/GamePlayPage.vue'),
      props: { game: 'singer' },
    },
    { path: '/games/worldcup', component: () => import('@/pages/WorldcupPage.vue') },
    {
      path: '/games/taste',
      component: () => import('@/pages/GamePlayPage.vue'),
      props: { game: 'taste' },
    },
    {
      path: '/games/room',
      component: () => import('@/pages/GamePlayPage.vue'),
      props: { game: 'room' },
    },
    {
      path: '/worldcup',
      redirect: (to) => ({ path: '/games/worldcup', query: to.query }),
    },
    {
      path: '/quiz',
      redirect: (to) => {
        if (to.query.view === 'singer') return { path: '/games/singer' }
        if (to.query.view === 'taste') return { path: '/games/taste' }
        if (to.query.view === 'room' || to.query.room)
          return {
            path: '/games/room',
            query: to.query.room ? { room: to.query.room } : undefined,
          }
        return { path: '/games' }
      },
    },
    { path: '/recommend', component: () => import('@/pages/RecommendPage.vue') },
    { path: '/artists/:artistId', component: () => import('@/pages/ArtistPage.vue') },
    { path: '/lives/:archiveId', component: () => import('@/pages/LivePage.vue') },
    { path: '/calendar', component: () => import('@/pages/CalendarPage.vue') },
    { path: '/settings', component: () => import('@/pages/SettingsPage.vue') },
    { path: '/search', component: () => import('@/pages/SearchPage.vue') },
    { path: '/:pathMatch(.*)*', component: () => import('@/pages/NotFoundPage.vue') },
  ],
  scrollBehavior(to, from, saved) {
    if (to.path === from.path) return false
    const position = saved ?? { top: positions.get(key(to.fullPath)) ?? 0 }
    if (to.path === '/explore' && position.top > 0) {
      pendingExploreScroll.value = position.top
      return false
    }
    pendingExploreScroll.value = null
    return { ...position, behavior: 'instant' }
  },
})
router.beforeEach((to, from) => {
  if (to.path !== from.path) positions.set(key(from.fullPath), window.scrollY)
})
function pageTitle(path: string) {
  if (path === '/recap') return 'RK Music 2026 Recap'
  if (import.meta.env.DEV && path === '/kamitsubaki-recap') return 'KAMITSUBAKI 2026 Recap'
  if (path === '/multiview') return '멀티뷰'
  if (path === '/games') return '게임'
  if (path === '/games/singer') return '누가 불렀게? · 게임'
  if (path === '/games/worldcup' || path === '/worldcup') return '월드컵 · 게임'
  if (path === '/games/taste') return '취향 유형 테스트 · 게임'
  if (path === '/games/room') return '같이 맞추기 · 게임'
  if (path === '/recommend') return '추천'
  if (path === '/') return '홈'
  if (path.startsWith('/calendar')) return '캘린더'
  if (path.startsWith('/settings')) return '설정'
  if (path.startsWith('/search')) return '검색'
  return '탐색'
}
router.afterEach((to) => {
  document.title = `${pageTitle(to.path)} · UtaMowa (우타모와)`
})
