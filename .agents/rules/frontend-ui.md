---
trigger: glob
globs: "frontend/src/**/*.vue, frontend/src/**/*.ts, frontend/src/**/*.js"
description: "EduSense frontend and UI implementation standards (integrating taste-skill, addy-agent-skills, better-ui, better-accessibility, shadcn-vue, and modern-web-guidance)"
---

# EduSense Frontend Engineering & UI Standards

Tất cả các tác vụ phát triển giao diện (UI) và mã nguồn Frontend trong dự án EduSense phải tuân thủ nghiêm ngặt 5 bộ tiêu chuẩn sau:

## 1. Kiến trúc Vue 3 & TypeScript (`addy-agent-skills` & `shadcn-vue`)
- **Strict Typing**: 100% mã mới viết bằng Vue 3 Single File Components (`<script setup lang="ts">`) với TypeScript nghiêm ngặt. Tuyệt đối không dùng `any` (sử dụng `unknown` kèm Type Guards hoặc Interface rõ ràng).
- **Component Architecture**: Tuân thủ chuẩn composition của `shadcn-vue`:
  - Card đầy đủ cấu trúc: `CardHeader` -> `CardTitle` / `CardDescription` -> `CardContent` -> `CardFooter` (không nhét toàn bộ vào CardContent).
  - Dialog / Sheet / Modal luôn phải có `DialogTitle` (dùng `class="sr-only"` nếu ẩn thị giác) để đảm bảo a11y.
  - Sử dụng hàm tiện ích `cn()` để gộp class có điều kiện thay vì viết template literal nối chuỗi thủ công.
  - Thông báo Toast tập trung qua `vue-sonner` (mount `<Toaster />` một lần tại layout gốc).
- **Quản lý dữ liệu**: Tách biệt Mock data và logic trạng thái vào Composables riêng (`frontend/src/composables/`), không nhúng cứng mock data trong template.
- **Spec-driven & TDD**: Luôn viết test (Vitest/Vue Test Utils) cho các luồng tương tác và tính toán logic trước hoặc đồng thời khi tạo component.

## 2. Tiêu chuẩn chống giao diện rập khuôn (`taste-skill` / Anti-AI Slop)
- **Tuyệt đối tuân thủ Design Tokens**: Tham chiếu trực tiếp `docs/DESIGN.md` (Màu chủ đạo `#5B34E6`, canvas `#F9F9FD`, font `Be Vietnam Pro`). Nghiêm cấm hard-code mã màu hex tùy tiện trong SFC components.
- **Loại bỏ AI Slop**: Cấm triệt để:
  - Thẻ card bo góc lồng nhau vô nghĩa (nested card soup).
  - Gradient trang trí tím/hồng tùy tiện không phục vụ phân cấp thông tin.
  - Khối tiêu đề căn giữa 3 dòng rập khuôn kiểu template generic.
  - Icon trang trí thừa thãi không mang ý nghĩa chức năng.
- **Bắt buộc đủ 4 trạng thái UI**: Mọi view/component dữ liệu phải xử lý trọn vẹn: `Loading` (Skeleton), `Empty` (thông điệp hướng dẫn), `Error` (nút retry rõ ràng), và `Success`.

## 3. Tinh chỉnh vi mô bề mặt & Chuyển động (`better-ui`)
- **Toán học bo góc (Concentric Radius)**: Bán kính ngoài phải bằng bán kính trong cộng padding cộng độ dày viền ($R_{outer} = R_{inner} + padding + border$). Với padding $> 24\text{px}$, đối xử như hai bề mặt độc lập.
- **Đổ bóng tạo chiều sâu, viền tạo cấu trúc**: Dùng `box-shadow` nhiều lớp trong suốt để thể hiện độ nổi (elevation), không dùng viền đậm tạo bóng giả. Giữ viền trên separator, bảng, và form input.
- **Căn chỉnh thị giác (Optical Alignment)**: Nút có icon lệch trọng tâm thị giác phải được nudge 1-2px để mắt nhìn cân bằng.
- **Phản hồi tương tác tức thì**:
  - Tương tác tần suất cao (hover dòng, gõ phím, chuyển tab): phản hồi ngay lập tức hoặc transition $\le 150\text{ms}$.
  - Hiệu ứng bấm (Active/Press): scale về `0.96` trong `150ms` với `ease-out` (nút disabled không bao giờ scale).
  - Tôn trọng thuộc tính `prefers-reduced-motion` của người dùng.

## 4. Khả năng tiếp cận & Tương phản (`better-accessibility`)
- **Tương phản chuẩn WCAG 2.2 AA**:
  - Văn bản thông thường: độ tương phản tối thiểu **4.5:1** so với nền.
  - Thành phần UI tương tác & viền input: tối thiểu **3:1** so với nền.
- **Điều hướng phím & Focus State**:
  - Mọi nút, liên kết, input phải có `focus-visible` ring rõ nét (không được `outline: none` mà không có style thay thế).
  - Trật tự tab (tab index) tuân theo đúng thứ tự logic thị giác.
- **Vùng bấm chuẩn**: Kích thước vùng bấm tối thiểu cho tương tác cảm ứng là **$44 \times 44\text{px}$**.
- **Ngữ nghĩa chuẩn**: Dùng thẻ HTML ngữ nghĩa (`<main>`, `<nav>`, `<header>`, `<article>`, `<button>`) thay vì lạm dụng `<div @click>`.

## 5. Web hiện đại & Hiệu năng (`modern-web-guidance`)
- **Bố cục hiện đại**: Sử dụng Flexbox/Grid kết hợp `gap-*`. Tránh sử dụng các tiện ích cũ như `space-x-*` / `space-y-*` vốn gây lỗi layout khi có phần tử ẩn (`hidden`).
- **Tối ưu Core Web Vitals (CWV)**:
  - Khắc phục CLS (Cumulative Layout Shift): Luôn khai báo `aspect-ratio` hoặc kích thước rõ ràng cho ảnh và khung video.
  - Tối ưu LCP: Ưu tiên tải tài nguyên màn hình đầu tiên (above-the-fold), hoãn tải (lazy load) các component bên dưới.
- **Sử dụng API chuẩn hiện đại**: Khai thác Native Dialog/Popover API, View Transitions API và Container Queries khi cần bố cục thích ứng linh hoạt.

