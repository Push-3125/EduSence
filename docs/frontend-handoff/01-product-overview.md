# 01. Product Overview — EduSense

> **Hệ thống Trợ lý Tự học Thông minh Ứng dụng Trí tuệ Nhân tạo (AI-Powered Self-Study & Lifelong Learning Support System)**  
> *Tài liệu đặc tả bàn giao phục vụ quá trình thiết kế và tái xây dựng Frontend trên Google AI Studio.*

---

## 1. Tầm nhìn & Mục tiêu sản phẩm (Vision & Mission)

### 1.1. Định vị sản phẩm (Product Identity)
EduSense là nền tảng **trợ lý tự học cá nhân thông minh (AI Personal Learning Assistant)** dành cho **mọi người muốn học** (những người tự học, học sinh, sinh viên, người đi làm ôn chứng chỉ hoặc nghiên cứu chuyên môn độc lập).
- **Là gì**: Nền tảng đồng hành học tập cá nhân, giúp người học quản lý toàn bộ vòng đời môn học/khóa học, tự động hóa việc tóm tắt tài liệu, tổ chức lịch thi/chứng chỉ/bài tập, ôn luyện kiến thức thông qua ngân hàng câu hỏi AI và gia sư trò chuyện học thuật có trích dẫn nguồn kiểm chứng chính xác.
- **Không phải là gì**: EduSense **không** giới hạn riêng cho môi trường đại học, không phải hệ thống quản lý trường học (School ERP), không phải hệ thống quản trị đào tạo hành chính (LMS giảng viên điểm danh, chấm thi chính quy), và không lưu trữ thông tin quản lý hành chính trường học.
- **Phong cách thẩm mỹ nhận diện (Design System Chính Thức)**: Chốt chính thức **Phương án 1 — Modern Purple & Minimal** với tỷ lệ vàng 70-20-10 và phong cách Bento UI tinh gọn:
  - *Primary*: `#7C3AED` (Tím hiện đại biểu trưng cho trí tuệ & AI).
  - *Deep Purple*: `#6D28D9` (Tím đậm cho hover, focus ring & điểm nhấn).
  - *Light Lavender*: `#EDE9FE` (Tím nhạt cho tag, chip trích dẫn).
  - *Background*: `#F3F4F6` (Xám nhạt canvas toàn hệ thống).
  - *Text / Heading*: `#334155` (Slate-700 êm mắt cho toàn bộ chữ đọc và tiêu đề).
  - *Card / Surface*: `#FFFFFF` (Trắng cho mặt thẻ Bento Card).
  - *Quy tắc 70-20-10*: 70% Trắng/Xám, 20% Tím nhạt/Slate, 10% Tím đậm nhấn; hạn chế đường viền và tránh lạm dụng gradient.

### 1.2. Mục tiêu chiến lược
1. **Giải quyết tình trạng quá tải thông tin & tài liệu**: Bất kỳ ai khi tự học (ôn thi đại học, học chuyên ngành, học lập trình, thi chứng chỉ CFA, IELTS, PMP...) đều phải đối mặt với hàng trăm trang tài liệu PDF/Word rời rạc. EduSense tập trung hóa toàn bộ tài liệu vào các không gian học tập khoa học.
2. **Khai thác sức mạnh Generative AI chuẩn xác (Grounded RAG)**: Tận dụng mô hình ngôn ngữ lớn Google Gemini AI (thông qua Backend Adapter) kết hợp với công nghệ truy xuất tăng cường vector (pgvector 768 chiều) để trả lời mọi thắc mắc học thuật, đảm bảo 100% câu trả lời đều có trích dẫn tài liệu cụ thể, loại bỏ hiện tượng ảo giác (hallucination).
3. **Thúc đẩy phương pháp học chủ động (Active Recall & Spaced Repetition)**: Chuyển đổi tài liệu tĩnh thành các đề thi thử trắc nghiệm & câu hỏi tự luận, chấm điểm tự động và lập lộ trình ôn tập cá nhân hóa gắn liền với hạn chót mục tiêu của người học.

---

## 2. Đối tượng người dùng mục tiêu (Target Personas)

### Persona 1: Người muốn học & Người tự học (Primary Actor — Self-Learners)
Bao gồm mọi cá nhân có nhu cầu tiếp thu kiến thức và nâng cao năng lực:
- **Sinh viên đại học & Sau đại học**: Học các môn đại cương, chuyên ngành, làm đồ án/nghiên cứu.
- **Học sinh trung học phổ thông**: Ôn thi tốt nghiệp, thi học sinh giỏi, các kỳ thi đánh giá năng lực.
- **Người đi làm & Chuyên gia tự học (Lifelong Learners)**: Ôn thi chứng chỉ chuyên môn (AWS, PMP, CPA, IELTS, CFA, Y khoa, Luật...), đọc tài liệu kỹ thuật chuyên sâu.
- **Nỗi đau chung (Pain points)**:
  - Tài liệu học tập nằm rải rác trên Drive, Zalo, thư mục máy tính cá nhân.
  - Sát ngày thi/hạn chót không kịp đọc hết giáo trình 300–500 trang để nắm kiến thức cốt lõi.
  - Thiếu đề thi thử hoặc câu hỏi ôn tập bám sát tài liệu riêng của mình.
  - Khó tự đánh giá câu trả lời tự luận (essay/short-answer questions).
  - Không biết phân bổ thời gian ôn tập hợp lý khi mục tiêu học tập dồn dập.
- **Mục tiêu trong app**: Tải tài liệu lên $\rightarrow$ Nhận tóm tắt chương mục $\rightarrow$ Đặt câu hỏi cho Gia sư AI $\rightarrow$ Tạo đề ôn tập $\rightarrow$ Lập kế hoạch học tập thích ứng bám theo lịch thi/hạn chót.

### Persona 2: Quản trị viên hệ thống (Secondary Actor — Admin)
- **Đặc điểm**: Đội ngũ vận hành kỹ thuật và quản trị viên hệ thống.
- **Mục tiêu trong app**:
  - Quản lý tài khoản người học (kích hoạt, tạm khóa vi phạm).
  - Giám sát hạn ngạch tiêu thụ AI token (Quota monitoring & System health).
  - Điều chỉnh chính sách hạn ngạch của các gói (Free vs Pro).
  - Theo dõi dung lượng lưu trữ tài liệu (MinIO) và số lượng vector chunks trong database.

---

## 3. Các giá trị cốt lõi (Core Value Propositions)

```
┌────────────────────────────────────────────────────────────────────────┐
│                          EDUSENSE CORE VALUES                          │
├───────────────────┬────────────────────┬───────────────────────────────┤
│ 1. Learning Hub   │ 2. Smart Ingestion │ 3. Grounded AI Tutoring (RAG) │
│ Quản lý môn học,  │ Tải PDF, DOCX,     │ Chat gia sư AI đa lượt,       │
│ khóa học, bài tập │ TXT, ảnh OCR       │ trích dẫn chính xác trang     │
│ & lịch thi mục tiêu│ MinIO + pgvector  │ và tài liệu nguồn tham khảo   │
├───────────────────┼────────────────────┼───────────────────────────────┤
│ 4. Active Recall  │ 5. Spaced Study    │ 6. Progress & Mastery         │
│ Sinh đề trắc      │ Lập kế hoạch ôn tập│ Dashboard trực quan hóa       │
│ nghiệm & tự luận; │ tự động từ hạn nộp │ chuỗi ngày học, tỷ lệ         │
│ AI chấm bài văn   │ & lịch thi         │ hoàn thành & hạn ngạch token  │
└───────────────────┴────────────────────┴───────────────────────────────┘
```

1. **Learning Organization (Trung tâm tổ chức học tập)**:
   - Tổ chức theo từng khóa học/môn học (`courses`), gán bài tập/nhiệm vụ (`assignments`), lịch thi/chứng chỉ (`exams`), thời khóa biểu hàng tuần (`schedules`), và tổng hợp lên một Lịch học duy nhất (`calendar`).
2. **Multi-Format Ingestion (Lưu trữ & bóc tách thông minh)**:
   - Upload file an toàn lên Object Storage (MinIO) qua Presigned URLs.
   - Bóc tách văn bản đa định dạng (PDF, DOCX, TXT, OCR hình ảnh), chia nhỏ thành các đoạn ngữ nghĩa (chunks 800 ký tự) và nhúng vector 768 chiều.
3. **Grounded RAG Tutoring (Gia sư AI có kiểm chứng)**:
   - AI chỉ trả lời dựa trên tài liệu người học đã tải lên.
   - Mỗi câu trả lời đi kèm danh sách trích dẫn (`citations`) hiển thị tên file, trang và đoạn trích thực tế.
4. **Adaptive Assessment Engine (Bộ máy luyện tập & khảo thí)**:
   - Sinh bộ câu hỏi theo ma trận độ khó (Dễ, Trung bình, Khó) hoặc ma trận chuẩn hóa (*Ôn tập chương*, *Thi giữa kỳ/mô phỏng*, *Thi cuối kỳ/chứng chỉ*).
   - Chấm điểm trắc nghiệm tức thì; chấm câu hỏi tự luận bằng AI với thang điểm chi tiết (Rubric scoring) và lời khuyên cải thiện.
5. **Personalized Study Planning (Kế hoạch học tập thích ứng)**:
   - AI tính toán khoảng cách từ ngày hiện tại đến ngày thi để chia nhỏ lượng kiến thức cần ôn luyện thành các tác vụ hàng ngày (`study plan items`), cho phép người học Chấp nhận/Bỏ qua và đồng bộ vào Lịch học.
6. **Transparent Quota & Monetization (Minh bạch hạn ngạch & Nâng cấp Pro)**:
   - Phân cấp gói người dùng rõ ràng (Free vs Pro).
   - Tích hợp thanh toán quét mã QR chuẩn quốc gia (VietQR) và xác thực tự động qua SePay webhook trong vòng 3–5 giây.

---

## 4. Danh mục 24 Module chức năng toàn hệ thống

Toàn bộ hệ thống EduSense được cấu trúc thành **24 module nghiệp vụ** (tương ứng với 24 OpenAPI tags chuẩn của Backend):

| STT | Mã Module (Tag) | Tên chức năng | Phân quyền | Mục đích cốt lõi |
|:---:|---|---|:---:|---|
| 1 | `auth` | Xác thực & Bảo mật | Public / Learner | Đăng ký, đăng nhập Argon2id, JWT Access/Refresh tokens, Google OAuth2, khôi phục mật khẩu. |
| 2 | `users` | Hồ sơ người dùng | Learner | Thông tin cá nhân, tổ chức/trường học, chuyên ngành, sở thích giao diện. |
| 3 | `courses` | Khóa học & Môn học | Learner | Quản lý khóa học, giáo trình, giảng viên/tác giả, tóm tắt khóa học AI (`/summary`). |
| 4 | `assignments` | Nhiệm vụ & Bài tập | Learner | Theo dõi bài tập cần nộp, độ ưu tiên, hạn nộp và trạng thái hoàn thành. |
| 5 | `exams` | Lịch thi & Chứng chỉ | Learner | Quản lý lịch thi, ngày đánh giá chứng chỉ, địa điểm, mục tiêu điểm số. |
| 6 | `schedules` | Thời khóa biểu | Learner | Lịch học định kỳ trong tuần (tiết học lý thuyết, thực hành, tự học). |
| 7 | `calendar` | Lịch học tích hợp | Learner | Tập hợp lịch học, lịch thi, hạn nộp bài tập và lịch ôn thi trên 1 giao diện duy nhất. |
| 8 | `documents` | Tài liệu học tập | Learner | Upload tài liệu MinIO, quản lý file, xem trước, tải về, xóa file và trích xuất vector. |
| 9 | `tags` | Nhãn tài liệu | Learner | Gán nhãn phân loại tài liệu (Slide, Giáo trình, Đề cương, Tài liệu đọc thêm). |
| 10 | `chat` | Gia sư AI (RAG) | Learner | Tạo hội thoại, hỏi đáp AI đa lượt, tìm kiếm vector ngữ nghĩa, trích dẫn nguồn. |
| 11 | `summaries` | Tóm tắt tài liệu AI | Learner | Tóm tắt tài liệu học tập, trích xuất điểm cốt lõi, hỗ trợ xử lý nền qua Celery. |
| 12 | `question-banks` | Ngân hàng câu hỏi AI | Learner | Tự động sinh trắc nghiệm/tự luận từ tài liệu hoặc ma trận khóa học. |
| 13 | `practice` | Luyện tập & Chấm thi | Learner | Làm bài kiểm tra tính giờ, lưu câu trả lời, AI chấm tự luận chi tiết. |
| 14 | `study-plans` | Kế hoạch học tập AI | Learner | AI đề xuất lộ trình học hàng ngày, xác nhận tác vụ, đánh dấu hoàn thành. |
| 15 | `progress` | Báo cáo tiến độ | Learner | Dashboard thống kê chuỗi ngày học (streak), tỷ lệ hoàn thành mục tiêu. |
| 16 | `jobs` | Quản lý tác vụ nền | Learner | Polling kiểm tra tiến độ các tác vụ AI mất nhiều thời gian (Celery background tasks). |
| 17 | `notifications` | Thông báo & Cảnh báo | Learner | Cảnh báo hạn nộp bài, lịch thi sắp tới, thông báo hoàn tất tạo đề AI. |
| 18 | `payments` | Thanh toán VietQR | Learner | Tạo mã VietQR động, lắng nghe webhook SePay để kích hoạt Pro tự động. |
| 19 | `subscriptions` | Gói cước & Hạn mức | Learner | Xem gói hiện tại (Free/Pro), lịch sử đăng ký, thời hạn sử dụng. |
| 20 | `admin-users` | Quản trị tài khoản | Admin | Danh sách người học, tìm kiếm, kích hoạt hoặc khóa tài khoản, can thiệp gói cước. |
| 21 | `admin-quotas` | Quản trị hạn ngạch | Admin | Xem và chỉnh sửa hạn ngạch token/lượt sử dụng AI của các gói. |
| 22 | `admin-ai-quotas` | Báo cáo AI Usage | Admin | Phân tích chi tiết lượt gọi Gemini, top người dùng tiêu thụ token, telemetry logs. |
| 23 | `admin-system` | Giám sát hệ thống | Admin | Đo lường dung lượng MinIO, số dòng các bảng Postgres, trạng thái hàng đợi Celery. |
| 24 | `health` | Sức khỏe hệ thống | Public | Probes kiểm tra trạng thái hoạt động của Backend, Database, Redis, MinIO. |

---

## 5. Nguyên tắc kiến trúc phục vụ tái xây dựng Frontend

1. **Kiến trúc hướng API Client độc lập (Headless Client)**:
   - Web Client hoàn toàn không tương tác trực tiếp với Database, MinIO, Celery hay Google Gemini SDK. Mọi giao tiếp bắt buộc đi qua RESTful API Gateway tại `http://localhost:8000/api/v1/`.
2. **Xác thực phi trạng thái (Stateless JWT + Refresh Rotation)**:
   - Frontend lưu `access_token` trong bộ nhớ/Store (Pinia/React Context/Redux) và tự động làm mới khi gặp HTTP 401 thông qua API `POST /api/v1/auth/refresh`.
3. **Mô hình phản hồi đồng nhất (Standardized API Envelope)**:
   - Mọi API thành công: `{ "success": true, "data": <payload>, "meta": <pagination_or_extra> }`
   - Mọi API thất bại: `{ "success": false, "error": { "code": "ERROR_CODE", "message": "Thông báo lỗi", "details": ... } }`
4. **Không có dữ liệu giả lập (Zero Mock Policy)**:
   - Khi tái xây dựng trên Google AI Studio, toàn bộ dữ liệu phải được bind trực tiếp từ API. Khi chưa có dữ liệu, hiển thị **Empty State** với nút bấm hành động (Call To Action), tuyệt đối không hiển thị mảng dữ liệu mẫu hardcoded.
5. **Bộ màu chủ đạo chuẩn hóa**:
   - Sử dụng màu **Tím `#7C3AED`** cho các thành phần chính (Primary Buttons, Active States, AI Badges) và màu **Xám `#F3F4F6`** cho nền canvas, container mềm mại và thanh lịch.
