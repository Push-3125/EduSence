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
  { title: 'Tài liệu phân mảnh', text: 'Slide giảng viên tải về Google Drive, ghi chú ở Zalo, bài tập ở LMS.' },
  { title: 'AI ảo tưởng (Hallucination)', text: 'Chatbot công cộng thường trả lời lan man, sai lệch với chuẩn đầu ra môn học.' },
]

const FEATURES = [
  {
    icon: 'calendar_month',
    title: 'Quản lý môn học, bài tập, lịch thi',
    text: 'Hệ thống hóa toàn bộ học phần, deadline và nhắc nhở lịch thi tập trung. Bạn sẽ không còn cảnh quên nộp bài tập lớn lúc 23:59.',
    link: 'Đồng bộ lịch học thông minh',
    highlight: false,
  },
  {
    icon: 'menu_book',
    title: 'Hỏi đáp AI trên tài liệu của bạn, có trích dẫn nguồn',
    text: 'AI đọc hiểu slide, PDF, giáo trình môn học và trả lời bám sát nguồn tài liệu để bạn kiểm chứng.',
    link: 'Trích dẫn từ tài liệu',
    highlight: true,
  },
  {
    icon: 'mail',
    title: 'Theo dõi tiến độ và nhắc deadline qua email',
    text: 'Báo cáo tiến độ học tập trực quan và tự động gửi email nhắc hạn bài tập, lịch thi để bạn luôn chủ động thời gian.',
    link: 'Không bỏ lỡ hạn chót quan trọng',
    highlight: false,
  },
]

const STEPS = [
  { title: 'Thêm môn học và tải tài liệu', text: 'Đăng tải giáo trình, slide bài giảng, đề cương ôn tập dạng PDF/Word. EduSense tự động trích xuất cấu trúc văn bản.' },
  { title: 'Hỏi AI, tóm tắt, tạo câu hỏi ôn tập', text: 'Nhận câu trả lời có căn cứ từ tài liệu, tóm tắt bài giảng và luyện tập trước ngày thi.' },
  { title: 'Theo dõi tiến độ', text: 'Kiểm soát mức độ hoàn thành môn học và tự tin bước vào kỳ thi cùng sự chuẩn bị vững vàng.' },
]

const COMPARISON = [
  ['Hỏi đáp trên tài liệu riêng', 'Có, bám sát tài liệu bạn tải lên', 'Chung chung, có thể thiếu nguồn nếu tài liệu dài', 'Có trích dẫn nguồn nhưng không tối ưu đề cương VN'],
  ['Quản lý môn/bài tập/lịch thi', 'Tích hợp sẵn chuyên sâu cho sinh viên', 'Không hỗ trợ quản lý', 'Phải tự cấu hình thủ công phức tạp'],
  ['Email nhắc deadline', 'Tự động qua email', 'Không có', 'Không có'],
  ['Giao diện tiếng Việt', '100% Tiếng Việt tối ưu văn cảnh ĐH Việt Nam', 'Hỗ trợ dịch thuật đa ngôn ngữ cơ bản', 'Giao diện chính chủ yếu bằng tiếng Anh'],
]

const FAQS = [
  {
    question: 'EduSense có trích dẫn chính xác trang tài liệu bài giảng không?',
    answer: 'Câu trả lời của trợ lý AI được đối chiếu với tài liệu bạn đã tải lên để bám sát nội dung môn học. Hãy kiểm tra lại thông tin quan trọng trước kỳ thi.',
  },
  { question: 'Tôi có thể tải lên những định dạng file nào?', answer: 'EduSense hỗ trợ PDF, DOCX và ảnh (PNG, JPG, WEBP), tối đa 20MB mỗi tệp.' },
  { question: 'Tính năng nhắc nhở deadline qua email hoạt động như thế nào?', answer: 'Hệ thống tự động quét hạn nộp bài tập và lịch thi sắp tới để gửi email nhắc bạn.' },
  { question: 'Sinh viên có thể sử dụng EduSense miễn phí không?', answer: 'Có. Gói miễn phí có hạn mức AI theo ngày, bạn có thể nâng cấp lên gói Pro khi cần thêm.' },
]

const openFaq = ref(0)
const startPath = () => (auth.isAuthenticated ? '/dashboard' : '/register')
</script>

<template>
  <div class="min-h-screen bg-card text-ink">
    <header class="sticky top-0 z-20 bg-card/90 backdrop-blur">
      <div class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
        <AppLogo to="/" />
        <nav class="hidden gap-8 text-sm text-ink-2 md:flex" aria-label="Điều hướng trang giới thiệu">
          <a v-for="item in NAV" :key="item.href" :href="item.href" class="hover:text-ink">{{ item.label }}</a>
        </nav>
        <div class="flex gap-2">
          <RouterLink v-if="!auth.isAuthenticated" to="/login" class="btn btn-soft">Đăng nhập</RouterLink>
          <RouterLink :to="startPath()" class="btn btn-primary">{{ auth.isAuthenticated ? 'Vào trang học tập' : 'Bắt đầu miễn phí' }}</RouterLink>
        </div>
      </div>
    </header>

    <main>
      <section class="bg-surface px-4 pt-16 pb-16 text-center">
        <div class="mx-auto max-w-4xl">
          <span class="chip"><span class="size-1.5 rounded-full bg-primary" />Hệ thống hỗ trợ học tập AI thông minh</span>
          <h1 class="mt-5 text-4xl leading-tight font-bold sm:text-6xl">Trợ lý học tập AI trả lời dựa trên chính tài liệu của bạn</h1>
          <p class="mx-auto mt-5 max-w-2xl text-lg text-ink-2">
            Tập hợp tài liệu bài giảng, quản lý môn học, lịch thi và giải đáp thắc mắc học tập ngay trên giáo trình của bạn.
          </p>
          <div class="mt-8 flex flex-wrap justify-center gap-3">
            <RouterLink :to="startPath()" class="btn btn-primary btn-lg">
              Bắt đầu miễn phí <AppIcon name="arrow_forward" :size="18" />
            </RouterLink>
            <a href="#how" class="btn btn-lg border border-line bg-card text-ink hover:bg-muted">
              <AppIcon name="play_circle" :size="18" class="text-primary" />Xem cách hoạt động
            </a>
          </div>

          <div class="card mx-auto mt-12 max-w-3xl text-left">
            <div class="mb-5 flex flex-wrap items-center gap-3 border-b border-line pb-4">
              <span class="flex size-9 items-center justify-center rounded-full bg-primary-soft text-sm font-semibold text-primary">AI</span>
              <div class="min-w-0 flex-1">
                <p class="text-sm font-semibold">Phòng học AI: Lập trình Cơ sở dữ liệu</p>
                <p class="text-xs text-ink-2">Ví dụ minh họa cách hỏi đáp trên slide bài giảng và giáo trình</p>
              </div>
              <span class="chip chip-success"><span class="size-1.5 rounded-full bg-success" />Đã đồng bộ tài liệu</span>
            </div>
            <div class="flex items-start justify-end gap-3">
              <p class="max-w-lg rounded-2xl bg-inverse px-4 py-3 text-sm text-on-inverse">
                Sự khác biệt cốt lõi giữa khóa chính (Primary Key) và khóa ngoại (Foreign Key) là gì? Có được phép để NULL không thầy?
              </p>
              <span class="flex size-8 shrink-0 items-center justify-center rounded-full bg-muted-strong text-xs font-medium text-ink-2">SV</span>
            </div>
            <div class="mt-4 flex gap-3">
              <span class="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary"><AppIcon name="auto_awesome" :size="16" fill /></span>
              <div class="max-w-xl rounded-2xl bg-muted p-4 text-sm">
                <p class="mb-2">Theo nội dung bài học môn Cơ sở dữ liệu của bạn, điểm khác biệt chính gồm:</p>
                <ul class="list-disc space-y-1 pl-5 text-ink-2">
                  <li><strong class="font-semibold text-ink">Khóa chính:</strong> Định danh duy nhất từng bản ghi, <em>không được chứa giá trị NULL.</em></li>
                  <li><strong class="font-semibold text-ink">Khóa ngoại:</strong> Liên kết tới khóa chính của bảng khác, <em>có thể NULL nếu ràng buộc là tùy chọn.</em></li>
                </ul>
                <p class="mt-3 border-t border-line pt-3 text-xs font-medium tracking-wide text-ink-2 uppercase">Nguồn tài liệu kiểm chứng:</p>
                <div class="mt-2 flex flex-wrap gap-2">
                  <span class="chip"><AppIcon name="description" :size="14" />Slide_Chuong2_ToanVen.pdf</span>
                  <span class="chip"><AppIcon name="description" :size="14" />GiaoTrinh_CSDL_DTU.pdf</span>
                </div>
              </div>
            </div>
            <RouterLink :to="startPath()" class="mt-5 flex items-center justify-between gap-3 rounded-field bg-muted p-2 pl-4 text-sm text-ink-3">
              Lấy ví dụ về bảng SinhVien và LopHoc để minh họa...
              <span class="flex size-8 shrink-0 items-center justify-center rounded-full bg-primary text-on-primary"><AppIcon name="arrow_forward" :size="16" /></span>
            </RouterLink>
          </div>
        </div>
      </section>

      <section class="px-4 py-16">
        <div class="mx-auto grid max-w-6xl items-center gap-8 md:grid-cols-[3fr_2fr]">
          <div>
            <p class="text-xs font-semibold tracking-wide text-primary uppercase">Thách thức học tập hiện tại</p>
            <h2 class="mt-2 text-3xl font-bold">Công cụ phân tán làm giảm hiệu suất tiếp thu của sinh viên</h2>
            <p class="mt-3 text-ink-2">
              Sinh viên thường xuyên quá tải khi phải xoay xở giữa nhiều lịch học rời rạc, ghi chú phân tán và các chatbot AI thông thường không nắm rõ bài giảng trường mình.
            </p>
            <div class="mt-5 grid gap-3 sm:grid-cols-2">
              <div v-for="problem in PROBLEMS" :key="problem.title" class="rounded-field bg-muted p-4">
                <p class="text-sm font-semibold">{{ problem.title }}</p>
                <p class="mt-1 text-xs text-ink-2">{{ problem.text }}</p>
              </div>
            </div>
          </div>
          <div class="rounded-card bg-primary p-8 text-on-primary shadow-cta">
            <p class="text-5xl font-bold">86%</p>
            <p class="mt-2 font-semibold">sinh viên đã dùng AI khi học</p>
            <p class="mt-3 text-sm opacity-90">Thế nhưng, phần lớn sinh viên gặp khó khăn vì câu trả lời của AI chung chung, không bám sát đề cương giảng dạy của trường đại học.</p>
            <span class="mt-4 inline-block rounded-full bg-card/20 px-3 py-1 text-xs">Digital Education Council 2024</span>
          </div>
        </div>
      </section>

      <section id="features" class="scroll-mt-20 bg-surface px-4 py-16">
        <div class="mx-auto max-w-6xl text-center">
          <p class="text-xs font-semibold tracking-wide text-primary uppercase">Giải pháp chuyên biệt</p>
          <h2 class="mt-2 text-3xl font-bold">Ba tính năng nền tảng tạo nên EduSense</h2>
          <p class="mx-auto mt-2 max-w-2xl text-ink-2">Được thiết kế tỉ mỉ xoay quanh chu trình học tập, chuẩn bị bài và thi cử của sinh viên đại học.</p>
          <div class="mt-10 grid gap-6 text-left md:grid-cols-3">
            <article v-for="feature in FEATURES" :key="feature.title" class="card relative flex flex-col" :class="feature.highlight ? 'ring-2 ring-primary-tint' : ''">
              <span v-if="feature.highlight" class="chip absolute -top-3 right-5 bg-primary text-on-primary">Trọng tâm</span>
              <span class="flex size-11 items-center justify-center rounded-full" :class="feature.highlight ? 'bg-primary text-on-primary' : 'bg-primary-soft text-primary'">
                <AppIcon :name="feature.icon" />
              </span>
              <h3 class="mt-5 font-semibold">{{ feature.title }}</h3>
              <p class="mt-3 flex-1 text-sm text-ink-2">{{ feature.text }}</p>
              <p class="mt-5 border-t border-line pt-4 text-xs font-medium text-primary">{{ feature.link }} →</p>
            </article>
          </div>
        </div>
      </section>

      <section id="how" class="mx-auto max-w-6xl scroll-mt-20 px-4 py-16 text-center">
        <p class="text-xs font-semibold tracking-wide text-primary uppercase">Đơn giản & nhanh chóng</p>
        <h2 class="mt-2 text-3xl font-bold">Cách EduSense đồng hành cùng bạn</h2>
        <p class="mt-2 text-ink-2">Chỉ mất vài bước để thiết lập kho tài liệu cho các môn học trong kỳ của bạn.</p>
        <ol class="mt-10 grid gap-6 text-left md:grid-cols-3">
          <li v-for="(item, index) in STEPS" :key="item.title" class="rounded-card bg-muted p-6">
            <span class="text-4xl font-bold text-primary-tint">0{{ index + 1 }}</span>
            <h3 class="mt-3 font-semibold">{{ item.title }}</h3>
            <p class="mt-2 text-sm text-ink-2">{{ item.text }}</p>
          </li>
        </ol>
      </section>

      <section id="compare" class="scroll-mt-20 bg-surface px-4 py-16 text-center">
        <div class="mx-auto max-w-6xl">
          <p class="text-xs font-semibold tracking-wide text-primary uppercase">Khác biệt vượt trội</p>
          <h2 class="mt-2 text-3xl font-bold">Tại sao sinh viên chọn EduSense?</h2>
          <p class="mt-2 text-ink-2">So sánh EduSense với các công cụ chatbot thông thường trên thị trường.</p>
          <div class="mt-10 overflow-x-auto rounded-card bg-card text-left shadow-card">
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
                  <th scope="row" class="bg-transparent font-medium tracking-normal normal-case text-ink">{{ row[0] }}</th>
                  <td class="bg-primary-soft/40 font-medium text-primary-strong">{{ row[1] }}</td>
                  <td class="text-ink-2">{{ row[2] }}</td>
                  <td class="text-ink-2">{{ row[3] }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section id="faq" class="mx-auto max-w-3xl scroll-mt-20 px-4 py-16">
        <p class="text-center text-xs font-semibold tracking-wide text-primary uppercase">Giải đáp thắc mắc</p>
        <h2 class="mt-2 text-center text-3xl font-bold">Hỏi đáp thường gặp</h2>
        <p class="mt-2 text-center text-ink-2">Mọi điều bạn cần biết trước khi bắt đầu học tập cùng EduSense.</p>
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
                <AppIcon :name="openFaq === index ? 'expand_less' : 'expand_more'" class="text-primary" />
              </button>
            </h3>
            <p v-if="openFaq === index" class="px-4 pb-4 text-sm text-ink-2">{{ faq.answer }}</p>
          </div>
        </div>
      </section>

      <section class="mx-auto max-w-6xl px-4 pb-16">
        <div class="rounded-card bg-primary px-6 py-14 text-center text-on-primary shadow-cta">
          <h2 class="mx-auto max-w-xl text-3xl font-bold sm:text-4xl">Nâng cao kết quả học tập cùng EduSense ngay hôm nay</h2>
          <p class="mx-auto mt-3 max-w-xl opacity-90">Tạm biệt nỗi lo ôn thi quá tải và tài liệu phân mảnh. Bắt đầu miễn phí chỉ trong vài bước.</p>
          <RouterLink :to="startPath()" class="btn btn-lg mt-6 bg-card text-primary-strong hover:bg-primary-soft">Bắt đầu miễn phí</RouterLink>
        </div>
      </section>
    </main>

    <footer class="border-t border-line px-4 py-6">
      <div class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 text-xs text-ink-2">
        <div>
          <AppLogo to="/" />
          <p class="mt-1">Trợ lý học tập AI cho sinh viên Việt Nam</p>
        </div>
        <nav class="flex gap-5" aria-label="Liên kết chân trang">
          <a href="#features" class="hover:text-ink">Tính năng</a>
          <a href="#how" class="hover:text-ink">Cách hoạt động</a>
          <a href="#faq" class="hover:text-ink">Hỏi đáp</a>
        </nav>
        <p>© Duy Tan University, Capstone 1 - 2026. All rights reserved.</p>
      </div>
    </footer>
  </div>
</template>
