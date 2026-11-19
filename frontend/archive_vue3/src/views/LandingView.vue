<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AppIcon from '@/components/common/AppIcon.vue'
import AppLogo from '@/components/common/AppLogo.vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

onMounted(() => {
  if (auth.isAuthenticated) {
    void router.replace('/dashboard')
  }
})

const mobileMenuOpen = ref(false)
const searchPrompt = ref('')
const emailInput = ref('')
const openFaq = ref<number | null>(0)

const NAV_LINKS = [
  { href: '#hero', label: 'Trang chủ' },
  { href: '#companies', label: 'Công nghệ' },
  { href: '#courses', label: 'Không gian học' },
  { href: '#mentor', label: 'Cố vấn AI' },
  { href: '#testimonials', label: 'Đánh giá' },
  { href: '#faq', label: 'Hỏi đáp' },
]

const TRUSTED_TECH = [
  {
    name: 'Google Gemini',
    role: 'Mô hình tạo lập & Embedding thế hệ mới',
    badge: 'AI Engine',
    icon: 'auto_awesome',
  },
  {
    name: 'pgvector',
    role: 'Tìm kiếm tương đồng ngữ nghĩa vector siêu tốc',
    badge: 'Vector DB',
    icon: 'manage_search',
  },
  {
    name: 'FastAPI',
    role: 'Backend chuẩn RESTful bất đồng bộ không độ trễ',
    badge: 'Backend Core',
    icon: 'bolt',
  },
  {
    name: 'PostgreSQL',
    role: 'Cơ sở dữ liệu quan hệ ACID an toàn & toàn vẹn',
    badge: 'Storage',
    icon: 'database',
  },
  {
    name: 'MinIO Silo',
    role: 'Lưu trữ giáo trình & học liệu số hóa bảo mật',
    badge: 'Object Store',
    icon: 'folder_zip',
  },
  {
    name: 'Celery & Redis',
    role: 'Hàng đợi xử lý tác vụ nhúng & chấm Rubric ngầm',
    badge: 'Task Queue',
    icon: 'memory',
  },
]

const FEATURE_COURSES = [
  {
    id: 1,
    tag: 'CƠ SỞ DỮ LIỆU',
    tagTone: 'bg-primary-soft text-primary-strong',
    banner: 'from-[#6B43F6] via-[#5B34E6] to-[#4A20CA]',
    format: 'PDF • 48 trang',
    title: 'Hệ quản trị CSDL & Chuẩn hóa 3NF',
    description:
      'Hỏi đáp ngữ nghĩa trực tiếp từ slide bài giảng, đối chiếu chính xác số trang trích dẫn với độ tin cậy 100%.',
    progress: 85,
    instructor: 'TS. Nguyễn Văn A',
    meta: 'Đã nhúng 124 đoạn vector',
    actionText: 'Hỏi đáp AI',
    actionTo: '/chat',
  },
  {
    id: 2,
    tag: 'TRÍ TUỆ NHÂN TẠO',
    tagTone: 'bg-success-soft text-success',
    banner: 'from-[#10B981] via-[#059669] to-[#047857]',
    format: 'DOCX • 32 trang',
    title: 'Đề cương Ôn thi: Tìm kiếm A* & Học máy cơ bản',
    description:
      'Tự động sinh đề thi trắc nghiệm và chấm bài tự luận chi tiết theo từng tiêu chí Rubric chuẩn xác.',
    progress: 68,
    instructor: 'Bộ đề 20 câu hỏi',
    meta: 'Chấm theo 4 tiêu chí chuẩn',
    actionText: 'Luyện đề',
    actionTo: '/questions',
  },
  {
    id: 3,
    tag: 'CÔNG NGHỆ PHẦN MỀM',
    tagTone: 'bg-warning-soft text-warning',
    banner: 'from-[#F59E0B] via-[#D97706] to-[#B45309]',
    format: 'SLIDE • 60 trang',
    title: 'Kiến trúc Microservices, REST API & CI/CD',
    description:
      'Tóm tắt cô đọng 15 khái niệm cốt lõi, cảnh báo trùng lịch học và tự động gửi email nhắc hạn bài tập.',
    progress: 92,
    instructor: 'Bản tóm tắt chi tiết',
    meta: 'Tự động gửi email thông báo',
    actionText: 'Xem kế hoạch',
    actionTo: '/calendar',
  },
]

const AI_MENTORS = [
  {
    id: 'rag',
    name: 'Trợ lý Phân tích Giáo trình',
    role: 'Document Ingestion & Semantic RAG',
    icon: 'menu_book',
    badge: 'Grounding 100%',
    description:
      'Chuyên gia đọc hiểu PDF/DOCX, chia nhỏ ngữ nghĩa và trả lời chính xác dựa trên giáo trình của trường bạn, không bịa đặt kiến thức.',
    skills: ['Trích dẫn số trang', 'Tóm tắt 3 cấp độ', 'Bóc tách thuật ngữ cốt lõi'],
  },
  {
    id: 'rubric',
    name: 'Chuyên gia Đánh giá Rubric',
    role: 'Rubric-Based Essay Evaluator',
    icon: 'fact_check',
    badge: 'Chấm tự luận AI',
    description:
      'Chấm điểm câu trả lời tự luận theo bảng tiêu chí định sẵn, chỉ rõ ý đạt, ý thiếu và hướng dẫn cách diễn đạt khoa học hơn.',
    skills: ['Phân tích theo tiêu chí', 'Nhận xét chi tiết', 'Gợi ý cải thiện điểm số'],
  },
  {
    id: 'planner',
    name: 'Cố vấn Lộ trình & Lịch học',
    role: 'Academic Planner & Reminder',
    icon: 'calendar_month',
    badge: 'Lộ trình cá nhân hóa',
    description:
      'Tự động phát hiện xung đột lịch học, xây dựng thời gian biểu ôn tập trước kỳ thi và gửi thông báo nhắc deadline đúng lúc.',
    skills: ['Cảnh báo trùng lịch', 'Nhắc hạn qua Email', 'Theo dõi tiến độ môn học'],
  },
]

const TESTIMONIALS = [
  {
    id: 1,
    name: 'Robert Nguyễn',
    role: 'Sinh viên K27 Khoa CNTT',
    avatarChar: 'R',
    avatarTone: 'bg-[#5B34E6] text-white',
    rating: 5,
    comment:
      'Trước đây mình mất hàng giờ tìm lại định nghĩa trong hàng trăm slide bài giảng. Với EduSense, mình chỉ cần gõ câu hỏi là nhận được câu trả lời kèm chính xác số trang giáo trình của thầy.',
  },
  {
    id: 2,
    name: 'Lê Thảo Linh',
    role: 'Sinh viên K28 Khoa Hệ thống Thông tin',
    avatarChar: 'L',
    avatarTone: 'bg-[#10B981] text-white',
    rating: 5,
    comment:
      'Tính năng chấm bài tự luận theo Rubric thực sự tạo khác biệt! AI chỉ ra đúng ý mình thiếu trong câu hỏi chuẩn hóa dữ liệu, giúp mình tự tin đạt điểm A trong kỳ thi cuối kỳ.',
  },
  {
    id: 3,
    name: 'Trần Hoàng Nam',
    role: 'Sinh viên K26 Khoa Kỹ thuật Phần mềm',
    avatarChar: 'N',
    avatarTone: 'bg-[#F59E0B] text-white',
    rating: 5,
    comment:
      'Hệ thống quản lý môn học và email nhắc bài tập hoạt động rất chuẩn xác. Mình không còn rơi vào cảnh quên nộp bài tập lớn giữa kỳ như những học kỳ trước nữa.',
  },
]

const FAQS = [
  {
    question: 'EduSense đối chiếu giáo trình của tôi như thế nào để đảm bảo không bịa kiến thức?',
    answer:
      'Khi bạn tải giáo trình lên, hệ thống chia nhỏ văn bản và tạo vector nhúng với pgvector. Mọi câu trả lời của Trợ lý AI đều bắt buộc đi qua bộ kiểm chứng GroundingChecker, đối chiếu trực tiếp với tài liệu bạn chọn và đính kèm chính xác số trang trích dẫn.',
  },
  {
    question: 'Tôi có thể tải lên những định dạng tệp nào và dung lượng bao nhiêu?',
    answer:
      'EduSense hỗ trợ các định dạng học liệu phổ biến nhất bao gồm PDF, DOCX và hình ảnh chụp slide (PNG, JPG, WEBP) với dung lượng tối đa 20MB cho mỗi tệp tin.',
  },
  {
    question: 'Chức năng chấm bài tự luận theo Rubric hoạt động ra sao?',
    answer:
      'Khác với các ứng dụng trắc nghiệm thông thường, bài làm tự luận của bạn được AI phân tích theo bảng Rubric gồm nhiều tiêu chí (tính chính xác, độ đầy đủ, ví dụ minh họa). Bạn sẽ nhận được điểm chi tiết cho từng ý cùng nhận xét cụ thể để cải thiện.',
  },
  {
    question: 'Sinh viên có thể sử dụng EduSense miễn phí không?',
    answer:
      'Có. Tài khoản sinh viên được sử dụng miễn phí toàn bộ các tính năng quản lý môn học, lịch thi, bài tập và được cấp hạn mức hỏi đáp AI miễn phí hàng ngày.',
  },
]

const startPath = () => (auth.isAuthenticated ? '/dashboard' : '/register')
const actionPath = (target: string) =>
  auth.isAuthenticated ? target : { path: '/register', query: { redirect: target } }

const handleSearchSubmit = () => {
  if (searchPrompt.value.trim()) {
    if (auth.isAuthenticated) {
      router.push({ path: '/chat', query: { q: searchPrompt.value.trim() } })
    } else {
      router.push({ path: '/register', query: { redirect: '/chat' } })
    }
  } else {
    router.push(startPath())
  }
}

const handleNewsletterSubmit = () => {
  if (emailInput.value.trim()) {
    router.push({ path: '/register', query: { email: emailInput.value.trim() } })
  } else {
    router.push('/register')
  }
}
</script>

<template>
  <div class="min-h-screen bg-canvas text-ink">
    <!-- 1. STICKY TOP NAVBAR (E-learning Layout/Header style) -->
    <header class="sticky top-0 z-40 border-b border-line bg-card/95 backdrop-blur-md">
      <div class="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
        <AppLogo to="/" />

        <!-- Desktop Navigation -->
        <nav
          class="hidden items-center gap-1 lg:flex"
          aria-label="Điều hướng trang chủ EduSense"
        >
          <a
            v-for="item in NAV_LINKS"
            :key="item.href"
            :href="item.href"
            class="rounded-full px-4 py-1.5 text-sm font-bold text-ink-2 transition-colors hover:bg-primary-soft hover:text-primary"
          >
            {{ item.label }}
          </a>
        </nav>

        <!-- Right Action Buttons -->
        <div class="flex items-center gap-3">
          <RouterLink
            v-if="!auth.isAuthenticated"
            to="/login"
            class="hidden rounded-full border border-line bg-card px-5 py-2 text-sm font-bold text-ink-2 transition-colors hover:border-primary hover:text-primary sm:inline-flex"
          >
            Đăng nhập
          </RouterLink>
          <RouterLink
            :to="startPath()"
            class="inline-flex items-center gap-2 rounded-full bg-primary px-5 py-2 text-sm font-extrabold text-on-primary shadow-sm transition-transform hover:bg-primary-hover active:scale-95"
          >
            <span>{{ auth.isAuthenticated ? 'Vào góc học tập' : 'Bắt đầu học ngay' }}</span>
            <AppIcon name="arrow_forward" :size="16" />
          </RouterLink>

          <!-- Mobile Hamburger Toggle -->
          <button
            type="button"
            class="flex size-10 items-center justify-center rounded-xl border border-line text-ink-2 transition-colors hover:bg-muted lg:hidden"
            aria-label="Mở menu điều hướng"
            @click="mobileMenuOpen = !mobileMenuOpen"
          >
            <AppIcon :name="mobileMenuOpen ? 'close' : 'menu'" :size="22" />
          </button>
        </div>
      </div>

      <!-- Mobile Dropdown Navigation -->
      <div
        v-if="mobileMenuOpen"
        class="border-t border-line bg-card px-4 py-4 lg:hidden"
      >
        <nav class="flex flex-col gap-2">
          <a
            v-for="item in NAV_LINKS"
            :key="item.href"
            :href="item.href"
            class="rounded-xl px-4 py-2.5 text-sm font-bold text-ink-2 hover:bg-primary-soft hover:text-primary"
            @click="mobileMenuOpen = false"
          >
            {{ item.label }}
          </a>
          <div class="mt-2 flex flex-col gap-2 border-t border-line pt-3">
            <RouterLink
              v-if="!auth.isAuthenticated"
              to="/login"
              class="w-full rounded-full border border-line py-2.5 text-center text-sm font-bold text-ink-2"
              @click="mobileMenuOpen = false"
            >
              Đăng nhập
            </RouterLink>
            <RouterLink
              :to="startPath()"
              class="w-full rounded-full bg-primary py-2.5 text-center text-sm font-extrabold text-on-primary"
              @click="mobileMenuOpen = false"
            >
              {{ auth.isAuthenticated ? 'Vào góc học tập' : 'Bắt đầu học miễn phí' }}
            </RouterLink>
          </div>
        </nav>
      </div>
    </header>

    <main>
      <!-- 2. HERO SECTION (E-learning Hero/index.tsx layout: Left Text & Big Search + Right Companion Preview) -->
      <section id="hero" class="relative overflow-hidden px-4 pt-10 pb-16 sm:px-6 sm:pt-14 sm:pb-20">
        <div class="mx-auto max-w-7xl">
          <div class="grid items-center gap-10 lg:grid-cols-12 lg:gap-12">
            <!-- Left Column (6 Cols): Header, Big Rounded Prompt Search, 3 Check Badges -->
            <div class="flex flex-col gap-6 lg:col-span-6">
              <!-- Top Verified Badge -->
              <div class="inline-flex w-fit items-center gap-2 rounded-full bg-success-soft px-3.5 py-1 text-xs font-bold text-success">
                <AppIcon name="verified" :size="16" />
                <span>Hệ thống hỗ trợ tự học đại học thông minh</span>
              </div>

              <!-- Main Heading -->
              <h1 class="text-3xl font-extrabold tracking-tight text-ink sm:text-4xl lg:text-5xl lg:leading-[1.18]">
                Chinh phục mọi học phần cùng Trợ lý AI EduSense
              </h1>

              <!-- Subtitle -->
              <p class="text-base leading-relaxed font-medium text-ink-2 sm:text-lg">
                Hỏi đáp giáo trình bám sát đề cương bằng RAG, tự động sinh bộ câu hỏi ôn tập thông minh và chấm điểm bài viết tự luận theo tiêu chí Rubric chuẩn xác.
              </p>

              <!-- Big Rounded Search / Question Input Pill -->
              <form class="relative mt-2" @submit.prevent="handleSearchSubmit">
                <div class="relative flex items-center rounded-full border border-line bg-card shadow-sm transition-all focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/20">
                  <div class="pointer-events-none absolute left-5 text-ink-3">
                    <AppIcon name="search" :size="20" />
                  </div>
                  <input
                    v-model="searchPrompt"
                    type="text"
                    placeholder="Hỏi thử: Chuẩn hóa dữ liệu 3NF có ý nghĩa gì trong CSDL?..."
                    class="w-full rounded-full py-4 pr-16 pl-12 text-sm font-medium text-ink placeholder:text-ink-3 focus:outline-none sm:text-base"
                  />
                  <button
                    type="submit"
                    class="absolute right-2 flex size-10 items-center justify-center rounded-full bg-primary text-white shadow-sm transition-transform hover:scale-105 active:scale-95"
                    aria-label="Gửi câu hỏi"
                  >
                    <AppIcon name="arrow_forward" :size="18" />
                  </button>
                </div>
              </form>

              <!-- 3 Feature Commitments Row (Check-circle style from reference) -->
              <div class="mt-2 flex flex-wrap items-center justify-between gap-4 border-t border-line pt-6">
                <div class="flex items-center gap-2">
                  <span class="flex size-7 items-center justify-center rounded-full bg-success-soft text-success">
                    <AppIcon name="check" :size="16" />
                  </span>
                  <span class="text-sm font-bold text-ink">Tự học linh hoạt 24/7</span>
                </div>
                <div class="flex items-center gap-2">
                  <span class="flex size-7 items-center justify-center rounded-full bg-primary-soft text-primary">
                    <AppIcon name="check" :size="16" />
                  </span>
                  <span class="text-sm font-bold text-ink">Bám sát đề cương môn</span>
                </div>
                <div class="flex items-center gap-2">
                  <span class="flex size-7 items-center justify-center rounded-full bg-warning-soft text-warning">
                    <AppIcon name="check" :size="16" />
                  </span>
                  <span class="text-sm font-bold text-ink">Đối chiếu giáo trình bám sát tài liệu</span>
                </div>
              </div>
            </div>

            <!-- Right Column (6 Cols): Interactive Study Buddy & Live RAG Card Preview -->
            <div class="lg:col-span-6">
              <div class="relative mx-auto max-w-lg rounded-3xl border border-line bg-card p-6 shadow-sm sm:p-7">
                <!-- Companion Top Status -->
                <div class="flex items-center justify-between border-b border-line pb-4">
                  <div class="flex items-center gap-3">
                    <div class="relative flex size-12 items-center justify-center rounded-full bg-primary text-white font-extrabold">
                      <AppIcon name="auto_awesome" :size="22" />
                    </div>
                    <div>
                      <span class="inline-flex items-center gap-1 rounded-md bg-primary-soft px-2 py-0.5 text-[10px] font-extrabold text-primary-strong">
                        TRỢ LÝ HỌC TẬP RAG
                      </span>
                      <h3 class="mt-0.5 text-sm font-extrabold text-ink">Slide_Chuong2_ToanVen.pdf</h3>
                    </div>
                  </div>
                  <span class="inline-flex items-center rounded-full bg-success-soft px-2.5 py-1 text-xs font-bold text-success">
                    ✓ 100% Grounded
                  </span>
                </div>

                <!-- Chat Dialog Demo -->
                <div class="mt-4 space-y-3 text-xs">
                  <div class="ml-auto max-w-[85%] rounded-2xl rounded-tr-xs bg-primary px-4 py-2.5 font-semibold text-white">
                    Sự khác biệt giữa Khóa chính (Primary Key) và Khóa ngoại (Foreign Key) là gì?
                  </div>

                  <div class="rounded-2xl border border-line bg-canvas p-4 text-ink-2">
                    <p class="font-extrabold text-primary">
                      <AppIcon name="verified" :size="14" class="mr-1 inline align-text-bottom text-primary" />
                      Trích xuất từ Slide Bài giảng (Trang 14):
                    </p>
                    <ul class="mt-2 list-disc space-y-1.5 pl-4 font-medium">
                      <li>
                        <strong class="font-bold text-ink">Khóa chính (Primary Key):</strong> Định danh duy nhất bản ghi trong bảng, bắt buộc <em>NOT NULL</em>.
                      </li>
                      <li>
                        <strong class="font-bold text-ink">Khóa ngoại (Foreign Key):</strong> Thiết lập mối quan hệ với bảng khác, có thể chấp nhận giá trị <em>NULL</em>.
                      </li>
                    </ul>
                    <div class="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-2 text-[10px] font-bold">
                      <span class="rounded bg-primary-soft px-2 py-0.5 text-primary-strong">
                        📄 Slide_Chuong2.pdf • tr.14
                      </span>
                      <span class="rounded bg-success-soft px-2 py-0.5 text-success">
                        Độ tương đồng: 0.94
                      </span>
                    </div>
                  </div>
                </div>

                <!-- Study Rhythm Bar Chart (from reference right panel) -->
                <div class="mt-4 rounded-2xl border border-line bg-canvas p-3.5">
                  <div class="flex items-center justify-between text-xs font-bold">
                    <span class="text-ink">Nhịp độ ôn tập trong tuần</span>
                    <span class="text-primary">5/5 ngày đạt mục tiêu</span>
                  </div>
                  <div class="mt-3 flex h-14 items-end gap-3 px-2" aria-hidden="true">
                    <div
                      v-for="(h, idx) in [40, 65, 80, 100, 75]"
                      :key="idx"
                      class="flex h-full flex-1 flex-col justify-end"
                    >
                      <div
                        class="w-full rounded-t-md bg-primary transition-all duration-300"
                        :style="{ height: `${h}%` }"
                      />
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- 3. TRUSTED TECH & STANDARDS (E-learning Companies/index.tsx style) -->
      <section id="companies" class="border-y border-line bg-card py-12">
        <div class="mx-auto max-w-7xl px-4 sm:px-6">
          <div class="text-center">
            <h2 class="text-xl font-extrabold tracking-tight text-ink sm:text-2xl">
              Nền tảng công nghệ và chuẩn mực học thuật tin cậy
            </h2>
            <p class="mt-2 text-sm font-medium text-ink-2">
              EduSense kết hợp trí tuệ nhân tạo thế hệ mới cùng hạ tầng dữ liệu quan hệ bảo mật cao.
            </p>
          </div>

          <div class="mt-8 grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <div
              v-for="tech in TRUSTED_TECH"
              :key="tech.name"
              class="flex flex-col items-center justify-center rounded-2xl border border-line bg-canvas p-4 text-center transition-transform hover:-translate-y-0.5"
            >
              <div class="flex size-10 items-center justify-center rounded-xl bg-primary-soft text-primary">
                <AppIcon :name="tech.icon" :size="20" />
              </div>
              <h3 class="mt-2.5 text-sm font-extrabold text-ink">{{ tech.name }}</h3>
              <span class="mt-1 inline-block rounded bg-primary-soft/50 px-1.5 py-0.5 text-[10px] font-bold text-primary-strong">
                {{ tech.badge }}
              </span>
              <p class="mt-1 line-clamp-2 text-[11px] font-medium text-ink-3">{{ tech.role }}</p>
            </div>
          </div>
        </div>
      </section>

      <!-- 4. FEATURE SPACES / COURSES (E-learning Courses/index.tsx style) -->
      <section id="courses" class="scroll-mt-16 px-4 py-16 sm:px-6">
        <div class="mx-auto max-w-7xl">
          <div class="flex flex-wrap items-end justify-between gap-4">
            <div>
              <span class="inline-block rounded-md bg-primary-soft px-3 py-1 text-xs font-bold text-primary-strong">
                KHÔNG GIAN TỰ HỌC CHUYÊN SÂU
              </span>
              <h2 class="mt-2 text-2xl font-extrabold tracking-tight text-ink sm:text-3xl">
                Mọi công cụ học tập bạn cần trong một nền tảng duy nhất
              </h2>
            </div>
            <RouterLink :to="startPath()" class="text-sm font-bold text-primary hover:underline">
              Khám phá toàn bộ tính năng →
            </RouterLink>
          </div>

          <div class="mt-8 grid gap-6 md:grid-cols-3">
            <article
              v-for="course in FEATURE_COURSES"
              :key="course.id"
              class="flex flex-col justify-between rounded-3xl border border-line bg-card p-5 shadow-sm transition-transform hover:-translate-y-1"
            >
              <div>
                <!-- Course Banner Card -->
                <div
                  class="relative mb-4 flex h-36 flex-col justify-between overflow-hidden rounded-2xl bg-gradient-to-br p-4 text-white"
                  :class="course.banner"
                >
                  <div class="flex items-center justify-between">
                    <span class="rounded-full bg-black/25 px-2.5 py-0.5 text-[10px] font-extrabold uppercase backdrop-blur-xs">
                      {{ course.format }}
                    </span>
                    <span class="flex size-7 items-center justify-center rounded-full bg-white/20 text-white backdrop-blur-xs">
                      <AppIcon name="bookmark" :size="16" />
                    </span>
                  </div>
                  <div class="flex items-end justify-between">
                    <span class="text-xs font-extrabold text-white/90">EduSense Vector Index</span>
                    <AppIcon name="description" :size="24" class="text-white/40" />
                  </div>
                </div>

                <span
                  class="inline-block rounded-md px-2.5 py-0.5 text-[10px] font-extrabold tracking-wider uppercase"
                  :class="course.tagTone"
                >
                  {{ course.tag }}
                </span>

                <h3 class="mt-2.5 text-base font-extrabold text-ink">
                  {{ course.title }}
                </h3>
                <p class="mt-1.5 text-xs leading-relaxed font-medium text-ink-2">
                  {{ course.description }}
                </p>
              </div>

              <div class="mt-5 border-t border-line pt-4">
                <!-- Progress Indicator -->
                <div class="mb-1.5 flex justify-between text-xs font-bold text-ink-2">
                  <span>Mức độ nắm vững</span>
                  <span class="text-primary">{{ course.progress }}%</span>
                </div>
                <div class="h-2 overflow-hidden rounded-full bg-muted">
                  <div class="h-full rounded-full bg-primary" :style="{ width: `${course.progress}%` }" />
                </div>

                <!-- Card Meta and Action Button -->
                <div class="mt-4 flex items-center justify-between">
                  <div class="min-w-0">
                    <p class="truncate text-xs font-extrabold text-ink">{{ course.instructor }}</p>
                    <p class="truncate text-[10px] font-medium text-ink-3">{{ course.meta }}</p>
                  </div>
                  <RouterLink
                    :to="actionPath(course.actionTo)"
                    class="rounded-full bg-primary-soft px-4 py-1.5 text-xs font-extrabold text-primary-strong transition-colors hover:bg-primary hover:text-white"
                  >
                    {{ course.actionText }}
                  </RouterLink>
                </div>
              </div>
            </article>
          </div>
        </div>
      </section>

      <!-- 5. AI MENTORS / 3 PILLARS (E-learning Mentor/index.tsx style) -->
      <section id="mentor" class="scroll-mt-16 bg-card py-16">
        <div class="mx-auto max-w-7xl px-4 sm:px-6">
          <div class="text-center">
            <span class="inline-block rounded-md bg-primary-soft px-3 py-1 text-xs font-bold text-primary-strong">
              ĐỒNG HÀNH CÙNG BẠN
            </span>
            <h2 class="mt-2 text-2xl font-extrabold tracking-tight text-ink sm:text-3xl">
              3 Trụ cột AI Trợ giảng đồng hành suốt học kỳ
            </h2>
            <p class="mx-auto mt-2 max-w-2xl text-sm font-medium text-ink-2">
              Không chỉ là một chatbot trả lời tự do, EduSense đóng vai trò như bộ ba trợ giảng chuyên môn luôn sẵn sàng hỗ trợ bạn 24/7.
            </p>
          </div>

          <div class="mt-10 grid gap-6 md:grid-cols-3">
            <div
              v-for="mentor in AI_MENTORS"
              :key="mentor.id"
              class="flex flex-col justify-between rounded-3xl border border-line bg-canvas p-6 text-center transition-transform hover:-translate-y-1"
            >
              <div>
                <div class="mx-auto flex size-16 items-center justify-center rounded-2xl bg-primary text-white shadow-sm">
                  <AppIcon :name="mentor.icon" :size="30" />
                </div>
                <span class="mt-4 inline-block rounded-full bg-primary-soft px-3 py-0.5 text-xs font-bold text-primary-strong">
                  {{ mentor.badge }}
                </span>
                <h3 class="mt-3 text-lg font-extrabold text-ink">{{ mentor.name }}</h3>
                <p class="mt-0.5 text-xs font-semibold text-ink-3">{{ mentor.role }}</p>
                <p class="mt-3 text-xs leading-relaxed font-medium text-ink-2">
                  {{ mentor.description }}
                </p>
              </div>

              <div class="mt-6 border-t border-line pt-4">
                <div class="flex flex-wrap justify-center gap-1.5">
                  <span
                    v-for="skill in mentor.skills"
                    :key="skill"
                    class="rounded-md border border-line bg-card px-2 py-0.5 text-[10px] font-bold text-ink-2"
                  >
                    ✓ {{ skill }}
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- 6. TESTIMONIALS (E-learning Testimonials/index.tsx style with overlap avatar cards) -->
      <section id="testimonials" class="scroll-mt-16 px-4 py-16 sm:px-6">
        <div class="mx-auto max-w-7xl">
          <div class="text-center">
            <span class="inline-block rounded-md bg-primary-soft px-3 py-1 text-xs font-bold text-primary-strong">
              ĐÁNH GIÁ THỰC TẾ
            </span>
            <h2 class="mt-2 text-2xl font-extrabold tracking-tight text-ink sm:text-3xl">
              Sinh viên nói gì sau khi sử dụng EduSense?
            </h2>
            <p class="mx-auto mt-2 max-w-xl text-sm font-medium text-ink-2">
              Chia sẻ chân thực từ các sinh viên đã chủ động nắm bắt kiến thức và cải thiện kết quả thi học kỳ.
            </p>
          </div>

          <div class="mt-12 grid gap-8 md:grid-cols-3">
            <div
              v-for="item in TESTIMONIALS"
              :key="item.id"
              class="relative rounded-3xl border border-line bg-card p-6 pt-10 shadow-sm"
            >
              <!-- Overlapping Avatar Pill -->
              <div
                class="absolute -top-6 left-6 flex size-12 items-center justify-center rounded-2xl text-base font-extrabold shadow-sm"
                :class="item.avatarTone"
              >
                {{ item.avatarChar }}
              </div>

              <!-- Star Ratings -->
              <div class="flex items-center gap-1 text-amber-500">
                <AppIcon v-for="s in item.rating" :key="s" name="star" :size="16" />
              </div>

              <p class="mt-3 text-xs leading-relaxed font-medium text-ink-2">
                "{{ item.comment }}"
              </p>

              <div class="mt-5 border-t border-line pt-3">
                <h3 class="text-sm font-extrabold text-ink">{{ item.name }}</h3>
                <div class="flex items-center gap-2">
                  <p class="text-xs font-medium text-ink-3">{{ item.role }}</p>
                  <span class="rounded-full bg-muted px-2 py-0.5 text-[10px] font-bold tracking-wider text-ink-3 uppercase">
                    Ví dụ minh họa
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- 7. NEWSLETTER / FAST REGISTRATION BANNER (E-learning Newsletter/index.tsx style) -->
      <section class="px-4 pb-16 sm:px-6">
        <div class="mx-auto max-w-7xl">
          <div class="relative overflow-hidden rounded-[28px] bg-gradient-to-r from-[#6B43F6] via-[#5B34E6] to-[#4A20CA] p-8 text-center text-white sm:p-12">
            <div class="relative z-10 mx-auto max-w-2xl">
              <span class="inline-block rounded-full bg-white/20 px-3.5 py-1 text-xs font-extrabold tracking-wider uppercase">
                SẴN SÀNG CHO HỌC KỲ MỚI
              </span>
              <h2 class="mt-3 text-2xl font-extrabold sm:text-4xl">
                Bắt đầu học kỳ mới với kết quả vượt trội
              </h2>
              <p class="mt-2 text-sm font-medium text-white/90 sm:text-base">
                Nhập email để tạo tài khoản sinh viên miễn phí và nhận ngay hạn mức hỏi đáp AI không giới hạn trong tuần đầu tiên.
              </p>

              <!-- Centered Input Pill -->
              <form class="mt-6 flex flex-col items-center justify-center" @submit.prevent="handleNewsletterSubmit">
                <div class="relative w-full max-w-md">
                  <input
                    v-model="emailInput"
                    type="email"
                    placeholder="Nhập email sinh viên của bạn..."
                    class="w-full rounded-full border border-white/20 bg-white py-3.5 pr-32 pl-6 text-sm font-medium text-ink placeholder:text-ink-3 focus:outline-none"
                  />
                  <button
                    type="submit"
                    class="absolute top-1/2 right-1.5 -translate-y-1/2 rounded-full bg-[#181523] px-5 py-2.5 text-xs font-extrabold text-white transition-colors hover:bg-black"
                  >
                    Bắt đầu ngay
                  </button>
                </div>
                <div class="mt-3 flex flex-wrap justify-center gap-4 text-xs font-medium text-white/80">
                  <span>✓ Miễn phí 100%</span>
                  <span>✓ Không cần thẻ tín dụng</span>
                  <span>✓ Hỗ trợ trích dẫn RAG</span>
                </div>
              </form>
            </div>
          </div>
        </div>
      </section>

      <!-- 8. FAQ ACCORDION -->
      <section id="faq" class="scroll-mt-16 bg-card py-16">
        <div class="mx-auto max-w-3xl px-4 sm:px-6">
          <div class="text-center">
            <span class="inline-block rounded-md bg-primary-soft px-3 py-1 text-xs font-bold text-primary-strong">
              HỎI ĐÁP
            </span>
            <h2 class="mt-2 text-2xl font-extrabold tracking-tight text-ink sm:text-3xl">
              Giải đáp thắc mắc thường gặp
            </h2>
          </div>

          <div class="mt-8 space-y-3">
            <div
              v-for="(faq, index) in FAQS"
              :key="faq.question"
              class="overflow-hidden rounded-2xl border border-line bg-canvas"
            >
              <h3>
                <button
                  type="button"
                  class="flex w-full cursor-pointer items-center justify-between gap-4 p-5 text-left text-sm font-extrabold text-ink transition-colors hover:bg-muted/50"
                  :aria-expanded="openFaq === index"
                  @click="openFaq = openFaq === index ? null : index"
                >
                  <span>{{ faq.question }}</span>
                  <span class="flex size-7 shrink-0 items-center justify-center rounded-full bg-primary-soft text-primary">
                    <AppIcon :name="openFaq === index ? 'expand_less' : 'expand_more'" :size="18" />
                  </span>
                </button>
              </h3>
              <p
                v-if="openFaq === index"
                class="border-t border-line bg-card px-5 py-4 text-xs leading-relaxed font-medium text-ink-2"
              >
                {{ faq.answer }}
              </p>
            </div>
          </div>
        </div>
      </section>
    </main>

    <!-- 9. FOOTER (E-learning Layout/Footer style) -->
    <footer class="border-t border-line bg-card py-12">
      <div class="mx-auto max-w-7xl px-4 sm:px-6">
        <div class="grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-4">
          <!-- Col 1: Brand & Bio -->
          <div>
            <AppLogo to="/" />
            <p class="mt-3 text-xs leading-relaxed font-medium text-ink-2">
              Hệ thống hỗ trợ tự học đại học thông minh, tích hợp trợ lý AI đối chiếu giáo trình chuẩn xác và quản lý lộ trình học tập cá nhân.
            </p>
            <div class="mt-4 flex items-center gap-2">
              <span class="rounded-md bg-primary-soft px-2.5 py-1 text-[11px] font-bold text-primary-strong">
                Capstone 1 Project • 2026
              </span>
            </div>
          </div>

          <!-- Col 2: Navigation Links -->
          <div>
            <h3 class="text-sm font-extrabold text-ink">Điều hướng</h3>
            <ul class="mt-3 space-y-2 text-xs font-semibold text-ink-2">
              <li><a href="#hero" class="hover:text-primary">Trang chủ</a></li>
              <li><a href="#companies" class="hover:text-primary">Công nghệ lõi</a></li>
              <li><a href="#courses" class="hover:text-primary">Không gian học tập</a></li>
              <li><a href="#mentor" class="hover:text-primary">Cố vấn AI</a></li>
              <li><a href="#testimonials" class="hover:text-primary">Đánh giá sinh viên</a></li>
              <li><a href="#faq" class="hover:text-primary">Câu hỏi thường gặp</a></li>
            </ul>
          </div>

          <!-- Col 3: Công nghệ -->
          <div>
            <h3 class="text-sm font-extrabold text-ink">Công nghệ nền tảng</h3>
            <ul class="mt-3 space-y-2 text-xs font-semibold text-ink-2">
              <li><span class="text-ink-3">•</span> Google Gemini 1.5 & Embedding</li>
              <li><span class="text-ink-3">•</span> PostgreSQL 16 & pgvector</li>
              <li><span class="text-ink-3">•</span> FastAPI & Python Async</li>
              <li><span class="text-ink-3">•</span> Vue 3 & Tailwind CSS</li>
              <li><span class="text-ink-3">•</span> MinIO Object Storage Silo</li>
              <li><span class="text-ink-3">•</span> Celery Task Worker & Redis</li>
            </ul>
          </div>

          <!-- Col 4: Liên hệ & Nhà trường -->
          <div>
            <h3 class="text-sm font-extrabold text-ink">Đơn vị & Liên hệ</h3>
            <div class="mt-3 space-y-2 text-xs font-medium text-ink-2">
              <p class="font-bold text-ink">Trường Đại học Duy Tân (DTU)</p>
              <p>Khoa Công nghệ Thông tin</p>
              <p>254 Nguyễn Văn Linh, Đà Nẵng</p>
              <p class="text-primary font-bold">edusense.support@duytan.edu.vn</p>
            </div>
          </div>
        </div>

        <div class="mt-10 flex flex-wrap items-center justify-between gap-4 border-t border-line pt-6 text-xs font-medium text-ink-3">
          <p>© 2026 EduSense. Dự án Đồ án Chuyên ngành Capstone 1.</p>
          <div class="flex gap-4">
            <a href="#faq" class="hover:text-primary">Điều khoản</a>
            <a href="#faq" class="hover:text-primary">Bảo mật học liệu</a>
            <a href="#hero" class="hover:text-primary">Lên đầu trang ↑</a>
          </div>
        </div>
      </div>
    </footer>
  </div>
</template>
