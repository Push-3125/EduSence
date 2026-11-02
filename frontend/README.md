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
| | Hạn mức sử dụng AI | Xem gói, mã QR nâng cấp Pro, lịch sử gói, hủy gói, thống kê sử dụng |
| | Bảo mật | Đổi mật khẩu qua mã email, đăng xuất |
| | Cài đặt thông báo | Email nhận nhắc nhở và lịch sử thông báo |
| | Cài đặt giao diện | Chế độ sáng/tối, màu chủ đạo, cỡ chữ, phông chữ; lưu trên trình duyệt |
| Quản trị | Người dùng | Tìm kiếm, khóa và mở tài khoản, đổi gói, xuất CSV |
| | Thống kê & hạn mức AI | Hệ thống, lưu trữ, sử dụng AI, tác vụ nền, nhật ký, sửa hạn mức |

## Khác biệt so với Figma

Bố cục các màn hình bám theo Figma. Backend chưa có API cho các phần sau, nên giao diện giữ chỗ và ghi "Chưa khả dụng", hoặc dùng dữ liệu thật gần nhất, thay vì hiển thị số giả:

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
| Kế hoạch | Ảnh minh họa, gợi ý giờ học của AI | Số ngày liên tiếp, tỷ lệ hoàn thành |
| Hồ sơ | Mã học viên, tải ảnh đại diện | "Chưa khả dụng", nhập đường dẫn ảnh |
| Thống kê quản trị | Biểu đồ theo ngày, khoa/lớp, định mức tổng, hành vi khi vượt hạn mức | Biểu đồ theo tính năng, token và tài liệu, hạn mức theo từng gói |
| Người dùng (quản trị) | Mã sinh viên, lọc theo khoa và vai trò | Chuyên ngành, lọc theo gói và trạng thái |

Các khác biệt khác:

- Giới hạn upload là 20MB theo backend, không phải 50MB như Figma.
- Ca thi 3 và 4 do giao diện tự đặt vì Figma chỉ có Ca 1 và Ca 2; backend chỉ lưu giờ bắt đầu và thời lượng.
- **Trang giới thiệu cần kiểm chứng trước khi công bố:** con số "86%" (Digital Education Council 2024), bảng so sánh với ChatGPT, NotebookLM, Notion AI, và các câu về trích dẫn nguồn. Các câu này lấy từ Figma, chưa có nguồn đối chiếu; backend hiện cũng chưa trả trích dẫn.
- Lấy Figma làm thiết kế đã duyệt thay cho bước duyệt trên Google Stitch trong `docs/ui-agent-team.md`, theo quyết định của chủ dự án.

## Lỗi backend cần sửa

1. **Tài liệu không được xử lý (nghiêm trọng nhất):** backend có `ingest_document_task` nhưng không nơi nào gọi, nên tài liệu mãi ở trạng thái `pending`. Tóm tắt, tạo câu hỏi AI và chat theo tài liệu vì vậy chưa dùng được.
2. **Chat trả lời giả khi thiếu key:** không có `GEMINI_API_KEY` thì câu trả lời có dạng `[Mock Gemini Chat] Response to: ...`.
3. **Google login chưa chạy trọn luồng:** cần đặt `GOOGLE_REDIRECT_URI=http://localhost:5173/auth/google/callback`, vì đường dẫn mặc định ở backend chỉ nhận POST.
4. **Vai trò bị xác định sai:** backend lấy `roles[0]`, nên tài khoản có cả student và admin có thể bị coi là student.
5. **Worker báo lỗi event loop:** tác vụ `scan_and_downgrade_expired_subscriptions` gặp `RuntimeError` ở lần đầu và phải retry.

## Kiểm tra

Kết quả chạy ngày 02/11/2026, sau khi đổi bố cục theo Figma:

- **Tự động:** 82/82 unit test qua; `npm run lint` và `npm run build` đều sạch.
- **Chrome với API giả:** mở 22 trang, không có lỗi console, không tràn ngang ở độ rộng 390px. Bước này chỉ kiểm tra bố cục, dữ liệu là dữ liệu mẫu.
- **Chrome với backend thật:** đăng ký; tạo và xóa môn học, bài tập, lịch thi theo ca, lịch học; hoàn thành, mở lại nhiệm vụ và xóa kế hoạch; đổi mật khẩu trong trang Bảo mật.

Script chạy trên Chrome và API giả không nằm trong repo, nên hiện chưa có test end-to-end chạy lại được.

**Chưa kiểm tra:**

- Trên bố cục mới với backend thật: trang quản trị, thanh toán QR, gửi chat, sửa bài tập, sửa lịch thi.
- Luồng AI thật: tóm tắt, tạo câu hỏi, chấm tự luận, kế hoạch AI. Ở môi trường hiện tại, kế hoạch AI trả về dữ liệu giả (`mock_rationale`), chưa phải nội dung thật từ Gemini.
- Google login đầy đủ, kích hoạt gói Pro sau thanh toán, email thật.

## Rủi ro đã biết

- Khi chọn "Ghi nhớ đăng nhập", refresh token lưu trong `localStorage`, nếu không thì lưu trong `sessionStorage`. Cả hai đều có thể bị đánh cắp nếu trang dính lỗi XSS. Cách an toàn hơn là cookie HttpOnly, nhưng phải sửa backend.
- `GET /api/v1/question-banks/{id}` trả cả `correct_answer` khi đang làm bài. Giao diện không hiển thị, nhưng xem network vẫn thấy.
- Với `DEBUG=true`, `/auth/password-reset/request` trả mã đặt lại mật khẩu ngay trong response. Không được deploy với cấu hình này.
- Font và icon tải từ Google Fonts, nên khi mất mạng icon sẽ hiện thành chữ.
- `npm ci` báo 19 lỗ hổng mức moderate trong các gói phụ thuộc, chưa xử lý.
