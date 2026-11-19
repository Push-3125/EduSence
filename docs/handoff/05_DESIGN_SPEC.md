# 05 — Đặc tả Thiết kế & UI/UX (Modern SaaS Design Spec)

> **Định hướng thẩm mỹ:** Modern Academic SaaS (tham khảo sự sắc nét, khoảng trắng và phân cấp thông tin của Linear, Stripe, Vercel, Notion — **không sao chép nguyên mẫu**).
> **Ràng buộc kỹ thuật:** Toàn bộ token định nghĩa trong `frontend/src/assets/main.css` (`@theme` + `:root`). **Tuyệt đối không dùng mã màu hex cứng trong bất kỳ file `.vue` hay `.ts` nào.** Bảo toàn 100% tính năng của `AppearanceView` (`data-theme="dark"`, `data-accent`, `data-contrast="high"`, `data-warm="true"`, `data-motion="reduced"`, `--app-font-scale`, `--app-line-height`).

---

## 1. Hệ thống Design Tokens (`src/assets/main.css`)

### 1.1 Màu sắc ngữ nghĩa (Semantic Colors)

Giữ nguyên tên biến đang dùng trong codebase để không làm gãy class Tailwind hiện có, đồng thời **bổ sung cặp token `warning` và `info`** đang thiếu (Audit U2) và làm dịu độ tương phản viền/bề mặt theo hướng Modern SaaS:

| Nhóm | Token CSS (`@theme`) | Light (Mặc định) | Dark (`[data-theme='dark']`) | Mục đích sử dụng |
|---|---|---|---|---|
| **Primary** | `--color-primary` | `#5b34e6` | `#a08cf8` | Hành động chính (Primary CTA), trạng thái active/focus |
| | `--color-primary-hover` | `#4e28d4` | `#b3a2fa` | Hover trên nút chính |
| | `--color-primary-strong` | `#4300cf` | `#c9beff` | Chữ/icon nhấn trên nền `primary-soft` |
| | `--color-primary-soft` | `#ede8fd` | `#2e2752` | Nền chip active, mục chọn trong sidebar |
| | `--color-primary-tint` | `#e5e0f5` | `#2e2752` | Hover nhẹ trên nền soft |
| | `--color-on-primary` | `#ffffff` | `#14102e` | Chữ trên nền `primary` |
| **Background & Surface** | `--color-surface` | `#f9f9fd` | `#131318` | Nền tổng thể của trang (`<body>`) |
| | `--color-card` | `#ffffff` | `#1d1d24` | Bề mặt thẻ (Card), bảng, modal, sidebar |
| | `--color-muted` | `#f3f3f7` | `#27272f` | Nền ô nhập (input), header bảng, khối phụ |
| | `--color-muted-strong` | `#ededf1` | `#30303a` | Hover của nút phụ, skeleton |
| **Border** | `--color-line` | `#e5e7eb` | `#3a3a45` | Đường kẻ chia khối, viền bảng, viền card (1px) |
| **Text (Ink)** | `--color-ink` | `#1a1c1f` | `#f0f0f4` | Chữ chính (tiêu đề, nội dung) — độ tương phản ≥ 12:1 |
| | `--color-ink-2` | `#484555` | `#c9c4d8` | Chữ phụ (mô tả, nhãn cột, metadata) — ≥ 4.5:1 |
| | `--color-ink-3` | `#6b6878` | `#a5a1b4` | Placeholder, chú thích phụ, trạng thái vô hiệu |
| **Semantic Status** | `--color-success` / `*-soft` | `#047857` / `#d1fae5` | `#6ee7b7` / `#123a2d` | Hoàn thành, đã sẵn sàng (`embedded`), đạt điểm tối đa |
| | `--color-warning` / `*-soft` *(MỚI)* | `#b45309` / `#fef3c7` | `#fbbf24` / `#3b2506` | Sắp đến hạn, môn học có rủi ro (`at_risk`), đang xử lý |
| | `--color-danger` / `*-soft` | `#ba1a1a` / `#ffdad6` | `#ffb4ab` / `#4d1a1a` | Quá hạn, lỗi, khóa tài khoản, hành động xóa |
| | `--color-info` / `*-soft` *(MỚI)* | `#1d4ed8` / `#dbeafe` | `#93c5fd` / `#172554` | Thông tin hệ thống, gợi ý AI, trạng thái đang chờ |

> **Lưu ý về xung đột `docs/DESIGN.md` vs `src/assets/main.css` (xem R-01 trong file 07):**
> `docs/DESIGN.md` dùng hệ tên token Material 3 (`surface-container-lowest`, `on-surface-variant`...) và quy định "No-Line Rule" (không dùng viền 1px). Tuy nhiên, toàn bộ 24 màn hình thực tế trên nhánh `frontend-v2` đã được xây dựng bằng bộ token ngắn gọn trong `src/assets/main.css` (`bg-surface`, `bg-card`, `text-ink`, `border-line`). **Quyết định:** Giữ bộ tên biến trong `src/assets/main.css` làm chuẩn thực thi để không phải sửa hàng nghìn class trong 24 view; tinh chỉnh giá trị radius/shadow/border ngay trong `main.css`.

### 1.2 Typography Scale

- **Font chữ:** `--font-sans: var(--app-font, 'Be Vietnam Pro'), 'Inter', system-ui, sans-serif;` (hỗ trợ đầy đủ dấu tiếng Việt); `--font-mono: 'Roboto Mono', ui-monospace, monospace;` (dùng cho mã môn học, thời gian đếm ngược, token count, latency, số liệu bảng).
- **Cỡ chữ gốc:** `html { font-size: calc(16px * var(--app-font-scale)); }` (tôn trọng cài đặt cỡ chữ của sinh viên).
- **Thang phân cấp bắt buộc:**
  - **Page Title (`h1`):** `text-xl sm:text-2xl font-bold tracking-tight text-ink` (20–24px, chỉ 1 thẻ `h1` mỗi trang).
  - **Section / Card Title (`h2`):** `text-base font-semibold tracking-tight text-ink` (16px).
  - **Item / Group Title (`h3`):** `text-sm font-semibold text-ink` (14px).
  - **Body Default:** `text-sm text-ink` (14px, `line-height: var(--app-line-height, 1.6)`).
  - **Caption / Metadata:** `text-xs text-ink-2` (12px).
  - **Table Header / Overline:** `text-xs font-semibold uppercase tracking-wider text-ink-2` (12px).
  - **Số liệu thống kê:** bắt buộc thêm `tabular-nums` để các chữ số thẳng hàng dọc.

### 1.3 Spacing, Radius & Shadow (Tinh chỉnh theo hướng Modern SaaS)

Hiện tại `--radius-card: 1.5rem` (24px) và nút `.btn` bo tròn hoàn toàn (`rounded-full`) làm giao diện giống ứng dụng tiêu dùng giải trí hơn là công cụ học tập chuyên sâu. Cần điều chỉnh trong `main.css`:

- **Radius:**
  - `--radius-card: 1rem` (16px — gọn gàng, sắc nét hơn 24px cũ).
  - `--radius-field: 0.625rem` (10px — dùng cho input, select, button, menu item).
  - Chip/Badge trạng thái: giữ `rounded-full` hoặc `rounded-md` (6px), kích thước nhỏ gọn (`px-2 py-0.5 text-xs`).
- **Shadow & Border:**
  - `.card`: thêm viền mảnh `border border-line/80` kết hợp bóng đổ rất nhẹ (`--shadow-card: 0 1px 2px 0 rgb(17 24 39 / 0.04), 0 4px 12px -2px rgb(17 24 39 / 0.04)`). Trong chế độ Dark mode, dựa vào `border-line` thay vì bóng đổ.
  - `--shadow-cta`: giảm độ lòe loẹt (`0 2px 8px -2px rgb(91 52 230 / 0.3)`).
- **Spacing Scale:**
  - Khoảng cách ngoài container chính: `px-4 py-6 sm:px-6 lg:px-8`, chiều rộng tối đa `max-w-7xl mx-auto`.
  - Khoảng cách giữa các khối lớn trên trang: `space-y-6` (24px); khoảng cách trong lưới thẻ: `gap-4` hoặc `gap-5` (16–20px).
  - Padding chuẩn của `.card`: `p-5` (20px) thay vì `p-6` (24px) để loại bỏ nhu cầu viết `!p-5` ở khắp nơi.

---

## 2. Chuẩn hóa Component Primitives (`src/components/common/`)

Để xóa bỏ toàn bộ các class ghi đè `!p-5`, `!min-h-9`, `!text-xs`, `!size-8` đang rải rác trong 24 view (Audit U3), Argon cần chuẩn hóa các class/component sau:

1. **Buttons (`.btn` trong `main.css`):**
   - Đổi từ `rounded-full` sang `rounded-field` (10px) để đồng bộ phong cách SaaS (Linear/Vercel).
   - Bổ sung biến thể kích thước chuẩn:
     - `.btn-sm`: `min-h-8 px-3 text-xs gap-1.5` (thay thế cho mọi nơi đang viết `.btn !min-h-9 !text-xs`).
     - `.btn` (mặc định): `min-h-10 px-4 text-sm gap-2`.
     - `.btn-lg`: `min-h-11 px-5 text-sm gap-2` (dùng cho nút submit auth/nộp bài).
   - `.btn-icon-sm`: `size-8` (thay thế cho `.btn-icon !size-8`).
2. **Chips / Badges (`.chip`):**
   - Bổ sung `.chip-warning` (`bg-warning-soft text-warning`) và `.chip-info` (`bg-info-soft text-info`).
3. **`PageHeader.vue`:**
   - Nhận `title`, `description?`, slot `#meta` (breadcrumb/chip phụ) và slot mặc định cho **tối đa 1 Primary CTA + 1 Secondary action** ở góc phải.
4. **`AsyncState.vue`:**
   - Giữ nguyên API (`loading`, `error`, `empty`, `emptyTitle`, `emptyIcon`, `@retry`), bổ sung slot `#empty-action` để đặt nút CTA ngay trong trạng thái trống (ví dụ: chưa có môn học → nút "Thêm môn học đầu tiên").
5. **`ModalDialog.vue` & `ConfirmDialog.vue`:**
   - Thêm prop `size?: 'sm' | 'md' | 'lg'` (`max-w-md`, `max-w-lg`, `max-w-2xl`) để modal xem chi tiết ngân hàng câu hỏi hoặc chi tiết sinh viên không bị chật.

---

## 3. Quy tắc mật độ hiển thị & Chống "UI Rối" (Anti-Clutter Rules)

1. **Một hành động chính mỗi màn hình:** Trên mỗi view, chỉ có **1 nút `.btn-primary`** nổi bật nhất (thường ở `PageHeader` hoặc nút Gửi/Nộp bài). Mọi hành động khác trên trang phải dùng `.btn-soft`, `.btn-muted` hoặc `.btn-ghost`.
2. **Cấm Card lồng trong Card (No Nested Cards):**
   - Không đặt một `.card` (có bóng đổ + viền + nền trắng) bên trong một `.card` khác.
   - Khi cần chia nhóm bên trong một `.card`, dùng đường kẻ ngang (`divide-y divide-line`) hoặc khung nền phẳng `rounded-field bg-muted/60 p-3.5` không có shadow.
3. **Giới hạn KPI & Badge:**
   - Tối đa **4 thẻ chỉ số (Stat Cards)** trên một hàng ở đầu trang.
   - Mỗi hàng trong bảng hoặc danh sách chỉ được gắn **tối đa 2 badge/chip** (ví dụ: 1 chip môn học + 1 chip trạng thái). Không gắn 4–5 badge màu sắc cạnh nhau.
4. **Không vẽ biểu đồ từ dữ liệu giả / dữ liệu bị cắt:**
   - Bỏ hoặc chuyển thành danh sách gọn đối với biểu đồ cột "Mật độ sử dụng AI 7 ngày" trong `QuotaView.vue:55-66` (vì thực chất đang đếm `updated_at` của 100 cuộc trò chuyện đầu tiên, gây hiểu nhầm là thống kê request AI).
   - Khi hiển thị tổng dung lượng hoặc số lượng lấy từ danh sách có `limit: 100`, nếu `total > items.length`, phải hiển thị rõ ghi chú `(tính trên 100 mục gần nhất)` hoặc lấy từ trường `total` của response.
5. **Progressive Disclosure (Tiết lộ tiệm tiến):**
   - Dùng tab (`segmented`), `<details>/<summary>` (accordion) hoặc modal/drawer cho phần thông tin phụ (ví dụ: chi tiết rubric từng câu, nhật ký telemetry, các tính năng "Chưa khả dụng").
6. **Không ẩn thông tin thiết yếu:**
   - Hạn nộp bài tập, ngày giờ thi, phòng thi, trạng thái xử lý tài liệu (`pending`/`processing`/`embedded`/`failed`), điểm số và nhận xét chấm bài phải hiển thị trực tiếp, không giấu vào tooltip.

---

## 4. Gợi ý bố cục chuẩn cho 6 loại trang

### 4.1 Trang Tổng quan (Dashboard — `DashboardView.vue`)
- **Cấu trúc:** `PageHeader` (Lời chào + ngày hiện tại + 1 CTA "Hỏi trợ lý AI") → Hàng 4 Stat Cards nhỏ gọn (`tabular-nums`: Tổng môn học, Tiến độ chung, Đúng tiến độ, Cần chú ý/Quá hạn) → Lưới 2 cột bất đối xứng `lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]`:
  - **Cột chính (2fr):** (1) Danh sách "Hạn nộp cần ưu tiên" (gộp quá hạn & sắp tới, có nút đánh dấu hoàn thành ngay trên dòng), (2) Bảng tiến độ theo môn học (thanh tiến độ gọn + chip rủi ro).
  - **Cột phụ (1fr):** Lịch trình hôm nay (timeline dọc theo giờ) + Tài liệu mở gần đây.

### 4.2 Trang Bảng dữ liệu / Danh sách (`DocumentsView`, `AssignmentsView`, `CoursesView`, `ExamsView`, `AdminUsersView`)
- **Cấu trúc:** `PageHeader` (Tiêu đề + Primary CTA "Tải tài liệu" / "Thêm bài tập") → Thanh công cụ (Toolbar) trên 1 dòng: Ô tìm kiếm (`Ctrl+K`) bên trái + Segmented filter / Select lọc môn học & sắp xếp bên phải → Bảng dữ liệu (`.data-table` bọc trong `.card !p-0 overflow-hidden`) hoặc danh sách nhóm theo trạng thái (`divide-y divide-line`) → `PaginationBar` ở chân bảng.
- **Upload trong `DocumentsView`:** Thay vì một khung kéo-thả khổng lồ chiếm nửa màn hình, dùng một thanh dropzone gọn (`p-4 border-dashed`) hoặc mở modal khi bấm "Tải lên".

### 4.3 Trang Biểu mẫu / Xác thực (Form — `LoginView`, `RegisterView`, `ForgotPasswordView`, `ProfileView`)
- **Auth:** Giữ bố cục `AuthLayout` 1 cột căn giữa (`max-w-md`), mỗi trường có `<label class="field-label">` rõ ràng, lỗi validation hiển thị ngay dưới trường (`.field-error`) kèm `aria-invalid="true"`.
- **Form tạo/sửa trong Modal:** Chia tối đa 2 cột cho các trường ngắn (ngày, giờ, độ ưu tiên, môn học); nút "Hủy" (`.btn-muted`) và nút "Lưu" (`.btn-primary`) luôn nằm cố định ở chân form bên phải.

### 4.4 Trang Chi tiết & Luyện tập (`PracticeView`, `PlansView`)
- **Làm bài (`PracticeView`):** Bố cục 1 cột tập trung (`max-w-3xl mx-auto`). Thanh trạng thái dính ở đầu/cuối hiển thị số câu đã làm (`tabular-nums`) và nút "Nộp bài".
- **Khi xem kết quả (`isFinished`):**
  - Thẻ tổng kết điểm ở đầu trang.
  - Danh sách từng câu hỏi: hiển thị câu trả lời của sinh viên, đáp án tham khảo, nhận xét tổng quát (`feedback`), và **bắt buộc hiển thị bảng/danh sách `rubric_breakdown`** (tên tiêu chí, điểm đạt / điểm tối đa, nhận xét từng tiêu chí) khi câu tự luận có dữ liệu này.

### 4.5 Trang Cài đặt (`ProfileView`, `QuotaView`, `SecurityView`, `NotificationSettingsView`, `AppearanceView`)
- **Cấu trúc:** `SettingsHeader` ở đầu → các khối cài đặt xếp dọc (`max-w-4xl`, `space-y-6`).
- **Quy tắc cho các mục "Chưa khả dụng" (Audit U4):**
  - Không dựng 4–7 thẻ lớn chỉ để gắn nhãn "Chưa khả dụng".
  - Gom toàn bộ các tính năng chưa được backend hỗ trợ (ví dụ: 2FA, Quản lý thiết bị, Xóa tài khoản trong `SecurityView`; Web Push, SMS, Tùy chỉnh nhắc nhở trong `NotificationSettingsView`) vào **một khối `<details>` thu gọn duy nhất** ở cuối trang với tiêu đề *"Tính năng đang phát triển (Chưa khả dụng trên máy chủ)"*. Nhờ vậy thông tin vẫn minh bạch 100% mà giao diện chính cực kỳ sạch sẽ.

### 4.6 Không gian làm việc AI (AI Workspace — `ChatView`, `SummariesView`, `QuestionsView`)
- **`ChatView`:**
  - Bố cục 2 cột `lg:grid-cols-[280px_minmax(0,1fr)]` hoặc `[minmax(0,1fr)_300px]`: cột lịch sử hội thoại + phạm vi tài liệu gọn ở bên cạnh; vùng đọc tin nhắn ở trung tâm có chiều rộng đọc tối ưu (`max-w-3xl`).
  - Thanh chọn phạm vi tài liệu (`scope`) tích hợp gọn ngay phía trên ô nhập câu hỏi (Composer) thay vì tốn thêm một `.card` rời ở đầu trang.
  - Hiển thị `disclaimer` do backend trả về (hoặc câu mặc định nếu trống) ở chân composer.
  - Khung "Trích dẫn đối chiếu": gộp chung với danh sách "Tài liệu trong phạm vi" kèm ghi chú ngắn gọn 1 dòng rằng máy chủ chưa trả số trang/đoạn trích.
- **`SummariesView` & `QuestionsView`:**
  - Cột trái (hoặc thanh trên): chọn tài liệu `embedded` + cấu hình sinh AI + danh sách đã tạo.
  - Cột phải (vùng chính): nội dung bản tóm tắt / chi tiết bộ câu hỏi và lịch sử các lần làm bài.
  - Khi chưa có tài liệu nào ở trạng thái `embedded`: hiển thị banner hướng dẫn rõ ràng giải thích rằng tài liệu cần được xử lý xong trước khi dùng AI (xem workaround cho lỗi backend ingest ở file `07`).
