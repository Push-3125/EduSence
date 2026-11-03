# Nhật Ký Tái Thiết Kế Nhận Diện Thị Giác (REDESIGN LOG)

## 1. Skills Đã Đọc & Áp Dụng
Trước khi thiết kế, tôi đã đọc và áp dụng hai skill đã cài trong dự án:
1. **`frontend-design`** ([`.agents/skills/frontend-design/SKILL.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/skills/frontend-design/SKILL.md)):
   - Tách biệt hoàn toàn tầng giao diện với logic gọi API (`apiRequest`), store Pinia và router guards.
   - Đảm bảo đầy đủ các trạng thái (`loading`, `empty`, `error`, `disabled`), semantic HTML, nhãn `label` rõ ràng, tương phản màu đạt chuẩn WCAG AA+ và bố cục responsive cho cả Desktop (1440px) lẫn Mobile (390px).
2. **`design-taste-frontend` (`taste-skill` v2)** ([`.agents/plugins/taste-skill/skills/taste-skill/SKILL.md`](file:///d:/LENOVO/Documents/Capstone%201/EduSence/.agents/plugins/taste-skill/skills/taste-skill/SKILL.md)):
   - Loại bỏ giao diện "template SaaS chung chung" (nền tối/xám lạnh, viền mảnh 1px mờ nhạt, các khối xếp chồng đơn điệu).
   - Thiết lập hệ thống phân cấp thị giác rõ rệt: một điểm nhấn chính trên màn hình đầu tiên (Hero Card), khoảng cách thoáng, viền và bóng đổ cứng có chủ đích (Tactile 3D Press), và kiểm định trực tiếp bằng trình duyệt thật (Headless Chrome CDP ở 1440px và 390px).

---

## 2. Phân Tích Ảnh Tham Khảo Đính Kèm ("Coursue" Dashboard) & Chuyển Hóa Vào EduSense
Từ ảnh tham khảo bạn đính kèm và định hướng **"Học tập thân thiện" (Duolingo / Notion Education)**:
- **Bố cục 3 vùng (3-Zone Architecture) trên Desktop:**
  1. **Left Floating Sidebar (`AppLayout.vue`):** Thanh điều hướng bo tròn lớn (`rounded-[28px]`), tách nổi trên nền kem ấm, nút đang chọn nổi bật với nền tím đậm (`#5B34E6`) + icon đặt trong ô bo góc + bóng đổ cứng. Nhóm `TỔNG QUAN HỌC TẬP` ở trên và `TÀI KHOẢN` (`Cài đặt`, `Đăng xuất` màu đỏ) ở dưới cùng. Trên Mobile (`390px`), tự động chuyển thành **Bottom Pill Tab Bar** để bấm bằng ngón cái thuận tiện.
  2. **Center Learning Stream (8 cột trên màn hình rộng):**
     - **Search Bar hình viên thuốc (`rounded-full`)** trên đỉnh trang kèm nút truy cập nhanh `✨ Hỏi AI`.
     - **Hero Banner tím (`#5B34E6`)** với họa tiết ngôi sao 4 cánh (Starburst SVG inline) và nút hành động chính dạng viên thuốc đen (`Hỏi trợ lý AI ngay` kèm nút Play tròn trắng).
     - **Hàng 3 thẻ Milestone nhỏ gọn** (tương ứng *2/8 Watched* trong ảnh mẫu): hiển thị số môn đang học, tỷ lệ bài tập hoàn thành (`completed/total`), và tổng sự kiện tuần từ dữ liệu thật của API.
     - **Khu vực "Tiếp tục ôn tập tài liệu" (3 thẻ ngang):** mỗi tài liệu có banner minh họa SVG inline theo 3 tông màu môn học (Tím Lavender, Xanh Mint, Cam Đào), nhãn trạng thái, thanh tiến độ và nút `Ôn bài →`.
     - **Danh sách "Bài tập & hạn nộp sắp tới":** thiết kế dạng danh sách thoáng có nút tick tròn hoàn thành ngay và nhãn môn học.
  3. **Right Companion Panel — "Hồ sơ học tập" (4 cột bên phải):**
     - **Vòng tiến độ tròn (SVG Circular Progress Ring)** bao quanh avatar chữ cái của sinh viên kèm huy hiệu `%` tiến độ tổng thể, lời chào theo buổi trong ngày (`Chào buổi sáng/chiều/tối, <Tên>! 👋`), và 3 nút tròn truy cập nhanh (`Thông báo`, `Kế hoạch`, `Hạn mức AI`).
     - **Biểu đồ cột "Nhịp độ tuần này"** (7 cột bo tròn từ Thứ 2 đến Chủ nhật như ảnh mẫu).
     - **Danh sách "Tiến độ các môn"** kèm thanh tiến độ từng môn và lịch học hôm nay.

---

## 3. Quyết Định Hệ Thống Token Mới (`frontend/src/assets/main.css`)
Ghi đè hoàn toàn `05_DESIGN_SPEC.md` và `ADR-06`:
- **Bảng màu ấm áp (Warm Cream & Friendly Accents):**
  - Nền chính (`--color-surface`): `#FDF9F3` (Kem giấy ấm, chống mỏi mắt khi đọc lâu, thay thế hoàn toàn nền tối/xám lạnh cũ).
  - Bề mặt thẻ (`--color-card`): `#FFFFFF` tinh khiết nổi bật trên nền kem.
  - Bề mặt phụ (`--color-muted` / `--color-muted-strong`): `#F6EFE4` / `#EBE2D3`.
  - Viền (`--color-line`): `#E4D9C8` (viền ấm `2px solid`).
  - Màu chủ đạo (`--color-primary` / `--color-primary-strong`): `#5B34E6` / `#4300CF` (Tím Indigo tươi sáng như ảnh mẫu).
  - Màu phụ theo môn/trạng thái: Xanh lá ngọc (`#0D8258` / nền `#D6F7E9`), Cam ấm (`#C96408` / nền `#FFEDD5`), Đỏ dâu dịu (`#C81E3A` / nền `#FFE4E8`).
  - Mực chữ (`--color-ink` / `--color-ink-2`): `#1E1B29` / `#4E475E` (Đạt chuẩn tương phản WCAG AAA/AA).
- **Hình khối & Hiệu ứng nhấn vật lý (Tactile Geometry):**
  - Card lớn: `border-radius: 24px` (`--radius-card: 1.5rem`) đến `28px`, viền `2px solid #E4D9C8`, bóng đổ cứng `0 3px 0 0 #E4D9C8`.
  - Nút bấm (`.btn`): Bo tròn viên thuốc hoàn toàn (`rounded-full`), bóng đổ cứng dưới đáy (`0 4px 0 0 #3A12A8`), khi nhấn (`:active`) lún xuống `translate-y-0.5`.
- **Typography (Font Stack hệ thống nét tròn):**
  - Để tuân thủ ràng buộc không tải thêm package hay CDN mới và vẫn giữ tốc độ tải tức thì, hệ thống sử dụng stack font nét tròn/hiện đại có sẵn trên hệ điều hành: `'Segoe UI Variable Display', 'Segoe UI Rounded', 'Nunito', 'Quicksand', 'Segoe UI', system-ui, sans-serif` (cùng `Be Vietnam Pro` nếu người dùng bật trong cài đặt). Tiêu đề đặt `font-weight: 800` (`extrabold`), tracking `-0.02em`.

---

## 4. Các Yếu Tố Thiết Kế Không Đưa Vào Do API Chưa Cung Cấp Dữ Liệu
Tuân thủ nghiêm ngặt quy tắc **"Chỉ dùng dữ liệu thật từ API, không bịa số liệu"**:
1. **Chuỗi ngày học liên tiếp (Study Streak - số ngày 🔥):** API `/api/v1/progress/dashboard` hiện chỉ trả về `total_courses`, `overall_progress_percent` và tiến độ từng môn (`courses`), không có trường `streak_days`. Do đó tôi **không hiển thị con số streak giả**, thay bằng **Vòng tiến độ tổng thể (`overall_progress_percent`%)** và **Biểu đồ hoạt động 7 ngày trong tuần (`weekEvents`)** từ dữ liệu thật.
2. **Danh sách bạn bè / giảng viên cố vấn ("Friends" / "Your Mentor" trong ảnh mẫu):** EduSense là hệ thống hỗ trợ tự học cá nhân (Personal AI Self-Study), không có tính năng mạng xã hội kết bạn hay follow mentor. Khu vực này trong ảnh mẫu đã được chuyển hóa thành **Tiến độ các môn học thực tế** và **Bài tập sắp đến hạn** của sinh viên.
3. **Số lượt hỏi AI đã dùng trong ngày trên Dashboard:** API `/api/v1/subscriptions/current` chỉ trả về thông tin gói (`plan_name`, `is_active`, `ends_at`), không trả về bộ đếm lượt hỏi còn lại trong ngày, nên thẻ Hồ sơ chỉ hiển thị tên gói thực tế (`Free` / `Pro`).
