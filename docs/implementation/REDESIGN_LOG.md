# Nhật Ký Tái Thiết Kế Nhận Diện Thị Giác (REDESIGN LOG)

## 1. Các Skill Đã Đọc & Áp Dụng Toàn Diện
Trước và trong quá trình thiết kế lại giao diện, toàn bộ các bộ skill chuyên trách UI/UX, Accessibility và Frontend Architecture đã cài trong dự án đã được đọc và áp dụng:

1. **`frontend-design`** ([`.agents/skills/frontend-design/SKILL.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/skills/frontend-design/SKILL.md)):
   - Tách biệt hoàn toàn tầng giao diện với logic gọi API (`apiRequest`), store Pinia và router guards.
   - Đảm bảo đầy đủ 5 trạng thái (`loading`, `empty`, `error`, `disabled`, `populated`), semantic HTML, nhãn `label` rõ ràng, tương phản màu đạt chuẩn WCAG AA+ và bố cục responsive cho cả Desktop (`1440px`) lẫn Mobile (`390px`).
2. **`design-taste-frontend` (`taste-skill` v2)** ([`.agents/plugins/taste-skill/skills/taste-skill/SKILL.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/plugins/taste-skill/skills/taste-skill/SKILL.md)):
   - Loại bỏ hoàn toàn giao diện "template SaaS chung chung" (nền tối/xám lạnh, viền mảnh 1px mờ nhạt, các khối xếp chồng đơn điệu).
   - Thiết lập hệ thống phân cấp thị giác rõ rệt: một điểm nhấn chính trên màn hình đầu tiên (Starburst Hero Card), khoảng cách thoáng, viền ấm `2px solid` và bóng đổ cứng có chủ đích (Tactile Hard-Edge Shadow), và kiểm định trực tiếp bằng trình duyệt thật (Headless Chrome CDP ở `1440px` và `390px`).
3. **`better-ui`** ([`.agents/skills/better-ui/SKILL.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/skills/better-ui/SKILL.md), [`surfaces.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/skills/better-ui/references/surfaces.md), [`animations.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/skills/better-ui/references/animations.md)):
   - **Concentric Border Radius (`outerRadius = innerRadius + padding`):** Các thẻ chứa ảnh/banner bên trong (`p-3.5` / `14px` hoặc `p-4` / `16px`) dùng `rounded-xl` (`12px`) bên trong `.card` (`24px–26px`) để đường cong đồng tâm hoàn hảo.
   - **Optical Alignment:** Biểu tượng tam giác Play bên trong nút tròn của Hero CTA được dịch nhẹ `translate-x-px` để tâm thị giác cân đối; các nút pill có icon đi kèm được cân chỉnh padding.
   - **Tactile Press Physics:** Mọi nút bấm tương tác (`.btn`, `.btn-icon`) có hiệu ứng nhấn vật lý `enabled:active:translate-y-0.5 enabled:active:scale-[0.96]` và khai báo `transition-property` tường minh (tuyệt đối không dùng `transition-all`).
   - **Overscroll Containment:** Thêm `overscroll-contain` cho ngăn kéo điều hướng mobile và hộp thoại `<dialog>` để tránh cuộn tràn nền trang.
4. **`better-interface`** ([`.agents/skills/better-interface/SKILL.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/skills/better-interface/SKILL.md)):
   - Tối ưu hệ thống phân cấp chữ (`font-extrabold`, `tracking-tight`, `tabular-nums` cho toàn bộ con số tiến độ, ngày tháng, điểm số và thời lượng).
   - Viết microcopy tiếng Việt thân thiện, khích lệ đúng tinh thần học tập đại học.
5. **`better-accessibility`** ([`.agents/skills/better-accessibility/SKILL.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/skills/better-accessibility/SKILL.md)):
   - Giữ nguyên `:focus-visible` rõ nét (`outline: 3px solid var(--color-primary)`), `aria-current="page"`, `aria-pressed`, `aria-expanded`, native `<dialog>` và tôn trọng `prefers-reduced-motion: reduce`.
6. **`addy-agent-skills` & `stitch-to-vue`** ([`.agents/skills/addy-agent-skills/SKILL.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/skills/addy-agent-skills/SKILL.md), [`.agents/skills/stitch-to-vue/SKILL.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/skills/stitch-to-vue/SKILL.md)):
   - Tuân thủ quy trình Verification-First: chạy đầy đủ `oxlint`, `vue-tsc`, `vitest` (96 unit tests) và `vite build` cùng chụp ảnh màn hình đối chứng thực tế trước & sau trên container Docker.

---

## 2. Phân Tích Ảnh Tham Khảo Đính Kèm ("Coursue" Dashboard) & Chuyển Hóa Vào EduSense
Từ ảnh tham khảo bạn đính kèm và định hướng **"Học tập thân thiện" (Duolingo / Notion Education)**:
- **Bố cục 3 vùng (3-Zone Architecture) trên Desktop:**
  1. **Left Floating Sidebar ([`AppLayout.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/layouts/AppLayout.vue)):**
     - Thanh điều hướng bo tròn lớn (`lg:rounded-[28px]`), tách nổi trên nền kem ấm `#FDF9F3`, nút đang chọn nổi bật với nền tím đậm (`#5B34E6`) + icon đặt trong ô bo góc + bóng đổ cứng.
     - Chia đúng 3 phân khu như ảnh mẫu:
       - `TỔNG QUAN`: Tổng quan, Lịch học, Môn học, Bài tập, Lịch thi, Kế hoạch, Tài liệu.
       - `GÓC TỰ HỌC AI` (tương ứng khu vực *FRIENDS* trong ảnh mẫu): 3 lối tắt có avatar tròn kèm tên & phụ đề (`Trợ lý RAG`, `Tóm tắt AI`, `Luyện đề AI`).
       - `CÀI ĐẶT` (tương ứng *SETTINGS* ở đáy ảnh mẫu): `Cài đặt` và nút `Đăng xuất` màu đỏ (`text-danger`).
     - Trên Mobile (`390px`), tự động chuyển thành **Bottom Pill Navigation Bar** để bấm bằng ngón cái thuận tiện.
  2. **Center Learning Stream (8 cột trên màn hình rộng — [`DashboardView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/DashboardView.vue)):**
     - **Top Search Bar hình viên thuốc (`rounded-full`)** kèm nút tròn lọc `filter_alt` ngay bên phải (khớp chính xác thanh tìm kiếm trên cùng của ảnh mẫu).
     - **Hero Banner tím (`#5B34E6`)** với họa tiết ngôi sao 4 cánh (Starburst SVG inline), nhãn `TRỢ LÝ TỰ HỌC AI EDUSENSE`, tiêu đề lớn và nút hành động chính dạng viên thuốc đen (`Hỏi trợ lý AI ngay` kèm nút Play tròn trắng).
     - **Hàng 3 thẻ Milestone nhỏ gọn** (khớp với 3 thẻ *2/8 Watched* + nút `more_vert` 3 chấm dọc trong ảnh mẫu): hiển thị tiến độ bài tập, số môn đang học, và tổng sự kiện tuần từ dữ liệu thật của API.
     - **Khu vực "Tiếp tục ôn tập tài liệu" (3 thẻ ngang + nút điều hướng tròn `<` `>`):** mỗi tài liệu có banner minh họa SVG inline theo 3 tông màu môn học, nút tròn góc phải trên, pill danh mục môn học, tiêu đề đậm, thanh tiến độ tím và hàng chân thẻ gồm avatar người học + nút pill `Ôn bài`.
     - **Bảng 4 cột "Bài tập & hạn nộp sắp tới"** (khớp bảng *Your Mentor* dưới cùng của ảnh mẫu): gồm cột avatar tròn + hạn nộp, pill môn học, tiêu đề bài tập và nút pill `CHI TIẾT`.
  3. **Right Companion Card — "Hồ sơ của bạn" (4 cột bên phải — [`DashboardView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/DashboardView.vue)):**
     - Gộp thành một thẻ dọc thống nhất (`card`) như cột *Your Profile* trong ảnh mẫu.
     - **Vòng tiến độ tròn (SVG Circular Progress Ring)** bao quanh avatar sinh viên, lời chào theo buổi trong ngày (`Chào buổi sáng/chiều/tối, <Tên>`), và 3 nút tròn truy cập nhanh (`notifications`, `calendar_month`, `auto_awesome`).
     - **Biểu đồ cột xếp chồng 3 sắc độ tím** (khớp biểu đồ cột tím trong ảnh mẫu) biểu diễn hoạt động trong tuần từ dữ liệu lịch học thực tế.
     - **Danh sách "Môn học của bạn" + nút tròn `+` thêm môn + nút pill tím `Học ngay` + nút lớn `Xem tất cả` màu tím nhạt ở đáy thẻ.**

---

## 3. Quyết Định Hệ Thống Token Mới ([`frontend/src/assets/main.css`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/assets/main.css))
Ghi đè hoàn toàn `05_DESIGN_SPEC.md` và `ADR-06`:
- **Bảng màu ấm áp (Warm Cream & Friendly Accents):**
  - Nền chính (`--color-surface`): `#FDF9F3` (Kem giấy ấm, chống mỏi mắt khi đọc lâu, thay thế hoàn toàn nền tối/xám lạnh cũ).
  - Bề mặt thẻ (`--color-card`): `#FFFFFF` tinh khiết nổi bật trên nền kem.
  - Bề mặt phụ (`--color-muted` / `--color-muted-strong`): `#F6EFE4` / `#EBE2D3`.
  - Viền (`--color-line`): `#E4D9C8` (viền ấm `2px solid`).
  - Màu chủ đạo (`--color-primary` / `--color-primary-strong`): `#5B34E6` / `#4300CF` (Tím Indigo tươi sáng như ảnh mẫu).
  - Màu phụ theo môn/trạng thái: Xanh lá ngọc (`#0D8258` / nền `#D6F7E9`), Cam ấm (`#C96408` / nền `#FFEDD5`), Đỏ dâu dịu (`#C81E3A` / nền `#FFE4E8`).
  - Mực chữ (`--color-ink` / `--color-ink-2`): `#1E1B29` / `#4E475E` (Đạt chuẩn tương phản WCAG AAA/AA).
  - Chế độ mặc định trong [`frontend/src/stores/appearance.ts`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/stores/appearance.ts) được đặt là `'light'` để giao diện luôn mở lên với nền kem ấm đúng thiết kế tham khảo (người dùng vẫn có thể tự chuyển sang Dark Mode trong phần Cài đặt giao diện).
- **Hình khối & Hiệu ứng nhấn vật lý (Tactile Geometry):**
  - Card lớn: `border-radius: 26px` (`--radius-card: 1.625rem`) đến `28px`, viền `2px solid #E4D9C8`, bóng đổ cứng `0 3px 0 0 #E4D9C8`.
  - Nút bấm (`.btn`): Bo tròn viên thuốc hoàn toàn (`rounded-full`), bóng đổ cứng dưới đáy (`0 4px 0 0 #3A12A8`), khi nhấn (`:active`) lún xuống `translate-y-0.5` và `scale-[0.96]`.
- **Typography (Font Stack hệ thống nét tròn):**
  - Tuân thủ ràng buộc không tải thêm package hay CDN mới, hệ thống sử dụng stack font nét tròn/hiện đại có sẵn trên hệ điều hành: `'Segoe UI Variable Display', 'Segoe UI Rounded', 'Nunito', 'Quicksand', 'Segoe UI', system-ui, sans-serif` (cùng `Be Vietnam Pro` nếu người dùng chọn trong cài đặt). Tiêu đề đặt `font-weight: 800` (`extrabold`), tracking `-0.02em`.

---

## 4. Danh Sách Các Trang & Thành Phần Đã Tái Thiết Kế
1. **Hệ thống Layout & Nền tảng:** [`main.css`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/assets/main.css), [`AppLayout.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/layouts/AppLayout.vue), [`AuthLayout.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/layouts/AuthLayout.vue), [`AppLogo.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/components/common/AppLogo.vue), [`PageHeader.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/components/common/PageHeader.vue), [`CardHeader.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/components/common/CardHeader.vue), [`ModalDialog.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/components/common/ModalDialog.vue), [`AsyncState.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/components/common/AsyncState.vue), [`ProgressBar.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/components/common/ProgressBar.vue), [`RowMenu.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/components/common/RowMenu.vue), [`ToastHost.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/components/common/ToastHost.vue), [`PaginationBar.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/components/common/PaginationBar.vue).
2. **Trang Chào & Xác thực:** [`LandingView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/LandingView.vue), [`LoginView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/auth/LoginView.vue), [`RegisterView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/auth/RegisterView.vue), [`ForgotPasswordView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/auth/ForgotPasswordView.vue), [`GoogleCallbackView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/auth/GoogleCallbackView.vue).
3. **Trang Học vụ & Kế hoạch:** [`DashboardView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/DashboardView.vue), [`CoursesView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/CoursesView.vue) (lưới thẻ môn học có banner màu theo bộ môn kiểu Coursue), [`AssignmentsView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/AssignmentsView.vue), [`ExamsView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/ExamsView.vue), [`ExamFormCard.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/features/academic/components/ExamFormCard.vue), [`CalendarView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/CalendarView.vue), [`CalendarGrid.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/features/academic/components/CalendarGrid.vue), [`PlansView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/PlansView.vue), [`PlanItemRow.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/plans/PlanItemRow.vue).
4. **Không gian Học liệu & AI:** [`DocumentsView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/DocumentsView.vue), [`DocumentUploadBar.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/features/documents/components/DocumentUploadBar.vue), [`SummariesView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/SummariesView.vue), [`SummaryReaderCard.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/features/summaries/components/SummaryReaderCard.vue), [`ChatView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/ChatView.vue), [`QuestionsView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/QuestionsView.vue), [`PracticeView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/PracticeView.vue), [`RubricBreakdownList.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/features/assessment/components/RubricBreakdownList.vue).
5. **Thông báo, Cài đặt & Quản trị:** [`NotificationsView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/NotificationsView.vue), [`ProfileView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/settings/ProfileView.vue), [`QuotaView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/settings/QuotaView.vue), [`SecurityView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/settings/SecurityView.vue), [`NotificationSettingsView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/settings/NotificationSettingsView.vue), [`AppearanceView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/settings/AppearanceView.vue), [`AdminUsersView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/admin/AdminUsersView.vue), [`AdminStatsView.vue`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/frontend/src/views/admin/AdminStatsView.vue).

---

## 5. Các Yếu Tố Thiết Kế Không Đưa Vào Do API Chưa Cung Cấp Dữ Liệu
Tuân thủ nghiêm ngặt quy tắc **"Chỉ dùng dữ liệu thật từ API, không bịa số liệu"**:
1. **Chuỗi ngày học liên tiếp (Study Streak - số ngày 🔥 trên Dashboard):** API `/api/v1/progress/dashboard` hiện chỉ trả về `total_courses`, `overall_progress_percent` và tiến độ từng môn (`courses`), không có trường `streak_days`. Do đó Dashboard **không hiển thị con số streak giả**, thay bằng **Vòng tiến độ tổng thể (`overall_progress_percent`%)** và **Biểu đồ cột xếp chồng 3 sắc độ tím (`weekEvents`)** từ dữ liệu thật. (Trên trang `PlansView.vue`, hàm `completionStreak(items)` tính trực tiếp từ danh sách `StudyPlanItemDTO` thực tế nên vẫn được hiển thị chính xác).
2. **Danh sách bạn bè / giảng viên cố vấn ("Friends" / "Your Mentor" trong ảnh mẫu):** EduSense là hệ thống hỗ trợ tự học cá nhân (Personal AI Self-Study), không có API kết bạn hay follow mentor. Khu vực *FRIENDS* ở thanh bên trái được chuyển hóa thành **Góc tự học AI** (3 lối tắt thực tế tới Trợ lý RAG, Tóm tắt AI, Luyện đề AI); khu vực *Your Mentor* được chuyển hóa thành **Môn học của bạn** và **Bài tập & hạn nộp sắp tới** lấy từ API thật.
3. **Số lượt hỏi AI đã dùng trong ngày:** API `/api/v1/subscriptions/current` chỉ trả về thông tin gói (`plan_name`, `is_active`, `ends_at`), không trả về bộ đếm lượt hỏi còn lại trong ngày, nên trang Hạn mức ghi rõ trạng thái thực tế.


---

## 6. Tái Cấu Trúc Giao Diện Theo Mẫu (Giai Đoạn 1: AppLayout, AuthLayout, Đăng Nhập, Dashboard)

### 6.1. Quyết định màu sắc & Hệ thống Design Token
- Nguồn sự thật: `docs/DESIGN.md` (phần mô tả):
  - Primary Accent: `#5B34E6` (hover `#4E28D4`, soft `#EDE8FD`, tertiary `#8B5CF6`)
  - Canvas / Surface: `#F9F9FD`
  - Card: `#FFFFFF`
  - Ink Typography: `#111827` (tiêu đề), `#374151` (thân bài), `#6B7280` (metadata/labels)
  - Line / Border: `#E5E7EB` (hairline 1px)
  - Card Radius: `24px` (`rounded-card: 1.5rem`), Field Radius: `16px` (`rounded-field: 1rem`), Button Radius: `9999px` (full pill)
  - Elevation: Soft ambient shadow (`0 4px 6px -1px rgba(91, 52, 230, 0.03), 0 20px 25px -5px rgba(17, 24, 39, 0.05)`)
- Font `Be Vietnam Pro`: Thư mục `public/fonts/` chưa có file font cục bộ; tuân thủ nghiêm ngặt quy tắc không tải CDN/package, hệ thống sử dụng font stack hệ thống sạch (`'Be Vietnam Pro', system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif`).

### 6.2. Bảng ánh xạ: Khối trong mẫu → Tính năng EduSense
| Khối trong Mẫu (`screen.png` / zip) | Thành phần EduSense tương ứng | Nguồn dữ liệu API thực tế |
| :--- | :--- | :--- |
| **Top Search & Filter** | Ô tìm kiếm dạng viên thuốc + nút lọc | Điều hướng tìm kiếm thật tới `/documents?q=...` |
| **Left Sidebar Overview** | Nhóm "TỔNG QUAN HỌC TẬP" | Trang chủ, Lịch học, Môn học, Bài tập, Lịch thi, Kế hoạch (`02_FEATURE_INVENTORY.md`) |
| **Left Sidebar Friends / Sub-modes** | Nhóm "TRỢ LÝ AI & TỰ HỌC" | Hỏi đáp AI RAG (`/chat`), Tài liệu (`/documents`), Luyện đề (`/questions`) |
| **Left Sidebar Settings & Logout** | Nhóm "TÀI KHOẢN" (ghim đáy) | Cài đặt (`/settings/profile`), Quản trị (nếu admin), Đăng xuất |
| **Center Hero Banner** | Banner mục tiêu học tập hôm nay | Tính toán từ lịch học thật (`data.weekEvents`), nút CTA `/chat` & `/calendar` |
| **3 Milestone Pills (2/8 Watched)** | 3 Thẻ số liệu nhỏ | Môn học kỳ này (`total_courses`), Tiến độ bài tập (`completed/total`), Sự kiện tuần |
| **Continue Watching (3 thẻ)** | Tiếp tục ôn tập giáo trình (3 thẻ) | Danh sách tài liệu thực tế từ `/api/v1/documents`, nút "Ôn bài" (`/summaries`) |
| **Your Mentor Table** | Bảng bài tập & hạn nộp sắp tới | Danh sách bài tập thật từ `/api/v1/assignments`, nút check hoàn thành nhanh |
| **Your Profile Card** | Panel hồ sơ & tiến độ bên phải | Avatar sinh viên, SVG Progress Ring (`overallPercent%`), lời chào theo giờ, 3 nút tắt |
| **Weekly Bar Chart** | Biểu đồ hoạt động 7 ngày | Đếm số sự kiện lịch học thật trong tuần từ `/api/v1/calendar` |
| **Mentor List in Profile** | Tiến độ môn học của bạn | Danh sách môn học thật và % tiến độ từ `/api/v1/progress/dashboard` |
| **Auth SignIn (`zip`)** | Thẻ đăng nhập giữa màn hình | Card rộng tối đa 440px, Google OAuth, phân cách OR, Form đăng nhập, link đăng ký |

### 6.3. Các khối bị lược bỏ do thiếu dữ liệu hoặc không phù hợp tính chất tự học cá nhân
1. **Inbox / Tin nhắn chat cá nhân**: EduSense là hệ thống tự học cá nhân, không có mạng lưới nhắn tin người-người. Hệ thống sử dụng `/notifications` cho toàn bộ thông báo hệ thống.
2. **Friends / Nút Follow**: Không có tính năng mạng xã hội theo dõi bạn bè trong User Stories.
3. **Ảnh thumbnail video / Avatar mentor giả**: Không dùng hình ảnh giả hoặc placeholder từ bên ngoài; thay bằng màu sắc theo định dạng tệp và chữ cái viết tắt của người dùng thực.

### 6.4. Các điểm lệch khỏi mẫu để giữ sự THÔNG THOÁNG và THUẬN TIỆN
1. **Panel phải có thể thu gọn (Collapsible Right Panel)**: Trên màn hình lớn (>=1280px), người dùng có thể nhấp "Thu gọn hồ sơ" để mở rộng luồng học tập chính thành 100% bề ngang, tối đa hóa không gian đọc và làm việc.
2. **Ẩn hoàn toàn Panel phải dưới 1280px**: Trên Tablet (820px) và Mobile (390px), Panel phải được ẩn (`hidden xl:block`) để màn hình không bị kéo dài lê thê và chật chội.
3. **Mỗi trang có Page Header rõ ràng**: Có tiêu đề, dòng phụ đề ngắn và duy nhất 1 hành động chính nổi bật (`Hỏi đáp AI ngay`).
4. **Auth Layout đơn kênh (Single-column centered card)**: Đưa về card giữa màn hình tối đa 440px theo mẫu zip và `DESIGN.md`, tạo sự tĩnh lặng và tập trung tuyệt đối khi đăng nhập.
