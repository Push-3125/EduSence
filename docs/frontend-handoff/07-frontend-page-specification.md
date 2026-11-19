# 07. Frontend Page Specification & Bento Layout — EduSense

> **Đặc tả Chi tiết Toàn bộ Màn hình Giao diện & Kiến trúc Bố cục Bento Grid**  
> *Hướng dẫn chi tiết từng trang cho Google AI Studio: Mục đích, cấu trúc lưới Bento Grid, thành phần giao diện, dữ liệu kết nối API và trạng thái tương tác.*

---

## 1. Sơ đồ Cấu trúc Điều hướng & Tuyến đường (Router Sitemap)

Toàn bộ ứng dụng được chia thành 3 phân vùng điều hướng chính:
1. **Phân vùng Khách (Public / Guest Routes)**: Không yêu cầu đăng nhập.
2. **Phân vùng Người học (Student Academic Workspace)**: Bắt buộc đăng nhập, layout chứa Sidebar bên trái và Header trên.
3. **Phân vùng Quản trị (Admin Portal)**: Bắt buộc đăng nhập với quyền `role: "admin"`.

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                              CẤU TRÚC ĐIỀU HƯỚNG GIAO DIỆN CHÍNH THỨC (26 TRANG)                               │
├───────────────────────┬──────────────────────────────────┬─────────────────────────────┬───────────────────────┤
│ 1. Public & Auth (5)  │ 2. Core Workspace (12)           │ 3. Settings & Cài đặt (5)   │ 4. Admin & Khác (4)   │
├───────────────────────┼──────────────────────────────────┼─────────────────────────────┼───────────────────────┤
│ / (Landing Page)      │ /dashboard (Bàn làm việc Bento)  │ /settings/profile (Hồ sơ)   │ /admin/users (Users)  │
│ /login (Đăng nhập)    │ /courses (Danh sách môn học)     │ /settings/quota (Gói & QR)  │ /admin/stats (AI Tele)│
│ /register (Đăng ký)   │ /courses/:id (Chi tiết môn học)  │ /settings/security (Bảo mật)│ /notifications (TB)   │
│ /forgot-password      │ /assignments/:id? (Bài tập)      │ /settings/notifications     │ /* (NotFound - 404)   │
│ /auth/google/callback │ /exams/:id? (Lịch thi)           │ /settings/appearance (Theme)│                       │
│                       │ /calendar (Lịch học hợp nhất)    │                             │                       │
│                       │ /documents (Kho tài liệu MinIO)  │                             │                       │
│                       │ /summaries (Tóm tắt kiến thức)   │                             │                       │
│                       │ /chat (Gia sư RAG Chat đa lượt)  │                             │                       │
│                       │ /questions (Ngân hàng đề thi)    │                             │                       │
│                       │ /practice/:attemptId (Phòng thi) │                             │                       │
│                       │ /plans (Lộ trình ôn thi AI)      │                             │                       │
└───────────────────────┴──────────────────────────────────┴─────────────────────────────┴───────────────────────┘
```

---

## 2. Đặc tả Chi tiết Từng Màn hình (Page Specifications)

> [!NOTE]
> **TÍNH TỰ DO TRONG THIẾT KẾ BỐ CỤC (LAYOUT FREEDOM)**:
> Các cấu trúc thẻ card, lưới cột và vị trí widget được mô tả trong từng màn hình dưới đây là **phương án kiến trúc tham khảo tối ưu (Design Recommendations)**. Google AI Studio và kỹ sư Frontend được **hoàn toàn tự do sáng tạo, sắp xếp và tùy biến layout** theo tư duy thẩm mỹ riêng, miễn là bảo đảm:
> 1. Bám sát Bảng màu chính thức (Phương án 1 — Modern Purple & Minimal) và Tỷ lệ phân bổ 70-20-10.
> 2. Phù hợp hoàn hảo với ứng dụng **E-Learning / Nền tảng tự học thông minh**: Khoảng trắng thoáng đãng, dễ tập trung vào nội dung bài giảng và tài liệu.
> 3. Hiển thị đầy đủ các dữ liệu và tính năng tương ứng với các API đã đặc tả.

---

### MÀN HÌNH 1: `DashboardView.vue` — Tổng quan Học tập (Bento Grid Layout)
- **Đường dẫn**: `/dashboard`
- **Mục đích**: Trung tâm điều khiển học tập cá nhân hóa, áp dụng **Bento Grid UI** hiện đại để tối ưu hóa khả năng quét nhanh thông tin.
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Cấu trúc Bento Grid (12 cột `grid grid-cols-12 gap-6`)**:
  1. **Thẻ 1 — Bento Hero Workspace (`col-span-12 lg:col-span-8 rounded-2xl bg-white border border-gray-100 shadow-sm p-6`)**:
     - Lời chào theo thời gian thực: *"Chào buổi sáng/chiều, [Tên người học]! 🎓"*.
     - Câu châm ngôn học thuật ngắn tạo động lực (màu `#334155`).
     - Thanh tiến trình tổng thể học kỳ (% hoàn thành bài tập & kỳ thi).
     - Nút hành động nhanh màu tím `#7C3AED`: *"Tiếp tục môn học gần nhất"* và *"Tải lên tài liệu mới"*.
  2. **Thẻ 2 — Bento Quick AI Tutor (`col-span-12 lg:col-span-4 rounded-2xl bg-white border border-gray-100 shadow-sm p-6`)**:
     - Ô chat hỏi nhanh mini kết nối trực tiếp với tài liệu vừa đọc gần đây.
     - 3 chip câu hỏi gợi ý nền `#EDE9FE` chữ `#7C3AED` (ví dụ: *"Tóm tắt chương vừa học"*, *"Tạo 3 câu hỏi trắc nghiệm"*).
     - Huy hiệu AI Assistant sẵn sàng.
  3. **Thẻ 3 — Bento Urgent Deadlines (`col-span-12 md:col-span-6 lg:col-span-4 rounded-2xl bg-white border border-gray-100 shadow-sm p-6`)**:
     - Tiêu đề: *"Hạn chót & Lịch thi sắp tới"* (màu `#334155`).
     - Đồng hồ đếm ngược ngày thi gần nhất (Countdown badge đỏ/cam).
     - 3 bài tập ưu tiên cao nhất có hạn nộp $< 72$ giờ kèm checkbox hoàn thành nhanh.
  4. **Thẻ 4 — Bento Learning Pulse & Streak (`col-span-12 md:col-span-6 lg:col-span-4 rounded-2xl bg-white border border-gray-100 shadow-sm p-6`)**:
     - Chuỗi ngày học liên tục (Study Streak 🔥).
     - Biểu đồ nhiệt nhỏ (Mini Activity Heatmap) 7 ngày gần nhất.
     - Điểm đánh giá trung bình từ các lượt làm bài kiểm tra trắc nghiệm.
  5. **Thẻ 5 — Bento Subscription & Plan Status (`col-span-12 md:col-span-12 lg:col-span-4 rounded-2xl bg-white border border-gray-100 shadow-sm p-6`)**:
     - Nhãn gói cước hiện tại (`current_plan_code`: Free hoặc Pro) và số ngày còn lại lấy từ `GET /api/v1/subscriptions/current`.
     - Nút nâng cấp nhanh *"Nâng cấp Pro qua VietQR"*.
     - *(Lưu ý: Backend chưa có API cung cấp số lượt AI đã dùng trong ngày cho client; banner quota >= 80% chưa có API cấp dữ liệu)*.
- **Dữ liệu & API**:
  - `GET /api/v1/progress/dashboard`: Lấy `overall_progress_percent`, `on_track_count`, `upcoming_urgent_deadlines`, v.v.
  - `GET /api/v1/calendar`: Lấy danh sách sự kiện lịch học và hạn nộp bài.
  - `GET /api/v1/subscriptions/current`: Lấy thông tin gói cước và số ngày còn lại.
- **Trạng thái giao diện**:
  - *Loading*: Bộ khung Shimmer Skeleton mô phỏng 5 khối Bento.
  - *Empty State*: Nếu người dùng mới chưa tạo môn học nào, thẻ Hero hiển thị minh họa chào mừng kèm nút tím `#7C3AED` *"Tạo không gian môn học đầu tiên"*. Tuyệt đối không sinh dữ liệu mẫu.

---

### MÀN HÌNH 2: `CourseDetailView.vue` — Không gian Tri thức Môn học (Bento Workspace)
- **Đường dẫn**: `/courses/:id`
- **Mục đích**: Không gian học tập chuyên sâu cho một môn học cụ thể.
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Cấu trúc Bento Grid**:
  1. **Thẻ A — Course Header Banner (`col-span-12 rounded-2xl bg-white border border-gray-100 shadow-sm p-6`)**:
     - Tên môn học, Mã môn, Giảng viên, Số tín chỉ, Học kỳ (chữ màu `#334155`).
     - Thanh tiến trình hoàn thành học phần.
     - Các nút thao tác: *Tải tài liệu*, *Lập kế hoạch thi*, *Lưu trữ*.
  2. **Thẻ B — Smart Document Vault (`col-span-12 lg:col-span-4 row-span-2 rounded-2xl bg-white border border-gray-100 shadow-sm p-6`)**:
     - Kệ tài liệu thông minh của môn học.
     - Upload dropzone kéo thả tài liệu trực tiếp.
     - Danh sách file đã tải lên, kèm trạng thái bóc tách (`pending`, `processing`, `embedded`, `failed`), dung lượng và nút tải về qua Presigned URL. Sẵn sàng cho AI = `embedded`.
  3. **Thẻ C — Chapter Roadmap & Knowledge Tree (`col-span-12 lg:col-span-8 rounded-2xl bg-white border border-gray-100 shadow-sm p-6`)**:
     - Khối Tóm tắt tổng quan môn học.
     - Cây chương mục (`Chapters 1, 2, 3...`) được AI phân rã từ tài liệu giáo trình.
     - Trên từng chương mục có nút *"Luyện tập chương này ✨"* để kích hoạt sinh đề kiểm tra tức thì.
  4. **Thẻ D — Quick Practice Presets (`col-span-12 lg:col-span-8 rounded-2xl bg-white border border-gray-100 shadow-sm p-6`)**:
     - 3 thẻ bài thi chuẩn hóa theo ma trận môn học:
       - *Ôn tập chương*: 15 câu • 20 phút.
       - *Đề thi Giữa kỳ*: 25 câu • 60 phút.
       - *Đề thi Cuối kỳ*: 27 câu • 90 phút.
     - Bấm vào mở ngay phòng thi `/practice/:attemptId`.
  5. **Thẻ E — Persistent AI Tutor Dock (`col-span-12 rounded-2xl bg-white border border-gray-100 shadow-sm p-6`)**:
     - Khung hội thoại AI bám sát ngữ cảnh môn học hiện tại.
     - 3 nút câu hỏi gợi ý nhanh nền `#EDE9FE` chữ `#7C3AED`:
       - *"Tóm tắt các công thức cốt lõi cần nhớ"*
       - *"Những lỗi sai phổ biến khi làm bài thi môn này"*
       - *"Cho tôi 1 bài tập tình huống thực tế kèm lời giải"*
- **Dữ liệu & API**:
  - `GET /api/v1/courses/{course_id}`
  - `GET /api/v1/courses/{course_id}/summary` (trả về HTTP 200 với `data=null` khi chưa có tóm tắt; `status="generating"` thì hiện "Đang chuẩn bị tóm tắt..." và polling 5s; `status="completed"` thì hiển thị)
  - `POST /api/v1/courses/{course_id}/summary`
  - `GET /api/v1/documents?course_id={course_id}`
  - `POST /api/v1/courses/{course_id}/question-banks/generate`

---

### MÀN HÌNH 3: `CoursesView.vue` — Danh sách Không gian Môn học
- **Đường dẫn**: `/courses`
- **Mục đích**: Quản lý toàn bộ môn học trong học kỳ hiện tại hoặc các kỳ trước.
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Thành phần giao diện**:
  1. **Thanh công cụ**:
     - Ô tìm kiếm môn học (Lưu ý quan trọng: **Lọc Client-side** vì Backend không hỗ trợ query param `search`).
     - Bộ lọc: Trạng thái (`active`/`archived`), Học kỳ, Niên khóa.
     - Nút tím khuyến nghị: *"Thêm môn học mới"*.
  2. **Lưới thẻ môn học (Bento Cards Grid)**:
     - Thẻ môn học bo góc `rounded-2xl`, hiển thị mã môn, tên môn, giảng viên, số tài liệu và số bài tập.
     - Menu thao tác: Chỉnh sửa, Lưu trữ, Xóa (kèm modal xác nhận an toàn).
  3. **Thanh phân trang (Pagination Bar)**:
     - Hiển thị theo `skip` và `limit`, công thức: `skip = (page - 1) * limit`.
- **Dữ liệu & API**:
  - `GET /api/v1/courses?status=...&semester=...&skip=0&limit=50`
  - `POST /api/v1/courses`
  - `DELETE /api/v1/courses/{course_id}`

---

### MÀN HÌNH 4: `CalendarView.vue` — Lịch học tập Hợp nhất (Unified Calendar)
- **Đường dẫn**: `/calendar`
- **Mục đích**: Tổng hợp mọi sự kiện học tập từ 4 nguồn trên 1 giao diện trực quan.
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Thành phần giao diện**:
  1. Bộ chuyển chế độ: Tháng (Month View), Tuần (Week View), Ngày (Day View).
  2. Bộ lọc nhãn: *Lịch học*, *Hạn nộp bài tập*, *Lịch thi*, *Tác vụ ôn thi AI*.
  3. Màu sắc sự kiện:
     - Tím: Tiết học trên lớp (`schedules`).
     - Đỏ / Cam: Hạn nộp bài tập (`assignments`).
     - Hổ phách / Vàng: Lịch thi (`exams`).
     - Xanh ngọc: Tác vụ ôn tập AI (`study_plans`).
  4. Modal chi tiết sự kiện khi bấm vào từng ô lịch.
- **Dữ liệu & API**:
  - `GET /api/v1/calendar?start_date={start}&end_date={end}`

---

### MÀN HÌNH 5: `DocumentsView.vue` — Kho Quản lý & Bóc tách Tài liệu
- **Đường dẫn**: `/documents`
- **Mục đích**: Trung tâm lưu trữ giáo trình, đề cương, slide bài giảng.
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Thành phần giao diện**:
  1. Khu vực kéo thả Upload Dropzone (hỗ trợ PDF, DOCX, TXT, Ảnh scan tối đa 25MB).
  2. Bộ lọc theo Môn học và Thẻ nhãn.
  3. Bảng dữ liệu tài liệu: Tên file, Môn học, Dung lượng, Ngày tải, Trạng thái (`pending`, `processing`, `embedded`, `failed`). Sẵn sàng cho AI = `embedded`.
  4. Thao tác: Xem trước (Presigned URL 15 phút), Tải về máy, Xóa tài liệu.
- **Dữ liệu & API**:
  - `POST /api/v1/documents/upload`
  - `GET /api/v1/documents`
  - `GET /api/v1/documents/{document_id}`
  - `DELETE /api/v1/documents/{document_id}`

---

### MÀN HÌNH 6: `ChatView.vue` — Gia sư AI Đa lượt (Conversational RAG)
- **Đường dẫn**: `/chat`
- **Mục đích**: Đối thoại học thuật chuyên sâu dựa trên nguồn tài liệu đã tải lên.
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Thành phần giao diện**:
  1. **Thanh bên Lịch sử (Conversations Sidebar)**: Danh sách các phiên hội thoại, nút *"Cuộc trò chuyện mới"*.
  2. **Thanh chọn Ngữ cảnh (Scope Selector Header)**: Cho phép giới hạn gia sư trả lời theo: Toàn bộ môn học, 1 tài liệu cụ thể hoặc tất cả tài liệu.
  3. **Khung tin nhắn (Message Viewport)**:
     - Bong bóng tin nhắn AI render Markdown chuẩn: Công thức toán KaTeX ($x = \frac{-b \pm \sqrt{b^2-4ac}}{2a}$), bảng biểu, khối code có nút copy.
     - **Thẻ Trích dẫn Nguồn (Citations Chips)**: Hiển thị tên file và số trang. Bấm vào mở modal hiển thị đoạn văn gốc được trích xuất từ `document_chunks`.
  4. **Ô nhập tin nhắn (Input Dock)**: Ô textarea tự co giãn, nút gửi mũi tên tím.
- **Dữ liệu & API**:
  - `GET /api/v1/chat/conversations`
  - `POST /api/v1/chat/conversations`
  - `POST /api/v1/chat/conversations/{conversation_id}/messages`

---

### MÀN HÌNH 7: `PracticeView.vue` — Phòng Luyện thi & Chấm điểm Tự động
- **Đường dẫn**: `/practice/:attemptId`
- **Mục đích**: Giao diện làm bài thi thử có tính giờ và xem kết quả chấm thi AI chi tiết.
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Thành phần giao diện**:
  1. **Thanh đầu trang (Exam Header)**: Bộ đếm ngược thời gian (Timer), nút *"Nộp bài thi"*.
  2. **Khung nội dung câu hỏi**:
     - Câu hỏi trắc nghiệm: 4 phương án Radio buttons A, B, C, D.
     - Câu hỏi tự luận: Khung textarea soạn thảo bài làm.
  3. **Thanh điều hướng Bento Câu hỏi (Question Navigator Rail)**: Ma trận các số câu 1, 2, 3... đổi màu khi đã làm bài.
  4. **Màn hình Tổng kết Kết quả (Sau khi nộp)**:
     - Điểm số tổng kết, tỷ lệ đúng/sai.
     - Xem lại chi tiết từng câu:
       - Trắc nghiệm: Hiển thị đáp án đúng và lời giải thích.
       - Tự luận: Hiển thị nhận xét chi tiết của AI (Điểm thành phần, Điểm mạnh, Điểm thiếu sót, Gợi ý hoàn thiện).
- **Dữ liệu & API**:
  - `GET /api/v1/practice/attempts/{attempt_id}`
  - `POST /api/v1/practice/attempts/{attempt_id}/submit`
  - *(Lưu ý: `PracticeAttempt.status` gồm `in_progress`, `graded`. Giữ hỗ trợ trạng thái chấm nền với `graded_at === null` khi Backend chuyển sang bất đồng bộ).*

---

### MÀN HÌNH 8: `PlansView.vue` — Lộ trình Ôn thi Thích ứng (AI Study Plan)
- **Đường dẫn**: `/plans`
- **Mục đích**: Quản lý kế hoạch ôn thi thích ứng do AI phân bổ.
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Thành phần giao diện**:
  1. Nút *"Tạo kế hoạch ôn thi mới bằng AI"*.
  2. Danh sách các nhiệm vụ ôn tập theo ngày (Bento timeline cards).
  3. Thao tác trên từng nhiệm vụ: Chấp nhận (`accept`), Bỏ qua (`dismiss`), Hoàn thành (`complete`).
  4. Nút *"Chấp nhận tất cả lộ trình"* để tự động đồng bộ vào Lịch học `/calendar`.
- **Dữ liệu & API**:
  - `GET /api/v1/study-plans`
  - `POST /api/v1/study-plans/generate`
  - `POST /api/v1/study-plans/{plan_id}/items/{item_id}/accept`

---

### MÀN HÌNH 9: `QuotaView.vue` & `PaymentQrModal.vue` — Gói cước & Nâng cấp Pro VietQR
- **Đường dẫn**: `/settings/quota`
- **Mục đích**: Xem gói cước hiện tại và thanh toán VietQR tự động kích hoạt gói Pro.
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Thành phần giao diện**:
  1. Thông tin gói cước hiện tại (`current_plan_code`), tên gói, hạn sử dụng và số ngày còn lại lấy từ `GET /api/v1/subscriptions/current`.
  2. Bảng so sánh đặc quyền gói Free vs Pro. *(Lưu ý: Chưa có API cấp số lượt AI đã dùng trong ngày cho client; banner quota >= 80% chưa có API)*.
  3. Nút *"Nâng cấp Pro ngay (50.000đ/tháng)"*.
  4. **`PaymentQrModal.vue` (Modal Quét mã VietQR)**:
     - Ảnh mã QR chuẩn NAPAS 247 tạo tự động từ `POST /api/v1/payments/create-qr`.
     - Thông tin chi tiết: `bank_name`, `account_number`, `amount_vnd` (50.000 đ), `reference_code` kèm nút Sao chép 1 chạm.
     - Đồng hồ đếm ngược hạn thanh toán 15 phút.
     - Polling tự động kiểm tra trạng thái mỗi 3 giây qua `GET /api/v1/payments/{payment_id}/status`, dừng khi `status` thuộc `{completed, paid, failed, cancelled, expired}`; `completed` hoặc `paid` là thành công, rồi làm mới `GET /api/v1/subscriptions/current`.
     - Khi SePay Webhook kích hoạt thành công: Tự động chuyển sang màn hình thành công và nâng cấp hạn ngạch.
- **Dữ liệu & API**:
  - `GET /api/v1/subscriptions/current`
  - `POST /api/v1/payments/create-qr`
  - `GET /api/v1/payments/{payment_id}/status`

---

### MÀN HÌNH 10: `AdminUsersView.vue` & `AdminStatsView.vue` (Cổng Quản trị Admin)
- **Đường dẫn**: `/admin/users` và `/admin/analytics`
- **Quyền hạn**: Bắt buộc `role: "admin"`.
- **Trạng thái thực tế**: `✅ Hoàn thiện`.
- **Thành phần giao diện**:
  - `/admin/users`: Bảng quản lý người dùng, tìm kiếm theo email/tên, khóa/mở khóa tài khoản (`is_active`), đổi vai trò, đổi gói Pro thủ công qua `PATCH /api/v1/admin/users/{user_id}/status`.
  - `/admin/analytics`: Bảng điều khiển viễn thám AI: Biểu đồ tiêu thụ token AI, độ trễ phản hồi, chi phí ước tính, dung lượng MinIO và hàng đợi Celery qua `GET /api/v1/admin/ai/analytics` và `GET /api/v1/admin/system/overview`.
