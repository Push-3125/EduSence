<script setup lang="ts">
import { useRoute } from 'vue-router'

import AppIcon from '@/components/common/AppIcon.vue'
import AppLogo from '@/components/common/AppLogo.vue'

const route = useRoute()
</script>

<template>
  <div class="relative flex min-h-screen flex-col bg-surface text-ink">
    <header class="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-4 px-5 py-5 sm:px-8">
      <AppLogo to="/" />
      <div class="flex items-center gap-3">
        <RouterLink to="/" class="btn btn-muted btn-sm">
          <AppIcon name="arrow_back" :size="16" />
          Về trang giới thiệu
        </RouterLink>
        <span class="chip chip-muted py-1.5"><AppIcon name="language" :size="15" />Tiếng Việt</span>
      </div>
    </header>

    <main class="mx-auto flex w-full max-w-6xl flex-1 items-center justify-center px-4 py-6 sm:px-8">
      <div class="grid w-full items-center gap-8 lg:grid-cols-12">
        <!-- Friendly Learning Companion Story Panel (Desktop Left Column) -->
        <section
          class="relative hidden overflow-hidden rounded-[28px] border-2 border-primary-strong bg-primary p-8 text-on-primary shadow-cta lg:col-span-6 lg:flex lg:flex-col lg:justify-between lg:min-h-[600px]"
          aria-label="Giới thiệu người bạn đồng hành học tập EduSense"
        >
          <!-- Decorative stars / sparkle motifs matching reference image -->
          <svg
            class="pointer-events-none absolute -top-6 -right-6 size-56 text-on-primary/12"
            viewBox="0 0 200 200"
            fill="currentColor"
            aria-hidden="true"
          >
            <path d="M100 0C106 62 138 94 200 100C138 106 106 138 100 200C94 138 62 106 0 100C62 94 94 62 100 0Z" />
          </svg>
          <svg
            class="pointer-events-none absolute right-24 bottom-28 size-28 text-on-primary/15"
            viewBox="0 0 120 120"
            fill="currentColor"
            aria-hidden="true"
          >
            <path d="M60 0C64 38 82 56 120 60C82 64 64 82 60 120C56 82 38 64 0 60C38 56 56 38 60 0Z" />
          </svg>

          <div class="relative z-10">
            <span class="inline-flex items-center gap-2 rounded-full bg-on-primary/20 px-4 py-1.5 text-xs font-extrabold tracking-wider uppercase">
              <span>✨</span> Không gian tự học thân thiện
            </span>
            <h2 class="mt-5 text-3xl leading-tight font-extrabold sm:text-4xl">
              Mỗi ngày một bước nhỏ, chinh phục học kỳ nhẹ nhàng hơn!
            </h2>
            <p class="mt-3 text-base text-on-primary/90">
              EduSense biến giáo trình dài thành tóm tắt dễ nhớ, bộ câu hỏi luyện tập có chấm điểm tiêu chí (Rubric) và lộ trình ôn thi vừa sức cho sinh viên đại học.
            </p>
          </div>

          <!-- Inline Custom Mascot & Study Illustration -->
          <div class="relative z-10 my-6 rounded-3xl border-2 border-on-primary/25 bg-on-primary/10 p-5">
            <div class="flex items-center gap-4">
              <div class="flex size-16 shrink-0 items-center justify-center rounded-2xl bg-card text-primary shadow-xs">
                <svg class="size-11" viewBox="0 0 64 64" fill="none" aria-hidden="true">
                  <rect x="8" y="14" width="48" height="38" rx="14" fill="#EDE8FD" stroke="#5B34E6" stroke-width="3" />
                  <circle cx="24" cy="31" r="4" fill="#4300CF" />
                  <circle cx="40" cy="31" r="4" fill="#4300CF" />
                  <path d="M25 41C27.5 44 36.5 44 39 41" stroke="#4300CF" stroke-width="3" stroke-linecap="round" />
                  <path d="M32 6V14" stroke="#5B34E6" stroke-width="3" stroke-linecap="round" />
                  <circle cx="32" cy="6" r="3.5" fill="#F59E0B" />
                </svg>
              </div>
              <div>
                <p class="text-sm font-extrabold">Trợ lý AI bám sát giáo trình</p>
                <p class="mt-0.5 text-xs text-on-primary/85">
                  Trích dẫn rõ trang tài liệu, chấm bài tự luận chi tiết và gợi ý việc cần làm hôm nay.
                </p>
              </div>
            </div>

            <div class="mt-4 grid grid-cols-3 gap-2.5 text-center text-xs font-bold">
              <div class="rounded-2xl bg-on-primary/15 px-3 py-2.5">
                <span class="block text-lg">📚</span>
                Tóm tắt nhanh
              </div>
              <div class="rounded-2xl bg-on-primary/15 px-3 py-2.5">
                <span class="block text-lg">🎯</span>
                Luyện đề AI
              </div>
              <div class="rounded-2xl bg-on-primary/15 px-3 py-2.5">
                <span class="block text-lg">🗓️</span>
                Lộ trình học
              </div>
            </div>
          </div>

          <div class="relative z-10 flex items-center justify-between text-xs font-semibold text-on-primary/85">
            <span>Đồng hành cùng sinh viên đại học</span>
            <span>An toàn • Minh bạch nguồn trích dẫn</span>
          </div>
        </section>

        <!-- Auth Form Card (Right Column / Centered on Mobile) -->
        <div class="mx-auto w-full max-w-[460px] lg:col-span-6">
          <div class="rounded-[28px] border-2 border-line bg-card p-7 shadow-card sm:p-10">
            <RouterView />
          </div>
          <p
            v-if="route.name === 'forgot-password'"
            class="mx-auto mt-5 flex w-fit items-center gap-2 rounded-full border-2 border-line bg-card px-4 py-2 text-xs font-bold text-ink-2"
          >
            <AppIcon name="shield" :size="16" class="text-primary" />
            Mã xác nhận an toàn, chỉ sử dụng một lần
          </p>
        </div>
      </div>
    </main>

    <footer class="mx-auto flex w-full max-w-6xl flex-wrap justify-between gap-2 px-5 py-5 text-xs font-semibold text-ink-2 sm:px-8">
      <span>© Duy Tan University, Capstone 1 - 2026</span>
      <span class="flex gap-4">
        <RouterLink :to="{ path: '/', hash: '#faq' }" class="hover:text-primary">Câu hỏi thường gặp</RouterLink>
        <RouterLink to="/" class="hover:text-primary">Quy chế bảo mật</RouterLink>
      </span>
    </footer>
  </div>
</template>
