# EduSense Frontend

Giao diện web của EduSense, viết bằng Vue 3, TypeScript và Tailwind CSS. Tài liệu này ghi lại những việc đã làm ở nhánh `frontend-v1`, cách chạy và những phần còn thiếu.

## Trạng thái

- Đã có 22 màn hình theo thiết kế Figma, nối với API thật của backend, cùng trang làm bài luyện tập và trang nhận kết quả đăng nhập Google.
- Frontend dùng 97/113 thao tác API của backend.
- **Chưa sẵn sàng cho các tính năng AI trên tài liệu:** backend chưa xử lý tài liệu sau khi upload, xem [Lỗi backend cần sửa](#lỗi-backend-cần-sửa).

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

## Lệnh thường dùng

| Lệnh | Tác dụng |
|---|---|
| `npm run test:unit -- --run` | Chạy unit test |
| `npm run lint` | Kiểm tra và tự sửa lỗi code |
| `npm run build` | Kiểm tra kiểu và build bản production |
| `node scripts/generate-api-types.mjs` | Sinh lại `src/api/schema.ts` khi API đổi (backend phải đang chạy) |

## Những việc đã làm

### Nền tảng

- **Type cho API:** sinh tự động từ OpenAPI của backend, nên gọi sai đường dẫn hoặc sai dữ liệu sẽ báo lỗi khi type-check.
- **API client:** tự gắn token, tự refresh khi access token hết hạn và hỗ trợ upload file. Khi mất mạng, người dùng không bị đăng xuất.
- **Đăng nhập và phân quyền:** có auth store và route guard. Guard chỉ phục vụ điều hướng, quyền thật vẫn do backend kiểm tra.
- **Thiết kế:** token màu, font và bo góc lấy từ `docs/DESIGN.md`, khớp với ảnh Figma. Component không chứa mã màu hex.
- **Component dùng chung:** trạng thái tải, trống và lỗi; hộp thoại; thông báo nhanh; phân trang; thanh tiến độ.
- **Dọn dẹp:** đã xóa toàn bộ code mẫu của Vue.

### Màn hình

| Nhóm | Màn hình | Chức năng chính |
|---|---|---|
| Công khai | Giới thiệu, Đăng nhập, Đăng ký, Khôi phục mật khẩu | Đăng ký, đăng nhập, Google login, đặt lại mật khẩu qua mã |
| Học tập | Trang chủ | Hạn nộp gần nhất, tiến độ các môn, lịch hôm nay |
| | Lịch | Xem theo tuần và tháng, thêm lịch học, cập nhật buổi học, cảnh báo trùng lịch |
| | Môn học | Thêm, sửa, lưu trữ, xóa, xem tiến độ |
| | Bài tập | Nhóm theo quá hạn, tuần này, sắp tới, đã xong; lọc và cập nhật trạng thái |
| | Lịch thi | Thêm, sửa, xóa, đếm ngày đến kỳ thi |
| | Kế hoạch | Tạo bằng AI hoặc thủ công, duyệt và hoàn thành từng mục |
| Tài liệu và AI | Tài liệu | Upload, tìm kiếm, sắp xếp, gắn thẻ, xóa |
| | Tóm tắt tài liệu | Tạo tóm tắt theo tác vụ nền, đọc, sao chép, xóa |
| | Trợ lý AI | Chat theo phạm vi tài liệu, lịch sử, đổi tên, xóa |
| | Câu hỏi ôn tập | Tạo bộ câu hỏi bằng AI hoặc thủ công, thống kê, làm bài và xem kết quả |
| Tài khoản | Thông báo | Lọc theo loại, đánh dấu đã đọc, xóa |
| | Hồ sơ | Xem và sửa thông tin cá nhân |
| | Gói & thanh toán | Xem gói, mã QR nâng cấp Pro, lịch sử gói, hủy gói |
| | Bảo mật | Đổi mật khẩu qua mã email, đăng xuất |
| | Cài đặt thông báo | Email nhận nhắc nhở và lịch sử thông báo |
| | Cài đặt giao diện | Chế độ sáng/tối, màu chủ đạo, cỡ chữ, phông chữ; lưu trên trình duyệt |
| Quản trị | Người dùng | Tìm kiếm, khóa và mở tài khoản, đổi gói, xuất CSV |
| | Thống kê & hạn mức AI | Hệ thống, lưu trữ, sử dụng AI, tác vụ nền, nhật ký, sửa hạn mức |

## Khác biệt so với Figma

Backend chưa có API cho các phần sau, nên chúng chưa được làm thay vì hiển thị dữ liệu giả:

| Màn hình | Phần chưa làm |
|---|---|
| Bảo mật | Đổi mật khẩu trực tiếp, 2FA, danh sách thiết bị, lịch sử an toàn |
| Cài đặt thông báo | Nút bật/tắt từng loại và khung giờ không làm phiền |
| Gói & thanh toán | Số lượt AI đã dùng của sinh viên |
| Trợ lý AI | Khung trích dẫn nguồn và số lượt trong ngày |
| Trang chủ, Môn học, Lịch | Thống kê tuần, GPA, tín chỉ, gợi ý đổi lịch bằng AI |
| Tài liệu | Dung lượng cá nhân |
| Thống kê quản trị | Biểu đồ theo ngày (đang hiển thị theo tính năng) |
| Đăng nhập, Hồ sơ | Ghi nhớ đăng nhập, mã số sinh viên, tải ảnh đại diện |

Các khác biệt khác:

- Giới hạn upload là 20MB theo backend, không phải 50MB như Figma.
- Cài đặt giao diện chưa có chế độ Zen Focus.
- Trang giới thiệu đã bỏ con số "86%" và tên đối thủ vì chưa có nguồn kiểm chứng.
- Thanh bên có thêm mục "Câu hỏi ôn tập" và "Tóm tắt tài liệu" để người dùng vào được hai màn này.
- Đợt này lấy Figma làm thiết kế đã duyệt thay cho bước duyệt trên Google Stitch trong `docs/ui-agent-team.md`, theo quyết định của chủ dự án.

## Lỗi backend cần sửa

1. **Tài liệu không được xử lý (nghiêm trọng nhất):** backend có `ingest_document_task` nhưng không nơi nào gọi, nên tài liệu mãi ở trạng thái `pending`. Tóm tắt, tạo câu hỏi AI và chat theo tài liệu vì vậy chưa dùng được.
2. **Chat trả lời giả khi thiếu key:** không có `GEMINI_API_KEY` thì câu trả lời có dạng `[Mock Gemini Chat] Response to: ...`.
3. **Google login chưa chạy trọn luồng:** cần đặt `GOOGLE_REDIRECT_URI=http://localhost:5173/auth/google/callback`, vì đường dẫn mặc định ở backend chỉ nhận POST.
4. **Vai trò bị xác định sai:** backend lấy `roles[0]`, nên tài khoản có cả student và admin có thể bị coi là student.
5. **Worker báo lỗi event loop:** tác vụ `scan_and_downgrade_expired_subscriptions` gặp `RuntimeError` ở lần đầu và phải retry.

## Kiểm tra

Kết quả chạy ngày 02/11/2026:

- **Tự động:** 69/69 unit test qua; `npm run lint` và `npm run build` đều sạch.
- **Chrome với backend thật:** đăng ký, đăng nhập, đặt lại mật khẩu, đăng xuất; chặn trang khi chưa đăng nhập và chặn student vào trang admin; tạo môn học, bài tập, lịch thi, lịch học, kế hoạch; làm bài và chấm điểm; upload; tạo mã QR; khóa và mở tài khoản; dark mode.
- **Màn hình hẹp:** không tràn ngang ở độ rộng 390px trên Trang chủ và Bài tập.

Script chạy trên Chrome không nằm trong repo, nên hiện chưa có test end-to-end chạy lại được.

**Chưa kiểm tra:**

- Luồng AI thật: tóm tắt, tạo câu hỏi, kế hoạch AI, chấm tự luận.
- Google login đầy đủ, kích hoạt gói Pro sau thanh toán, email thật.
- Một số nút sửa và xóa ít dùng; bố cục ở màn hẹp của các trang còn lại.

## Rủi ro đã biết

- Refresh token lưu trong `localStorage`, nên có thể bị đánh cắp nếu trang dính lỗi XSS. Cách an toàn hơn là cookie HttpOnly, nhưng phải sửa backend.
- `GET /api/v1/question-banks/{id}` trả cả `correct_answer` khi đang làm bài. Giao diện không hiển thị, nhưng xem network vẫn thấy.
- Với `DEBUG=true`, `/auth/password-reset/request` trả mã đặt lại mật khẩu ngay trong response. Không được deploy với cấu hình này.
- Font và icon tải từ Google Fonts, nên khi mất mạng icon sẽ hiện thành chữ.
- `npm ci` báo 19 lỗ hổng mức moderate trong các gói phụ thuộc, chưa xử lý.
