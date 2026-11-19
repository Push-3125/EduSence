# Câu Hỏi Mở & Điểm Cần Chốt (Open Questions) — EduSense Frontend

Tài liệu này ghi nhận các điểm chưa xác định hoặc có sự khác biệt giữa các tài liệu đặc tả cần Product Owner / Backend xác nhận.

## 1. Nơi lưu trữ `refresh_token` ở phía Client (`DECISION-PENDING-01`)
- **Tham chiếu**: `10-discrepancies-and-status-matrix.md` (Mục 4.1.9).
- **Hiện trạng**: Toàn bộ logic đọc/ghi token được cô lập hoàn toàn trong một file duy nhất `src/api/tokenStorage.ts` (`access_token` lưu trong bộ nhớ RAM, `refresh_token` lưu trong `localStorage` để duy trì phiên khi người dùng F5 tải lại trang).
- **Câu hỏi**: Product Owner có muốn giữ nguyên cơ chế lưu `refresh_token` tại `localStorage` hay chuyển sang cơ chế khác trong tương lai?

## 2. Hành vi sau khi Đăng ký tài khoản `POST /api/v1/auth/register` (`DECISION-PENDING-02`)
- **Tham chiếu**: `08-api-integration-mapping.md` (Module 1) vs `02-feature-specification.md` (FEAT-01).
- **Hiện trạng**: Theo nguồn chân lý số 1 (`08-api-integration-mapping.md` và `swagger.json`), `POST /api/v1/auth/register` trả về `RegisterResponse` với `data: UserData` (không trả về `access_token` và `refresh_token`). Trong khi đó, `02-feature-specification.md` ghi sau khi đăng ký sẽ lưu cặp token và chuyển vào `/dashboard`.
- **Câu hỏi**: Ở Giai đoạn làm UI Đăng ký, sau khi `POST /api/v1/auth/register` thành công (HTTP 201), Frontend nên:
  1. Tự động gọi tiếp `POST /api/v1/auth/login` với `{ email, password }` vừa nhập để lấy token và đưa thẳng vào `/dashboard`?
  2. Hay thông báo đăng ký thành công và chuyển hướng người dùng sang `/login`?

## 3. Thời hạn đếm ngược 15 phút của đơn thanh toán VietQR (`DECISION-PENDING-03`)
- **Tham chiếu**: `10-discrepancies-and-status-matrix.md` (Mục 4.1.10) & `08-api-integration-mapping.md` (Module 18).
- **Hiện trạng**: `POST /api/v1/payments/create-qr` trả về `PaymentQRData` không có trường `expires_at`.
- **Câu hỏi**: Ở Giai đoạn làm UI `PaymentQrModal`, có hiển thị bộ đếm ngược 15 phút tính từ thời điểm client nhận phản hồi tạo QR hay ẩn bộ đếm ngược?

## 4. Số lượng Endpoint thực tế trong `swagger.json` và `08-api-integration-mapping.md`
- **Tham chiếu**: Theo đặc tả, swagger.json có 117 operation trên 87 path.
- **Hiện trạng**: Toàn bộ các operation có mặt trong `08-api-integration-mapping.md` và `swagger.json` đã được ánh xạ đầy đủ 100% trong `src/api/*`.

## 5. Cấu trúc chuẩn `CourseSummaryData.chapters` / `key_concepts` & Quy ước ghép chương (`CHỐT THEO SOURCE BACKEND`)
- **Tham chiếu**: `backend/app/services/course_summary_service.py` (dòng 54-70: `ChapterItem`, `ConceptItem`, `GeneratedCourseSummary`) và `backend/app/api/v1/courses.py` (dòng 198-210: `CourseSummaryData`).
- **Cấu trúc JSON thật từ Backend**:
  1. `chapters: CourseChapterItem[]`:
     - `chapter_index: number` (số nguyên bắt đầu từ 1: 1, 2, 3...).
     - `title: string` (tên chương học, vd: `"Chương 1: Giới thiệu..."`).
     - `description: string` (mô tả nội dung chi tiết các chủ đề của chương; frontend giữ fallback `description || summary`).
     - `key_topics: string[]` (danh sách chủ đề con/tiểu mục trong chương).
  2. `key_concepts: CourseKeyConceptItem[]`:
     - `concept: string` (tên khái niệm / thuật ngữ cốt lõi; frontend giữ fallback `concept || term`).
     - `definition: string` (định nghĩa sư phạm của khái niệm).
     - `chapter_index: number` (chỉ số chương liên kết, mặc định 1).
  3. **Quy ước ghép chương với `chapter_index` của ngân hàng đề**:
     - Trong Backend, `PracticeQuestionBankDTO` và `PracticeQuestionDTO` (`backend/app/services/question_generation_service.py` dòng 310, 328) lưu `chapter_index: int | None` và `chapter_name: str | None`.
     - `chapter_index` của ngân hàng đề là số nguyên bắt đầu từ `1`, **khớp 1-1** với `ChapterItem.chapter_index` trong tóm tắt môn học.
     - Khi người học tạo bài tập cho chương (gọi `POST /api/v1/courses/{id}/question-banks/generate`), Frontend gửi `chapter_index = chapNum` và `chapter_name = chapTitle`.
     - Phía Frontend, tab Bài tập lọc bộ đề theo từng chương bằng điều kiện `b.chapter_index === chapNum`. Các đề có `chapter_index == null` được gom vào nhóm "Chưa phân chương".

## 6. Định dạng trường `answer_text` cho câu hỏi trắc nghiệm khi nộp bài (`CHỐT THEO SOURCE BACKEND`)
- **Tham chiếu**: `backend/app/services/grading_service.py` (dòng 625-672: hàm `_is_mcq_answer_correct`) và `backend/app/services/question_generation_service.py` (dòng 115, 555, 837-870).
- **Cấu trúc options & quy tắc so khớp**:
  1. `options` trong Backend luôn là mảng chuỗi `list[str]` (danh sách 4 lựa chọn).
  2. Backend hàm `_is_mcq_answer_correct(student_ans, correct_ans, options)` hỗ trợ linh hoạt cả 2 cách gửi:
     - Khớp chuỗi chính xác: so sánh trực tiếp `student_norm == correct_norm` (Dòng 640).
     - Gửi ký hiệu chữ cái: nếu `student_ans` là `'A'`, `'B'`, `'C'`, `'D'` (Dòng 644-652), Backend tự tính `idx = ord(s_letter) - ord('a')` và lấy `options[idx]` để so với `correct_ans`.
     - Bóc tiền tố: tự động bỏ tiền tố `"A. "`, `"B) "` để so sánh (Dòng 666-671).
  3. Hàm `buildAnswerText(questionType, rawAnswer)` tại `src/features/practice/answerUtils.ts` chuẩn hóa `rawAnswer` (hỗ trợ cả chuỗi option text lẫn index số 0/1/2/3 sang `'A'`/`'B'`/`'C'`/`'D'`), đảm bảo tương thích 100% với Backend.

## 7. Các giá trị trạng thái `status` của Lượt làm bài (`CHỐT THEO SOURCE BACKEND`)
- **Tham chiếu**: `AttemptDetailDTO.status`, `AttemptResultDTO.status` và `backend/app/repositories/practice_repo.py`.
- **Giá trị chuẩn**:
  1. `PracticeAttempt.status` gồm: `in_progress`, `graded`.
  2. Frontend luôn giữ hỗ trợ trạng thái chấm nền (`graded_at === null` hoặc khi nộp xong đang chờ chấm) để sẵn sàng khi Backend đổi sang bất đồng bộ.
  3. Lượt làm bài được coi là hoàn tất khi `status === 'graded'` hoặc `Boolean(graded_at)`.

## 8. Trạng thái giao dịch và Polling `GET /api/v1/payments/{payment_id}/status` (`CHỐT THEO SOURCE BACKEND`)
- **Tham chiếu**: `08-api-integration-mapping.md` (Module 18) & `PaymentStatusData.status`.
- **Quy tắc thực tế**:
  1. Khi tạo mã QR qua `POST /api/v1/payments/create-qr` với `{ plan_code: 'pro' }`, trạng thái ban đầu là `pending`.
  2. Frontend thực hiện polling `GET /api/v1/payments/{payment_id}/status` mỗi 3 giây.
  3. Polling thanh toán dừng khi `status` thuộc `{completed, paid, failed, cancelled, expired}`. Trong đó `completed` hoặc `paid` được xem là thành công, sau đó tự động làm mới `GET /api/v1/subscriptions/current` và `GET /api/v1/subscriptions/history`.

## 9. Lưu trữ tùy chọn Thông báo & Giao diện tại `SettingsPage` (`ASSUMPTION-SETTINGS-01`)
- **Tham chiếu**: `08-api-integration-mapping.md`.
- **Giả định**:
  1. Swagger / `08-api-integration-mapping.md` không có endpoint lưu cấu hình giao diện hoặc bật/tắt thông báo cá nhân của người học.
  2. `SettingsPage` sử dụng `GET /api/v1/users/profile/me` để đồng bộ email tài khoản và `POST /api/v1/auth/password-reset/request` cho thao tác bảo mật mật khẩu, còn các công tắc thông báo/giao diện được quản lý ở trạng thái client.

## 10. Trạng thái tài liệu `DocumentData.status` (`CHỐT THEO SOURCE BACKEND`)
- **Tham chiếu**: `backend/app/repositories/document_repo.py` và `backend/app/services/document_service.py`.
- **Quy tắc thực tế**:
  1. `DocumentData.status` gồm 4 giá trị chuẩn: `pending`, `processing`, `embedded`, `failed`.
  2. "Sẵn sàng" cho AI = `embedded` (tài liệu đã được bóc tách và nhúng vector vào pgvector thành công).
  3. "Đang xử lý" = `pending` hoặc `processing`.
  4. Đã thay thế toàn bộ logic sử dụng `"ready"` cũ bằng `"embedded"` (lọc tài liệu chọn cho chat và tạo đề, trạng thái trống "chưa có tài liệu", vô hiệu hóa nút submit khi chưa có tài liệu sẵn sàng, và thanh tiến trình bóc tách chunk).

## 11. Xử lý phản hồi Tóm tắt môn học `GET /api/v1/courses/{id}/summary` (`CHỐT THEO SOURCE BACKEND`)
- **Tham chiếu**: `backend/app/api/v1/courses.py` (hàm `get_course_summary` dòng 534-537) và `backend/app/services/course_summary_service.py`.
- **Quy tắc thực tế**:
  1. Khi môn học chưa có bản tóm tắt, API trả về HTTP 200 với `data: null`. Frontend xử lý `data === null` là chưa có tóm tắt.
  2. Khi `status="generating"`: Frontend hiển thị giao diện "Đang chuẩn bị tóm tắt..." và kích hoạt polling 5 giây.
  3. Khi `status="completed"`: Frontend hiển thị toàn bộ nội dung tóm tắt học phần, cây chương mục (`chapters`) và các khái niệm cốt lõi (`key_concepts`).

