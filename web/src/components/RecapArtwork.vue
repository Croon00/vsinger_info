<script setup lang="ts">
defineProps<{ cover: boolean }>()
</script>

<template>
  <div v-if="cover" class="recap-album" aria-hidden="true">
    <div class="recap-record"><i></i></div>
    <div class="recap-sleeve">
      <img src="/images/artists/1.png" alt="" fetchpriority="high" />
      <div class="recap-spine">RK MUSIC　 •　 YEAR IN REVIEW　 2026</div>
      <div class="recap-press">RK MUSIC</div>
      <div class="recap-edition">2026</div>
      <div class="recap-code"></div>
    </div>
    <svg class="recap-flare" viewBox="0 0 100 100" fill="currentColor">
      <path d="M50 0 Q53 46 100 50 Q53 53 50 100 Q47 53 0 50 Q47 46 50 0" />
    </svg>
  </div>
  <svg
    v-else
    class="recap-sky"
    viewBox="0 0 1600 960"
    preserveAspectRatio="none"
    aria-hidden="true"
  >
    <defs>
      <linearGradient id="recap-wave">
        <stop stop-color="#7285ff" />
        <stop offset=".25" stop-color="#5569ff" stop-opacity="0.12" />
        <stop offset=".48" stop-color="#8b7aff" />
        <stop offset=".65" stop-color="#ecacff" />
        <stop offset="1" stop-color="#747bff" />
      </linearGradient>
      <path
        id="recap-star"
        d="M0 -14 Q1 -1 11 0 Q1 1 0 14 Q-1 1 -11 0 Q-1 -1 0 -14"
        fill="currentColor"
      />
    </defs>
    <g fill="none" stroke="url(#recap-wave)">
      <path
        v-for="i in 46"
        :key="i"
        :d="`M-40 ${550 + 6 * i} C 440 ${1070 - 6 * i}, 555 ${540 + 8 * i}, 861 ${596 + 2 * i} S 1260 ${1120 - 13 * i},1660 ${206 + 9 * i}`"
        :opacity="0.06 + i * 0.005"
        stroke-width="1.1"
      />
      <path
        v-for="i in 22"
        :key="'b' + i"
        :d="`M600 ${675 + 5 * i} C 1040 ${750 - 7 * i}, 930 ${150 - 6 * i}, 1640 ${95 + 6 * i}`"
        opacity=".13"
      />
    </g>
    <g fill="currentColor">
      <circle
        v-for="i in 290"
        :key="i"
        :cx="(i * i * 111.87) % 1600"
        :cy="(i * 83.76) % 960"
        :r="0.4 + (i % 7) * 0.16"
        :opacity="0.12 + (i % 6) * 0.095"
      />
    </g>
    <use href="#recap-star" x="716" y="223" />
    <use href="#recap-star" x="1465" y="684" />
    <use href="#recap-star" x="819" y="736" />
    <use href="#recap-star" x="1234" y="111" />
  </svg>
</template>
