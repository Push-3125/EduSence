<script setup lang="ts">
import { ref } from 'vue'

import AppIcon from '@/components/common/AppIcon.vue'
import AppLogo from '@/components/common/AppLogo.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()

const NAV = [
  { href: '#features', label: 'Tính năng' },
  { href: '#how', label: 'Cách hoạt động' },
  { href: '#compare', label: 'So sánh' },
  { href: '#faq', label: 'Hỏi đáp' },
]

const PROBLEMS = [
  {
    title: 'Tài liệu phân mảnh',
    text: 'Slide giảng viên tải về Google Drive, ghi chú ở Zalo, bài tập ở LMS.',
  },
  {
    title: 'AI ảo tưởng (Hallucination)',
    text: 'Chatbot công cộng thường trả lời lan man, sai lệch với chuẩn đầu ra môn học.',
  },
]

const FEATURES = [
  {
    icon: 'calendar_month',
    title: 'Quản lý môn học, bài tập, lịch thi',
    text: 'Hệ thống hóa toàn bộ học phần, deadline và nhắc nhở lịch thi tập trung. Bạn sẽ không còn cảnh quên nộp bài tập lớn lúc 23:59.',
    link: 'Đồng bộ lịch học thông minh',
    tone: 'bg-primary-soft text-primary-strong',
    highlight: false,
  },
  {
    icon: 'menu_book',
    title: 'Hỏi đáp AI trên tài liệu của bạn, có trích dẫn nguồn',
    text: 'AI đọc hiểu slide, PDF, giáo trình môn học và trả lời bám sát nguồn tài liệu để bạn kiểm chứng.',
    link: 'Trích dẫn từ tài liệu',
    tone: 'bg-primary text-on-primary',
    highlight: true,
  },
  {
    icon: 'mail',
    title: 'Theo dõi tiến độ và nhắc deadline qua email',
    text: 'Báo cáo tiến độ học tập trực quan và tự động gửi email nhắc hạn bài tập, lịch thi để bạn luôn chủ động thời gian.',
    link: 'Không bỏ lỡ hạn chót quan trọng',
    tone: 'bg-success-soft text-success',
    highlight: false,
  },
]

const STEPS = [
  {
    title: 'Thêm môn học và tải tài liệu',
    text: 'Đăng tải giáo trình, slide bài giảng, đề cương ôn tập dạng PDF/Word. EduSense tự động trích xuất cấu trúc văn bản.',
    tone: 'bg-primary-soft text-primary-strong',
  },
  {
    title: 'Hỏi AI, tóm tắt, tạo câu hỏi ôn tập',
    text: 'Nhận câu trả lời có căn cứ từ tài liệu, tóm tắt bài giảng và luyện tập trước ngày thi.',
    tone: 'bg-success-soft text-success',
  },
  {
    title: 'Theo dõi tiến độ',
    text: 'Kiểm soát mức độ hoàn thành môn học và tự tin bước vào kỳ thi cùng sự chuẩn bị vững vàng.',
    tone: 'bg-warning-soft text-warning',
  },
]

const COMPARISON = [
  [
    'Hỏi đáp trên tài liệu riêng',
    'Có, bám sát tài liệu bạn tải lên',
    'Chung chung, có thể thiếu nguồn nếu tài liệu dài',
    'Có trích dẫn nguồn nhưng không tối ưu đề cương VN',
  ],
  [
    'Quản lý môn/bài tập/lịch thi',
    'Tích hợp sẵn chuyên sâu cho sinh viên',
    'Không hỗ trợ quản lý',
    'Phải tự cấu hình thủ công phức tạp',
  ],
  ['Email nhắc deadline', 'Tự động qua email', 'Không có', 'Không có'],
  [
    'Giao diện tiếng Việt',
    '100% Tiếng Việt tối ưu văn cảnh ĐH Việt Nam',
    'Hỗ trợ dịch thuật đa ngôn ngữ cơ bản',
    'Giao diện chính chủ yếu bằng tiếng Anh',
  ],
]

const FAQS = [
  {
    question: 'EduSense có trích dẫn chính xác trang tài liệu bài giảng không?',
    answer:
      'Câu trả lời của trợ lý AI được đối chiếu với tài liệu bạn đã tải lên để bám sát nội dung môn học. Hãy kiểm tra lại thông tin quan trọng trước kỳ thi.',
  },
  {
    question: 'Tôi có thể tải lên những định dạng file nào?',
    answer: 'EduSense hỗ trợ PDF, DOCX và TXT, tối đa 50MB mỗi tệp.',
  },
  {
    question: 'Tính năng nhắc nhở deadline qua email hoạt động như thế nào?',
    answer:
      'Hệ thống tự động quét hạn nộp bài tập và lịch thi sắp tới để gửi email nhắc bạn.',
  },
  {
    question: 'Sinh viên có thể sử dụng EduSense miễn phí không?',
    answer:
      'Có. Gói miễn phí có hạn mức AI theo ngày, bạn có thể nâng cấp lên gói Pro khi cần thêm.',
  },
]

const openFaq = ref(0)
const startPath = () => (auth.isAuthenticated ? '/dashboard' : '/register')
</script>

<template>
  <div class="min-h-screen bg-surface text-ink">
    <header class="sticky top-0 z-20 border-b-2 border-line bg-surface/90 backdrop-blur">
      <div class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3.5">
        <AppLogo to="/" />
        <nav
          class="hidden gap-7 text-sm font-bold text-ink-2 md:flex"
          aria-label="Điều hướng trang giới thiệu"
        >
          <a
            v-for="item in NAV"
            :key="item.href"
            :href="item.href"
            class="transition-colors hover:text-primary"
          >
            {{ item.label }}
          </a>
        </nav>
        <div class="flex gap-2.5">
          <RouterLink v-if="!auth.isAuthenticated" to="/login" class="btn btn-soft">
            Đăng nhập
          </RouterLink>
          <RouterLink :to="startPath()" class="btn btn-primary">
            {{ auth.isAuthenticated ? 'Vào góc học tập' : 'Bắt đầu miễn phí' }}
          </RouterLink>
        </div>
      </div>
    </header>

    <main>
      <!-- Hero Poster Banner (Coursue Purple Starburst Style) -->
      <section class="px-4 pt-8 pb-16">
        <div class="mx-auto max-w-6xl">
          <div
            class="relative overflow-hidden rounded-[32px] border-2 border-primary-strong bg-primary px-6 py-12 text-on-primary shadow-cta sm:px-12 sm:py-16"
          >
            <!-- Starburst SVG Illustrations matching reference image -->
            <svg
              class="pointer-events-none absolute -top-10 -right-10 size-72 text-on-primary/14"
              viewBox="0 0 200 200"
              fill="currentColor"
              aria-hidden="true"
            >
              <path
                d="M100 0C106 62 138 94 200 100C138 106 106 138 100 200C94 138 62 106 0 100C62 94 94 62 100 0Z"
              />
            </svg>
            <svg
              class="pointer-events-none absolute right-52 bottom-6 size-32 text-on-primary/18"
              viewBox="0 0 120 120"
              fill="currentColor"
              aria-hidden="true"
            >
              <path
                d="M60 0C64 38 82 56 120 60C82 64 64 82 60 120C56 82 38 64 0 60C38 56 56 38 60 0Z"
              />
            </svg>

            <div class="relative z-10 max-w-3xl">
              <span
                class="inline-flex items-center gap-2 rounded-full bg-on-primary/20 px-4 py-1.5 text-xs font-extrabold tracking-wider uppercase"
              >
                ✨ TRỢ LÝ HỌC TẬP AI CHO SINH VIÊN ĐẠI HỌC
              </span>
              <h1 class="mt-4 text-3xl leading-tight font-extrabold sm:text-5xl">
                Học thông minh hơn ngay trên chính giáo trình của bạn
              </h1>
              <p class="mt-4 max-w-2xl text-base font-medium text-on-primary/90 sm:text-lg">
                Tập hợp bài giảng, quản lý môn học, lịch thi và hỏi đáp trợ lý AI có trích dẫn nguồn
                chính xác từng trang tài liệu.
              </p>

              <div class="mt-7 flex flex-wrap items-center gap-3.5">
                <RouterLink
                  :to="startPath()"
                  class="inline-flex min-h-12 items-center gap-3 rounded-full bg-inverse ps-6 pe-4 py-2.5 text-base font-extrabold text-on-inverse shadow-xs transition-transform duration-150 ease-out enabled:active:scale-[0.96]"
                >
                  <span>{{
                    auth.isAuthenticated ? 'Mở bảng điều khiển' : 'Bắt đầu miễn phí'
                  }}</span>
                  <span
                    class="flex size-8 items-center justify-center rounded-full bg-on-inverse text-inverse"
                  >
                    <svg
                      class="size-4 translate-x-px"
                      viewBox="0 0 16 16"
                      fill="currentColor"
                      aria-hidden="true"
                    >
                      <path d="M4 2.5v11l9-5.5-9-5.5z" />
                    </svg>
                  </span>
                </RouterLink>
                <a
                  href="#how"
                  class="inline-flex min-h-12 items-center gap-2 rounded-full border-2 border-on-primary/40 bg-on-primary/10 px-6 py-2.5 text-base font-bold text-on-primary hover:bg-on-primary/20"
                >
                  Xem cách hoạt động
                </a>
              </div>
            </div>
          </div>

          <!-- Live App Interface Fragment Preview -->
          <div class="card mx-auto -mt-8 relative z-20 max-w-4xl text-left">
            <div class="mb-5 flex flex-wrap items-center gap-3 border-b-2 border-line pb-4">
              <span
                class="flex size-10 items-center justify-center rounded-2xl bg-primary text-sm font-extrabold text-on-primary"
              >
                AI
              </span>
              <div class="min-w-0 flex-1">
                <p class="text-sm font-extrabold text-ink">Phòng học AI: Lập trình Cơ sở dữ liệu</p>
                <p class="text-xs font-medium text-ink-2">
                  Minh họa thực tế hỏi đáp trên slide bài giảng và giáo trình của bạn
                </p>
              </div>
              <span class="chip chip-success">Đã đồng bộ tài liệu</span>
            </div>

            <div class="flex items-start justify-end gap-3">
              <p class="max-w-lg rounded-2xl bg-primary px-4 py-3 text-sm font-semibold text-on-primary">
                Sự khác biệt cốt lõi giữa khóa chính (Primary Key) và khóa ngoại (Foreign Key) là
                gì? Có được phép để NULL không thầy?
              </p>
              <span
                class="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary-soft text-xs font-extrabold text-primary-strong"
              >
                SV
              </span>
            </div>

            <div class="mt-4 flex gap-3">
              <span
                class="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary"
              >
                <AppIcon name="auto_awesome" :size="17" fill />
              </span>
              <div class="max-w-2xl rounded-2xl border-2 border-line bg-surface p-4 text-sm">
                <p class="mb-2 font-bold text-ink">
                  Theo nội dung bài học môn Cơ sở dữ liệu của bạn, điểm khác biệt chính gồm:
                </p>
                <ul class="list-disc space-y-1.5 pl-5 font-medium text-ink-2">
                  <li>
                    <strong class="font-extrabold text-ink">Khóa chính:</strong> Định danh duy nhất
                    từng bản ghi, <em>không được chứa giá trị NULL.</em>
                  </li>
                  <li>
                    <strong class="font-extrabold text-ink">Khóa ngoại:</strong> Liên kết tới khóa
                    chính của bảng khác, <em>có thể NULL nếu ràng buộc là tùy chọn.</em>
                  </li>
                </ul>
                <p
                  class="mt-3 border-t border-line pt-3 text-xs font-extrabold tracking-wide text-ink-3 uppercase"
                >
                  Nguồn tài liệu kiểm chứng:
                </p>
                <div class="mt-2 flex flex-wrap gap-2">
                  <span class="chip">
                    <AppIcon name="description" :size="14" />Slide_Chuong2_ToanVen.pdf
                  </span>
                  <span class="chip">
                    <AppIcon name="description" :size="14" />GiaoTrinh_CSDL_DTU.pdf
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- Problem & Stat Section -->
      <section class="px-4 py-14">
        <div class="mx-auto grid max-w-6xl items-center gap-8 md:grid-cols-[3fr_2fr]">
          <div>
            <span class="chip">Thách thức học tập hiện tại</span>
            <h2 class="mt-3 text-3xl font-extrabold">
              Công cụ phân tán làm giảm hiệu suất tiếp thu của sinh viên
            </h2>
            <p class="mt-3 font-medium text-ink-2">
              Sinh viên thường xuyên quá tải khi phải xoay xở giữa nhiều lịch học rời rạc, ghi chú
              phân tán và các chatbot AI thông thường không nắm rõ bài giảng trường mình.
            </p>
            <div class="mt-5 grid gap-4 sm:grid-cols-2">
              <div v-for="problem in PROBLEMS" :key="problem.title" class="card p-5">
                <p class="text-base font-extrabold text-ink">{{ problem.title }}</p>
                <p class="mt-1.5 text-xs font-medium text-ink-2">{{ problem.text }}</p>
              </div>
            </div>
          </div>

          <div
            class="rounded-[28px] border-2 border-primary-strong bg-primary p-8 text-on-primary shadow-cta"
          >
            <p class="text-5xl font-extrabold">86%</p>
            <p class="mt-2 text-lg font-extrabold">sinh viên đã dùng AI khi học đại học</p>
            <p class="mt-3 text-sm font-medium text-on-primary/90">
              Thế nhưng, phần lớn sinh viên gặp khó khăn vì câu trả lời của AI chung chung, không
              bám sát đề cương giảng dạy của trường đại học.
            </p>
            <span
              class="mt-5 inline-block rounded-full bg-on-primary/20 px-3.5 py-1 text-xs font-bold"
            >
              Digital Education Council 2024
            </span>
          </div>
        </div>
      </section>

      <!-- 3 Core Features -->
      <section id="features" class="scroll-mt-20 px-4 py-14">
        <div class="mx-auto max-w-6xl text-center">
          <span class="chip">Giải pháp chuyên biệt</span>
          <h2 class="mt-3 text-3xl font-extrabold">Ba trụ cột tạo nên EduSense</h2>
          <p class="mx-auto mt-2 max-w-2xl font-medium text-ink-2">
            Được thiết kế tỉ mỉ xoay quanh chu trình học tập, chuẩn bị bài và thi cử của sinh viên
            đại học.
          </p>
          <div class="mt-10 grid gap-6 text-left md:grid-cols-3">
            <article
              v-for="feature in FEATURES"
              :key="feature.title"
              class="card relative flex flex-col"
              :class="feature.highlight ? 'border-primary' : ''"
            >
              <span
                v-if="feature.highlight"
                class="chip absolute -top-3.5 right-6 bg-primary text-on-primary"
              >
                Trọng tâm
              </span>
              <span
                class="flex size-12 items-center justify-center rounded-2xl"
                :class="feature.tone"
              >
                <AppIcon :name="feature.icon" :size="22" />
              </span>
              <h3 class="mt-5 text-lg font-extrabold text-ink">{{ feature.title }}</h3>
              <p class="mt-2.5 flex-1 text-sm font-medium text-ink-2">{{ feature.text }}</p>
              <p class="mt-5 border-t-2 border-line pt-4 text-xs font-extrabold text-primary">
                {{ feature.link }} →
              </p>
            </article>
          </div>
        </div>
      </section>

      <!-- 3 Steps -->
      <section id="how" class="mx-auto max-w-6xl scroll-mt-20 px-4 py-14 text-center">
        <span class="chip">Đơn giản & nhanh chóng</span>
        <h2 class="mt-3 text-3xl font-extrabold">Cách EduSense đồng hành cùng bạn</h2>
        <p class="mt-2 font-medium text-ink-2">
          Chỉ mất vài bước để thiết lập kho tài liệu cho các môn học trong kỳ của bạn.
        </p>
        <ol class="mt-10 grid gap-6 text-left md:grid-cols-3">
          <li v-for="(item, index) in STEPS" :key="item.title" class="card p-6">
            <span
              class="inline-flex size-10 items-center justify-center rounded-full text-sm font-extrabold"
              :class="item.tone"
            >
              Bước {{ index + 1 }}
            </span>
            <h3 class="mt-4 text-lg font-extrabold text-ink">{{ item.title }}</h3>
            <p class="mt-2 text-sm font-medium text-ink-2">{{ item.text }}</p>
          </li>
        </ol>
      </section>

      <!-- Comparison Table -->
      <section id="compare" class="scroll-mt-20 px-4 py-14 text-center">
        <div class="mx-auto max-w-6xl">
          <span class="chip">Khác biệt vượt trội</span>
          <h2 class="mt-3 text-3xl font-extrabold">Tại sao sinh viên chọn EduSense?</h2>
          <p class="mt-2 font-medium text-ink-2">
            So sánh EduSense với các công cụ chatbot thông thường trên thị trường.
          </p>
          <div class="card mt-10 overflow-x-auto p-0 text-left">
            <table class="data-table min-w-[760px]">
              <thead>
                <tr>
                  <th scope="col">Tiêu chí đánh giá</th>
                  <th scope="col" class="text-primary">EduSense</th>
                  <th scope="col">ChatGPT Free / Plus</th>
                  <th scope="col">NotebookLM / Notion AI</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in COMPARISON" :key="row[0]">
                  <th scope="row" class="bg-transparent font-bold tracking-normal normal-case text-ink">
                    {{ row[0] }}
                  </th>
                  <td class="bg-primary-soft/50 font-extrabold text-primary-strong">
                    {{ row[1] }}
                  </td>
                  <td class="font-medium text-ink-2">{{ row[2] }}</td>
                  <td class="font-medium text-ink-2">{{ row[3] }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- FAQ -->
      <section id="faq" class="mx-auto max-w-3xl scroll-mt-20 px-4 py-14">
        <div class="text-center">
          <span class="chip">Giải đáp thắc mắc</span>
          <h2 class="mt-3 text-3xl font-extrabold">Hỏi đáp thường gặp</h2>
        </div>
        <div class="mt-8 space-y-3">
          <div v-for="(faq, index) in FAQS" :key="faq.question" class="card p-0 overflow-hidden">
            <h3>
              <button
                type="button"
                class="flex w-full cursor-pointer items-center justify-between gap-4 p-5 text-left text-sm font-extrabold text-ink hover:bg-muted/50"
                :aria-expanded="openFaq === index"
                @click="openFaq = openFaq === index ? -1 : index"
              >
                {{ faq.question }}
                <AppIcon
                  :name="openFaq === index ? 'expand_less' : 'expand_more'"
                  class="text-primary"
                />
              </button>
            </h3>
            <p v-if="openFaq === index" class="px-5 pb-5 text-sm font-medium text-ink-2">
              {{ faq.answer }}
            </p>
          </div>
        </div>
      </section>

      <!-- Bottom CTA -->
      <section class="mx-auto max-w-6xl px-4 pb-16">
        <div
          class="rounded-[32px] border-2 border-primary-strong bg-primary px-6 py-14 text-center text-on-primary shadow-cta"
        >
          <h2 class="mx-auto max-w-xl text-3xl font-extrabold sm:text-4xl">
            Nâng cao kết quả học tập cùng EduSense ngay hôm nay
          </h2>
          <p class="mx-auto mt-3 max-w-xl font-medium text-on-primary/90">
            Tạm biệt nỗi lo ôn thi quá tải và tài liệu phân mảnh. Bắt đầu miễn phí chỉ trong vài
            bước.
          </p>
          <RouterLink
            :to="startPath()"
            class="btn btn-lg mt-6 bg-card text-primary-strong hover:bg-primary-soft"
          >
            Bắt đầu miễn phí ngay
          </RouterLink>
        </div>
      </section>
    </main>

    <footer class="border-t-2 border-line px-4 py-6">
      <div
        class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 text-xs font-semibold text-ink-2"
      >
        <div>
          <AppLogo to="/" />
          <p class="mt-1">Trợ lý học tập AI cho sinh viên Việt Nam</p>
        </div>
        <nav class="flex gap-5" aria-label="Liên kết chân trang">
          <a href="#features" class="hover:text-primary">Tính năng</a>
          <a href="#how" class="hover:text-primary">Cách hoạt động</a>
          <a href="#faq" class="hover:text-primary">Hỏi đáp</a>
        </nav>
        <p>© Duy Tan University, Capstone 1 - 2026. All rights reserved.</p>
      </div>
    </footer>
  </div>
</template>
