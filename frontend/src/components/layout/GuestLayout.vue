<script setup lang="ts">
import { RouterLink, RouterView } from 'vue-router';
import { Star } from 'lucide-vue-next';
import MockBanner from '../MockBanner.vue';
import ToastContainer from '../ui/ToastContainer.vue';

const currentYear = new Date().getFullYear();
</script>

<template>
  <div class="min-h-screen bg-[#F3F4F6] studio-grid-bg flex flex-col font-sans text-[#334155]">
    <MockBanner />

    <header class="w-full max-w-[var(--page-max-width)] mx-auto px-4 sm:px-7 lg:px-[4.5rem] pt-5 pb-2 flex items-center justify-between">
      <RouterLink to="/" class="flex items-center gap-3 shrink-0 group">
        <div class="w-9 h-9 rounded-xl bg-gradient-to-br from-[#7C3AED] to-[#6D28D9] text-white flex items-center justify-center font-bold shadow-sm group-hover:scale-105 transition-transform">
          <Star class="w-4.5 h-4.5 fill-white text-white" />
        </div>
        <div>
          <span class="text-lg font-extrabold text-[#334155] tracking-tight block leading-tight">
            EduSense
          </span>
          <span class="text-[9.5px] font-mono font-bold text-[#7C3AED] tracking-widest block uppercase leading-none mt-0.5">
            STUDY BUDDY
          </span>
        </div>
      </RouterLink>
      <RouterLink
        to="/"
        class="text-xs font-bold text-[#64748B] hover:text-[#7C3AED] transition-colors"
      >
        Trang giới thiệu
      </RouterLink>
    </header>

    <main class="flex-1 flex items-center justify-center p-4 sm:p-6 my-auto">
      <div class="w-full max-w-[480px]">
        <RouterView />
      </div>
    </main>

    <footer class="py-4 text-center text-xs text-[#64748B] font-medium">
      EduSense &copy; {{ currentYear }} — Nền tảng tự học trực tuyến thông minh dành cho mọi người muốn học
    </footer>

    <ToastContainer />
  </div>
</template>
