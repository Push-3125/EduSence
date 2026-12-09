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
    colorClass: 'text-emerald-600',
    label: 'An toàn: Có thể làm bất kỳ lúc nào',
  },
  warning: {
    colorClass: 'text-amber-500',
    label: 'Chú ý: Cần làm ngay để kịp tiến độ',
  },
  danger: {
    colorClass: 'text-rose-600',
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
  <div class="min-h-screen bg-[#F3F4F6] text-slate-900 font-sans selection:bg-[#EDE9FE] selection:text-[#6D28D9]">
    <!-- Unified Sticky Top Stack -->
    <div class="sticky top-0 z-40">
      <MockBanner />

      <header class="bg-white/95 backdrop-blur-md border-b border-slate-200/80">
        <div class="max-w-[var(--page-max-width)] mx-auto px-4 sm:px-7 lg:px-[4.5rem] h-16 flex items-center justify-between gap-4">
          <RouterLink
            to="/"
            class="flex items-center gap-3 shrink-0 group focus:outline-none"
            aria-label="EduSense STUDY BUDDY"
          >
            <div class="w-9 h-9 bg-[#7C3AED] rounded-xl flex items-center justify-center shadow-xs">
              <svg class="w-5 h-5 text-white" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
                <path d="M12 2L15.09 8.26L22 9.27L17 14.14L18.18 21.02L12 17.77L5.82 21.02L7 14.14L2 9.27L8.91 8.26L12 2Z" />
              </svg>
            </div>
            <div class="flex flex-col">
              <span class="text-lg font-bold tracking-tight text-slate-800 leading-none">
                EduSense
              </span>
              <span class="text-[10px] font-bold tracking-widest text-[#7C3AED] uppercase mt-0.5">
                STUDY BUDDY
              </span>
            </div>
          </RouterLink>

          <nav
            class="hidden md:flex items-center gap-7 text-sm font-semibold text-slate-600"
            aria-label="Điều hướng trang giới thiệu"
          >
            <button
              type="button"
              class="hover:text-[#7C3AED] transition-colors cursor-pointer"
              @click="scrollToSection('hero-bento')"
            >
              Khởi đầu
            </button>
            <button
              type="button"
              class="hover:text-[#7C3AED] transition-colors cursor-pointer"
              @click="scrollToSection('story-bento')"
            >
              Tri thức AI &amp; RAG
            </button>
            <button
              type="button"
              class="hover:text-[#7C3AED] transition-colors cursor-pointer"
              @click="scrollToSection('product-bento')"
            >
              Luyện tập &amp; Lộ trình
            </button>
            <button
              type="button"
              class="hover:text-[#7C3AED] transition-colors cursor-pointer"
              @click="scrollToSection('conversion-bento')"
            >
              Gói dịch vụ
            </button>
          </nav>

          <div class="hidden md:flex items-center gap-3">
            <button
              v-if="authStore.isAuthenticated"
              type="button"
              class="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#7C3AED] hover:bg-[#6D28D9] text-white text-sm font-bold shadow-xs transition-all cursor-pointer"
              @click="router.push('/dashboard')"
            >
              <span>Vào Bảng điều khiển</span>
              <ArrowRight class="w-4 h-4" />
            </button>
            <template v-else>
              <RouterLink
                to="/login"
                class="px-3.5 py-2 rounded-xl text-sm font-bold text-slate-700 hover:text-[#7C3AED] hover:bg-[#EDE9FE]/50 transition-colors"
              >
                Đăng nhập
              </RouterLink>
              <button
                type="button"
                class="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-[#7C3AED] hover:bg-[#6D28D9] text-white text-sm font-bold shadow-xs transition-all cursor-pointer"
                @click="handlePrimaryAction"
              >
                <span>Bắt đầu học miễn phí</span>
                <ArrowRight class="w-4 h-4" />
              </button>
            </template>
          </div>

          <button
            type="button"
            class="md:hidden p-2 rounded-xl text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition-colors"
            :aria-label="mobileMenuOpen ? 'Đóng menu' : 'Mở menu'"
            @click="mobileMenuOpen = !mobileMenuOpen"
          >
            <X v-if="mobileMenuOpen" class="w-6 h-6" />
            <Menu v-else class="w-6 h-6" />
          </button>
        </div>

        <div v-if="mobileMenuOpen" class="md:hidden border-t border-slate-100 bg-white px-4 pt-3 pb-5 space-y-3">
          <div class="flex flex-col space-y-1">
            <button
              type="button"
              class="text-left px-3 py-2 rounded-lg text-sm font-semibold text-slate-700 hover:bg-[#EDE9FE]/50 hover:text-[#7C3AED]"
              @click="scrollToSection('hero-bento')"
            >
              Khởi đầu
            </button>
            <button
              type="button"
              class="text-left px-3 py-2 rounded-lg text-sm font-semibold text-slate-700 hover:bg-[#EDE9FE]/50 hover:text-[#7C3AED]"
              @click="scrollToSection('story-bento')"
            >
              Tri thức AI &amp; RAG
            </button>
            <button
              type="button"
              class="text-left px-3 py-2 rounded-lg text-sm font-semibold text-slate-700 hover:bg-[#EDE9FE]/50 hover:text-[#7C3AED]"
              @click="scrollToSection('product-bento')"
            >
              Luyện tập &amp; Lộ trình
            </button>
            <button
              type="button"
              class="text-left px-3 py-2 rounded-lg text-sm font-semibold text-slate-700 hover:bg-[#EDE9FE]/50 hover:text-[#7C3AED]"
              @click="scrollToSection('conversion-bento')"
            >
              Gói dịch vụ
            </button>
          </div>
          <div class="pt-2 border-t border-slate-100 flex flex-col gap-2">
            <button
              v-if="authStore.isAuthenticated"
              type="button"
              class="w-full py-2.5 px-4 rounded-xl bg-[#7C3AED] text-white text-sm font-bold text-center"
              @click="router.push('/dashboard')"
            >
              Vào Bảng điều khiển
            </button>
            <template v-else>
              <RouterLink
                to="/login"
                class="w-full py-2.5 px-4 rounded-xl border border-slate-200 text-slate-700 text-sm font-bold text-center"
                @click="mobileMenuOpen = false"
              >
                Đăng nhập
              </RouterLink>
              <button
                type="button"
                class="w-full py-2.5 px-4 rounded-xl bg-[#7C3AED] text-white text-sm font-bold text-center"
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
        <div class="lg:col-span-7 rounded-3xl bg-gradient-to-br from-[#6D28D9] via-[#7C3AED] to-[#4C1D95] text-white p-6 sm:p-9 lg:p-10 shadow-sm flex flex-col justify-between relative overflow-hidden">
          <div class="relative z-10 space-y-4">
            <div class="inline-flex items-center gap-2 px-3 py-1 rounded-lg bg-white/15 border border-white/20 text-xs font-mono uppercase tracking-widest text-[#EDE9FE]">
              <Sparkles class="w-3.5 h-3.5 text-[#EDE9FE]" />
              <span>EDUSENSE · AI-POWERED LEARNING SUPPORT SYSTEM</span>
            </div>

            <h1 class="text-3xl sm:text-4xl lg:text-[42px] font-extrabold tracking-tight leading-[1.16] text-white">
              Đánh thức kho tài liệu tĩnh thành
              <span class="text-[#EDE9FE] bg-white/15 px-2.5 py-0.5 rounded-xl box-decoration-clone">
                vũ trụ tri thức sống động.
              </span>
            </h1>

            <p class="text-sm sm:text-base text-[#EDE9FE]/90 leading-relaxed max-w-2xl">
              Không còn những tệp PDF nằm im trong thư mục. EduSense kết nối giáo trình cá nhân,
              trợ lý hỏi đáp ngữ cảnh RAG AI, ngân hàng đề tự sinh và đồng hồ tiến độ thông minh
              trong một không gian tự học trực tuyến đầy cảm hứng.
            </p>

            <div class="pt-1 flex flex-wrap items-center gap-3">
              <button
                type="button"
                class="inline-flex items-center gap-2.5 px-6 py-3 rounded-2xl bg-white text-[#6D28D9] hover:bg-[#EDE9FE] text-sm font-extrabold shadow-xs transition-all cursor-pointer"
                @click="handlePrimaryAction"
              >
                <span>
                  {{ authStore.isAuthenticated ? 'Mở Không gian Học tập' : 'Bắt đầu học miễn phí' }}
                </span>
                <ArrowRight class="w-4 h-4" />
              </button>

              <button
                type="button"
                class="inline-flex items-center gap-2 px-5 py-3 rounded-2xl bg-[#5B21B6]/70 hover:bg-[#5B21B6] border border-white/25 text-white text-sm font-bold transition-all cursor-pointer"
                @click="scrollToSection('story-bento')"
              >
                <span>Khám phá câu chuyện sản phẩm</span>
              </button>
            </div>
          </div>

          <div class="relative z-10 my-6 rounded-2xl overflow-hidden border border-white/20 bg-[#4C1D95]/60 shadow-inner group">
            <img
              :src="hero3dImg"
              alt="Minh họa 3D không gian tri thức thông minh EduSense"
              class="w-full h-56 sm:h-64 object-cover object-center group-hover:scale-[1.02] transition-transform duration-500"
            />
            <div class="absolute inset-0 bg-gradient-to-t from-[#3B0764]/85 via-transparent to-[#3B0764]/30 pointer-events-none" />

            <div class="absolute top-3 left-3 sm:top-4 sm:left-4 bg-white/95 text-slate-900 rounded-xl px-3 py-2 shadow-sm border border-[#EDE9FE] flex items-center gap-2.5">
              <span class="w-2.5 h-2.5 rounded-full bg-emerald-500 animate-pulse" />
              <div>
                <p class="text-[10px] font-mono uppercase tracking-wider text-[#6D28D9] font-bold">
                  AI KNOWLEDGE GRAPH
                </p>
                <p class="text-xs font-extrabold text-slate-800">
                  {{ activePersona.documentName }}
                </p>
              </div>
            </div>

            <div class="hidden sm:flex absolute bottom-3 right-3 sm:bottom-4 sm:right-4 bg-[#6D28D9]/95 backdrop-blur-xs text-white rounded-xl px-3.5 py-2 border border-white/25 items-center gap-2 shadow-sm">
              <Bot class="w-4 h-4 text-[#EDE9FE]" />
              <span class="text-xs font-semibold text-[#EDE9FE]">
                {{ activePersona.documentChunks }}
              </span>
            </div>
          </div>

          <div class="relative z-10 pt-3 border-t border-white/15">
            <div class="flex items-center justify-between gap-2 mb-2.5">
              <div class="flex items-center gap-2">
                <span class="text-xs font-semibold text-[#EDE9FE]">
                  Chọn chân dung người học:
                </span>
                <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-[#4C1D95] text-[#EDE9FE] border border-white/20">
                  Ví dụ minh họa
                </span>
              </div>
              <span class="text-[11px] font-mono text-[#EDE9FE]/80 uppercase tracking-wider">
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
                    ? 'bg-white text-[#6D28D9] border-white font-extrabold shadow-xs'
                    : 'bg-[#5B21B6]/55 text-[#EDE9FE] border-white/15 hover:bg-[#5B21B6] font-semibold'
                }`"
                @click="selectedPersona = persona.id"
              >
                <div class="flex items-center justify-between gap-1">
                  <span class="block text-xs whitespace-nowrap">{{ persona.label }}</span>
                  <span class="text-[9px] opacity-75 font-normal">Ví dụ minh họa</span>
                </div>
              </button>
            </div>
          </div>
        </div>

        <div class="lg:col-span-5 flex flex-col gap-5 justify-between">
          <div class="rounded-3xl bg-white border border-slate-200/90 p-6 shadow-2xs flex flex-col justify-between gap-4">
            <div class="flex items-start justify-between gap-3">
              <div class="flex items-center gap-2.5">
                <BookOpen class="w-6 h-6 text-[#7C3AED] shrink-0" />
                <div>
                  <p class="text-[11px] font-mono uppercase tracking-wider text-slate-400">
                    DASHBOARD TIẾN ĐỘ TRỰC TUYẾN
                  </p>
                  <h2 class="text-base font-extrabold text-slate-900 leading-snug">
                    {{ activePersona.courseCode }} · {{ activePersona.courseName }}
                  </h2>
                </div>
              </div>
              <span class="px-2.5 py-1 rounded-lg bg-[#EDE9FE] text-xs font-mono font-extrabold text-[#6D28D9]">
                {{ activePersona.progressPercent }}%
              </span>
            </div>

            <div class="space-y-2">
              <div class="w-full h-2.5 bg-slate-100 rounded-full overflow-hidden">
                <div
                  class="h-full bg-gradient-to-r from-[#6D28D9] to-[#7C3AED] rounded-full transition-all duration-300"
                  :style="{ width: `${activePersona.progressPercent}%` }"
                />
              </div>
              <div class="flex items-center justify-between text-[11px] font-medium text-slate-500">
                <span>{{ activePersona.label }}</span>
                <span class="text-[#6D28D9] font-semibold">Đúng lộ trình tuần này</span>
              </div>
            </div>

            <div class="rounded-2xl bg-[#F3F4F6]/80 border border-slate-200/80 p-3.5 space-y-2">
              <div class="flex items-center justify-between">
                <span class="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Việc cần ưu tiên &amp; Hạn nộp
                </span>
                <span class="text-[11px] font-mono text-[#7C3AED] font-semibold">
                  Tín hiệu đồng hồ 3 màu
                </span>
              </div>
              <div class="rounded-xl bg-white border border-slate-200/80 px-3 py-2.5 flex items-center gap-3 shadow-2xs">
                <Clock
                  :class="`w-5 h-5 shrink-0 ${activeClockMeta.colorClass}`"
                  :aria-label="activeClockMeta.label"
                />
                <div class="min-w-0 flex-1">
                  <p class="text-xs font-bold text-slate-800 truncate">
                    {{ activePersona.upcomingTask }}
                  </p>
                  <p class="text-[11px] font-mono text-slate-500 mt-0.5">
                    {{ activePersona.upcomingDate }} · {{ activeClockMeta.label }}
                  </p>
                </div>
              </div>
            </div>
          </div>

          <div class="rounded-3xl bg-[#EDE9FE] border border-[#7C3AED]/20 p-6 shadow-2xs flex flex-col justify-between gap-4 flex-1 relative overflow-hidden">
            <div class="grid grid-cols-1 sm:grid-cols-12 gap-4 items-center">
              <div class="sm:col-span-7 space-y-2">
                <div class="inline-flex items-center gap-1.5 text-[11px] font-mono font-bold uppercase tracking-wider text-[#6D28D9]">
                  <FileText class="w-4 h-4 text-[#7C3AED]" />
                  <span>LĂNG KÍNH TỔNG HỢP AI</span>
                </div>
                <h2 class="text-base font-extrabold text-slate-900 leading-snug">
                  Tải tài liệu lên, nhận ngay bản đồ khái niệm
                </h2>
                <p class="text-xs text-slate-600 leading-relaxed">
                  AI tự động bóc tách chương mục, công thức và thuật ngữ cốt lõi từ giáo trình của bạn.
                </p>
                <div class="flex flex-wrap gap-1.5 pt-1">
                  <span class="px-2.5 py-1 rounded-lg bg-white/80 text-[11px] font-mono font-bold text-[#6D28D9]">
                    Đề cương chương mục
                  </span>
                  <span class="px-2.5 py-1 rounded-lg bg-white/80 text-[11px] font-mono font-bold text-[#6D28D9]">
                    Thuật ngữ cốt lõi
                  </span>
                </div>
              </div>

              <div class="sm:col-span-5">
                <div class="rounded-2xl overflow-hidden border border-[#7C3AED]/20 bg-white shadow-2xs">
                  <img
                    :src="rag3dImg"
                    alt="Minh họa 3D lăng kính AI phân tích tài liệu"
                    class="w-full h-36 object-cover"
                  />
                </div>
              </div>
            </div>

            <div class="rounded-2xl bg-white/95 border border-[#7C3AED]/15 p-4 space-y-1.5 shadow-2xs">
              <div class="flex items-center justify-between gap-2">
                <span class="text-[11px] font-mono font-bold text-[#6D28D9]">
                  KHÁI NIỆM TRÍCH XUẤT TỰ ĐỘNG
                </span>
                <span class="text-[11px] font-mono text-emerald-700 font-semibold">
                  ✓ Bám sát trang giáo trình
                </span>
              </div>
              <p class="text-xs font-extrabold text-[#6D28D9]">
                {{ activePersona.summaryConceptTerm }}
              </p>
              <p class="text-xs text-slate-600 leading-relaxed">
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
            <div class="inline-flex items-center gap-2 text-xs font-mono font-bold uppercase tracking-widest text-[#7C3AED]">
              <span>CHƯƠNG 01 // HÀNH TRÌNH CHUYỂN HÓA TRI THỨC</span>
            </div>
            <h2 class="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
              Từ mê cung tài liệu rời rạc đến dòng chảy tự học có hệ thống
            </h2>
          </div>
          <p class="text-sm text-slate-600 max-w-md">
            Mỗi tài liệu tải lên EduSense không chỉ được lưu trữ, mà được AI đọc hiểu, phân đoạn
            ngữ nghĩa và biến thành trợ lý gia sư riêng cho từng môn học.
          </p>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
          <div class="lg:col-span-4 rounded-3xl bg-[#EDE9FE] border border-[#7C3AED]/20 p-6 sm:p-7 flex flex-col justify-between gap-5">
            <div class="space-y-2">
              <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white text-[#6D28D9] text-[11px] font-mono font-bold uppercase tracking-wider">
                <Compass class="w-3.5 h-3.5 text-[#7C3AED]" />
                <span>Cấu trúc hóa tự động</span>
              </span>
              <h3 class="text-xl font-extrabold text-slate-900 leading-snug">
                Kết nối tài liệu thô thành cây tri thức mạch lạc
              </h3>
              <p class="text-xs sm:text-sm text-slate-600 leading-relaxed">
                Thay vì phải tự dò tìm từng trang slide trước kỳ thi, EduSense tự động xây dựng đề
                cương chương mục và bảng thuật ngữ đối chiếu.
              </p>
            </div>

            <div class="rounded-2xl bg-white border border-[#7C3AED]/15 p-4 shadow-2xs space-y-3">
              <svg
                viewBox="0 0 320 120"
                class="w-full h-28"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
                role="img"
                aria-label="Sơ đồ minh họa AI kết nối tài liệu rời rạc thành cây tri thức"
              >
                <rect x="12" y="18" width="58" height="26" rx="6" fill="#F3F4F6" stroke="#CBD5E1" stroke-width="1.5" />
                <text x="22" y="35" fill="#475569" font-size="9" font-weight="700">PDF / Slide</text>

                <rect x="12" y="50" width="58" height="26" rx="6" fill="#F3F4F6" stroke="#CBD5E1" stroke-width="1.5" />
                <text x="20" y="67" fill="#475569" font-size="9" font-weight="700">Giáo trình</text>

                <rect x="12" y="82" width="58" height="26" rx="6" fill="#F3F4F6" stroke="#CBD5E1" stroke-width="1.5" />
                <text x="22" y="99" fill="#475569" font-size="9" font-weight="700">Ghi chú</text>

                <path d="M70 31 C 98 31, 102 60, 126 60" stroke="#7C3AED" stroke-width="2" stroke-dasharray="3 3" />
                <path d="M70 63 L 126 60" stroke="#7C3AED" stroke-width="2" />
                <path d="M70 95 C 98 95, 102 60, 126 60" stroke="#7C3AED" stroke-width="2" stroke-dasharray="3 3" />

                <rect x="126" y="34" width="54" height="52" rx="14" fill="#7C3AED" />
                <polygon points="153,44 166,68 140,68" fill="#EDE9FE" />
                <circle cx="153" cy="60" r="4" fill="#6D28D9" />

                <path d="M180 50 C 202 50, 204 28, 224 28" stroke="#6D28D9" stroke-width="2" />
                <path d="M180 60 L 224 60" stroke="#6D28D9" stroke-width="2" />
                <path d="M180 70 C 202 70, 204 92, 224 92" stroke="#6D28D9" stroke-width="2" />

                <rect x="224" y="15" width="84" height="26" rx="7" fill="#EDE9FE" stroke="#7C3AED" stroke-width="1.5" />
                <text x="234" y="31" fill="#6D28D9" font-size="9" font-weight="800">Đề cương AI</text>

                <rect x="224" y="47" width="84" height="26" rx="7" fill="#EDE9FE" stroke="#7C3AED" stroke-width="1.5" />
                <text x="234" y="63" fill="#6D28D9" font-size="9" font-weight="800">Hỏi đáp RAG</text>

                <rect x="224" y="79" width="84" height="26" rx="7" fill="#EDE9FE" stroke="#7C3AED" stroke-width="1.5" />
                <text x="234" y="95" fill="#6D28D9" font-size="9" font-weight="800">Ngân hàng đề</text>
              </svg>

              <div class="space-y-1.5 pt-1 border-t border-slate-100">
                <div class="flex items-center justify-between text-xs">
                  <span class="font-bold text-slate-700">Chương 01: Độ phức tạp Big-O</span>
                  <span class="font-mono text-[11px] text-[#7C3AED] font-semibold">Đã tóm tắt</span>
                </div>
                <div class="flex items-center justify-between text-xs">
                  <span class="font-bold text-slate-700">Chương 02: Cây tự cân bằng AVL</span>
                  <span class="font-mono text-[11px] text-[#7C3AED] font-semibold">Đã tóm tắt</span>
                </div>
              </div>
            </div>
          </div>

          <div class="lg:col-span-8 rounded-3xl bg-white border border-slate-200/90 p-6 sm:p-8 shadow-2xs flex flex-col justify-between gap-6">
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
              <div class="flex items-start gap-3">
                <Sparkles class="w-6 h-6 text-[#7C3AED] shrink-0 mt-0.5" />
                <div>
                  <div class="flex items-center gap-2">
                    <h3 class="text-lg sm:text-xl font-extrabold text-slate-900">
                      Trợ lý AI Hỏi đáp dựa trên Tài liệu Cá nhân (RAG)
                    </h3>
                  </div>
                  <p class="text-xs sm:text-sm text-slate-500 mt-0.5">
                    Đối thoại trực tiếp với giáo trình của bạn, hạn chế tối đa suy diễn ngoài phạm vi bài học.
                  </p>
                </div>
              </div>

              <div class="flex items-center gap-1.5 bg-[#F3F4F6] p-1 rounded-xl shrink-0 self-start">
                <button
                  v-for="prompt in RAG_DEMO_PROMPTS"
                  :key="prompt.id"
                  type="button"
                  :class="`px-3 py-1.5 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                    prompt.id === selectedPromptId
                      ? 'bg-white text-[#6D28D9] shadow-2xs'
                      : 'text-slate-600 hover:text-slate-900'
                  }`"
                  @click="selectedPromptId = prompt.id"
                >
                  {{ prompt.label }}
                </button>
              </div>
            </div>

            <div class="grid grid-cols-1 md:grid-cols-12 gap-5 items-stretch">
              <div class="md:col-span-5 rounded-2xl bg-[#EDE9FE]/60 border border-[#7C3AED]/15 p-3.5 flex flex-col justify-between gap-3">
                <div class="rounded-xl overflow-hidden border border-white shadow-2xs bg-white">
                  <img
                    :src="rag3dImg"
                    alt="Minh họa 3D truy xuất ngữ nghĩa RAG từ tài liệu học tập"
                    class="w-full h-44 object-cover"
                  />
                </div>
                <div class="space-y-2">
                  <p class="text-[11px] font-mono font-bold uppercase tracking-wider text-[#6D28D9]">
                    RETRIEVAL-AUGMENTED GENERATION
                  </p>
                  <p class="text-xs text-slate-700 font-medium leading-relaxed">
                    Mỗi câu hỏi được đối chiếu trực tiếp với các vector phân đoạn từ tài liệu bạn đã chọn trong khóa học.
                  </p>
                  <div class="rounded-xl bg-white/90 border border-[#7C3AED]/15 px-3 py-2 flex items-center justify-between text-[11px] font-mono">
                    <span class="text-[#6D28D9] font-bold">Độ khớp ngữ nghĩa</span>
                    <span class="text-emerald-700 font-extrabold">98.4% Verified</span>
                  </div>
                </div>
              </div>

              <div class="md:col-span-7 rounded-2xl bg-[#F3F4F6]/85 border border-slate-200/80 p-4 sm:p-5 flex flex-col justify-between gap-3.5">
                <div class="flex items-center justify-between gap-2 pb-2.5 border-b border-slate-200/80">
                  <span class="inline-flex items-center gap-1.5 text-xs font-mono font-bold text-[#6D28D9] truncate">
                    <FileText class="w-4 h-4 text-[#7C3AED] shrink-0" />
                    <span class="truncate">{{ activePrompt.source }}</span>
                  </span>
                  <span class="px-2 py-0.5 rounded-md bg-[#EDE9FE] text-[10px] font-mono font-bold text-[#6D28D9] shrink-0">
                    RAG Verified
                  </span>
                </div>

                <div class="flex justify-end">
                  <div class="bg-[#7C3AED] text-white rounded-2xl rounded-tr-xs px-4 py-2.5 text-xs sm:text-sm font-semibold max-w-md shadow-2xs">
                    {{ activePrompt.question }}
                  </div>
                </div>

                <div class="bg-white border border-slate-200/90 rounded-2xl p-4 space-y-2.5 shadow-2xs">
                  <div class="flex items-center gap-2">
                    <Bot class="w-4 h-4 text-[#7C3AED] shrink-0" />
                    <span class="text-xs font-extrabold text-slate-800">Trợ lý AI EduSense</span>
                  </div>
                  <div class="text-xs sm:text-sm text-slate-700 leading-relaxed">
                    <AIMarkdown :content="activePrompt.answer" />
                  </div>
                  <div class="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
                    <span class="px-2.5 py-1 rounded-lg bg-[#EDE9FE]/70 text-[11px] font-mono font-bold text-[#6D28D9]">
                      Trọng tâm: {{ activePrompt.conceptTag }}
                    </span>
                    <span class="text-[11px] font-mono text-emerald-700 font-semibold">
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
            <div class="inline-flex items-center gap-2 text-xs font-mono font-bold uppercase tracking-widest text-[#7C3AED]">
              <span>CHƯƠNG 02 // RÈN LUYỆN PHẢN XẠ &amp; KẾ HOẠCH THÔNG MINH</span>
            </div>
            <h2 class="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
              Biến lý thuyết thành điểm số và thói quen tự học bền vững
            </h2>
          </div>
          <RouterLink
            :to="authStore.isAuthenticated ? '/dashboard' : '/register'"
            class="inline-flex items-center gap-1.5 text-sm font-extrabold text-[#7C3AED] hover:text-[#6D28D9]"
          >
            <span>Trải nghiệm toàn bộ công cụ</span>
            <ChevronRight class="w-4 h-4" />
          </RouterLink>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
          <div class="lg:col-span-5 rounded-3xl bg-gradient-to-br from-[#6D28D9] via-[#7C3AED] to-[#5B21B6] text-white p-6 sm:p-7 shadow-sm flex flex-col justify-between gap-5">
            <div class="space-y-2">
              <div class="inline-flex items-center gap-2 text-xs font-mono uppercase tracking-wider text-[#EDE9FE]">
                <HelpCircle class="w-4 h-4 text-[#EDE9FE]" />
                <span>NGÂN HÀNG ĐỀ &amp; LUYỆN TẬP CHỦ ĐỘNG</span>
              </div>
              <h3 class="text-xl font-extrabold text-white leading-snug">
                Tự động sinh đề trắc nghiệm &amp; tự luận từ chính giáo trình
              </h3>
              <p class="text-xs sm:text-sm text-[#EDE9FE]/90 leading-relaxed">
                Kiểm tra mức độ hiểu bài ngay sau khi đọc tài liệu. Thử chọn một phương án trả lời bên dưới:
              </p>
            </div>

            <div class="rounded-2xl overflow-hidden border border-white/20 bg-[#4C1D95]/50 shadow-inner relative">
              <img
                :src="quiz3dImg"
                alt="Minh họa 3D ngân hàng câu hỏi và luyện tập phản xạ"
                class="w-full h-36 object-cover"
              />
              <div class="absolute bottom-2.5 left-2.5 bg-white/95 text-[#6D28D9] px-2.5 py-1 rounded-lg text-[11px] font-mono font-extrabold shadow-2xs">
                Chế độ Luyện tập · Giải thích tức thì
              </div>
            </div>

            <div class="rounded-2xl bg-white text-slate-900 p-4 space-y-3 shadow-xs">
              <p class="text-xs sm:text-sm font-extrabold text-slate-900">
                Câu hỏi: Độ phức tạp tìm kiếm xấu nhất trên cây AVL có n nút là?
              </p>
              <div class="grid grid-cols-2 gap-2">
                <button
                  v-for="(option, idx) in QUIZ_OPTIONS"
                  :key="option"
                  type="button"
                  :class="`px-3 py-2 rounded-xl border text-left text-xs font-semibold transition-all cursor-pointer ${
                    selectedQuizOption === idx && idx === 1
                      ? 'bg-emerald-50 border-emerald-500 text-emerald-900 font-bold'
                      : selectedQuizOption === idx && idx !== 1
                        ? 'bg-rose-50 border-rose-400 text-rose-900 font-bold'
                        : 'bg-[#F3F4F6] border-slate-200 text-slate-700 hover:border-[#7C3AED]/40'
                  }`"
                  @click="selectedQuizOption = idx"
                >
                  {{ option }}
                </button>
              </div>
              <p
                :class="`text-xs px-3 py-2 rounded-xl border ${
                  selectedQuizOption === 1
                    ? 'bg-emerald-50/90 border-emerald-200 text-emerald-800'
                    : 'bg-amber-50/90 border-amber-200 text-amber-800'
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

          <div class="lg:col-span-7 rounded-3xl bg-white border border-slate-200/90 p-6 sm:p-8 shadow-2xs flex flex-col justify-between gap-6">
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div class="flex items-start gap-3">
                <Target class="w-6 h-6 text-[#7C3AED] shrink-0 mt-0.5" />
                <div>
                  <h3 class="text-lg sm:text-xl font-extrabold text-slate-900">
                    Lộ trình Tự học AI &amp; Đồng hồ Cảnh báo Tiến độ
                  </h3>
                  <p class="text-xs sm:text-sm text-slate-500 mt-0.5">
                    AI chia nhỏ mục tiêu ôn tập theo ngày thi; bấm vào từng chặng để thử đánh dấu hoàn thành:
                  </p>
                </div>
              </div>
              <span class="px-3 py-1 rounded-xl bg-[#EDE9FE] text-xs font-mono font-extrabold text-[#6D28D9] shrink-0 self-start">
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
                      ? 'bg-[#EDE9FE]/55 border-[#7C3AED]/30'
                      : 'bg-[#F3F4F6]/70 border-slate-200/80 hover:border-[#7C3AED]/40'
                  }`"
                  @click="toggleTask(idx)"
                >
                  <CheckCircle2
                    :class="`w-5 h-5 shrink-0 ${
                      completedTasks[idx] ? 'text-emerald-600' : 'text-slate-300'
                    }`"
                  />
                  <div class="min-w-0 flex-1">
                    <p
                      :class="`text-xs sm:text-sm font-bold truncate ${
                        completedTasks[idx] ? 'text-slate-500 line-through' : 'text-slate-800'
                      }`"
                    >
                      {{ task.title }}
                    </p>
                    <p class="text-[11px] font-mono text-slate-500">{{ task.meta }}</p>
                  </div>
                </button>
              </div>

              <div class="md:col-span-5 rounded-2xl bg-[#EDE9FE]/65 border border-[#7C3AED]/20 p-3.5 flex flex-col justify-between gap-3">
                <div class="rounded-xl overflow-hidden border border-white bg-white shadow-2xs">
                  <img
                    :src="mastery3dImg"
                    alt="Minh họa 3D đồng hồ tiến độ và bậc thang chinh phục mục tiêu học tập"
                    class="w-full h-32 object-cover"
                  />
                </div>

                <div class="space-y-1.5">
                  <p class="text-[11px] font-mono font-bold uppercase tracking-wider text-[#6D28D9]">
                    TÍN HIỆU ĐỒNG HỒ HẠN NỘP &amp; LỊCH THI
                  </p>
                  <div class="space-y-1.5">
                    <div class="flex items-center gap-2 bg-white rounded-xl px-2.5 py-1.5 border border-slate-200/70">
                      <Clock class="w-4 h-4 text-emerald-600 shrink-0" />
                      <span class="text-[11px] font-bold text-slate-700">Xanh: An toàn, chủ động làm</span>
                    </div>
                    <div class="flex items-center gap-2 bg-white rounded-xl px-2.5 py-1.5 border border-slate-200/70">
                      <Clock class="w-4 h-4 text-amber-500 shrink-0" />
                      <span class="text-[11px] font-bold text-slate-700">Vàng: Chú ý, cần làm ngay</span>
                    </div>
                    <div class="flex items-center gap-2 bg-white rounded-xl px-2.5 py-1.5 border border-slate-200/70">
                      <Clock class="w-4 h-4 text-rose-600 shrink-0" />
                      <span class="text-[11px] font-bold text-slate-700">Đỏ: Khẩn cấp / Đã trễ hạn</span>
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
        <div class="lg:col-span-5 rounded-3xl bg-white border border-slate-200/90 p-6 sm:p-7 shadow-2xs flex flex-col justify-between gap-5">
          <div class="space-y-1.5">
            <div class="inline-flex items-center gap-2 text-xs font-mono font-bold uppercase tracking-wider text-[#7C3AED]">
              <Zap class="w-4 h-4 text-[#7C3AED]" />
              <span>GÓI DỊCH VỤ MINH BẠCH</span>
            </div>
            <h2 class="text-xl font-extrabold text-slate-900">
              Khởi đầu miễn phí, nâng cấp Pro khi cần mở rộng AI
            </h2>
            <p class="text-xs sm:text-sm text-slate-500 leading-relaxed">
              Tất cả người học đều có thể sử dụng đầy đủ 6 phân hệ cốt lõi ngay khi tạo tài khoản.
            </p>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div class="rounded-2xl bg-[#F3F4F6] border border-slate-200/80 p-4 space-y-1.5">
              <p class="text-xs font-mono font-bold text-slate-500 uppercase">Gói Free</p>
              <p class="text-base font-extrabold text-slate-900">Miễn phí mặc định</p>
              <p class="text-xs text-slate-600 leading-relaxed">
                Quản lý môn học, lưu trữ tài liệu, hỏi đáp RAG &amp; luyện đề theo hạn mức ngày.
              </p>
            </div>
            <div class="rounded-2xl bg-[#EDE9FE]/75 border border-[#7C3AED]/30 p-4 space-y-1.5">
              <p class="text-xs font-mono font-bold text-[#6D28D9] uppercase">EduSense Pro</p>
              <p class="text-base font-extrabold text-[#6D28D9]">Mở rộng hạn ngạch AI</p>
              <p class="text-xs text-slate-700 leading-relaxed">
                Tăng giới hạn lượt gọi LLM, token mỗi ngày &amp; thanh toán kích hoạt nhanh qua QR.
              </p>
            </div>
          </div>
        </div>

        <div class="lg:col-span-7 rounded-3xl bg-gradient-to-br from-[#6D28D9] via-[#7C3AED] to-[#4C1D95] text-white p-6 sm:p-8 lg:p-9 shadow-sm grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
          <div class="md:col-span-7 space-y-3">
            <p class="text-xs font-mono uppercase tracking-widest text-[#EDE9FE]">
              BẮT ĐẦU HÀNH TRÌNH TỰ HỌC TRỰC TUYẾN
            </p>
            <h2 class="text-2xl sm:text-3xl font-extrabold tracking-tight leading-tight">
              Kiến tạo không gian tri thức thông minh của riêng bạn ngay hôm nay.
            </h2>
            <p class="text-xs sm:text-sm text-[#EDE9FE]/90 leading-relaxed">
              Tạo tài khoản miễn phí trong 30 giây hoặc đăng nhập vào hệ thống để tiếp tục lộ trình học tập cùng trợ lý AI.
            </p>
            <div class="pt-2 flex flex-wrap items-center gap-3">
              <button
                type="button"
                class="inline-flex items-center gap-2 px-5 py-3 rounded-2xl bg-white text-[#6D28D9] hover:bg-[#EDE9FE] text-sm font-extrabold shadow-xs transition-all cursor-pointer"
                @click="handlePrimaryAction"
              >
                <span>
                  {{ authStore.isAuthenticated ? 'Vào Bảng điều khiển' : 'Bắt đầu học miễn phí' }}
                </span>
                <ArrowRight class="w-4 h-4" />
              </button>
              <button
                type="button"
                class="inline-flex items-center gap-2 px-4 py-3 rounded-2xl bg-[#5B21B6]/70 hover:bg-[#5B21B6] border border-white/25 text-white text-sm font-bold transition-all cursor-pointer"
                @click="handleSecondaryAuthAction"
              >
                <span>
                  {{ authStore.isAuthenticated ? 'Khám phá Khóa học' : 'Đăng nhập vào hệ thống' }}
                </span>
              </button>
            </div>
          </div>

          <div class="md:col-span-5">
            <div class="rounded-2xl overflow-hidden border border-white/25 bg-[#4C1D95]/60 shadow-sm p-2 space-y-2">
              <img
                :src="hero3dImg"
                alt="Không gian học tập thông minh 3D EduSense"
                class="w-full h-36 object-cover rounded-xl"
              />
              <div class="flex items-center justify-between px-1.5 py-0.5 text-[11px] font-mono text-[#EDE9FE]">
                <span>6 Phân hệ Tích hợp</span>
                <span>100% Trực tuyến</span>
              </div>
            </div>
          </div>
        </div>
      </section>
    </main>

    <!-- Minimal Brand Footer -->
    <footer class="bg-white border-t border-slate-200/80 mt-8">
      <div class="max-w-[var(--page-max-width)] mx-auto px-4 sm:px-7 lg:px-[4.5rem] py-6 flex flex-col sm:flex-row items-center justify-between gap-4">
        <div class="flex items-center gap-3">
          <div class="w-8 h-8 bg-[#7C3AED] rounded-xl flex items-center justify-center shadow-2xs">
            <svg class="w-4 h-4 text-white" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
              <path d="M12 2L15.09 8.26L22 9.27L17 14.14L18.18 21.02L12 17.77L5.82 21.02L7 14.14L2 9.27L8.91 8.26L12 2Z" />
            </svg>
          </div>
          <div class="flex flex-col">
            <span class="text-base font-bold tracking-tight text-slate-800 leading-none">
              EduSense
            </span>
            <span class="text-[9px] font-bold tracking-widest text-[#7C3AED] uppercase mt-0.5">
              STUDY BUDDY
            </span>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-5 text-xs font-semibold text-slate-600">
          <button type="button" class="hover:text-[#7C3AED] cursor-pointer" @click="scrollToSection('hero-bento')">
            Khởi đầu
          </button>
          <button type="button" class="hover:text-[#7C3AED] cursor-pointer" @click="scrollToSection('story-bento')">
            Tri thức AI &amp; RAG
          </button>
          <button type="button" class="hover:text-[#7C3AED] cursor-pointer" @click="scrollToSection('product-bento')">
            Luyện tập &amp; Lộ trình
          </button>
          <RouterLink to="/login" class="hover:text-[#7C3AED]">
            Đăng nhập
          </RouterLink>
          <RouterLink to="/register" class="hover:text-[#7C3AED]">
            Đăng ký miễn phí
          </RouterLink>
        </div>

        <p class="text-xs text-slate-400">
          EduSense © {{ currentYear }} — Nền tảng tự học trực tuyến thông minh dành cho mọi người muốn học.
        </p>
      </div>
    </footer>
  </div>
</template>
