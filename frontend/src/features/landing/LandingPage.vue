<script setup lang="ts">
import { computed, ref } from 'vue';
import { RouterLink, useRouter } from 'vue-router';
import {
  ArrowRight,
  BookOpen,
  Bot,
  CheckCircle2,
  ChevronRight,
  Clock,
  Compass,
  FileText,
  HelpCircle,
  Menu,
  Sparkles,
  Target,
  X,
  Zap,
} from 'lucide-vue-next';
import { useAuthStore } from '../../stores/auth';
import AIMarkdown from '../../components/ui/AIMarkdown.vue';
import MockBanner from '../../components/MockBanner.vue';
import {
  PERSONA_SHOWCASES,
  type LearnerPersonaId,
  getPersonaShowcase,
} from './landingData';

import hero3dImg from '../../assets/images/edusense_hero_3d_1794239729002.jpg';
import rag3dImg from '../../assets/images/edusense_rag_3d_1794239728951.jpg';
import mastery3dImg from '../../assets/images/edusense_mastery_3d_1794239730742.jpg';
import quiz3dImg from '../../assets/images/edusense_quiz_3d_1794239769192.jpg';

const URGENCY_CLOCK_META = {
  safe: {
    colorClass: 'text-success',
    label: 'An toàn: Có thể làm bất kỳ lúc nào',
  },
  warning: {
    colorClass: 'text-warning',
    label: 'Chú ý: Cần làm ngay để kịp tiến độ',
  },
  danger: {
    colorClass: 'text-error',
    label: 'Nguy hiểm: Làm gấp, sắp/đã trễ tiến độ',
  },
} as const;

const RAG_DEMO_PROMPTS = [
  {
    id: 'avl',
    label: 'Cây cân bằng AVL',
    question: 'Tại sao thao tác tìm kiếm trên cây AVL luôn đảm bảo độ phức tạp O(log n)?',
    source: 'Giao_Trinh_Cau_Truc_Du_Lieu_AVL.pdf · Trang 14–18',
    answer:
      'Tại mọi nút trên cây AVL, hệ số cân bằng (độ lệch chiều cao giữa cây con trái và phải) luôn thuộc tập {-1, 0, 1} nhờ 4 phép quay đơn và kép. Do đó chiều cao h của cây n nút luôn bị chặn trên bởi 1.44 log2(n + 2), ngăn hiện tượng suy biến thành danh sách liên kết O(n).',
    conceptTag: '|h(T_Left) - h(T_Right)| ≤ 1',
  },
  {
    id: 'btree',
    label: 'Tối ưu B-Tree SQL',
    question: 'Khi nào Composite Index (A, B) trong cơ sở dữ liệu không phát huy tác dụng?',
    source: 'Tai_Lieu_Toi_Uu_Truy_Van_SQL.pdf · Trang 22–25',
    answer:
      'Theo nguyên lý Leftmost Prefix trong tài liệu mục 3.2, nếu mệnh đề WHERE chỉ lọc theo cột B mà bỏ qua cột dẫn đầu A, bộ tối ưu truy vấn không thể duyệt trực tiếp nhánh B-Tree mà phải chuyển sang Full Index Scan hoặc Full Table Scan.',
    conceptTag: 'Quy tắc Leftmost Prefix (A → B)',
  },
] as const;

const STUDY_PLAN_TASKS = [
  {
    title: 'Chặng 1: Ôn tập lý thuyết phép quay cây AVL',
    meta: '45 phút · Đã đồng bộ từ tài liệu chương 2',
  },
  {
    title: 'Chặng 2: Tối ưu hóa truy vấn B-Tree Index',
    meta: '60 phút · Kèm 10 câu hỏi tự kiểm tra',
  },
  {
    title: 'Chặng 3: Luyện đề tổng hợp trước kỳ thi',
    meta: '30 phút · Mục tiêu hoàn thành tuần này',
  },
];

const QUIZ_OPTIONS = ['A. O(n)', 'B. O(log n)', 'C. O(n log n)', 'D. O(1)'];

const authStore = useAuthStore();
const router = useRouter();

const mobileMenuOpen = ref(false);
const selectedPersona = ref<LearnerPersonaId>('it_student');
const selectedPromptId = ref<string>('avl');
const selectedQuizOption = ref<number>(1);
const completedTasks = ref<Record<number, boolean>>({
  0: true,
  1: true,
  2: false,
});

const activePersona = computed(() => getPersonaShowcase(selectedPersona.value));
const activeClockMeta = computed(() => URGENCY_CLOCK_META[activePersona.value.urgencyLevel]);
const activePrompt = computed(
  () => RAG_DEMO_PROMPTS.find((item) => item.id === selectedPromptId.value) || RAG_DEMO_PROMPTS[0],
);
const completedCount = computed(() => Object.values(completedTasks.value).filter(Boolean).length);
const currentYear = new Date().getFullYear();

const handlePrimaryAction = () => {
  void router.push(authStore.isAuthenticated ? '/dashboard' : '/register');
};

const handleSecondaryAuthAction = () => {
  void router.push(authStore.isAuthenticated ? '/dashboard' : '/login');
};

const scrollToSection = (sectionId: string) => {
  mobileMenuOpen.value = false;
  const el = document.getElementById(sectionId);
  if (el) {
    el.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
};

const toggleTask = (idx: number) => {
  completedTasks.value = {
    ...completedTasks.value,
    [idx]: !completedTasks.value[idx],
  };
};
</script>

<template>
  <div class="min-h-screen bg-background text-text-primary font-sans selection:bg-selection selection:text-on-selection">
    <!-- Unified Sticky Top Stack -->
    <div class="sticky top-0 z-40">
      <MockBanner />

      <header class="bg-surface/95 backdrop-blur-md border-b border-border shadow-[var(--elevation-card)]">
        <div class="max-w-[var(--page-max-width)] mx-auto px-4 sm:px-7 lg:px-[4.5rem] h-16 flex items-center justify-between gap-4">
          <RouterLink
            to="/"
            class="flex items-center gap-3 shrink-0 group focus:outline-none"
            aria-label="EduSense STUDY BUDDY"
          >
            <div class="w-9 h-9 bg-[image:var(--gradient-brand)] rounded-xl flex items-center justify-center shadow-xs group-hover:scale-105 motion-reduce:group-hover:scale-100 transition-transform">
              <svg class="w-5 h-5 text-on-primary" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <path d="M12 2L15.09 8.26L22 9.27L17 14.14L18.18 21.02L12 17.77L5.82 21.02L7 14.14L2 9.27L8.91 8.26L12 2Z" />
              </svg>
            </div>
            <div class="flex flex-col">
              <span class="text-lg font-extrabold tracking-tight text-text-primary leading-none">
                EduSense
              </span>
              <span class="text-[10px] font-mono font-bold tracking-widest text-primary-text uppercase mt-0.5">
                STUDY BUDDY
              </span>
            </div>
          </RouterLink>

          <nav
            class="hidden md:flex items-center gap-7 text-sm font-semibold text-text-secondary"
            aria-label="Điều hướng trang giới thiệu"
          >
            <button
              type="button"
              class="hover:text-primary-text transition-colors cursor-pointer"
              @click="scrollToSection('hero-bento')"
            >
              Khởi đầu
            </button>
            <button
              type="button"
              class="hover:text-primary-text transition-colors cursor-pointer"
              @click="scrollToSection('story-bento')"
            >
              Tri thức AI &amp; RAG
            </button>
            <button
              type="button"
              class="hover:text-primary-text transition-colors cursor-pointer"
              @click="scrollToSection('product-bento')"
            >
              Luyện tập &amp; Lộ trình
            </button>
            <button
              type="button"
              class="hover:text-primary-text transition-colors cursor-pointer"
              @click="scrollToSection('conversion-bento')"
            >
              Gói dịch vụ
            </button>
          </nav>

          <div class="hidden md:flex items-center gap-3">
            <button
              v-if="authStore.isAuthenticated"
              type="button"
              class="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-primary hover:bg-primary-hover text-on-primary text-sm font-bold shadow-xs transition-all cursor-pointer"
              @click="router.push('/dashboard')"
            >
              <span>Vào Bảng điều khiển</span>
              <ArrowRight class="w-4 h-4" />
            </button>
            <template v-else>
              <RouterLink
                to="/login"
                class="px-3.5 py-2 rounded-xl text-sm font-bold text-text-primary hover:text-primary-text hover:bg-primary-container/60 transition-colors"
              >
                Đăng nhập
              </RouterLink>
              <button
                type="button"
                class="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-primary hover:bg-primary-hover text-on-primary text-sm font-bold shadow-xs transition-all cursor-pointer"
                @click="handlePrimaryAction"
              >
                <span>Bắt đầu học miễn phí</span>
                <ArrowRight class="w-4 h-4" />
              </button>
            </template>
          </div>

          <button
            type="button"
            class="md:hidden p-2 rounded-xl text-text-secondary hover:text-text-primary hover:bg-surface-container transition-colors"
            :aria-label="mobileMenuOpen ? 'Đóng menu' : 'Mở menu'"
            @click="mobileMenuOpen = !mobileMenuOpen"
          >
            <X v-if="mobileMenuOpen" class="w-6 h-6" />
            <Menu v-else class="w-6 h-6" />
          </button>
        </div>

        <div v-if="mobileMenuOpen" class="md:hidden border-t border-border bg-surface px-4 pt-3 pb-5 space-y-3">
          <div class="flex flex-col space-y-1">
            <button
              type="button"
              class="text-left px-3 py-2 rounded-lg text-sm font-semibold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container"
              @click="scrollToSection('hero-bento')"
            >
              Khởi đầu
            </button>
            <button
              type="button"
              class="text-left px-3 py-2 rounded-lg text-sm font-semibold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container"
              @click="scrollToSection('story-bento')"
            >
              Tri thức AI &amp; RAG
            </button>
            <button
              type="button"
              class="text-left px-3 py-2 rounded-lg text-sm font-semibold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container"
              @click="scrollToSection('product-bento')"
            >
              Luyện tập &amp; Lộ trình
            </button>
            <button
              type="button"
              class="text-left px-3 py-2 rounded-lg text-sm font-semibold text-text-primary hover:bg-primary-container/60 hover:text-on-primary-container"
              @click="scrollToSection('conversion-bento')"
            >
              Gói dịch vụ
            </button>
          </div>
          <div class="pt-2 border-t border-border flex flex-col gap-2">
            <button
              v-if="authStore.isAuthenticated"
              type="button"
              class="w-full py-2.5 px-4 rounded-xl bg-primary hover:bg-primary-hover text-on-primary text-sm font-bold text-center"
              @click="router.push('/dashboard')"
            >
              Vào Bảng điều khiển
            </button>
            <template v-else>
              <RouterLink
                to="/login"
                class="w-full py-2.5 px-4 rounded-xl border border-border text-text-primary hover:bg-surface-container-low text-sm font-bold text-center"
                @click="mobileMenuOpen = false"
              >
                Đăng nhập
              </RouterLink>
              <button
                type="button"
                class="w-full py-2.5 px-4 rounded-xl bg-primary hover:bg-primary-hover text-on-primary text-sm font-bold text-center"
                @click="() => { mobileMenuOpen = false; handlePrimaryAction(); }"
              >
                Bắt đầu học miễn phí
              </button>
            </template>
          </div>
        </div>
      </header>
    </div>

    <!-- Main Bento + 3D + Editorial Canvas -->
    <main class="max-w-[var(--page-max-width)] mx-auto px-4 sm:px-7 lg:px-[4.5rem] py-6 sm:py-10 space-y-12 sm:space-y-16">
      <!-- HERO BENTO STAGE -->
      <section id="hero-bento" class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        <div class="lg:col-span-7 rounded-3xl bg-gradient-to-br from-purple-700 via-primary to-purple-900 border border-primary-border/30 text-on-primary p-6 sm:p-9 lg:p-10 shadow-md flex flex-col justify-between relative overflow-hidden">
          <div class="relative z-10 space-y-4">
            <div class="inline-flex items-center gap-2 px-3 py-1 rounded-lg bg-on-primary/15 border border-on-primary/20 text-xs font-mono uppercase tracking-widest text-purple-100">
              <Sparkles class="w-3.5 h-3.5 text-purple-100" />
              <span>EDUSENSE · AI-POWERED LEARNING SUPPORT SYSTEM</span>
            </div>

            <h1 class="text-3xl sm:text-4xl lg:text-[42px] font-extrabold tracking-tight leading-[1.16] text-on-primary">
              Đánh thức kho tài liệu tĩnh thành
              <span class="text-purple-100 bg-on-primary/15 px-2.5 py-0.5 rounded-xl box-decoration-clone">
                vũ trụ tri thức sống động.
              </span>
            </h1>

            <p class="text-sm sm:text-base text-purple-100/95 leading-relaxed max-w-2xl">
              Không còn những tệp PDF nằm im trong thư mục. EduSense kết nối giáo trình cá nhân,
              trợ lý hỏi đáp ngữ cảnh RAG AI, ngân hàng đề tự sinh và đồng hồ tiến độ thông minh
              trong một không gian tự học trực tuyến đầy cảm hứng.
            </p>

            <div class="pt-1 flex flex-wrap items-center gap-3">
              <button
                type="button"
                class="hero-cta inline-flex items-center gap-2.5 px-6 py-3 rounded-2xl bg-on-primary text-purple-700 hover:bg-purple-100 text-sm font-extrabold shadow-xs transition-all cursor-pointer"
                @click="handlePrimaryAction"
              >
                <span>
                  {{ authStore.isAuthenticated ? 'Mở Không gian Học tập' : 'Bắt đầu học miễn phí' }}
                </span>
                <ArrowRight class="w-4 h-4" />
              </button>

              <button
                type="button"
                class="inline-flex items-center gap-2 px-5 py-3 rounded-2xl bg-on-primary/15 hover:bg-on-primary/25 border border-on-primary/25 text-on-primary text-sm font-bold transition-all cursor-pointer"
                @click="scrollToSection('story-bento')"
              >
                <span>Khám phá câu chuyện sản phẩm</span>
              </button>
            </div>
          </div>

          <div class="relative z-10 my-6 rounded-2xl overflow-hidden border border-on-primary/20 bg-purple-925/70 shadow-inner group">
            <img
              :src="hero3dImg"
              alt="Minh họa 3D không gian tri thức thông minh EduSense"
              class="w-full h-56 sm:h-64 object-cover object-center group-hover:scale-[1.02] motion-reduce:group-hover:scale-100 transition-transform duration-500"
            />
            <div class="absolute inset-0 bg-gradient-to-t from-purple-950/85 via-transparent to-purple-950/30 pointer-events-none" />

            <div class="absolute top-3 left-3 sm:top-4 sm:left-4 bg-surface/95 backdrop-blur-md text-text-primary rounded-xl px-3 py-2 shadow-sm border border-primary-border flex items-center gap-2.5">
              <span class="w-2.5 h-2.5 rounded-full bg-success animate-pulse" />
              <div>
                <p class="text-[10px] font-mono uppercase tracking-wider text-primary-text font-bold">
                  AI KNOWLEDGE GRAPH
                </p>
                <p class="text-xs font-extrabold text-text-primary">
                  {{ activePersona.documentName }}
                </p>
              </div>
            </div>

            <div class="hidden sm:flex absolute bottom-3 right-3 sm:bottom-4 sm:right-4 bg-purple-700/95 backdrop-blur-xs text-on-primary rounded-xl px-3.5 py-2 border border-on-primary/25 items-center gap-2 shadow-sm">
              <Bot class="w-4 h-4 text-purple-100" />
              <span class="text-xs font-semibold text-purple-100">
                {{ activePersona.documentChunks }}
              </span>
            </div>
          </div>

          <div class="relative z-10 pt-3 border-t border-on-primary/15">
            <div class="flex items-center justify-between gap-2 mb-2.5">
              <div class="flex items-center gap-2">
                <span class="text-xs font-semibold text-purple-100">
                  Chọn chân dung người học:
                </span>
                <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-purple-900/75 text-purple-100 border border-on-primary/20">
                  Ví dụ minh họa
                </span>
              </div>
              <span class="text-[11px] font-mono text-purple-100/85 uppercase tracking-wider">
                Interactive Mockup
              </span>
            </div>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-2" role="tablist" aria-label="Chọn nhóm người học">
              <button
                v-for="persona in PERSONA_SHOWCASES"
                :key="persona.id"
                type="button"
                role="tab"
                :aria-selected="persona.id === selectedPersona"
                :class="`px-3 py-2.5 rounded-xl text-left transition-all cursor-pointer border ${
                  persona.id === selectedPersona
                    ? 'hero-cta bg-on-primary text-purple-700 border-on-primary font-extrabold shadow-xs'
                    : 'bg-purple-900/55 text-purple-100 border-on-primary/20 hover:bg-purple-900/80 font-semibold'
                }`"
                @click="selectedPersona = persona.id"
              >
                <div class="flex items-center justify-between gap-1">
                  <span class="block text-xs whitespace-nowrap">{{ persona.label }}</span>
                  <span class="text-[9px] opacity-80 font-normal">Ví dụ minh họa</span>
                </div>
              </button>
            </div>
          </div>
        </div>

        <div class="lg:col-span-5 flex flex-col gap-5 justify-between">
          <div class="rounded-3xl bg-surface border border-border p-6 shadow-[var(--elevation-card)] flex flex-col justify-between gap-4">
            <div class="flex items-start justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <BookOpen class="w-6 h-6 text-primary-text shrink-0" />
                <div>
                  <p class="text-[11px] font-mono uppercase tracking-wider text-text-muted">
                    DASHBOARD TIẾN ĐỘ TRỰC TUYẾN
                  </p>
                  <h2 class="text-base font-extrabold text-text-primary leading-snug">
                    {{ activePersona.courseCode }} · {{ activePersona.courseName }}
                  </h2>
                </div>
              </div>
              <span class="px-2.5 py-1 rounded-lg bg-primary-container border border-primary-border text-xs font-mono font-extrabold text-on-primary-container">
                {{ activePersona.progressPercent }}%
              </span>
            </div>

            <div class="space-y-2">
              <div class="w-full h-2.5 bg-surface-container rounded-full overflow-hidden">
                <div
                  class="h-full bg-[image:var(--gradient-glow)] rounded-full transition-all duration-300"
                  :style="{ width: `${activePersona.progressPercent}%` }"
                />
              </div>
              <div class="flex items-center justify-between text-[11px] font-medium text-text-secondary">
                <span>{{ activePersona.label }}</span>
                <span class="text-primary-text font-semibold">Đúng lộ trình tuần này</span>
              </div>
            </div>

            <div class="rounded-2xl bg-surface-container-low border border-border p-3.5 space-y-2">
              <div class="flex items-center justify-between">
                <span class="text-[11px] font-bold uppercase tracking-wider text-text-secondary">
                  Việc cần ưu tiên &amp; Hạn nộp
                </span>
                <span class="text-[11px] font-mono text-primary-text font-semibold">
                  Tín hiệu đồng hồ 3 màu
                </span>
              </div>
              <div class="rounded-xl bg-surface-elevated border border-border px-3 py-2.5 flex items-center gap-3 shadow-2xs">
                <Clock
                  :class="`w-5 h-5 shrink-0 ${activeClockMeta.colorClass}`"
                  :aria-label="activeClockMeta.label"
                />
                <div class="min-w-0 flex-1">
                  <p class="text-xs font-bold text-text-primary truncate">
                    {{ activePersona.upcomingTask }}
                  </p>
                  <p class="text-[11px] font-mono text-text-secondary mt-0.5">
                    {{ activePersona.upcomingDate }} · {{ activeClockMeta.label }}
                  </p>
                </div>
              </div>
            </div>
          </div>

          <div class="rounded-3xl bg-primary-container border border-primary-border p-6 shadow-[var(--elevation-card)] flex flex-col justify-between gap-4 flex-1 relative overflow-hidden">
            <div class="grid grid-cols-1 sm:grid-cols-12 gap-4 items-center">
              <div class="sm:col-span-7 space-y-2">
                <div class="inline-flex items-center gap-1.5 text-[11px] font-mono font-bold uppercase tracking-wider text-primary-text dark:text-on-primary-container">
                  <FileText class="w-4 h-4 text-primary-text dark:text-on-primary-container" />
                  <span>LĂNG KÍNH TỔNG HỢP AI</span>
                </div>
                <h2 class="text-base font-extrabold text-text-primary leading-snug">
                  Tải tài liệu lên, nhận ngay bản đồ khái niệm
                </h2>
                <p class="text-xs text-text-secondary dark:text-on-primary-container/90 leading-relaxed">
                  AI tự động bóc tách chương mục, công thức và thuật ngữ cốt lõi từ giáo trình của bạn.
                </p>
                <div class="flex flex-wrap gap-1.5 pt-1">
                  <span class="px-2.5 py-1 rounded-lg bg-surface dark:bg-surface-elevated border border-primary-border text-[11px] font-mono font-bold text-primary-text dark:text-on-primary-container">
                    Đề cương chương mục
                  </span>
                  <span class="px-2.5 py-1 rounded-lg bg-surface dark:bg-surface-elevated border border-primary-border text-[11px] font-mono font-bold text-primary-text dark:text-on-primary-container">
                    Thuật ngữ cốt lõi
                  </span>
                </div>
              </div>

              <div class="sm:col-span-5">
                <div class="rounded-2xl overflow-hidden border border-primary-border bg-surface shadow-2xs">
                  <img
                    :src="rag3dImg"
                    alt="Minh họa 3D lăng kính AI phân tích tài liệu"
                    class="w-full h-36 object-cover"
                  />
                </div>
              </div>
            </div>

            <div class="rounded-2xl bg-surface dark:bg-surface-elevated border border-primary-border p-4 space-y-1.5 shadow-2xs">
              <div class="flex items-center justify-between gap-2">
                <span class="text-[11px] font-mono font-bold text-primary-text dark:text-on-primary-container">
                  KHÁI NIỆM TRÍCH XUẤT TỰ ĐỘNG
                </span>
                <span class="text-[11px] font-mono text-success font-semibold">
                  ✓ Bám sát trang giáo trình
                </span>
              </div>
              <p class="text-xs font-extrabold text-text-primary">
                {{ activePersona.summaryConceptTerm }}
              </p>
              <p class="text-xs text-text-secondary leading-relaxed">
                {{ activePersona.summaryConceptDef }}
              </p>
            </div>
          </div>
        </div>
      </section>

      <!-- CHAPTER 01: STORYTELLING + RAG STUDIO -->
      <section id="story-bento" class="space-y-6">
        <div class="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div class="space-y-1.5 max-w-2xl">
            <div class="inline-flex items-center gap-2 text-xs font-mono font-bold uppercase tracking-widest text-primary-text">
              <span>CHƯƠNG 01 // HÀNH TRÌNH CHUYỂN HÓA TRI THỨC</span>
            </div>
            <h2 class="text-2xl sm:text-3xl font-extrabold text-text-primary tracking-tight">
              Từ mê cung tài liệu rời rạc đến dòng chảy tự học có hệ thống
            </h2>
          </div>
          <p class="text-sm text-text-secondary max-w-md">
            Mỗi tài liệu tải lên EduSense không chỉ được lưu trữ, mà được AI đọc hiểu, phân đoạn
            ngữ nghĩa và biến thành trợ lý gia sư riêng cho từng môn học.
          </p>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
          <div class="lg:col-span-4 rounded-3xl bg-primary-container border border-primary-border p-6 sm:p-7 shadow-[var(--elevation-card)] flex flex-col justify-between gap-5">
            <div class="space-y-2">
              <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-surface dark:bg-surface-elevated border border-primary-border text-primary-text dark:text-on-primary-container text-[11px] font-mono font-bold uppercase tracking-wider">
                <Compass class="w-3.5 h-3.5 text-primary-text dark:text-on-primary-container" />
                <span>Cấu trúc hóa tự động</span>
              </span>
              <h3 class="text-xl font-extrabold text-text-primary leading-snug">
                Kết nối tài liệu thô thành cây tri thức mạch lạc
              </h3>
              <p class="text-xs sm:text-sm text-text-secondary dark:text-on-primary-container/90 leading-relaxed">
                Thay vì phải tự dò tìm từng trang slide trước kỳ thi, EduSense tự động xây dựng đề
                cương chương mục và bảng thuật ngữ đối chiếu.
              </p>
            </div>

            <div class="rounded-2xl bg-surface dark:bg-surface-elevated border border-primary-border p-4 shadow-2xs space-y-3">
              <svg
                viewBox="0 0 320 120"
                class="w-full h-28"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
                role="img"
                aria-label="Sơ đồ minh họa AI kết nối tài liệu rời rạc thành cây tri thức"
              >
                <rect x="12" y="18" width="58" height="26" rx="6" fill="var(--surface-container)" stroke="var(--outline)" stroke-width="1.5" />
                <text x="22" y="35" fill="var(--text-primary)" font-size="9" font-weight="700">PDF / Slide</text>

                <rect x="12" y="50" width="58" height="26" rx="6" fill="var(--surface-container)" stroke="var(--outline)" stroke-width="1.5" />
                <text x="20" y="67" fill="var(--text-primary)" font-size="9" font-weight="700">Giáo trình</text>

                <rect x="12" y="82" width="58" height="26" rx="6" fill="var(--surface-container)" stroke="var(--outline)" stroke-width="1.5" />
                <text x="22" y="99" fill="var(--text-primary)" font-size="9" font-weight="700">Ghi chú</text>

                <path d="M70 31 C 98 31, 102 60, 126 60" stroke="var(--primary-text)" stroke-width="2" stroke-dasharray="3 3" />
                <path d="M70 63 L 126 60" stroke="var(--primary-text)" stroke-width="2" />
                <path d="M70 95 C 98 95, 102 60, 126 60" stroke="var(--primary-text)" stroke-width="2" stroke-dasharray="3 3" />

                <rect x="126" y="34" width="54" height="52" rx="14" fill="var(--primary)" />
                <polygon points="153,44 166,68 140,68" fill="var(--on-primary)" />
                <circle cx="153" cy="60" r="4" fill="var(--primary-strong)" />

                <path d="M180 50 C 202 50, 204 28, 224 28" stroke="var(--primary-text)" stroke-width="2" />
                <path d="M180 60 L 224 60" stroke="var(--primary-text)" stroke-width="2" />
                <path d="M180 70 C 202 70, 204 92, 224 92" stroke="var(--primary-text)" stroke-width="2" />

                <rect x="224" y="15" width="84" height="26" rx="7" fill="var(--primary-container)" stroke="var(--primary-text)" stroke-width="1.5" />
                <text x="234" y="31" fill="var(--on-primary-container)" font-size="9" font-weight="800">Đề cương AI</text>

                <rect x="224" y="47" width="84" height="26" rx="7" fill="var(--primary-container)" stroke="var(--primary-text)" stroke-width="1.5" />
                <text x="234" y="63" fill="var(--on-primary-container)" font-size="9" font-weight="800">Hỏi đáp RAG</text>

                <rect x="224" y="79" width="84" height="26" rx="7" fill="var(--primary-container)" stroke="var(--primary-text)" stroke-width="1.5" />
                <text x="234" y="95" fill="var(--on-primary-container)" font-size="9" font-weight="800">Ngân hàng đề</text>
              </svg>

              <div class="space-y-1.5 pt-1 border-t border-border">
                <div class="flex items-center justify-between text-xs">
                  <span class="font-bold text-text-primary">Chương 01: Độ phức tạp Big-O</span>
                  <span class="font-mono text-[11px] text-primary-text font-semibold">Đã tóm tắt</span>
                </div>
                <div class="flex items-center justify-between text-xs">
                  <span class="font-bold text-text-primary">Chương 02: Cây tự cân bằng AVL</span>
                  <span class="font-mono text-[11px] text-primary-text font-semibold">Đã tóm tắt</span>
                </div>
              </div>
            </div>
          </div>

          <div class="lg:col-span-8 rounded-3xl bg-surface border border-border p-6 sm:p-8 shadow-[var(--elevation-card)] flex flex-col justify-between gap-6">
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div class="flex items-start gap-3">
                <Sparkles class="w-6 h-6 text-primary-text shrink-0 mt-0.5" />
                <div>
                  <div class="flex items-center gap-2">
                    <h3 class="text-lg sm:text-xl font-extrabold text-text-primary">
                      Trợ lý AI Hỏi đáp dựa trên Tài liệu Cá nhân (RAG)
                    </h3>
                  </div>
                  <p class="text-xs sm:text-sm text-text-secondary mt-0.5">
                    Đối thoại trực tiếp với giáo trình của bạn, hạn chế tối đa suy diễn ngoài phạm vi bài học.
                  </p>
                </div>
              </div>

              <div class="flex items-center gap-1.5 bg-surface-container border border-border p-1 rounded-xl shrink-0 self-start">
                <button
                  v-for="prompt in RAG_DEMO_PROMPTS"
                  :key="prompt.id"
                  type="button"
                  :class="`px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                    prompt.id === selectedPromptId
                      ? 'bg-surface-elevated text-primary-text dark:text-on-primary-container shadow-2xs border border-primary-border/60'
                      : 'text-text-secondary hover:text-text-primary'
                  }`"
                  @click="selectedPromptId = prompt.id"
                >
                  {{ prompt.label }}
                </button>
              </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-12 gap-5 items-stretch">
              <div class="md:col-span-5 rounded-2xl bg-primary-container border border-primary-border p-3.5 flex flex-col justify-between gap-3">
                <div class="rounded-xl overflow-hidden border border-primary-border shadow-2xs bg-surface">
                  <img
                    :src="rag3dImg"
                    alt="Minh họa 3D truy xuất ngữ nghĩa RAG từ tài liệu học tập"
                    class="w-full h-44 object-cover"
                  />
                </div>
                <div class="space-y-2">
                  <p class="text-[11px] font-mono font-bold uppercase tracking-wider text-primary-text dark:text-on-primary-container">
                    RETRIEVAL-AUGMENTED GENERATION
                  </p>
                  <p class="text-xs text-text-secondary dark:text-on-primary-container/90 font-medium leading-relaxed">
                    Mỗi câu hỏi được đối chiếu trực tiếp với các vector phân đoạn từ tài liệu bạn đã chọn trong khóa học.
                  </p>
                  <div class="rounded-xl bg-surface dark:bg-surface-elevated border border-primary-border px-3 py-2 flex items-center justify-between text-[11px] font-mono">
                    <span class="text-primary-text dark:text-on-primary-container font-bold">Độ khớp ngữ nghĩa</span>
                    <span class="text-success font-extrabold">98.4% Verified</span>
                  </div>
                </div>
              </div>

              <div class="md:col-span-7 rounded-2xl bg-surface-container-low border border-border p-4 sm:p-5 flex flex-col justify-between gap-3.5">
                <div class="flex items-center justify-between gap-2 pb-2.5 border-b border-border">
                  <span class="inline-flex items-center gap-1.5 text-xs font-mono font-bold text-primary-text truncate">
                    <FileText class="w-4 h-4 text-primary-text shrink-0" />
                    <span class="truncate">{{ activePrompt.source }}</span>
                  </span>
                  <span class="px-2 py-0.5 rounded-md bg-primary-container border border-primary-border text-[10px] font-mono font-bold text-on-primary-container shrink-0">
                    RAG Verified
                  </span>
                </div>

                <div class="flex justify-end">
                  <div class="bg-primary text-on-primary rounded-2xl rounded-tr-xs px-4 py-2.5 text-xs sm:text-sm font-semibold max-w-md shadow-2xs">
                    {{ activePrompt.question }}
                  </div>
                </div>

                <div class="bg-surface-elevated border border-border rounded-2xl p-4 space-y-2.5 shadow-2xs">
                  <div class="flex items-center gap-2">
                    <Bot class="w-4 h-4 text-primary-text shrink-0" />
                    <span class="text-xs font-extrabold text-text-primary">Trợ lý AI EduSense</span>
                  </div>
                  <div class="text-xs sm:text-sm text-text-primary leading-relaxed">
                    <AIMarkdown :content="activePrompt.answer" />
                  </div>
                  <div class="pt-2 border-t border-border flex flex-wrap items-center justify-between gap-2">
                    <span class="px-2.5 py-1 rounded-lg bg-primary-container border border-primary-border text-[11px] font-mono font-bold text-on-primary-container">
                      Trọng tâm: {{ activePrompt.conceptTag }}
                    </span>
                    <span class="text-[11px] font-mono text-success font-semibold">
                      ✓ Trích xuất từ tài liệu cá nhân
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- CHAPTER 02: ACTIVE RECALL & SMART SCHEDULE -->
      <section id="product-bento" class="space-y-6">
        <div class="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div class="space-y-1.5 max-w-2xl">
            <div class="inline-flex items-center gap-2 text-xs font-mono font-bold uppercase tracking-widest text-primary-text">
              <span>CHƯƠNG 02 // RÈN LUYỆN PHẢN XẠ &amp; KẾ HOẠCH THÔNG MINH</span>
            </div>
            <h2 class="text-2xl sm:text-3xl font-extrabold text-text-primary tracking-tight">
              Biến lý thuyết thành điểm số và thói quen tự học bền vững
            </h2>
          </div>
          <RouterLink
            :to="authStore.isAuthenticated ? '/dashboard' : '/register'"
            class="inline-flex items-center gap-1.5 text-sm font-extrabold text-primary-text hover:underline"
          >
            <span>Trải nghiệm toàn bộ công cụ</span>
            <ChevronRight class="w-4 h-4" />
          </RouterLink>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
          <div class="lg:col-span-5 rounded-3xl bg-gradient-to-br from-purple-700 via-primary to-purple-900 border border-primary-border/30 text-on-primary p-6 sm:p-7 shadow-md flex flex-col justify-between gap-5">
            <div class="space-y-2">
              <div class="inline-flex items-center gap-2 text-xs font-mono uppercase tracking-wider text-purple-100">
                <HelpCircle class="w-4 h-4 text-purple-100" />
                <span>NGÂN HÀNG ĐỀ &amp; LUYỆN TẬP CHỦ ĐỘNG</span>
              </div>
              <h3 class="text-xl font-extrabold text-on-primary leading-snug">
                Tự động sinh đề trắc nghiệm &amp; tự luận từ chính giáo trình
              </h3>
              <p class="text-xs sm:text-sm text-purple-100/95 leading-relaxed">
                Kiểm tra mức độ hiểu bài ngay sau khi đọc tài liệu. Thử chọn một phương án trả lời bên dưới:
              </p>
            </div>

            <div class="rounded-2xl overflow-hidden border border-on-primary/20 bg-purple-925/60 shadow-inner relative">
              <img
                :src="quiz3dImg"
                alt="Minh họa 3D ngân hàng câu hỏi và luyện tập phản xạ"
                class="w-full h-36 object-cover"
              />
              <div class="absolute bottom-2.5 left-2.5 bg-surface/95 backdrop-blur-md text-primary-text border border-primary-border px-2.5 py-1 rounded-lg text-[11px] font-mono font-extrabold shadow-2xs">
                Chế độ Luyện tập · Giải thích tức thì
              </div>
            </div>

            <div class="rounded-2xl bg-surface dark:bg-surface-elevated text-text-primary border border-primary-border/60 p-4 space-y-3 shadow-xs">
              <p class="text-xs sm:text-sm font-extrabold text-text-primary">
                Câu hỏi: Độ phức tạp tìm kiếm xấu nhất trên cây AVL có n nút là?
              </p>
              <div class="grid grid-cols-2 gap-2">
                <button
                  v-for="(option, idx) in QUIZ_OPTIONS"
                  :key="option"
                  type="button"
                  :class="`px-3 py-2 rounded-xl border text-left text-xs font-semibold transition-all cursor-pointer ${
                    selectedQuizOption === idx && idx === 1
                      ? 'bg-success-container border-success text-on-success-container font-bold'
                      : selectedQuizOption === idx && idx !== 1
                        ? 'bg-error-container border-error text-on-error-container font-bold'
                        : 'bg-surface-container-low dark:bg-surface-container border-border text-text-primary hover:border-primary-border'
                  }`"
                  @click="selectedQuizOption = idx"
                >
                  {{ option }}
                </button>
              </div>
              <p
                :class="`text-xs px-3 py-2 rounded-xl border ${
                  selectedQuizOption === 1
                    ? 'bg-success-container border-success-border text-on-success-container'
                    : 'bg-warning-container border-warning-border text-on-warning-container'
                }`"
              >
                {{
                  selectedQuizOption === 1
                    ? '✓ Chính xác! Nhờ cân bằng độ cao |Δh| ≤ 1 nên tìm kiếm luôn đạt O(log n).'
                    : 'Gợi ý từ AI: Cây AVL tự cân bằng sau mỗi phép chèn/xóa — hãy chọn B. O(log n).'
                }}
              </p>
            </div>
          </div>

          <div class="lg:col-span-7 rounded-3xl bg-surface border border-border p-6 sm:p-8 shadow-[var(--elevation-card)] flex flex-col justify-between gap-6">
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div class="flex items-start gap-3">
                <Target class="w-6 h-6 text-primary-text shrink-0 mt-0.5" />
                <div>
                  <h3 class="text-lg sm:text-xl font-extrabold text-text-primary">
                    Lộ trình Tự học AI &amp; Đồng hồ Cảnh báo Tiến độ
                  </h3>
                  <p class="text-xs sm:text-sm text-text-secondary mt-0.5">
                    AI chia nhỏ mục tiêu ôn tập theo ngày thi; bấm vào từng chặng để thử đánh dấu hoàn thành:
                  </p>
                </div>
              </div>
              <span class="px-3 py-1 rounded-xl bg-primary-container border border-primary-border text-xs font-mono font-extrabold text-on-primary-container shrink-0 self-start">
                Hoàn thành: {{ completedCount }}/3 chặng
              </span>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-12 gap-5 items-stretch">
              <div class="md:col-span-7 space-y-2.5 flex flex-col justify-between">
                <button
                  v-for="(task, idx) in STUDY_PLAN_TASKS"
                  :key="task.title"
                  type="button"
                  :class="`w-full text-left p-3.5 rounded-2xl border transition-all flex items-center gap-3 cursor-pointer ${
                    completedTasks[idx]
                      ? 'bg-primary-container/65 dark:bg-primary-container/80 border-primary-border'
                      : 'bg-surface-container-low border-border hover:border-primary-border hover:bg-surface-container'
                  }`"
                  @click="toggleTask(idx)"
                >
                  <CheckCircle2
                    :class="`w-5 h-5 shrink-0 ${
                      completedTasks[idx] ? 'text-success' : 'text-text-muted'
                    }`"
                  />
                  <div class="min-w-0 flex-1">
                    <p
                      :class="`text-xs sm:text-sm font-bold truncate ${
                        completedTasks[idx] ? 'text-text-muted line-through' : 'text-text-primary'
                      }`"
                    >
                      {{ task.title }}
                    </p>
                    <p class="text-[11px] font-mono text-text-secondary">{{ task.meta }}</p>
                  </div>
                </button>
              </div>

              <div class="md:col-span-5 rounded-2xl bg-primary-container border border-primary-border p-3.5 flex flex-col justify-between gap-3">
                <div class="rounded-xl overflow-hidden border border-primary-border bg-surface shadow-2xs">
                  <img
                    :src="mastery3dImg"
                    alt="Minh họa 3D đồng hồ tiến độ và bậc thang chinh phục mục tiêu học tập"
                    class="w-full h-32 object-cover"
                  />
                </div>

                <div class="space-y-1.5">
                  <p class="text-[11px] font-mono font-bold uppercase tracking-wider text-primary-text dark:text-on-primary-container">
                    TÍN HIỆU ĐỒNG HỒ HẠN NỘP &amp; LỊCH THI
                  </p>
                  <div class="space-y-1.5">
                    <div class="flex items-center gap-2 bg-surface dark:bg-surface-elevated rounded-xl px-2.5 py-1.5 border border-border">
                      <Clock class="w-4 h-4 text-success shrink-0" />
                      <span class="text-[11px] font-bold text-text-primary">Xanh: An toàn, chủ động làm</span>
                    </div>
                    <div class="flex items-center gap-2 bg-surface dark:bg-surface-elevated rounded-xl px-2.5 py-1.5 border border-border">
                      <Clock class="w-4 h-4 text-warning shrink-0" />
                      <span class="text-[11px] font-bold text-text-primary">Vàng: Chú ý, cần làm ngay</span>
                    </div>
                    <div class="flex items-center gap-2 bg-surface dark:bg-surface-elevated rounded-xl px-2.5 py-1.5 border border-border">
                      <Clock class="w-4 h-4 text-error shrink-0" />
                      <span class="text-[11px] font-bold text-text-primary">Đỏ: Khẩn cấp / Đã trễ hạn</span>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <!-- CHAPTER 03: PLANS & CONVERSION -->
      <section id="conversion-bento" class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
        <div class="lg:col-span-5 rounded-3xl bg-surface border border-border p-6 sm:p-7 shadow-[var(--elevation-card)] flex flex-col justify-between gap-5">
          <div class="space-y-1.5">
            <div class="inline-flex items-center gap-2 text-xs font-mono font-bold uppercase tracking-wider text-primary-text">
              <Zap class="w-4 h-4 text-primary-text" />
              <span>GÓI DỊCH VỤ MINH BẠCH</span>
            </div>
            <h2 class="text-xl font-extrabold text-text-primary">
              Khởi đầu miễn phí, nâng cấp Pro khi cần mở rộng AI
            </h2>
            <p class="text-xs sm:text-sm text-text-secondary leading-relaxed">
              Tất cả người học đều có thể sử dụng đầy đủ 6 phân hệ cốt lõi ngay khi tạo tài khoản.
            </p>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div class="rounded-2xl bg-surface-container-low border border-border p-4 space-y-1.5">
              <p class="text-xs font-mono font-bold text-text-muted uppercase">Gói Free</p>
              <p class="text-base font-extrabold text-text-primary">Miễn phí mặc định</p>
              <p class="text-xs text-text-secondary leading-relaxed">
                Quản lý môn học, lưu trữ tài liệu, hỏi đáp RAG &amp; luyện đề theo hạn mức ngày.
              </p>
            </div>
            <div class="rounded-2xl bg-primary-container border border-primary-border p-4 space-y-1.5">
              <p class="text-xs font-mono font-bold text-primary-text dark:text-on-primary-container uppercase">EduSense Pro</p>
              <p class="text-base font-extrabold text-primary-text dark:text-on-primary-container">Mở rộng hạn ngạch AI</p>
              <p class="text-xs text-text-secondary dark:text-on-primary-container/90 leading-relaxed">
                Tăng giới hạn lượt gọi LLM, token mỗi ngày &amp; thanh toán kích hoạt nhanh qua QR.
              </p>
            </div>
          </div>
        </div>

        <div class="lg:col-span-7 rounded-3xl bg-gradient-to-br from-purple-700 via-primary to-purple-900 border border-primary-border/30 text-on-primary p-6 sm:p-8 lg:p-9 shadow-md grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
          <div class="md:col-span-7 space-y-3">
            <p class="text-xs font-mono uppercase tracking-widest text-purple-100">
              BẮT ĐẦU HÀNH TRÌNH TỰ HỌC TRỰC TUYẾN
            </p>
            <h2 class="text-2xl sm:text-3xl font-extrabold tracking-tight leading-tight text-on-primary">
              Kiến tạo không gian tri thức thông minh của riêng bạn ngay hôm nay.
            </h2>
            <p class="text-xs sm:text-sm text-purple-100/95 leading-relaxed">
              Tạo tài khoản miễn phí trong 30 giây hoặc đăng nhập vào hệ thống để tiếp tục lộ trình học tập cùng trợ lý AI.
            </p>
            <div class="pt-2 flex flex-wrap items-center gap-3">
              <button
                type="button"
                class="hero-cta inline-flex items-center gap-2 px-5 py-3 rounded-2xl bg-on-primary text-purple-700 hover:bg-purple-100 text-sm font-extrabold shadow-xs transition-all cursor-pointer"
                @click="handlePrimaryAction"
              >
                <span>
                  {{ authStore.isAuthenticated ? 'Vào Bảng điều khiển' : 'Bắt đầu học miễn phí' }}
                </span>
                <ArrowRight class="w-4 h-4" />
              </button>
              <button
                type="button"
                class="inline-flex items-center gap-2 px-4 py-3 rounded-2xl bg-on-primary/15 hover:bg-on-primary/25 border border-on-primary/25 text-on-primary text-sm font-bold transition-all cursor-pointer"
                @click="handleSecondaryAuthAction"
              >
                <span>
                  {{ authStore.isAuthenticated ? 'Khám phá Khóa học' : 'Đăng nhập vào hệ thống' }}
                </span>
              </button>
            </div>
          </div>

          <div class="md:col-span-5">
            <div class="rounded-2xl overflow-hidden border border-on-primary/25 bg-purple-925/65 shadow-sm p-2 space-y-2">
              <img
                :src="hero3dImg"
                alt="Không gian học tập thông minh 3D EduSense"
                class="w-full h-36 object-cover rounded-xl"
              />
              <div class="flex items-center justify-between px-1.5 py-0.5 text-[11px] font-mono text-purple-100">
                <span>6 Phân hệ Tích hợp</span>
                <span>100% Trực tuyến</span>
              </div>
            </div>
          </div>
        </div>
      </section>
    </main>

    <!-- Minimal Brand Footer -->
    <footer class="bg-surface border-t border-border mt-8">
      <div class="max-w-[var(--page-max-width)] mx-auto px-4 sm:px-7 lg:px-[4.5rem] py-6 flex flex-col sm:flex-row items-center justify-between gap-4">
        <div class="flex items-center gap-3">
          <div class="w-8 h-8 bg-[image:var(--gradient-brand)] rounded-xl flex items-center justify-center shadow-2xs">
            <svg class="w-4 h-4 text-on-primary" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M12 2L15.09 8.26L22 9.27L17 14.14L18.18 21.02L12 17.77L5.82 21.02L7 14.14L2 9.27L8.91 8.26L12 2Z" />
            </svg>
          </div>
          <div class="flex flex-col">
            <span class="text-base font-extrabold tracking-tight text-text-primary leading-none">
              EduSense
            </span>
            <span class="text-[9px] font-mono font-bold tracking-widest text-primary-text uppercase mt-0.5">
              STUDY BUDDY
            </span>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-5 text-xs font-semibold text-text-secondary">
          <button type="button" class="hover:text-primary-text cursor-pointer" @click="scrollToSection('hero-bento')">
            Khởi đầu
          </button>
          <button type="button" class="hover:text-primary-text cursor-pointer" @click="scrollToSection('story-bento')">
            Tri thức AI &amp; RAG
          </button>
          <button type="button" class="hover:text-primary-text cursor-pointer" @click="scrollToSection('product-bento')">
            Luyện tập &amp; Lộ trình
          </button>
          <RouterLink to="/login" class="hover:text-primary-text">
            Đăng nhập
          </RouterLink>
          <RouterLink to="/register" class="hover:text-primary-text">
            Đăng ký miễn phí
          </RouterLink>
        </div>

        <p class="text-xs text-text-muted">
          EduSense © {{ currentYear }} — Nền tảng tự học trực tuyến thông minh dành cho mọi người muốn học.
        </p>
      </div>
    </footer>
  </div>
</template>
