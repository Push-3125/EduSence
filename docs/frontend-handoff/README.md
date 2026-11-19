# EduSense — Frontend Handoff Package for Google AI Studio

> **Bộ Tài liệu Đặc tả Nghiệp vụ, Kiến trúc Bento Grid & Đối chiếu Kỹ thuật Xây dựng lại Toàn bộ Giao diện Frontend**  
> *Được biên soạn bởi Senior Business Analyst & System Analyst — Dành cho Google AI Studio & AI Coding Agents.*

---

## 1. Giới thiệu Bộ tài liệu & Design System Chính Thức

Thư mục `docs/frontend-handoff/` chứa bộ tài liệu đặc tả toàn diện về sản phẩm **EduSense — Nền tảng Trợ lý Tự học Cá nhân Thông minh (AI Self-Study & Lifelong Learning Assistant)** dành cho **mọi người muốn học** (học sinh phổ thông ôn thi, sinh viên đại học, người đi làm tự nâng cao kỹ năng, ôn thi chứng chỉ nghề nghiệp hoặc người tự học độc lập).  

Bộ tài liệu này được thiết kế theo chuẩn độc lập hoàn toàn (Self-contained Specification), cho phép **Google AI Studio** hoặc bất kỳ kỹ sư/AI coding agent nào có thể xây dựng lại mới 100% toàn bộ giao diện Web Frontend mà **không cần phải đọc lại mã nguồn Backend hay cơ sở dữ liệu**.

### Design System Chính Thức: Phương án 1 – Modern Purple & Minimal

> [!IMPORTANT]
> **NGUYÊN TẮC THIẾT KẾ CỐT LÕI (CORE DESIGN PRINCIPLE)**:
> 1. **CHỈ QUY ĐỊNH MÀU SẮC CHÍNH THỨC**: Hệ thống chỉ quy định bảng màu thương hiệu (Phương án 1 — Modern Purple & Minimal) và Tỷ lệ vàng phân bổ 70-20-10 để giữ tính nhất quán nhận diện.
> 2. **LAYOUT TỰ DO SÁNG TẠO (LAYOUT FREEDOM)**: Tài liệu **HOÀN TOÀN KHÔNG ÁP ĐẶT CỐ ĐỊNH** một khuôn mẫu layout duy nhất. Kỹ sư Frontend và Google AI Studio được **hoàn toàn tự do sáng tạo, tùy biến và thiết kế bố cục** (sắp đặt vị trí thẻ, phân chia lưới cột, luồng giao diện), miễn là:
>    - **Phù hợp hoàn hảo với sản phẩm E-Learning / Tự học thông minh**: Đảm bảo không gian học tập tập trung, thoáng đãng, dễ đọc tài liệu dài, êm mắt.
>    - **Bento UI là gợi ý kiến trúc xuất sắc**: Khuyến nghị sử dụng các thẻ card modular bo góc vừa phải (`rounded-xl` / `rounded-2xl`), shadow nhẹ, hạn chế đường viền dày và tránh lạm dụng gradient.
>    - Đầy đủ tính năng, dữ liệu kết nối API và 4 trạng thái tương tác đã đặc tả.

Hệ thống đã chốt chính thức **Phương án 1 – Modern Purple & Minimal** làm chuẩn thiết kế thống nhất:

#### Bảng màu chính thức (Official Palette):
| Vai trò (Role) | Mã màu Hex | Lớp Tailwind CSS | Mục đích sử dụng |
|---|:---:|---|---|
| **Primary** | **`#7C3AED`** | `bg-[#7C3AED]` / `text-[#7C3AED]` | Màu thương hiệu chính, nút CTA, active state, AI badge |
| **Deep Purple** | **`#6D28D9`** | `hover:bg-[#6D28D9]` | Hover nút chính, text nhấn mạnh, viền active |
| **Light Lavender** | **`#EDE9FE`** | `bg-[#EDE9FE]` / `text-[#7C3AED]` | Nền chip trích dẫn (citations), tag danh mục, quote AI |
| **Background** | **`#F3F4F6`** | `bg-[#F3F4F6]` | Nền canvas toàn bộ ứng dụng |
| **Text / Heading** | **`#334155`** | `text-[#334155]` | Toàn bộ tiêu đề H1/H2/H3 và chữ nội dung đọc |
| **Card / Surface** | **`#FFFFFF`** | `bg-white` | Nền thẻ Bento Card, modal dialogs, panel nổi |

#### Quy tắc phân bổ màu sắc 70 – 20 – 10:
- **70%**: Trắng (`#FFFFFF`) và xám nhạt (`#F3F4F6`) — chiếm phần lớn không gian nền canvas và mặt thẻ card.
- **20%**: Tím nhạt (`#EDE9FE`) và các màu trung tính (`#334155`, `#94A3B8`) — cấu trúc, tiêu đề, tag và chip.
- **10%**: Tím đậm (`#7C3AED`, `#6D28D9`) và màu nhấn — nút bấm hành động chính (Primary CTA), trạng thái kích hoạt và thanh tiến trình.

#### Phong cách Bento UI Tinh gọn:
- **Card bo góc vừa phải**: Sử dụng `rounded-xl` (12px) hoặc `rounded-2xl` (16px).
- **Khoảng trắng thoáng**: Bố cục rộng rãi, padding bên trong `p-6`, khoảng cách giữa các thẻ `gap-6`.
- **Shadow nhẹ nhàng**: Sử dụng bóng đổ siêu mềm `box-shadow: 0 1px 3px 0 rgba(0,0,0,0.04)`.
- **Hạn chế đường viền**: Không dùng border dày, chỉ dùng viền siêu nhạt `border border-gray-100` hoặc borderless.
- **Tránh gradient quá nhiều**: Giữ các mảng màu phẳng đơn sắc sạch sẽ, tinh tế; không dùng gradient cầu vồng loè loẹt.

---

## 2. Cấu trúc Tài liệu & Thư mục Dự án

```
docs/
├── swagger.json                           # Hợp đồng API Swagger chính thức (87 endpoints Backend thực tế)
└── frontend-handoff/                      # Thư mục bộ tài liệu bàn giao Frontend
    ├── README.md                          # Tài liệu tổng hợp & Hướng dẫn Google AI Studio (File này)
    ├── 01-product-overview.md             # Tầm nhìn, đối tượng "người muốn học", giá trị cốt lõi & module
    ├── 02-feature-specification.md        # Đặc tả chi tiết từng tính năng, ma trận trạng thái thực tế & hành vi
    ├── 03-user-flows.md                   # Sơ đồ Mermaid luồng thao tác người dùng (Onboarding, Ingestion, RAG...)
    ├── 04-business-rules.md               # Quy tắc nghiệp vụ, phân quyền, hạn ngạch token & thanh toán VietQR
    ├── 05-ai-rag-specification.md         # Đặc tả kiến trúc AI, nhúng vector pgvector, RAG chat & chấm thi
    ├── 06-data-structure.md               # Sơ đồ ERD, từ điển 22+ bảng dữ liệu & ánh xạ theo màn hình
    ├── 07-frontend-page-specification.md  # Bố cục Bento Grid, thành phần UI & 4 trạng thái cho toàn bộ 18 màn hình
    ├── 08-api-integration-mapping.md      # Bảng đối chiếu 117 endpoints API với các chức năng giao diện
    ├── 09-ui-ux-requirements.md           # Chuẩn Phương án 1: Modern Purple & Minimal, Quy tắc 70-20-10, Bento UI
    └── 10-discrepancies-and-status-matrix.md # Báo cáo đối chiếu 14 mâu thuẫn Swagger vs FE vs BE; Ma trận Trạng thái
```

### Bảng tóm tắt nội dung từng tài liệu:

| Thứ tự | Tệp tài liệu | Trọng tâm nội dung | Đối tượng tham khảo chính |
|:---:|---|---|---|
| **01** | [01-product-overview.md](./01-product-overview.md) | Mục tiêu sản phẩm, Người tự học & Người muốn học, Giá trị cốt lõi, Phương án 1 Modern Purple & Minimal. | Product Manager, Lead Designer |
| **02** | [02-feature-specification.md](./02-feature-specification.md) | Bảng Ma trận trạng thái tính năng, 25 chức năng chi tiết, input/output, điểm chưa triển khai. | Business Analyst, Frontend Dev |
| **03** | [03-user-flows.md](./03-user-flows.md) | 8 luồng người dùng End-to-End kèm biểu đồ Mermaid sequence & flowchart. | UX Designer, Frontend Dev |
| **04** | [04-business-rules.md](./04-business-rules.md) | Bất biến hệ thống, JWT 15p, phân quyền RBAC, hạn ngạch token, VietQR Napas 247. | System Analyst, Security Engineer |
| **05** | [05-ai-rag-specification.md](./05-ai-rag-specification.md) | Quy trình RAG, Google Gemini AI & pgvector 768 chiều, trích dẫn citations. | AI Engineer, Fullstack Dev |
| **06** | [06-data-structure.md](./06-data-structure.md) | Sơ đồ ERD quan hệ thực thể, từ điển dữ liệu 22 bảng Postgres. | Database Architect, Frontend Dev |
| **07** | [07-frontend-page-specification.md](./07-frontend-page-specification.md) | Chi tiết 18 màn hình: Cấu trúc Bento Grid, thẻ modular bo góc vừa phải, 4 trạng thái tương tác. | UI Designer, Frontend Dev |
| **08** | [08-api-integration-mapping.md](./08-api-integration-mapping.md) | Ma trận đầy đủ API theo chuẩn Swagger (Method, Path, Request, Response, Auth). | Integration Engineer, QA |
| **09** | [09-ui-ux-requirements.md](./09-ui-ux-requirements.md) | Design System chính thức: Modern Purple & Minimal, Tỷ lệ 70-20-10, Bento UI, WCAG 2.2 AA. | UI/UX Designer, CSS Specialist |
| **10** | [10-discrepancies-and-status-matrix.md](./10-discrepancies-and-status-matrix.md) | Báo cáo đối chiếu 14 mâu thuẫn giữa Swagger, FE cũ và BE runtime; Ma trận Hoàn thiện/Đang làm/Chưa có. | Lead Dev, System Analyst |

---

## 3. Tóm tắt Điểm Kỹ thuật & Bảng Mâu thuẫn Cần Lưu Ý

Khi Google AI Studio sinh mã nguồn, **bắt buộc tuân thủ các quy tắc sau** để không gặp lỗi 422 hoặc sai lệch logic:

```
┌────────────────────────────────────────────────────────────────────────────────────────────────┐
│                   QUY TẮC BẤT BIẾN KHI SINH MÃ NGUỒN FRONTEND CHO EDUSENSE                     │
├────┬─────────────────────────────┬─────────────────────────────────────────────────────────────┤
│ 1  │ Đăng nhập (/auth/login)     │ BẮT BUỘC gửi { email, password } (KHÔNG DÙNG username)      │
├────┼─────────────────────────────┼─────────────────────────────────────────────────────────────┤
│ 2  │ Refresh & Logout Token      │ BẮT BUỘC gửi Body { refresh_token: "<token>" }              │
├────┼─────────────────────────────┼─────────────────────────────────────────────────────────────┤
│ 3  │ Thông tin người dùng (/me)  │ Đọc trường user.current_plan_code (KHÔNG ĐỌC user.plan)     │
├────┼─────────────────────────────┼─────────────────────────────────────────────────────────────┤
│ 4  │ Phân trang (Pagination)     │ Dùng query params skip và limit: skip = (page - 1) * limit  │
├────┼─────────────────────────────┼─────────────────────────────────────────────────────────────┤
│ 5  │ Danh sách dữ liệu           │ Mảng danh sách nằm trong data.items (hoặc data + meta)      │
├────┼─────────────────────────────┼─────────────────────────────────────────────────────────────┤
│ 6  │ Tìm kiếm môn học (/courses) │ Backend KHÔNG CÓ param search. FE mới phải lọc Client-side  │
├────┼─────────────────────────────┼─────────────────────────────────────────────────────────────┤
│ 7  │ Theo dõi Job nền (/jobs)    │ Đọc job.id, job.progress_percent (0-100) và result_payload  │
├────┼─────────────────────────────┼─────────────────────────────────────────────────────────────┤
│ 8  │ Cấu trúc Lỗi Runtime        │ Lỗi runtime trả về { success: false, error: { message } }   │
├────┼─────────────────────────────┼─────────────────────────────────────────────────────────────┤
│ 9  │ Tạo QR & Trạng thái TT      │ POST /payments/create-qr và GET /payments/{payment_id}/status│
├────┼─────────────────────────────┼─────────────────────────────────────────────────────────────┤
│ 10 │ Tiến độ & Gói cước          │ GET /progress/dashboard và GET /subscriptions/current       │
│    │                             │ (Lưu ý: Chưa có API số lượt AI đã dùng; banner quota ≥ 80%  │
│    │                             │ chưa có API cấp dữ liệu).                                   │
└────┴─────────────────────────────┴─────────────────────────────────────────────────────────────┘
```

---

## 4. Hướng dẫn Từng bước cho Google AI Studio (Prompting Pipeline)

Khi sử dụng Google AI Studio (Gemini 1.5 Pro / Gemini 2.0 Flash / Gemini 2.0 Pro) để sinh mã nguồn giao diện, hãy áp dụng quy trình 4 giai đoạn sau:

### Giai đoạn 1: Nạp Ngữ cảnh Nền tảng (System Instruction)
Gửi System Instruction chuẩn cho Google AI Studio:
```
Bạn là Senior Frontend Architect chuyên sâu về Vue 3, TypeScript và Tailwind CSS.
Nhiệm vụ của bạn là tái xây dựng Frontend cho hệ thống EduSense — Nền tảng tự học thông minh cho mọi người muốn học.

QUY TẮC CỐT LÕI (TUÂN THỦ 100% THEO DESIGN SYSTEM CHÍNH THỨC & RUNTIME BACKEND):
1. BẢNG MÀU CHÍNH THỨC (PHƯƠNG ÁN 1: MODERN PURPLE & MINIMAL):
   - Primary: #7C3AED (Nút CTA chính, active navigation, huy hiệu AI).
   - Deep Purple: #6D28D9 (Hover nút chính, text nhấn mạnh, active focus).
   - Light Lavender: #EDE9FE (Nền chip trích dẫn, tag phân loại, quote AI).
   - Background: #F3F4F6 (Nền canvas toàn bộ ứng dụng).
   - Text / Heading: #334155 (Tiêu đề và nội dung đọc - Slate 700).
   - Card / Surface: #FFFFFF (Nền thẻ Bento, modal, panel).
2. QUY TẮC TỶ LỆ VÀNG 70 - 20 - 10:
   - 70%: Trắng (#FFFFFF) và xám nhạt (#F3F4F6).
   - 20%: Tím nhạt (#EDE9FE) và các màu trung tính (#334155).
   - 10%: Tím đậm (#7C3AED / #6D28D9) và màu nhấn.
3. LAYOUT TỰ DO THIẾT KẾ (KHUYẾN NGHỊ BENTO UI):
   - Bạn được hoàn toàn tự do thiết kế, tùy biến và sắp đặt layout theo tư duy thẩm mỹ riêng, miễn là phù hợp hoàn hảo với sản phẩm E-Learning / Nền tảng tự học (khoảng trắng thoáng đãng, dễ tập trung đọc tài liệu dài, responsive mượt mà).
   - Khuyến nghị phong cách Bento UI tinh gọn: Thẻ card bo góc vừa phải (rounded-xl 12px hoặc rounded-2xl 16px), inner padding thoáng đãng p-6, shadow nhẹ tự nhiên (box-shadow: 0 1px 3px rgba(0,0,0,0.04)), hạn chế đường viền dày và tuyệt đối tránh dùng gradient quá nhiều.
4. ĐỐI TƯỢNG NGƯỜI DÙNG: Phục vụ mọi người muốn học (học sinh, sinh viên, người ôn thi chứng chỉ, chuyên gia nghiên cứu).
5. ĐĂNG NHẬP & PHIÊN TOKEN:
   - LoginRequest bắt buộc gửi { email, password } (KHÔNG DÙNG username).
   - RefreshRequest và LogoutRequest đều bắt buộc gửi Body { refresh_token: "<token>" }.
   - Dữ liệu người dùng (/auth/me) dùng trường current_plan_code ('free' | 'pro'), KHÔNG PHẢI plan.
6. PHÂN TRANG & KHUNG DỮ LIỆU:
   - Phân trang dùng query params skip và limit: skip = (page - 1) * limit.
   - Trích xuất mảng dữ liệu qua response.data.data.items hoặc response.data.data.
7. TÌM KIẾM MÔN HỌC (COURSES):
   - GET /api/v1/courses không có param search. Ô tìm kiếm tại FE thực hiện Client-side filter.
8. THEO DÕI TÁC VỤ NỀN (JOBS):
   - GET /api/v1/jobs/{job_id} trả về JobDTO gồm id, progress_percent (0-100 để vẽ thanh tiến trình) và result_payload.
9. ĐẦY ĐỦ 4 TRẠNG THÁI: Loading (Skeleton Shimmer), Empty (Icon + CTA button), Error (Toast), Success (Toast). Không bao giờ dùng mock data ảo.
```

### Giai đoạn 2: Khởi tạo Lớp Dịch vụ API & Store (API Client & Auth Store)
- Nạp file `04-business-rules.md`, `08-api-integration-mapping.md` và `10-discrepancies-and-status-matrix.md`.
- Yêu cầu Google AI Studio:
  *"Hãy tạo `src/api/client.ts` chứa cấu hình Axios kèm interceptor tự động refresh token khi nhận 401 (gửi body `{ refresh_token }`), xử lý envelope lỗi chuẩn `{ success: false, error: { message } }`, và `src/stores/auth.ts` lưu `access_token`, `refresh_token` và `user`."*

### Giai đoạn 3: Khởi tạo Bố cục Bento Grid & Shell Ứng dụng
- Nạp file `07-frontend-page-specification.md` và `09-ui-ux-requirements.md`.
- Yêu cầu Google AI Studio:
  *"Hãy sinh mã nguồn cho `AppLayout.vue` gồm thanh Sidebar điều hướng dạng Mini-rail hoặc Drawer, Header chứa thanh tìm kiếm, chuông thông báo, Quota badge và Menu tài khoản, trên nền canvas xám `#F3F4F6` với thẻ trắng `#FFFFFF` và text `#334155` theo phong cách Bento UI tối giản."*

### Giai đoạn 4: Sinh mã nguồn từng Màn hình Cụ thể theo Bento Grid
Ví dụ sinh màn hình **Dashboard học tập**:
- Nạp tài liệu: `07-frontend-page-specification.md` (Màn hình 1: `DashboardView.vue`), `09-ui-ux-requirements.md` (Design System Phương án 1), và `08-api-integration-mapping.md` (Module `progress`, `calendar`, `subscriptions`).
- Lệnh Prompt mẫu:
  ```
  Dựa trên đặc tả màn hình DashboardView.vue trong file 07-frontend-page-specification.md:
  1. Xây dựng component DashboardView.vue hoàn chỉnh (<script setup lang="ts">) theo kiến trúc Bento Grid 12 cột (grid grid-cols-12 gap-6) với Tailwind CSS.
  2. Áp dụng bảng màu Phương án 1 (Modern Purple & Minimal): Nền canvas #F3F4F6, các thẻ card #FFFFFF bo góc rounded-2xl với shadow nhẹ, text màu #334155, nút chính tím #7C3AED, tag tím nhạt #EDE9FE.
  3. Thẻ 1 (col-span-8): Hero Workspace hiển thị tiến độ học tập và nút thao tác nhanh.
  4. Thẻ 2 (col-span-4): Quick AI Tutor Hub mini chat với Google Gemini AI Assistant.
  5. Thẻ 3 (col-span-4): Hạn chót & Lịch thi đếm ngược khẩn cấp.
  6. Thẻ 4 (col-span-4): Chuỗi học tập Streak & điểm TB.
  7. Thẻ 5 (col-span-4): Thẻ thông tin gói cước và số ngày còn lại lấy từ GET /api/v1/subscriptions/current.
  8. Tích hợp API: GET /api/v1/progress/dashboard, GET /api/v1/calendar, GET /api/v1/subscriptions/current.
  9. Xử lý đầy đủ Skeleton loading và Empty state khi người học chưa có dữ liệu. Tuyệt đối không hardcode dữ liệu giả.
  ```

---

## 5. Bảng Tiêu chí Kiểm định Nghiệm thu (Verification Checklist)

Mỗi màn hình do Google AI Studio tạo ra cần được kiểm tra đối chiếu theo các tiêu chí sau trước khi bàn giao:

- [ ] **Bảng màu Chuẩn (Phương án 1)**: Đúng 6 màu: Primary `#7C3AED`, Deep `#6D28D9`, Lavender `#EDE9FE`, Canvas `#F3F4F6`, Text `#334155`, Card `#FFFFFF`.
- [ ] **Tỷ lệ 70 – 20 – 10**: 70% Trắng/Xám, 20% Tím nhạt/Slate, 10% Tím đậm nhấn. Không lạm dụng gradient.
- [ ] **Bố cục Phù hợp E-Learning**: Các thẻ card modular bo góc `rounded-xl` hoặc `rounded-2xl`, khoảng trắng thoáng `p-6` và `gap-6`, shadow nhẹ nhàng.
- [ ] **Khớp API Payload**:
  - Đăng nhập: Gửi `{ email, password }` (không gửi `username`).
  - Refresh / Logout: Gửi Body `{ refresh_token: "<token>" }`.
  - Môn học: Gửi `status`, `semester`, `academic_year`, `skip`, `limit` (không gửi param `search`).
  - Thanh toán: Gửi `POST /api/v1/payments/create-qr` và polling `GET /api/v1/payments/{payment_id}/status`.
- [ ] **Khớp DTO Response**:
  - Dữ liệu người dùng: Đọc `user.current_plan_code` (không đọc `user.plan`).
  - Tác vụ nền: Đọc `job.id` và `job.progress_percent` (0-100) để cập nhật thanh tiến trình.
- [ ] **Xác thực Token**: Có gắn header `Authorization: Bearer <token>` vào request bảo vệ.
- [ ] **Xử lý Khung phản hồi Danh sách**: Trích xuất mảng dữ liệu qua `response.data.data.items` (hoặc `response.data.data`) và phân trang qua `skip`, `limit`.
- [ ] **Xử lý Lỗi chuẩn hóa**: Trích xuất thông điệp lỗi qua `err.response?.data?.error?.message`.
- [ ] **Trạng thái Trống (Empty State)**: Khi dữ liệu rỗng `[]`, hiển thị icon + thông điệp + nút hành động (CTA), không để trắng và không render dữ liệu giả lập.
- [ ] **Trạng thái Tải (Loading State)**: Hiển thị hiệu ứng Skeleton nhấp nháy mô phỏng đúng tỷ lệ thẻ Bento.
- [ ] **Khả năng Responsive**: Co giãn mượt mà trên Mobile (1 cột), Tablet (2 cột) và Desktop (Lưới Bento 12 cột).
