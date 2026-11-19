# 03. User Flows — EduSense

> **Sơ đồ & Đặc tả chi tiết các luồng thao tác thực tế của người dùng (End-to-End User Journeys)**  
> *Hướng dẫn trực quan hóa trình tự thao tác, trạng thái hệ thống và xử lý tình huống phát sinh.*

---

## 1. Luồng 1: Đăng ký, Đăng nhập & Khởi tạo môi trường học tập (Onboarding Flow)

```mermaid
sequenceDiagram
    autonumber
    actor Student as Sinh viên
    participant Web as Web Client (Frontend)
    participant API as API Backend
    participant DB as PostgreSQL
    participant Google as Google OAuth2

    alt Đăng ký tài khoản mới
        Student->>Web: Nhập Email, Họ tên, Mật khẩu
        Web->>API: POST /api/v1/auth/register
        API->>DB: Kiểm tra Email & Lưu User (Argon2id)
        API->>DB: Tạo bản ghi Quota mặc định (Free)
        API-->>Web: Trả về access_token & UserProfile
        Web->>Web: Lưu token vào Store & Chuyển hướng /dashboard
    else Đăng nhập với Google
        Student->>Web: Bấm "Tiếp tục với Google"
        Web->>API: GET /api/v1/auth/google/url
        API-->>Web: Trả về Google Auth URL
        Web->>Google: Chuyển hướng xác thực Google
        Google-->>Web: Trả về Callback kèm authorization_code
        Web->>API: POST /api/v1/auth/google/callback { code }
        API->>Google: Đổi code lấy Profile & Email
        API->>DB: Tìm hoặc Tạo User mới
        API-->>Web: Trả về access_token & UserProfile
        Web->>Web: Chuyển hướng /dashboard
    end
```

### Các bước chi tiết:
1. **Khởi tạo**: Người dùng vào trang Landing (`/`), bấm *"Bắt đầu miễn phí"* hoặc *"Đăng nhập"*.
2. **Nhập thông tin**: Điền form đăng ký với validation client (kiểm tra độ mạnh mật khẩu và trùng khớp mật khẩu).
3. **Phản hồi hệ thống**:
   - Nếu thành công: Cặp access_token và refresh_token được lưu an toàn tại Web Storage / in-memory client.
   - Nếu thất bại: Hiển thị thông báo lỗi cụ thể (ví dụ: *"Email này đã được đăng ký"*).
4. **Chào mừng lần đầu (First-time user)**:
   - Nếu sinh viên chưa có môn học nào, Dashboard hiển thị banner chào mừng và gợi ý bấm *"Thêm môn học đầu tiên"* để bắt đầu.

---

## 2. Luồng 2: Tải lên & Xử lý tài liệu học tập (Document Ingestion Flow)

```mermaid
flowchart TD
    A[Sinh viên kéo thả file PDF/DOCX/Ảnh] --> B{Kiểm tra file ở Client}
    B -- Dung lượng > 25MB hoặc sai đuôi --> C[Báo lỗi tại chỗ: File quá lớn hoặc không hỗ trợ]
    B -- Hợp lệ --> D[Gửi POST /api/v1/documents/upload]
    D --> E[Backend lưu file vào MinIO Object Storage]
    E --> F[Lưu metadata vào DB: trạng thái pending]
    F --> G[Đẩy tác vụ vào hàng đợi Celery Worker]
    G --> H[Worker bóc tách text: PyPDF2/Docx/OCR]
    H --> I[Chia text thành các chunks 800 ký tự]
    I --> J[Gọi Gemini Embedding 768 dimensions]
    J --> K[Lưu chunks & vector vào pgvector]
    K --> L[Cập nhật trạng thái tài liệu: embedded]
    L --> M[Frontend Polling hoặc Reload: Hiển thị sẵn sàng]
```

### Các bước chi tiết:
1. Sinh viên vào trang Tài liệu (`/documents`) hoặc tab Tài liệu trong Môn học (`/courses/:id`).
2. Chọn file hoặc kéo thả vào khung upload (hỗ trợ nhiều file cùng lúc).
3. Thanh tiến trình (Upload Progress Bar) hiển thị tỷ lệ tải lên.
4. Tài liệu xuất hiện trong danh sách với badge màu vàng: `Đang xử lý (processing)`.
5. Khi Backend bóc tách xong và nhúng vector vào `pgvector`, trạng thái chuyển sang badge xanh: `Sẵn sàng (embedded)`.
6. Sinh viên có thể bấm vào để xem trước nội dung, tải về qua Presigned URL hoặc gán nhãn môn học.

---

## 3. Luồng 3: Hỏi đáp Gia sư AI & Trích dẫn kiểm chứng (Grounded RAG Chat Flow)

```mermaid
sequenceDiagram
    autonumber
    actor Student as Sinh viên
    participant Web as Web Client (ChatView)
    participant API as API Backend
    participant PG as PostgreSQL (pgvector)
    participant Gemini as Google Gemini AI Adapter

    Student->>Web: Chọn môn học hoặc tài liệu làm ngữ cảnh
    Student->>Web: Nhập câu hỏi thắc mắc học thuật
    Web->>API: POST /api/v1/chat/conversations/{id}/messages
    API->>API: Nhúng câu hỏi thành Vector 768 chiều
    API->>PG: Tìm kiếm Cosine Distance (Top 5 Chunks theo user_id & scope)
    PG-->>API: Trả về 5 đoạn trích ngữ nghĩa liên quan nhất
    API->>Gemini: Gửi Prompt + 5 đoạn trích + Lịch sử hội thoại
    Gemini-->>API: Phản hồi câu trả lời Markdown + Số trích dẫn
    API->>API: GroundingChecker: Kiểm chứng độ khớp dữ liệu
    API->>PG: Lưu ChatMessage & Citations vào Database
    API-->>Web: Trả về câu trả lời hoàn chỉnh + mảng Citations
    Web->>Student: Render câu trả lời (KaTeX, Code) + Chip trích dẫn
    Student->>Web: Bấm vào Chip trích dẫn
    Web->>Student: Mở Modal hiển thị số trang và đoạn văn gốc trong tài liệu
```

### Các bước chi tiết:
1. Sinh viên vào `/chat`, tạo hội thoại mới hoặc chọn hội thoại cũ trong thanh bên.
2. Chọn phạm vi kiến thức (ví dụ: chỉ hỏi trong giáo trình môn *Giải tích 2*).
3. Đặt câu hỏi: AI trả lời rõ ràng, định dạng công thức toán học và bảng biểu đẹp mắt.
4. Điểm mấu chốt chống ảo giác: Bên dưới câu trả lời luôn có các thẻ trích dẫn (ví dụ: `[Tài liệu: Giao_trinh_GT2.pdf - Trang 42]`). Bấm vào thẻ để đọc ngay đoạn trích đối chiếu.

---

## 4. Luồng 4: Tóm tắt tài liệu & Bóc tách cấu trúc chương mục (Summarization Flow)

```mermaid
flowchart TD
    A[Bấm 'Tạo bản tóm tắt AI' trên Môn học hoặc Tài liệu] --> B{Độ dài tài liệu}
    B -- Tài liệu ngắn < 5000 ký tự --> C[Gọi xử lý Đồng bộ: Gemini Summarize]
    C --> D[Trả về kết quả ngay: HTTP 200]
    B -- Tài liệu dài / Toàn bộ môn --> E[Đẩy Celery Worker: HTTP 202 Accepted + job_id]
    E --> F[Frontend hiển thị trạng thái: AI đang đọc và phân tích...]
    F --> G[Frontend Polling GET /api/v1/jobs/{job_id} mỗi 2s]
    G --> H{Trạng thái Job}
    H -- pending / processing --> F
    H -- completed --> I[Lấy tóm tắt và danh sách chương mục hoàn chỉnh]
    I --> J[Hiển thị Overview, Key Takeaways và các nút Tạo đề theo chương]
```

### Các bước chi tiết:
1. Tại màn hình chi tiết môn học (`/courses/:id`), nếu chưa có tóm tắt, sinh viên bấm *"Tạo bản tóm tắt AI ✨"*.
2. Hệ thống tự động phân tích tất cả tài liệu thuộc môn học đó để trích xuất:
   - Tổng quan nội dung môn học.
   - Danh sách các chương mục trọng tâm (Chương 1, 2, 3...).
3. Sinh viên có thể bấm *"Tạo bài tập"* ngay trên từng chương mục để ôn luyện riêng cho chương đó.

---

## 5. Luồng 5: Sinh ngân hàng câu hỏi & Làm bài kiểm tra tương tác (Assessment & Practice Flow)

```mermaid
sequenceDiagram
    autonumber
    actor Student as Sinh viên
    participant Web as Web Client (PracticeView)
    participant API as API Backend
    participant DB as PostgreSQL
    participant Gemini as Google Gemini AI

    Student->>Web: Chọn Ma trận đề: Ôn tập chương (15 câu) hoặc Giữa kỳ (25 câu)
    Web->>API: POST /api/v1/courses/{id}/question-banks/generate
    API->>Gemini: Sinh câu hỏi bám sát tài liệu (Trắc nghiệm + Tự luận)
    Gemini-->>API: Trả về cấu trúc JSON câu hỏi, đáp án, giải thích, rubric
    API->>DB: Lưu QuestionBank & Questions
    API-->>Web: Trả về ngân hàng đề thi đã sẵn sàng
    Student->>Web: Bấm "Bắt đầu làm bài"
    Web->>API: POST /api/v1/practice/banks/{id}/attempts
    API-->>Web: Trả về attempt_id & Bộ câu hỏi (ẩn đáp án đúng)
    Web->>Student: Bắt đầu đếm ngược đồng hồ (Timer 20/60/90 phút)
    Student->>Web: Trả lời trắc nghiệm & nhập đoạn văn cho câu tự luận
    Student->>Web: Bấm "Nộp bài"
    Web->>API: POST /api/v1/practice/attempts/{id}/submit { answers }
    API->>API: Chấm tự động trắc nghiệm
    API->>Gemini: Gửi câu trả lời tự luận + Rubric để chấm điểm & nhận xét
    Gemini-->>API: Trả về điểm tự luận (0-10) + Góp ý chi tiết
    API->>DB: Cập nhật tổng điểm, lưu lịch sử lượt thi
    API-->>Web: Trả về kết quả đánh giá toàn diện
    Web->>Student: Hiển thị bảng điểm, phân tích đúng/sai và lời khuyên cải thiện
```

### Các bước chi tiết:
1. Sinh viên có thể chọn sinh đề nhanh theo ma trận hoặc tùy chỉnh số lượng câu hỏi.
2. Màn hình làm bài được tối ưu tập trung:
   - Có đồng hồ đếm ngược cảnh báo khi sắp hết giờ.
   - Thanh điều hướng danh sách câu hỏi bên phải giúp dễ dàng nhảy đến câu chưa làm.
   - Tự động lưu tạm câu trả lời vào LocalStorage để phòng ngừa mất mạng đột ngột.
3. Khi nộp bài: Nhận điểm số ngay lập tức cùng nhận xét của AI cho từng câu tự luận (chỉ ra chỗ thiếu ý, sai công thức hoặc gợi ý bổ sung luận điểm).

---

## 6. Luồng 6: Lập kế hoạch ôn tập AI & Đồng bộ Lịch học (Study Planning Flow)

```mermaid
flowchart TD
    A[Sinh viên chọn Kỳ thi mục tiêu hoặc Môn học] --> B[Bấm 'Lập kế hoạch ôn thi AI']
    B --> C[Gửi POST /api/v1/study-plans/generate]
    C --> D[AI tính khoảng cách đến ngày thi và lượng kiến thức]
    D --> E[Sinh ra danh sách các tác vụ ôn tập hàng ngày: trạng thái suggested]
    E --> F[Sinh viên xem trước lộ trình ôn tập trên PlansView]
    F --> G{Quyết định của sinh viên}
    G -- Chấp nhận từng mục hoặc Chấp nhận tất cả --> H[Trạng thái đổi sang accepted]
    H --> I[Tự động đồng bộ các buổi học vào Lịch học Calendar]
    G -- Bỏ qua mục không phù hợp --> J[Trạng thái đổi sang dismissed]
    I --> K[Đến ngày học: Sinh viên học xong bấm Hoàn thành completed]
    K --> L[Cộng điểm tiến độ vào Study Streak trên Dashboard]
```

---

## 7. Luồng 7: Theo dõi Hạn ngạch & Nâng cấp Pro qua VietQR (Monetization & VietQR Flow)

```mermaid
sequenceDiagram
    autonumber
    actor Student as Sinh viên
    participant Web as Web Client (QuotaView & Modal)
    participant API as API Backend
    participant SePay as Cổng thanh toán SePay
    participant BankApp as App Ngân hàng (VietQR)

    Student->>Web: Vào /settings/quota (hoặc hết hạn ngạch AI)
    Student->>Web: Bấm "Nâng cấp Pro ngay (50.000đ/tháng)"
    Web->>API: POST /api/v1/payments/create-qr { plan: "pro" }
    API->>API: Tạo PaymentOrder duy nhất (ví dụ: EDUPRO_7721)
    API-->>Web: Trả về payment_id, mã VietQR URL, số tiền, hạn 15p
    Web->>Student: Mở Modal hiển thị mã VietQR & Thông tin chuyển khoản
    Web->>API: Bắt đầu Polling GET /api/v1/payments/{payment_id}/status (mỗi 3s)
    Student->>BankApp: Mở app ngân hàng, Quét mã QR & Xác nhận chuyển tiền
    BankApp->>SePay: Chuyển khoản thành công qua Napas 247
    SePay->>API: Webhook POST /api/v1/payments/sepay/webhook
    API->>API: Xác thực API Key / Signature & Khớp mã đơn hàng EDUPRO_7721
    API->>API: Cập nhật PaymentOrder sang completed & User.plan = "pro" (+30 ngày)
    API->>API: Ghi nhận sổ cái WebhookEventLedger (Idempotent guard)
    API-->>SePay: HTTP 200 OK
    Web->>API: Lần Polling tiếp theo: GET /api/v1/payments/{payment_id}/status
    API-->>Web: Trả về status: "completed"
    Web->>Web: Dừng polling, Đóng modal, Hiển thị thông báo thành công
    Web->>Student: Tải lại trang, Hạn ngạch nâng cấp lên Pro ngay lập tức!
```

---

## 8. Luồng 8: Quản trị viên quản lý người dùng & Hệ thống (Admin Operations Flow)

```mermaid
flowchart TD
    A[Quản trị viên đăng nhập tài khoản Admin] --> B[Truy cập /admin/users]
    B --> C[Tìm kiếm sinh viên theo email hoặc tên]
    C --> D[Xem chi tiết mức độ tiêu thụ token và dung lượng lưu trữ]
    D --> E{Hành động quản trị}
    E -- Sinh viên vi phạm quy định --> F[Bấm Khóa tài khoản: PATCH status = suspended]
    E -- Sinh viên thanh toán thủ công hoặc trao học bổng --> G[Bấm Nâng gói: PATCH plan = pro]
    B --> H[Chuyển sang trang /admin/stats]
    H --> I[Xem biểu đồ tiêu thụ token Gemini toàn trường]
    I --> J[Kiểm tra dung lượng MinIO và hàng đợi Celery]
```
