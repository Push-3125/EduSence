<script setup lang="ts">
import { ref } from 'vue'

import AppIcon from '@/components/common/AppIcon.vue'
import AppLogo from '@/components/common/AppLogo.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()

const NAV = [
  { href: '#features', label: 'Tính năng' },
  { href: '#workspace', label: 'Không gian học' },
  { href: '#how', label: 'Cách hoạt động' },
  { href: '#compare', label: 'So sánh' },
  { href: '#faq', label: 'Hỏi đáp' },
]

const HERO_MILESTONES = [
  {
    icon: 'menu_book',
    meta: 'Trích dẫn chuẩn xác',
    title: 'RAG bám sát giáo trình',
  },
  {
    icon: 'fact_check',
    meta: 'Chấm điểm Rubric AI',
    title: 'Trắc nghiệm & Tự luận',
  },
  {
    icon: 'calendar_month',
    meta: 'Tự động cảnh báo',
    title: 'Lịch học, Bài tập & Thi',
  },
]

const SHOWCASE_CARDS = [
  {
    tag: 'CƠ SỞ DỮ LIỆU',
    tagTone: 'bg-primary-soft text-primary-strong',
    banner: 'from-[#6B43F6] via-[#5B34E6] to-[#3A12A8]',
    format: 'PDF • 48 trang',
    title: 'Giáo trình Hệ quản trị Cơ sở dữ liệu & Chuẩn hóa 3NF',
    progress: 82,
    author: 'TS. Nguyễn Văn A',
    role: 'Đã nhúng 124 đoạn vector',
    action: 'Hỏi AI ngay',
  },
  {
    tag: 'TRÍ TUỆ NHÂN TẠO',
    tagTone: 'bg-success-soft text-success',
    banner: 'from-[#10B981] via-[#059669] to-[#047857]',
    format: 'DOCX • 32 trang',
    title: ' Đề cương Ôn tập Giữa kỳ: Tìm kiếm A* & Học máy cơ bản',
    progress: 65,
    author: 'Bộ đề 20 câu hỏi',
    role: 'Có chấm tự luận theo Rubric',
    action: 'Luyện đề',
  },
  {
    tag: 'CÔNG NGHỆ PHẦN MỀM',
    tagTone: 'bg-warning-soft text-warning',
    banner: 'from-[#F59E0B] via-[#D97706] to-[#B45309]',
    format: 'SLIDE • 60 trang',
    title: 'Kiến trúc Microservices, REST API & Kiểm thử tự động',
    progress: 90,
    author: 'Bản tóm tắt chi tiết',
    role: 'Trích xuất 15 khái niệm cốt lõi',
    action: 'Đọc tóm tắt',
  },
]

const PROBLEMS = [
  {
    icon: 'folder_off',
    title: 'Học liệu phân mảnh khắp nơi',
    text: 'Slide giảng viên trên LMS, giáo trình PDF trong Google Drive, lịch thi và bài tập lại nằm rải rác trong nhóm chat.',
  },
  {
    icon: 'psychology_alt',
    title: 'AI công cộng trả lời lan man',
    text: 'Chatbot thông thường không biết đề cương môn học của trường bạn, dễ bịa kiến thức (hallucination) và không trích dẫn trang.',
  },
]

const STEPS = [
  {
    step: '01',
    icon: 'cloud_upload',
    title: 'Tạo môn học & tải giáo trình lên',
    text: 'Kéo thả PDF, DOCX hoặc ảnh chụp slide. Hệ thống tự động bóc tách văn bản và lập chỉ mục vector riêng cho từng môn.',
    tone: 'bg-primary-soft text-primary-strong',
  },
  {
    step: '02',
    icon: 'auto_awesome',
    title: 'Hỏi đáp RAG, tóm tắt & luyện đề',
    text: 'Đặt câu hỏi nhận trích dẫn rõ ràng, tóm tắt chương dài trong 1 cú nhấp và làm đề tự luận có AI chấm theo từng tiêu chí Rubric.',
    tone: 'bg-success-soft text-success',
  },
  {
    step: '03',
    icon: 'emoji_events',
    title: 'Bám sát lộ trình & về đích đúng hạn',
    text: 'Theo dõi tiến độ hoàn thành từng môn, nhận lịch ôn tập cá nhân hóa và email nhắc hạn nộp bài tập tự động.',
    tone: 'bg-warning-soft text-warning',
  },
]

const COMPARISON = [
  [
    'Hỏi đáp trên giáo trình riêng',
    'Đối chiếu trực tiếp tài liệu đã tải lên (RAG)',
    'Chung chung, dễ vượt ngoài phạm vi môn học',
    'Có nguồn nhưng thiếu gắn kết lịch học & bài tập',
  ],
  [
    'Chấm câu hỏi tự luận',
    'Chấm điểm chi tiết theo từng tiêu chí (Rubric)',
    'Chỉ nhận xét tự do, không lưu lịch sử điểm',
    'Không hỗ trợ luồng thi thử & chấm điểm',
  ],
  [
    'Quản lý môn, bài tập & lịch thi',
    'Tích hợp sẵn cùng phát hiện trùng lịch học',
    'Không hỗ trợ',
    'Phải tự dựng bảng thủ công phức tạp',
  ],
  [
    'Nhắc hạn tự động qua Email',
    'Tự động quét hạn bài tập & kỳ thi sắp tới',
    'Không hỗ trợ',
    'Không hỗ trợ',
  ],
]

const FAQS = [
  {
    question: 'EduSense đối chiếu tài liệu bài giảng của tôi như thế nào?',
    answer:
      'Khi bạn tải giáo trình lên, hệ thống chia nhỏ văn bản và tạo chỉ mục vector (pgvector). Mỗi câu trả lời của AI đều chỉ dựa trên các đoạn văn bản tìm thấy trong phạm vi môn học hoặc tài liệu bạn chọn.',
  },
  {
    question: 'Tôi có thể tải lên những định dạng tệp nào?',
    answer:
      'EduSense hỗ trợ PDF, DOCX và ảnh chụp tài liệu (PNG, JPG, WEBP) với dung lượng tối đa 20MB mỗi tệp.',
  },
  {
    question: 'Câu hỏi tự luận được AI chấm điểm ra sao?',
    answer:
      'Khác với trắc nghiệm thông thường, câu trả lời tự luận của bạn được AI phân tích theo bảng tiêu chí (Rubric Breakdown), chỉ rõ điểm đạt được ở từng ý và gợi ý cách diễn đạt tốt hơn.',
  },
  {
    question: 'Sinh viên có thể sử dụng EduSense miễn phí không?',
    answer:
      'Hoàn toàn được. Tài khoản miễn phí có sẵn hạn mức hỏi đáp AI mỗi ngày và đầy đủ tính năng quản lý môn học, lịch thi, bài tập.',
  },
]

const openFaq = ref(0)
const startPath = () => (auth.isAuthenticated ? '/dashboard' : '/register')
</script>

<template>
  <div class="min-h-screen bg-surface text-ink">
    <!-- Top Floating Pill Header (Coursue Style) -->
    <header class="sticky top-0 z-30 px-4 pt-3 pb-2">
      <div
        class="mx-auto flex max-w-6xl items-center justify-between gap-2 rounded-3xl border-2 border-line bg-card/95 px-4 py-2.5 shadow-[0_4px_0_0_#E4D9C8] backdrop-blur-md sm:rounded-full sm:px-5"
      >
        <AppLogo to="/" />

        <nav
          class="hidden items-center gap-1 lg:flex"
          aria-label="Điều hướng trang giới thiệu"
        >
          <a
            v-for="item in NAV"
            :key="item.href"
            :href="item.href"
            class="rounded-full px-4 py-1.5 text-sm font-extrabold text-ink-2 transition-colors hover:bg-primary-soft/60 hover:text-primary"
          >
            {{ item.label }}
          </a>
        </nav>

        <div class="flex items-center gap-2">
          <RouterLink
            v-if="!auth.isAuthenticated"
            to="/login"
            class="btn btn-muted btn-sm hidden sm:inline-flex"
          >
            Đăng nhập
          </RouterLink>
          <RouterLink :to="startPath()" class="btn btn-primary btn-sm">
            <span>{{ auth.isAuthenticated ? 'Vào góc học tập' : 'Bắt đầu miễn phí' }}</span>
            <AppIcon name="arrow_forward" :size="16" />
          </RouterLink>
        </div>
      </div>
    </header>

    <main>
      <!-- HERO SECTION: 2-Column Coursue Split (Left Purple Starburst Poster + Right Companion Preview Card) -->
      <section class="px-4 pt-5 pb-14">
        <div class="mx-auto max-w-6xl">
          <div class="grid items-stretch gap-6 lg:grid-cols-12">
            <!-- Left 7 Cols: Coursue Starburst Banner + 3 Milestone Pills -->
            <div class="flex flex-col justify-between gap-5 lg:col-span-7">
              <div
                class="relative flex-1 overflow-hidden rounded-[28px] bg-gradient-to-br from-[#6B43F6] via-[#5B34E6] to-[#4A20CA] p-7 text-white shadow-[0_8px_0_0_#3A12A8] sm:p-10"
              >
                <!-- 4-point Starburst vector decorations matching reference image -->
                <svg
                  class="pointer-events-none absolute -top-6 right-8 size-48 text-white/15"
                  viewBox="0 0 100 100"
                  fill="currentColor"
                  aria-hidden="true"
                >
                  <path
                    d="M50 0 C54 36 64 46 100 50 C64 54 54 64 50 100 C46 64 36 54 0 50 C36 46 46 36 50 0 Z"
                  />
                </svg>
                <svg
                  class="pointer-events-none absolute right-44 bottom-6 size-24 text-white/12"
                  viewBox="0 0 100 100"
                  fill="currentColor"
                  aria-hidden="true"
                >
                  <path
                    d="M50 0 C54 36 64 46 100 50 C64 54 54 64 50 100 C46 64 36 54 0 50 C36 46 46 36 50 0 Z"
                  />
                </svg>
                <svg
                  class="pointer-events-none absolute -right-4 -bottom-8 size-36 text-white/18"
                  viewBox="0 0 100 100"
                  fill="currentColor"
                  aria-hidden="true"
                >
                  <path
                    d="M50 0 C54 36 64 46 100 50 C64 54 54 64 50 100 C46 64 36 54 0 50 C36 46 46 36 50 0 Z"
                  />
                </svg>

                <div class="relative z-10">
                  <span
                    class="inline-flex items-center gap-2 rounded-full bg-white/18 px-3.5 py-1 text-xs font-extrabold tracking-widest text-white uppercase backdrop-blur-xs"
                  >
                    ✨ KHÔNG GIAN TỰ HỌC AI CHO SINH VIÊN ĐẠI HỌC
                  </span>

                  <h1
                    class="mt-4 text-3xl leading-[1.15] font-extrabold tracking-tight text-white sm:text-5xl"
                  >
                    Chinh phục mọi học phần ngay trên giáo trình của bạn
                  </h1>

                  <p class="mt-4 max-w-xl text-base leading-relaxed font-medium text-white/90">
                    Quản lý lịch học, hạn nộp bài tập, tóm tắt bài giảng và hỏi đáp trợ lý AI có
                    trích dẫn nguồn cùng chấm bài tự luận theo tiêu chí Rubric.
                  </p>

                  <!-- Exact Coursue Black Pill CTA with White Circle Play Icon -->
                  <div class="mt-7 flex flex-wrap items-center gap-3.5">
                    <RouterLink
                      :to="startPath()"
                      class="inline-flex items-center gap-3 rounded-full bg-[#181523] py-2.5 ps-6 pe-3.5 text-sm font-extrabold text-white shadow-[0_4px_0_0_rgba(0,0,0,0.3)] transition-transform duration-150 hover:-translate-y-0.5 active:translate-y-0 active:scale-[0.96]"
                    >
                      <span>{{
                        auth.isAuthenticated ? 'Mở góc học tập ngay' : 'Bắt đầu học miễn phí'
                      }}</span>
                      <span
                        class="flex size-7 items-center justify-center rounded-full bg-white text-[#181523]"
                      >
                        <svg
                          class="size-3.5 translate-x-px"
                          viewBox="0 0 24 24"
                          fill="currentColor"
                          aria-hidden="true"
                        >
                          <path d="M8 5v14l11-7z" />
                        </svg>
                      </span>
                    </RouterLink>

                    <a
                      href="#workspace"
                      class="inline-flex items-center gap-2 rounded-full border-2 border-white/35 bg-white/15 px-5 py-2.5 text-sm font-extrabold text-white backdrop-blur-xs transition-colors hover:bg-white/25"
                    >
                      <AppIcon name="visibility" :size="18" />
                      Xem giao diện mẫu
                    </a>
                  </div>
                </div>
              </div>

              <!-- 3 Compact Milestone Cards (Exact match to "2/8 Watched Product Design" row in reference) -->
              <div class="grid gap-3.5 sm:grid-cols-3">
                <div
                  v-for="item in HERO_MILESTONES"
                  :key="item.title"
                  class="card flex items-center gap-3 px-4 py-3.5"
                >
                  <span
                    class="flex size-10 shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary"
                  >
                    <AppIcon :name="item.icon" :size="20" />
                  </span>
                  <div class="min-w-0 flex-1">
                    <p class="text-[11px] leading-tight font-bold text-ink-3">{{ item.meta }}</p>
                    <p class="mt-0.5 text-sm leading-snug font-extrabold text-ink">
                      {{ item.title }}
                    </p>
                  </div>
                </div>
              </div>
            </div>

            <!-- Right 5 Cols: Interactive Study Buddy Preview Card (Matches "Your Profile" right column in reference) -->
            <div class="card flex flex-col justify-between p-6 lg:col-span-5">
              <div>
                <div class="flex items-center justify-between border-b border-line pb-4">
                  <div class="flex items-center gap-3">
                    <!-- Circular Ring Avatar like reference -->
                    <div class="relative flex size-14 items-center justify-center">
                      <svg class="size-14 -rotate-90" viewBox="0 0 64 64" aria-hidden="true">
                        <circle
                          cx="32"
                          cy="32"
                          r="28"
                          fill="none"
                          stroke="currentColor"
                          stroke-width="4"
                          class="text-muted-strong"
                        />
                        <circle
                          cx="32"
                          cy="32"
                          r="28"
                          fill="none"
                          stroke="currentColor"
                          stroke-width="4"
                          stroke-linecap="round"
                          stroke-dasharray="175.9"
                          stroke-dashoffset="35"
                          class="text-primary"
                        />
                      </svg>
                      <span
                        class="absolute flex size-10 items-center justify-center rounded-full bg-primary text-xs font-extrabold text-on-primary"
                      >
                        AI
                      </span>
                    </div>
                    <div>
                      <span class="chip py-0.5 text-[10px]">TRỢ LÝ RAG TRỰC TUYẾN</span>
                      <h2 class="mt-1 text-base font-extrabold text-ink">
                        Đối chiếu giáo trình tức thì
                      </h2>
                    </div>
                  </div>
                  <span class="chip chip-success">80% mục tiêu tuần</span>
                </div>

                <!-- Simulated Student Question + Grounded AI Response -->
                <div class="mt-4 space-y-3">
                  <div class="ml-auto max-w-[88%] rounded-2xl rounded-tr-xs bg-primary px-4 py-2.5 text-xs font-semibold text-on-primary shadow-[0_3px_0_0_#3A12A8]">
                    Sự khác biệt giữa khóa chính (Primary Key) và khóa ngoại (Foreign Key) trong
                    chương 2 là gì?
                  </div>

                  <div class="rounded-2xl border-2 border-line bg-muted/45 p-3.5 text-xs">
                    <p class="font-extrabold text-primary-strong">
                      <AppIcon name="auto_awesome" :size="14" class="mr-1 align-text-bottom" />
                      Trích xuất từ Slide_Chuong2_ToanVen.pdf (Trang 14):
                    </p>
                    <ul class="mt-1.5 list-disc space-y-1 pl-4 font-medium text-ink-2">
                      <li>
                        <strong class="font-extrabold text-ink">Primary Key:</strong> Định danh duy
                        nhất bản ghi, <em>bắt buộc NOT NULL</em>.
                      </li>
                      <li>
                        <strong class="font-extrabold text-ink">Foreign Key:</strong> Tham chiếu khóa
                        chính bảng khác, <em>có thể nhận NULL</em>.
                      </li>
                    </ul>
                    <div class="mt-2.5 flex flex-wrap gap-1.5 border-t border-line pt-2">
                      <span class="rounded-md bg-primary-soft px-2 py-0.5 text-[10px] font-extrabold text-primary-strong">
                        📄 Slide_Chuong2.pdf • tr.14
                      </span>
                      <span class="rounded-md bg-success-soft px-2 py-0.5 text-[10px] font-extrabold text-success">
                        ✓ Đã kiểm chứng nguồn
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              <!-- Stacked 3-Tone Purple Activity Mini Chart (Like reference right column) -->
              <div class="mt-5 rounded-2xl border-2 border-line bg-muted/50 p-4">
                <div class="mb-2.5 flex items-center justify-between text-xs">
                  <span class="font-extrabold text-ink">Nhịp độ tự học trong tuần</span>
                  <span class="font-extrabold text-primary">5/5 mục tiêu đạt chuẩn</span>
                </div>
                <div class="grid h-20 grid-cols-5 items-end gap-2.5 pt-2" aria-hidden="true">
                  <div
                    v-for="(h, idx) in [45, 65, 80, 100, 75]"
                    :key="idx"
                    class="flex h-full flex-col justify-end"
                  >
                    <div
                      class="flex w-full flex-col overflow-hidden rounded-t-lg"
                      :style="{ height: `${h}%` }"
                    >
                      <span class="flex-1 bg-primary-soft" />
                      <span class="flex-1 bg-primary-tint" />
                      <span class="flex-1 bg-primary" />
                    </div>
                  </div>
                </div>
                <div class="mt-2 flex items-center justify-between border-t border-line pt-2.5">
                  <span class="text-xs font-bold text-ink-2">Sẵn sàng cho kỳ thi học kỳ</span>
                  <RouterLink :to="startPath()" class="text-xs font-extrabold text-primary hover:underline">
                    Trải nghiệm ngay →
                  </RouterLink>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- WORKSPACE SHOWCASE: 3 Coursue-Style Course/Document Cards ("Continue Watching" style) -->
      <section id="workspace" class="scroll-mt-20 px-4 py-12">
        <div class="mx-auto max-w-6xl">
          <div class="mb-6 flex flex-wrap items-end justify-between gap-4">
            <div>
              <span class="chip">Trải nghiệm trực quan</span>
              <h2 class="mt-2 text-2xl font-extrabold tracking-tight text-ink sm:text-3xl">
                Mọi môn học, giáo trình và bộ đề trong một góc học tập ấm áp
              </h2>
            </div>
            <RouterLink :to="startPath()" class="btn btn-soft btn-sm">
              Khám phá toàn bộ tính năng <AppIcon name="arrow_forward" :size="16" />
            </RouterLink>
          </div>

          <div class="grid gap-5 md:grid-cols-3">
            <article
              v-for="item in SHOWCASE_CARDS"
              :key="item.title"
              class="card flex flex-col justify-between p-4 transition-transform duration-200 hover:-translate-y-0.5"
            >
              <div>
                <!-- Concentric Radius Banner (card 26px - p-4 16px => inner rounded-xl) -->
                <div
                  class="relative mb-3.5 flex h-32 flex-col justify-between overflow-hidden rounded-xl bg-gradient-to-br p-4 text-white"
                  :class="item.banner"
                >
                  <svg
                    class="pointer-events-none absolute -top-4 -right-4 size-28 text-white/15"
                    viewBox="0 0 100 100"
                    fill="currentColor"
                    aria-hidden="true"
                  >
                    <path
                      d="M50 0 C54 36 64 46 100 50 C64 54 54 64 50 100 C46 64 36 54 0 50 C36 46 46 36 50 0 Z"
                    />
                  </svg>
                  <div class="relative z-10 flex items-center justify-between">
                    <span
                      class="rounded-full bg-black/25 px-2.5 py-0.5 text-[10px] font-extrabold tracking-wider uppercase backdrop-blur-xs"
                    >
                      {{ item.format }}
                    </span>
                    <span
                      class="flex size-7 items-center justify-center rounded-full bg-white/25 text-white backdrop-blur-xs"
                    >
                      <AppIcon name="bookmark" :size="15" />
                    </span>
                  </div>
                  <div class="relative z-10 flex items-end justify-between">
                    <span class="text-xs font-extrabold text-white/95">EduSense AI Indexed</span>
                    <AppIcon name="description" :size="28" class="text-white/40" />
                  </div>
                </div>

                <span
                  class="inline-block rounded-md px-2.5 py-0.5 text-[10px] font-extrabold tracking-wider uppercase"
                  :class="item.tagTone"
                >
                  {{ item.tag }}
                </span>

                <h3 class="mt-2 line-clamp-2 text-base font-extrabold text-ink">
                  {{ item.title }}
                </h3>
              </div>

              <div class="mt-4">
                <!-- Progress bar -->
                <div class="mb-1.5 flex justify-between text-xs font-bold text-ink-2 tabular-nums">
                  <span>Mức độ nắm vững</span>
                  <span class="text-primary">{{ item.progress }}%</span>
                </div>
                <div class="h-2 overflow-hidden rounded-full bg-muted-strong">
                  <div class="h-full rounded-full bg-primary" :style="{ width: `${item.progress}%` }" />
                </div>

                <!-- Bottom instructor/meta + action pill -->
                <div class="mt-3.5 flex items-center justify-between gap-2 border-t border-line pt-3">
                  <div class="flex min-w-0 items-center gap-2">
                    <span
                      class="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-xs font-extrabold text-primary-strong"
                    >
                      {{ item.author.slice(0, 1) }}
                    </span>
                    <div class="min-w-0 leading-tight">
                      <p class="truncate text-xs font-extrabold text-ink">{{ item.author }}</p>
                      <p class="truncate text-[10px] font-semibold text-ink-3">{{ item.role }}</p>
                    </div>
                  </div>
                  <RouterLink
                    :to="startPath()"
                    class="shrink-0 rounded-full bg-primary-soft px-3 py-1 text-xs font-extrabold text-primary-strong transition-colors hover:bg-primary hover:text-on-primary"
                  >
                    {{ item.action }}
                  </RouterLink>
                </div>
              </div>
            </article>
          </div>
        </div>
      </section>

      <!-- PROBLEM & BENTO STATS SECTION -->
      <section id="features" class="scroll-mt-20 px-4 py-12">
        <div class="mx-auto grid max-w-6xl items-stretch gap-6 lg:grid-cols-12">
          <div class="card flex flex-col justify-between p-7 lg:col-span-7">
            <div>
              <span class="chip chip-warning">Thách thức khi tự học đại học</span>
              <h2 class="mt-3 text-2xl font-extrabold text-ink sm:text-3xl">
                Tại sao sinh viên dễ quá tải trước mỗi kỳ thi giữa kỳ & cuối kỳ?
              </h2>
              <p class="mt-2 text-sm font-medium text-ink-2">
                Khi tài liệu nằm rời rạc ở nhiều nơi và các công cụ AI thông thường không bám sát đề
                cương môn học, thời gian tìm kiếm lấy mất thời gian ôn luyện thực chất.
              </p>
            </div>

            <div class="mt-6 grid gap-4 sm:grid-cols-2">
              <div
                v-for="problem in PROBLEMS"
                :key="problem.title"
                class="rounded-2xl border-2 border-line bg-muted/45 p-4"
              >
                <span
                  class="flex size-10 items-center justify-center rounded-xl bg-danger-soft text-danger"
                >
                  <AppIcon :name="problem.icon" :size="20" />
                </span>
                <h3 class="mt-3 text-base font-extrabold text-ink">{{ problem.title }}</h3>
                <p class="mt-1 text-xs leading-relaxed font-medium text-ink-2">{{ problem.text }}</p>
              </div>
            </div>
          </div>

          <div
            class="relative flex flex-col justify-between overflow-hidden rounded-[28px] bg-gradient-to-br from-[#6B43F6] via-[#5B34E6] to-[#3A12A8] p-7 text-white shadow-[0_8px_0_0_#3A12A8] lg:col-span-5"
          >
            <svg
              class="pointer-events-none absolute -top-6 -right-6 size-40 text-white/15"
              viewBox="0 0 100 100"
              fill="currentColor"
              aria-hidden="true"
            >
              <path
                d="M50 0 C54 36 64 46 100 50 C64 54 54 64 50 100 C46 64 36 54 0 50 C36 46 46 36 50 0 Z"
              />
            </svg>
            <div class="relative z-10">
              <span
                class="rounded-full bg-white/20 px-3 py-1 text-xs font-extrabold tracking-wider uppercase"
              >
                Giải pháp từ EduSense
              </span>
              <p class="mt-5 text-5xl font-extrabold tabular-nums">100%</p>
              <p class="mt-1 text-lg font-extrabold">
                Câu trả lời AI được kiểm chứng trên tài liệu bạn chọn
              </p>
              <p class="mt-2 text-sm leading-relaxed font-medium text-white/85">
                Bộ kiểm duyệt Grounding Checker tự động từ chối suy diễn ngoài phạm vi tài liệu và
                luôn đính kèm đoạn trích gốc để bạn an tâm ôn thi.
              </p>
            </div>

            <div class="relative z-10 mt-6 grid grid-cols-2 gap-3">
              <div class="rounded-2xl border border-white/25 bg-white/15 p-3.5 backdrop-blur-xs">
                <p class="text-xl font-extrabold tabular-nums">3 chế độ</p>
                <p class="text-xs font-semibold text-white/85">Tóm tắt Ngắn • Vừa • Chi tiết</p>
              </div>
              <div class="rounded-2xl border border-white/25 bg-white/15 p-3.5 backdrop-blur-xs">
                <p class="text-xl font-extrabold tabular-nums">Rubric AI</p>
                <p class="text-xs font-semibold text-white/85">Chấm tự luận theo tiêu chí</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- 3 STEPS SECTION -->
      <section id="how" class="mx-auto max-w-6xl scroll-mt-20 px-4 py-12">
        <div class="text-center">
          <span class="chip">Quy trình 3 bước</span>
          <h2 class="mt-2 text-2xl font-extrabold text-ink sm:text-3xl">
            Bắt đầu góc tự học thông minh chỉ trong 2 phút
          </h2>
        </div>

        <ol class="mt-8 grid gap-5 md:grid-cols-3">
          <li
            v-for="item in STEPS"
            :key="item.step"
            class="card flex flex-col justify-between p-6"
          >
            <div>
              <div class="flex items-center justify-between">
                <span
                  class="flex size-12 items-center justify-center rounded-2xl"
                  :class="item.tone"
                >
                  <AppIcon :name="item.icon" :size="24" />
                </span>
                <span class="text-2xl font-extrabold text-ink-3 tabular-nums">
                  Bước {{ item.step }}
                </span>
              </div>
              <h3 class="mt-5 text-lg font-extrabold text-ink">{{ item.title }}</h3>
              <p class="mt-2 text-sm leading-relaxed font-medium text-ink-2">{{ item.text }}</p>
            </div>
            <div class="mt-5 border-t border-line pt-3">
              <RouterLink
                :to="startPath()"
                class="inline-flex items-center gap-1 text-xs font-extrabold text-primary hover:underline"
              >
                Thiết lập ngay <AppIcon name="arrow_forward" :size="14" />
              </RouterLink>
            </div>
          </li>
        </ol>
      </section>

      <!-- COMPARISON TABLE -->
      <section id="compare" class="scroll-mt-20 px-4 py-12">
        <div class="mx-auto max-w-6xl">
          <div class="mb-8 text-center">
            <span class="chip">Khác biệt cốt lõi</span>
            <h2 class="mt-2 text-2xl font-extrabold text-ink sm:text-3xl">
              Vì sao sinh viên chọn EduSense thay vì công cụ rời rạc?
            </h2>
          </div>

          <div class="card overflow-x-auto p-0">
            <table class="data-table min-w-[760px]">
              <thead>
                <tr>
                  <th scope="col" class="pl-6">Tiêu chí học tập</th>
                  <th scope="col" class="text-primary">✨ EduSense Study Buddy</th>
                  <th scope="col">Chatbot AI phổ thông</th>
                  <th scope="col" class="pr-6">Ghi chú & công cụ rời rạc</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in COMPARISON" :key="row[0]">
                  <th
                    scope="row"
                    class="bg-transparent pl-6 font-extrabold tracking-normal text-ink normal-case"
                  >
                    {{ row[0] }}
                  </th>
                  <td class="bg-primary-soft/45 font-extrabold text-primary-strong">
                    {{ row[1] }}
                  </td>
                  <td class="font-medium text-ink-2">{{ row[2] }}</td>
                  <td class="pr-6 font-medium text-ink-2">{{ row[3] }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <!-- FAQ -->
      <section id="faq" class="mx-auto max-w-3xl scroll-mt-20 px-4 py-12">
        <div class="text-center">
          <span class="chip">Câu hỏi thường gặp</span>
          <h2 class="mt-2 text-2xl font-extrabold text-ink sm:text-3xl">Giải đáp nhanh cho bạn</h2>
        </div>

        <div class="mt-7 space-y-3">
          <div
            v-for="(faq, index) in FAQS"
            :key="faq.question"
            class="card overflow-hidden p-0"
          >
            <h3>
              <button
                type="button"
                class="flex w-full cursor-pointer items-center justify-between gap-4 p-5 text-left text-sm font-extrabold text-ink transition-colors hover:bg-muted/50"
                :aria-expanded="openFaq === index"
                @click="openFaq = openFaq === index ? -1 : index"
              >
                <span>{{ faq.question }}</span>
                <span
                  class="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary"
                >
                  <AppIcon :name="openFaq === index ? 'expand_less' : 'expand_more'" :size="18" />
                </span>
              </button>
            </h3>
            <p
              v-if="openFaq === index"
              class="border-t border-line bg-muted/30 px-5 py-4 text-sm leading-relaxed font-medium text-ink-2"
            >
              {{ faq.answer }}
            </p>
          </div>
        </div>
      </section>

      <!-- BOTTOM CTA BANNER -->
      <section class="mx-auto max-w-6xl px-4 pb-16">
        <div
          class="relative overflow-hidden rounded-[32px] bg-gradient-to-r from-[#6B43F6] via-[#5B34E6] to-[#4A20CA] px-6 py-12 text-center text-white shadow-[0_8px_0_0_#3A12A8] sm:px-12"
        >
          <svg
            class="pointer-events-none absolute -top-8 left-10 size-36 text-white/12"
            viewBox="0 0 100 100"
            fill="currentColor"
            aria-hidden="true"
          >
            <path
              d="M50 0 C54 36 64 46 100 50 C64 54 54 64 50 100 C46 64 36 54 0 50 C36 46 46 36 50 0 Z"
            />
          </svg>
          <svg
            class="pointer-events-none absolute -right-6 -bottom-8 size-44 text-white/15"
            viewBox="0 0 100 100"
            fill="currentColor"
            aria-hidden="true"
          >
            <path
              d="M50 0 C54 36 64 46 100 50 C64 54 54 64 50 100 C46 64 36 54 0 50 C36 46 46 36 50 0 Z"
            />
          </svg>

          <div class="relative z-10 mx-auto max-w-2xl">
            <span
              class="inline-block rounded-full bg-white/20 px-3.5 py-1 text-xs font-extrabold tracking-wider uppercase"
            >
              Sẵn sàng cho học kỳ mới
            </span>
            <h2 class="mt-3 text-2xl font-extrabold text-white sm:text-4xl">
              Nâng tầm kết quả học tập đại học cùng EduSense ngay hôm nay
            </h2>
            <p class="mt-3 text-sm font-medium text-white/90 sm:text-base">
              Tạo tài khoản miễn phí, tải lên giáo trình đầu tiên và trải nghiệm trợ lý học tập AI
              bám sát bài giảng của riêng bạn.
            </p>
            <div class="mt-6 flex flex-wrap justify-center gap-3">
              <RouterLink
                :to="startPath()"
                class="inline-flex items-center gap-3 rounded-full bg-[#181523] py-3 ps-6 pe-4 text-sm font-extrabold text-white shadow-[0_4px_0_0_rgba(0,0,0,0.3)] transition-transform duration-150 hover:-translate-y-0.5 active:translate-y-0 active:scale-[0.96]"
              >
                <span>{{
                  auth.isAuthenticated ? 'Vào bảng điều khiển' : 'Tạo tài khoản miễn phí'
                }}</span>
                <span
                  class="flex size-7 items-center justify-center rounded-full bg-white text-[#181523]"
                >
                  <svg
                    class="size-3.5 translate-x-px"
                    viewBox="0 0 24 24"
                    fill="currentColor"
                    aria-hidden="true"
                  >
                    <path d="M8 5v14l11-7z" />
                  </svg>
                </span>
              </RouterLink>
              <RouterLink
                v-if="!auth.isAuthenticated"
                to="/login"
                class="inline-flex items-center gap-2 rounded-full border-2 border-white/35 bg-white/15 px-6 py-3 text-sm font-extrabold text-white hover:bg-white/25"
              >
                Đã có tài khoản? Đăng nhập
              </RouterLink>
            </div>
          </div>
        </div>
      </section>
    </main>

    <footer class="border-t-2 border-line bg-card/60 px-4 py-6">
      <div
        class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 text-xs font-bold text-ink-2"
      >
        <div class="flex items-center gap-3">
          <AppLogo to="/" />
          <span class="hidden text-ink-3 sm:inline">•</span>
          <p class="hidden sm:block">Hệ thống hỗ trợ tự học thông minh cho sinh viên đại học</p>
        </div>
        <nav class="flex flex-wrap gap-5" aria-label="Liên kết chân trang">
          <a href="#features" class="hover:text-primary">Tính năng</a>
          <a href="#workspace" class="hover:text-primary">Không gian học</a>
          <a href="#how" class="hover:text-primary">Cách hoạt động</a>
          <a href="#faq" class="hover:text-primary">Hỏi đáp</a>
        </nav>
        <p>© Duy Tan University, Capstone 1 - 2026</p>
      </div>
    </footer>
  </div>
</template>
