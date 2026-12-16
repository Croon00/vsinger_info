<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useMediaQuery } from '@vueuse/core'
import { ConfigProvider } from 'reka-ui'
import { AudioLines, Disc3, Heart } from '@lucide/vue'
import CalendarIcon from '@/components/icons/CalendarIcon.vue'
import CompassIcon from '@/components/icons/CompassIcon.vue'
import HomeIcon from '@/components/icons/HomeIcon.vue'
import MultiviewIcon from '@/components/icons/MultiviewIcon.vue'
import SettingsIcon from '@/components/icons/SettingsIcon.vue'
import QuizIcon from '@/components/icons/QuizIcon.vue'
import RecommendIcon from '@/components/icons/RecommendIcon.vue'
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
} from '@/components/ui/sidebar'
import { Button } from '@/components/ui/button'
import { recapLanguage, statusMessage } from '@/composables/preferences'
import { recapLanguages, resolveRecapLanguage } from '@/lib/recap-locales'
import ContentOverlay from '@/components/ContentOverlay.vue'
const route = useRoute()
const skip = computed(() =>
  route.path === '/recap'
    ? recapLanguages.find(({ code }) => code === resolveRecapLanguage(route.query.lang, recapLanguage.value))
    : undefined,
)
// The KAMITSUBAKI recap is registered only in development (see router).
const fullScreen = ['/multiview', '/recap', ...(import.meta.env.DEV ? ['/kamitsubaki-recap'] : [])]
const wide = useMediaQuery('(min-width: 1024px)')
const mobile = useMediaQuery('(max-width: 768px)')
const nav = [
  { title: '홈', href: '/', icon: HomeIcon },
  { title: '탐색', href: '/explore', icon: CompassIcon },
  { title: '추천', href: '/recommend', icon: RecommendIcon },
  { title: '게임', href: '/games', icon: QuizIcon },
  { title: '멀티뷰', href: '/multiview', icon: MultiviewIcon },
  { title: '캘린더', href: '/calendar', icon: CalendarIcon },
  { title: 'Recap', href: '/recap', icon: Disc3 },
  { title: '설정', href: '/settings', icon: SettingsIcon },
]
const active = computed(() =>
  ['/', '/search'].includes(route.path)
    ? '/'
    : route.path === '/games' ||
        route.path.startsWith('/games/') ||
        ['/worldcup', '/quiz'].includes(route.path)
      ? '/games'
      : ['/calendar', '/settings', '/recommend'].includes(route.path)
        ? route.path
        : '/explore',
)
const activeIndex = computed(() => nav.findIndex((item) => item.href === active.value))
</script>
<template>
  <ConfigProvider :scroll-body="false">
    <a href="#main-content" class="skip-link" :lang="skip?.code">{{ skip?.skip ?? '본문으로 이동' }}</a>
    <main
      v-if="fullScreen.includes(route.path)"
      id="main-content"
      tabindex="-1"
    >
      <RouterView />
    </main>
    <SidebarProvider v-else :open="wide" style="--sidebar-width: 232px; --sidebar-width-icon: 80px">
      <Sidebar v-if="!mobile" collapsible="icon">
        <SidebarHeader class="px-5 pt-8 pb-10 group-data-[collapsible=icon]:px-3">
          <RouterLink
            to="/"
            class="brand group-data-[collapsible=icon]:justify-center"
            aria-label="UtaMowa (우타모와) 홈"
          >
            <span class="brand-symbol"><AudioLines class="size-6" /></span>
            <span v-if="wide">
              UtaMowa
              <span class="font-normal text-muted-foreground">(우타모와)</span>
            </span>
          </RouterLink>
        </SidebarHeader>
        <SidebarContent>
          <SidebarGroup class="px-4 group-data-[collapsible=icon]:px-3">
            <SidebarGroupContent>
              <SidebarMenu class="gap-2" aria-label="주 메뉴">
                <SidebarMenuItem v-for="item in nav" :key="item.href">
                  <SidebarMenuButton
                    as-child
                    :is-active="active === item.href"
                    :tooltip="item.title"
                    size="lg"
                    class="sidebar-nav-item group-data-[collapsible=icon]:size-14! group-data-[collapsible=icon]:justify-center"
                  >
                    <RouterLink
                      :to="item.href"
                      :aria-label="item.title"
                      :aria-current="active === item.href ? 'page' : undefined"
                    >
                      <component :is="item.icon" />
                      <span v-if="wide">{{ item.title }}</span>
                    </RouterLink>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>
      </Sidebar>
      <SidebarInset class="min-w-0">
        <main id="main-content" tabindex="-1"><RouterView /></main>
      </SidebarInset>
      <nav
        v-if="mobile"
        class="mobile-dock"
        aria-label="주 메뉴"
        :style="{ '--dock-index': activeIndex }"
      >
        <span class="dock-indicator" aria-hidden="true" />
        <Button
          v-for="item in nav"
          :key="item.href"
          as-child
          variant="ghost"
          size="icon-lg"
          class="dock-item"
        >
          <RouterLink
            :to="item.href"
            :aria-label="item.title"
            :aria-current="active === item.href ? 'page' : undefined"
          >
            <component :is="item.icon" />
          </RouterLink>
        </Button>
      </nav>
      <div class="sr-only" :data-visible="!!statusMessage" role="status" aria-live="polite">
        <Heart class="size-4" />
        <span>{{ statusMessage }}</span>
      </div>
      <ContentOverlay />
    </SidebarProvider>
  </ConfigProvider>
</template>
