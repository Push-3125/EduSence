# EduSense Frontend

Giao diện web của EduSense, trợ lý học tập AI cho sinh viên. Viết bằng Vue 3, TypeScript và Tailwind CSS, bố cục theo thiết kế Figma và lấy dữ liệu từ API backend.

## Trạng thái

- **Giao diện:** 22 màn hình theo định hướng Modern SaaS (dựa trên Figma), cùng màn Làm bài và trang nhận kết quả đăng nhập Google.
- **API:** dùng 97/113 thao tác của backend. Xem [phần chưa dùng](#api-chưa-dùng).
- **Nhánh:** `refactor/frontend-modern-saas` (tách từ `frontend-v2`), chưa merge vào `main`.
- **Hạn chế lớn nhất:** các tính năng AI trên tài liệu chưa dùng được vì backend chưa xử lý tài liệu sau khi tải lên. Xem [Lỗi backend cần sửa](#lỗi-backend-cần-sửa).

## Cách chạy

Yêu cầu: Docker Desktop và Node.js `^22.18.0` hoặc `>=24.12.0`.

Tại thư mục gốc của repo, khởi động backend:

```powershell
docker compose up -d
```

Tại thư mục `frontend/`, cài đặt và chạy giao diện:

```powershell
npm ci
npm run dev
```

| Dịch vụ | Địa chỉ |
|---|---|
| Giao diện | http://localhost:5173 |
| Tài liệu API | http://localhost:8000/docs |

Địa chỉ backend mặc định là `http://localhost:8000`. Để đổi, chép `.env.example` thành `.env` rồi sửa `VITE_API_BASE_URL`.

Database mới không có tài khoản admin. Muốn vào trang quản trị, cần cấp quyền admin cho một tài khoản trong database.

## Lệnh thường dùng

Chạy trong thư mục `frontend/`.

| Lệnh | Tác dụng |
|---|---|
| `npm run dev` | Chạy giao diện ở chế độ phát triển |
| `npm run test:unit -- --run` | Chạy unit và component test |
| `npm run lint` | Kiểm tra và tự sửa lỗi code |
| `npm run lint:check` | Kiểm tra oxlint ở chế độ read-only |
| `npm run lint:eslint-check` | Kiểm tra eslint ở chế độ read-only |
| `npm run type-check` | Kiểm tra kiểu TypeScript (`vue-tsc --build`) |
| `npm run build` | Kiểm tra kiểu và build bản production |
| `node scripts/generate-api-types.mjs` | Sinh lại `src/api/schema.ts` khi API đổi (backend phải đang chạy) |

## Cấu trúc thư mục

```text
src/
├── api/          API client (timeout, AbortSignal), token và type sinh tự động từ OpenAPI
├── assets/       main.css: token màu semantic, font và các class UI nền tảng
├── components/   Component dùng chung (ModalDialog, PageHeader, CardHeader, AsyncState...)
├── composables/  Logic dùng lại: useAsync, useConfirmAction, useCourses (có cache), useJobPolling, useToast
├── features/     Sub-components tách theo miền nghiệp vụ (academic, admin, assessment, chat, dashboard, documents, plans, settings, summaries)
├── layouts/      AppLayout (sau đăng nhập), AuthLayout (đăng nhập, đăng ký)
├── router/       Khai báo route và route guard (RBAC case-insensitive)
├── stores/       Pinia: auth (cross-tab sync, resilient restore), appearance, notifications
├── test/         Cấu hình test
├── utils/        Hàm thuần: định dạng, ánh xạ lỗi 422, nhãn, lịch, kế hoạch, ca thi, tải file
└── views/        Màn hình theo route, kết nối với các sub-components trong features/
```

## Quy ước khi viết code

- **Gọi API:** luôn dùng `apiRequest` trong `src/api/client.ts`. Gọi sai đường dẫn hoặc sai dữ liệu sẽ báo lỗi khi type-check.
- **Màu sắc:** chỉ dùng token trong `src/assets/main.css`, không viết mã hex trong component.
- **Trạng thái màn hình:** mỗi màn cần có trạng thái tải, trống và lỗi. Dùng `AsyncState` cho việc này.
- **Xóa có xác nhận:** dùng `useConfirmAction` cùng `ConfirmDialog`.
- **Quyền truy cập:** route guard chỉ phục vụ điều hướng, quyền thật do backend kiểm tra.
- **Dữ liệu chưa có API:** giữ chỗ trên giao diện và ghi "Chưa khả dụng", không hiển thị số giả.

## Màn hình

| Nhóm | Màn hình | Chức năng chính |
|---|---|---|
| Công khai | Giới thiệu, Đăng nhập, Đăng ký, Khôi phục mật khẩu | Ghi nhớ đăng nhập, đăng nhập Google, đặt lại mật khẩu qua mã |
| Học tập | Trang chủ | Hạn nộp gần nhất, tiến độ các môn, kế hoạch hôm nay, thống kê tuần |
| | Lịch | Lưới theo khung giờ và theo tháng, thêm lịch học, cảnh báo trùng lịch, tải trọng |
| | Môn học | Thêm, sửa, lưu trữ, xóa, xem tiến độ, nhóm học kỳ trước |
| | Bài tập | Nhóm theo quá hạn, tuần này, sắp tới, đã xong; lọc và cập nhật trạng thái |
| | Lịch thi | Thêm, sửa, xóa, chọn ca thi, đếm ngày đến kỳ thi |
| | Kế hoạch | Tạo bằng AI hoặc thủ công, duyệt và hoàn thành nhiệm vụ, xem theo tuần hoặc theo môn |
| Tài liệu và AI | Tài liệu | Tải lên, tìm kiếm, lọc theo môn, sắp xếp, gắn thẻ, xóa |
| | Tóm tắt tài liệu | Tạo tóm tắt theo tác vụ nền, đọc, sao chép, tải `.txt`, xóa |
| | Trợ lý AI | Chat theo phạm vi tài liệu, lịch sử, đổi tên, xóa, xuất ghi chú |
| | Câu hỏi ôn tập | Tạo bộ câu hỏi bằng AI hoặc thủ công, thống kê, làm bài, mức độ sẵn sàng |
| Tài khoản | Thông báo | Lọc theo loại, đánh dấu đã đọc, xóa |
| | Hồ sơ | Xem và sửa thông tin cá nhân |
| | Hạn mức sử dụng AI | Gói hiện tại, mã QR nâng cấp Pro, lịch sử gói, hủy gói, thống kê sử dụng |
| | Bảo mật | Đổi mật khẩu bằng mã email, đăng xuất |
| | Cài đặt thông báo | Kênh nhận, các nhắc nhở đang bật, lịch sử thông báo |
| | Cài đặt giao diện | Sáng/tối, màu chủ đạo, cỡ chữ, phông chữ, Zen Focus; lưu trên trình duyệt |
| Quản trị | Người dùng | Tìm kiếm, khóa và mở tài khoản, đổi gói, xuất CSV |
| | Thống kê & hạn mức AI | Hệ thống, lưu trữ, sử dụng AI, tác vụ nền, nhật ký, sửa hạn mức |

## Khác biệt so với Figma

Bố cục bám theo Figma nhưng chưa giống hoàn toàn; việc so sánh được làm bằng mắt qua ảnh chụp, không so từng pixel.

**Backend chưa có dữ liệu.** Các khối này được giữ chỗ và ghi "Chưa khả dụng", hoặc dùng dữ liệu thật gần nhất:

| Màn hình | Figma | Giao diện hiện tại |
|---|---|---|
| Bảo mật | Đổi mật khẩu bằng mật khẩu cũ | Đổi bằng mã gửi qua email |
| Bảo mật | Thiết bị khác, 2FA, lịch sử an toàn, xóa tài khoản | Hiển thị, bị khóa, ghi "Chưa khả dụng" |
| Cài đặt thông báo | Bật/tắt từng loại, Web Push, SMS, không làm phiền | Công tắc bị khóa; Email và trong ứng dụng đang bật |
| Hạn mức AI, Trang chủ | Số lượt đã dùng (42/50) | Ghi "Chưa khả dụng"; thống kê lấy từ số cuộc trò chuyện, bộ câu hỏi, tài liệu, kế hoạch |
| Trợ lý AI | Đoạn trích và số trang, thích/không thích, đính kèm, micro | Khung trích dẫn liệt kê tài liệu trong phạm vi và ghi rõ chưa có trích dẫn |
| Trang chủ | Giờ học trong tuần | Số sự kiện mỗi ngày trong tuần |
| Môn học | Tín chỉ, GPA, lọc lý thuyết/thực hành | Số môn, tiến độ trung bình, lọc đang học/lưu trữ |
| Lịch | Giải pháp đổi ca bằng AI, lịch học bù | Nút hỏi trợ lý AI, bộ lọc kế hoạch |
| Lịch | Tải trọng theo tín chỉ | Tổng giờ đã xếp lịch so với mốc 40 giờ/tuần do giao diện tự đặt |
| Tài liệu | Hạn mức 5 GB, mã hóa AES-256, "khái niệm AI" | Dung lượng đã dùng, số đoạn AI |
| Tóm tắt | Loại "Cấp tốc", xuất PDF, tỷ lệ cô đọng | Ba loại của backend (Ngắn gọn, Tổng quát, Chi tiết), tải `.txt`, tỷ lệ đoạn đã lập chỉ mục |
| Kế hoạch | Gợi ý giờ học của AI | Số ngày liên tiếp, tỷ lệ hoàn thành |
| Hồ sơ | Mã học viên, tải ảnh đại diện | "Chưa khả dụng", nhập đường dẫn ảnh |
| Thống kê quản trị | Biểu đồ theo ngày, khoa/lớp, định mức tổng, hành vi khi vượt hạn mức | Biểu đồ theo tính năng, token và tài liệu, hạn mức theo từng gói |
| Người dùng (quản trị) | Mã sinh viên, lọc theo khoa và vai trò | Chuyên ngành, lọc theo gói và trạng thái |

**Bố cục làm khác, có thể sửa ngay trên frontend:**

- Lịch: các ô trong lưới tuần rộng đều nhau; Figma có ô rộng hẹp khác nhau.
- Kế hoạch: thẻ "Chuỗi tập trung" dùng số lớn thay cho ảnh minh họa.
- Trợ lý AI: câu trả lời là văn bản thường, không chia khối có tiêu đề và icon.
- Hồ sơ: icon nằm bên trái ô nhập, có thêm các ô Trường, Tên hiển thị, Số điện thoại, Năm học.
- Lịch thi: có thêm ô Ghi chú.

**Khác biệt khác:**

- Giới hạn tải lên là 20MB theo backend, không phải 50MB như Figma.
- Ca thi 3 và 4 do giao diện tự đặt vì Figma chỉ có Ca 1 và Ca 2; backend chỉ lưu giờ bắt đầu và thời lượng.
- Figma được dùng làm thiết kế đã duyệt thay cho bước duyệt trên Google Stitch trong `docs/ui-agent-team.md`, theo quyết định của chủ dự án.

**Cần kiểm chứng trước khi công bố trang Giới thiệu:** con số "86%" (Digital Education Council 2024), bảng so sánh với ChatGPT, NotebookLM, Notion AI, và các câu về trích dẫn nguồn. Các nội dung này lấy từ Figma, chưa có nguồn đối chiếu; backend hiện cũng chưa trả trích dẫn.

## API chưa dùng

| Nhóm | Thao tác | Lý do |
|---|---|---|
| Kiểm tra hệ thống | `GET /health`, `GET /health/ready` | Dành cho vận hành |
| Thanh toán | `POST /api/v1/payments/sepay/webhook` | Do cổng thanh toán gọi |
| Thay thế | `PUT` hồ sơ, môn học, bài tập, lịch thi | Giao diện dùng `PATCH` |
| Lấy một bản ghi | `GET` môn học, bài tập, lịch thi, lịch học, tiến độ môn theo id | Dữ liệu đã có trong danh sách |
| Khác | `GET /api/v1/schedules/sessions`, `POST /api/v1/tags` | Buổi học lấy qua lịch tổng hợp; thẻ được tạo khi gắn vào tài liệu |
| Quản trị | `GET` và `PATCH /api/v1/admin/quotas` | Giao diện dùng nhóm `/api/v1/admin/ai/quotas` |

## Lỗi backend cần sửa

1. **Tài liệu không được xử lý (nghiêm trọng nhất):** backend có `ingest_document_task` nhưng không nơi nào gọi, nên tài liệu mãi ở trạng thái `pending`. Tóm tắt, tạo câu hỏi AI và chat theo tài liệu vì vậy chưa dùng được.
2. **AI trả lời giả khi thiếu key:** không có `GEMINI_API_KEY` thì chat trả về dạng `[Mock Gemini Chat] Response to: ...`, còn kế hoạch AI có nội dung `mock_rationale`.
3. **Google login chưa chạy trọn luồng:** cần đặt `GOOGLE_REDIRECT_URI=http://localhost:5173/auth/google/callback`, vì đường dẫn mặc định ở backend chỉ nhận POST.
4. **Vai trò bị xác định sai:** backend lấy `roles[0]`, nên tài khoản có cả student và admin có thể bị coi là student.
5. **Worker báo lỗi event loop:** tác vụ `scan_and_downgrade_expired_subscriptions` gặp `RuntimeError` ở lần đầu và phải retry.

## Kiểm tra

Kết quả chạy ngày 02/11/2026:

- **Tự động:** 82/82 unit test qua; `npm run lint` và `npm run build` đều sạch.
- **Chrome với API giả:** mở 22 trang, không có lỗi console, không tràn ngang ở độ rộng 390px. Bước này chỉ kiểm tra bố cục.
- **Chrome với backend thật:** đăng ký; tạo và xóa môn học, bài tập, lịch thi theo ca, lịch học; hoàn thành, mở lại nhiệm vụ và xóa kế hoạch; đổi mật khẩu trong trang Bảo mật.

Script chạy trên Chrome không nằm trong repo, nên hiện chưa có test end-to-end chạy lại được.

**Chưa kiểm tra:**

- Trên bố cục mới với backend thật: trang quản trị, thanh toán QR, gửi chat, sửa bài tập, sửa lịch thi.
- Luồng AI thật: tóm tắt, tạo câu hỏi, chấm tự luận, kế hoạch AI.
- Google login đầy đủ, kích hoạt gói Pro sau thanh toán, email thật.

## Rủi ro đã biết

- Khi chọn "Ghi nhớ đăng nhập", refresh token lưu trong `localStorage`, nếu không thì lưu trong `sessionStorage`. Cả hai đều có thể bị đánh cắp nếu trang dính lỗi XSS. Cách an toàn hơn là cookie HttpOnly, nhưng phải sửa backend.
- `GET /api/v1/question-banks/{id}` trả cả `correct_answer` khi đang làm bài. Giao diện không hiển thị, nhưng xem network vẫn thấy.
- Với `DEBUG=true`, `/auth/password-reset/request` trả mã đặt lại mật khẩu ngay trong response. Không được deploy với cấu hình này.
- Font và icon tải từ Google Fonts, nên khi mất mạng icon sẽ hiện thành chữ.
- `npm ci` báo 19 lỗ hổng mức moderate trong các gói phụ thuộc, chưa xử lý.
