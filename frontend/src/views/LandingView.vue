<script setup lang="ts">
import { ref } from 'vue'

import AppIcon from '@/components/common/AppIcon.vue'
import AppLogo from '@/components/common/AppLogo.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()

const FEATURES = [
  {
    icon: 'calendar_month',
    title: 'Quản lý môn học, bài tập, lịch thi',
    text: 'Hệ thống hóa toàn bộ học phần, deadline và nhắc nhở lịch thi tập trung tại một nơi.',
    highlight: false,
  },
  {
    icon: 'menu_book',
    title: 'Hỏi đáp AI trên tài liệu của bạn, có trích dẫn nguồn',
    text: 'AI đọc hiểu slide, PDF, giáo trình môn học và trả lời kèm trích dẫn để bạn kiểm chứng.',
    highlight: true,
  },
  {
    icon: 'mail',
    title: 'Theo dõi tiến độ và nhắc deadline qua email',
    text: 'Báo cáo tiến độ học tập trực quan và tự động gửi email nhắc hạn bài tập, lịch thi.',
    highlight: false,
  },
]

const STEPS = [
  {
    title: 'Thêm môn học và tải tài liệu',
    text: 'Đăng tải giáo trình, slide bài giảng, đề cương dạng PDF hoặc Word.',
  },
  {
    title: 'Hỏi AI, tóm tắt, tạo câu hỏi ôn tập',
    text: 'Nhận câu trả lời có căn cứ từ tài liệu, tóm tắt bài giảng và luyện tập trước ngày thi.',
  },
  {
    title: 'Theo dõi tiến độ',
    text: 'Kiểm soát mức độ hoàn thành từng môn học và tự tin bước vào kỳ thi.',
  },
]

const COMPARISON = [
  ['Hỏi đáp trên tài liệu riêng', 'Có, kèm trích dẫn từ tài liệu', 'Chung chung, có thể thiếu nguồn', 'Có trích dẫn nguồn'],
  ['Quản lý môn/bài tập/lịch thi', 'Tích hợp sẵn cho sinh viên', 'Không hỗ trợ quản lý', 'Phải tự cấu hình'],
  ['Email nhắc deadline', 'Tự động qua email', 'Không có', 'Không có'],
  ['Giao diện tiếng Việt', 'Tối ưu cho sinh viên Việt Nam', 'Hỗ trợ đa ngôn ngữ', 'Tùy từng công cụ'],
]

const FAQS = [
  {
    question: 'EduSense có trích dẫn chính xác trang tài liệu không?',
    answer: 'Câu trả lời của trợ lý AI được kiểm tra đối chiếu với tài liệu bạn đã tải lên và kèm nguồn tham chiếu để bạn kiểm chứng.',
  },
  {
    question: 'Tôi có thể tải lên những định dạng file nào?',
    answer: 'EduSense hỗ trợ PDF, DOCX và ảnh (PNG, JPG, WEBP), tối đa 20MB mỗi tệp.',
  },
  {
    question: 'Tính năng nhắc nhở deadline qua email hoạt động như thế nào?',
    answer: 'Hệ thống tự động quét hạn nộp bài tập và lịch thi sắp tới để gửi email nhắc bạn.',
  },
  {
    question: 'Sinh viên có thể sử dụng EduSense miễn phí không?',
    answer: 'Có. Gói miễn phí có hạn mức AI theo ngày, bạn có thể nâng cấp lên gói Pro khi cần thêm.',
  },
]

const openFaq = ref(0)
const startPath = () => (auth.isAuthenticated ? '/dashboard' : '/register')
</script>

<template>
  <div class="min-h-screen bg-surface text-ink">
    <header class="sticky top-0 z-20 bg-card/90 backdrop-blur">
      <div class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
        <AppLogo to="/" />
        <nav class="hidden gap-7 text-sm text-ink-2 md:flex" aria-label="Điều hướng trang giới thiệu">
          <a href="#features" class="hover:text-ink">Tính năng</a>
          <a href="#how" class="hover:text-ink">Cách hoạt động</a>
          <a href="#compare" class="hover:text-ink">So sánh</a>
          <a href="#faq" class="hover:text-ink">Hỏi đáp</a>
        </nav>
        <div class="flex gap-2">
          <RouterLink v-if="!auth.isAuthenticated" to="/login" class="btn btn-soft">Đăng nhập</RouterLink>
          <RouterLink :to="startPath()" class="btn btn-primary">
            {{ auth.isAuthenticated ? 'Vào trang học tập' : 'Bắt đầu miễn phí' }}
          </RouterLink>
        </div>
      </div>
    </header>

    <main>
      <section class="mx-auto max-w-4xl px-4 pt-16 pb-14 text-center">
        <span class="chip"><span class="size-1.5 rounded-full bg-primary" />Hệ thống hỗ trợ học tập AI thông minh</span>
        <h1 class="mt-5 text-4xl leading-tight font-bold sm:text-6xl">Trợ lý học tập AI trả lời dựa trên chính tài liệu của bạn</h1>
        <p class="mx-auto mt-5 max-w-2xl text-lg text-ink-2">
          Tập hợp tài liệu bài giảng, quản lý môn học, lịch thi và giải đáp thắc mắc học tập ngay trên giáo trình của bạn.
        </p>
        <div class="mt-8 flex flex-wrap justify-center gap-3">
          <RouterLink :to="startPath()" class="btn btn-primary min-h-12">
            Bắt đầu miễn phí <AppIcon name="arrow_forward" :size="18" />
          </RouterLink>
          <a href="#how" class="btn btn-muted min-h-12"><AppIcon name="play_circle" :size="18" />Xem cách hoạt động</a>
        </div>

        <div class="card mt-12 text-left">
          <div class="mb-5 flex flex-wrap items-center gap-3 border-b border-line pb-4">
            <span class="flex size-9 items-center justify-center rounded-full bg-primary-soft text-sm font-semibold text-primary">AI</span>
            <div class="min-w-0 flex-1">
              <p class="text-sm font-semibold">Phòng học AI: Lập trình Cơ sở dữ liệu</p>
              <p class="text-xs text-ink-2">Minh họa cách hỏi đáp trên tài liệu của bạn</p>
            </div>
          </div>
          <p class="ml-auto w-fit max-w-lg rounded-2xl bg-inverse px-4 py-3 text-sm text-on-inverse">
            Sự khác biệt cốt lõi giữa khóa chính (Primary Key) và khóa ngoại (Foreign Key) là gì?
          </p>
          <div class="mt-4 max-w-xl rounded-2xl bg-muted p-4 text-sm">
            <p class="font-semibold">Khóa chính:</p>
            <p class="text-ink-2">Định danh duy nhất từng bản ghi trong bảng, không được chứa giá trị NULL.</p>
            <p class="mt-2 font-semibold">Khóa ngoại:</p>
            <p class="text-ink-2">Liên kết tới khóa chính của bảng khác để duy trì tính toàn vẹn tham chiếu.</p>
          </div>
        </div>
      </section>

      <section id="features" class="bg-muted/60 px-4 py-16">
        <div class="mx-auto max-w-6xl">
          <p class="text-center text-xs font-semibold tracking-wide text-primary uppercase">Giải pháp chuyên biệt</p>
          <h2 class="mt-2 text-center text-3xl font-bold">Ba tính năng nền tảng tạo nên EduSense</h2>
          <div class="mt-10 grid gap-6 md:grid-cols-3">
            <article
              v-for="feature in FEATURES"
              :key="feature.title"
              class="card"
              :class="feature.highlight ? 'ring-2 ring-primary-tint' : ''"
            >
              <span
                class="flex size-11 items-center justify-center rounded-full"
                :class="feature.highlight ? 'bg-primary text-on-primary' : 'bg-primary-soft text-primary'"
              >
                <AppIcon :name="feature.icon" />
              </span>
              <h3 class="mt-5 font-semibold">{{ feature.title }}</h3>
              <p class="mt-3 text-sm text-ink-2">{{ feature.text }}</p>
            </article>
          </div>
        </div>
      </section>

      <section id="how" class="mx-auto max-w-6xl px-4 py-16">
        <p class="text-center text-xs font-semibold tracking-wide text-primary uppercase">Đơn giản & nhanh chóng</p>
        <h2 class="mt-2 text-center text-3xl font-bold">Cách EduSense đồng hành cùng bạn</h2>
        <ol class="mt-10 grid gap-6 md:grid-cols-3">
          <li v-for="(item, index) in STEPS" :key="item.title" class="rounded-card bg-muted p-6">
            <span class="text-4xl font-bold text-primary-tint">0{{ index + 1 }}</span>
            <h3 class="mt-3 font-semibold">{{ item.title }}</h3>
            <p class="mt-2 text-sm text-ink-2">{{ item.text }}</p>
          </li>
        </ol>
      </section>

      <section id="compare" class="bg-muted/60 px-4 py-16">
        <div class="mx-auto max-w-6xl">
          <p class="text-center text-xs font-semibold tracking-wide text-primary uppercase">Khác biệt vượt trội</p>
          <h2 class="mt-2 text-center text-3xl font-bold">Tại sao sinh viên chọn EduSense?</h2>
          <div class="mt-10 overflow-x-auto rounded-card bg-card shadow-card">
            <table class="data-table min-w-[720px]">
              <thead>
                <tr>
                  <th scope="col">Tiêu chí đánh giá</th>
                  <th scope="col" class="!text-primary">EduSense</th>
                  <th scope="col">Chatbot phổ thông</th>
                  <th scope="col">Công cụ ghi chú AI</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in COMPARISON" :key="row[0]">
                  <th scope="row" class="!bg-transparent !font-normal !normal-case !tracking-normal text-ink">{{ row[0] }}</th>
                  <td class="font-medium text-primary-strong">{{ row[1] }}</td>
                  <td class="text-ink-2">{{ row[2] }}</td>
                  <td class="text-ink-2">{{ row[3] }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section id="faq" class="mx-auto max-w-3xl px-4 py-16">
        <p class="text-center text-xs font-semibold tracking-wide text-primary uppercase">Giải đáp thắc mắc</p>
        <h2 class="mt-2 text-center text-3xl font-bold">Hỏi đáp thường gặp</h2>
        <div class="mt-8 space-y-3">
          <div v-for="(faq, index) in FAQS" :key="faq.question" class="rounded-field bg-muted">
            <h3>
              <button
                type="button"
                class="flex w-full cursor-pointer items-center justify-between gap-4 p-4 text-left text-sm font-semibold"
                :aria-expanded="openFaq === index"
                @click="openFaq = openFaq === index ? -1 : index"
              >
                {{ faq.question }}
                <AppIcon :name="openFaq === index ? 'expand_less' : 'expand_more'" />
              </button>
            </h3>
            <p v-if="openFaq === index" class="px-4 pb-4 text-sm text-ink-2">{{ faq.answer }}</p>
          </div>
        </div>
      </section>

      <section class="mx-auto max-w-6xl px-4 pb-16">
        <div class="rounded-card bg-primary px-6 py-14 text-center text-on-primary">
          <h2 class="text-3xl font-bold">Nâng cao kết quả học tập cùng EduSense ngay hôm nay</h2>
          <p class="mx-auto mt-3 max-w-xl opacity-90">Tạm biệt nỗi lo ôn thi quá tải và tài liệu phân mảnh.</p>
          <RouterLink :to="startPath()" class="btn mt-6 min-h-12 bg-card text-primary-strong hover:bg-primary-soft">
            Bắt đầu miễn phí
          </RouterLink>
        </div>
      </section>
    </main>

    <footer class="border-t border-line px-4 py-6">
      <div class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 text-xs text-ink-2">
        <AppLogo to="/" />
        <p>© Duy Tan University, Capstone 1 - 2026. All rights reserved.</p>
      </div>
    </footer>
  </div>
</template>
