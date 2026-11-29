# Tóm tắt Toàn bộ Những Gì Đã Làm — Đợt Nâng cấp EduSense

> **Muốn xem chi tiết kỹ thuật** (danh sách file đã sửa, mã commit, câu lệnh kiểm chứng, thiết kế từng hạng mục và lịch sử quy trình), hãy mở xem tại:
> - [HANDOFF_UPGRADE_SESSION.md](file:///d:/capcap/EduSence/docs/HANDOFF_UPGRADE_SESSION.md) *(tài liệu bàn giao & nhật ký phiên nâng cấp — tương ứng `TASK_UPGRADE_SESSION.md`)*
> - [TASKS_UPGRADE_PLAN.md](file:///d:/capcap/EduSence/docs/TASKS_UPGRADE_PLAN.md) *(kế hoạch gốc 23 đầu việc)*

- **Nhánh làm việc:** `feature/yc-upgrade-clean` (tách sạch từ `origin/main`, tổng cộng **20 lượt lưu / commit**, **không đụng và không đẩy lên `main`**).
- **Tiến độ chung:** Đã hoàn thành **22/23 đầu việc** (xong 100% nhóm ưu tiên Cao, 7/8 nhóm Trung bình, 100% nhóm Thấp; riêng **`T-M08` đã thống nhất bỏ qua**).

---

## 1. Phần Nền tảng, AI, Chi phí & Dữ liệu (Nhóm Cao: `T-H01` → `T-H11`)

1. **Nâng cấp cơ sở dữ liệu & bảo mật nền (`T-H01`):**
   - Tạo bản cập nhật bảng dữ liệu cho các tính năng mới: quản lý chuẩn đầu ra môn học (CLO), lưu mốc khi tóm tắt tài liệu dài, theo dõi điểm yếu của sinh viên, lưu thông tin độ tin cậy và nhà cung cấp AI đã dùng.
   - Chặn lỗi sập trang khi tìm kiếm tài liệu chưa có vector và chặn các đường link độc hại (XSS) có thể lọt vào câu trả lời của AI.
   - Cho phép trình duyệt đọc đúng tên file tải về từ máy chủ.

2. **Chuyển bộ tìm kiếm ngữ nghĩa sang chạy cục bộ miễn phí (`T-H02`):**
   - Dùng mô hình nhúng văn bản chạy ngay trên máy chủ (`multilingual-e5-small`, 384 chiều) hỗ trợ tốt tiếng Việt thay vì phụ thuộc hoàn toàn vào dịch vụ trả phí.
   - Thêm bước tự kiểm tra khớp kích thước vector khi máy chủ khởi động và có tác vụ tạo lại vector cho các tài liệu cũ.

3. **Đo đúng số token & tính chi phí chính xác (`T-H03`):**
   - Sửa lỗi trang quản trị thống kê token và chi phí bị lệch so với thực tế: hệ thống giờ luôn ưu tiên ghi nhận đúng số token thật mà nhà cung cấp AI trả về, đồng thời tính chi phí của Ollama chạy cục bộ là **$0**.
   - Áp dụng giới hạn token 2 cấp (theo từng yêu cầu và theo ngày của từng người dùng), chống trừ đúp và tự khóa an toàn nếu bộ đếm Redis bị mất kết nối.
   - Tạo API xem thống kê sử dụng AI cho từng sinh viên.

4. **Cơ chế dự phòng AI 3 tầng & công tắc bảo vệ (`T-H04`):**
   - Tự động chuyển tầng khi nhà cung cấp AI gặp sự cố: **DeepSeek → Google Gemini → Ollama chạy trên máy (`qwen2.5:3b`) → chế độ dự phòng an toàn**.
   - Nâng cấp công tắc ngắt mạch (chỉ cho 1 lượt thăm dò khi dịch vụ bắt đầu hồi phục) và giới hạn số lượt gọi đồng thời vào Ollama để máy không bị quá tải.
   - Xóa các dòng ghi nhật ký làm lộ nội dung thô của AI.

5. **Sửa toàn bộ đường dẫn thông báo bị lỗi 404 (`T-H05`):**
   - Rà soát và sửa toàn bộ thông báo trong hệ thống để bấm vào là mở đúng trang: chấm bài xong vào thẳng trang kết quả bài làm, nhắc lịch thi vào trang Lịch thi, thông báo duyệt thanh toán của Admin vào trang thống kê Admin, thông báo hết hạn gói Pro vào trang bảng giá...
   - Thêm cơ chế tự chuyển hướng cho các thông báo cũ đã lỡ lưu từ trước để không còn gặp trang 404.
   - Sửa thêm lỗi ghi nhật ký AI bị vướng khóa ngoài trên tiến trình chạy nền.

6. **Gỡ bỏ hoàn toàn tính năng "Đồ án môn học" (`T-H06`):**
   - Xóa triệt để từ bảng dữ liệu trong PostgreSQL (có bước hoàn tác an toàn), bỏ API, bỏ lịch tự động nhắc hạn đồ án, và gỡ sạch menu, trang giao diện, bộ lọc liên quan.
   - Điều chỉnh trang Tiến độ, Lịch học và Trang chủ để tính toán dựa trên lộ trình học và kỳ thi mà không bị lỗi sau khi bỏ Đồ án.

7. **Nâng cấp Hỏi đáp AI (Chat) & Chấm bài thông minh 3 tầng (`T-H07`):**
   - Sửa lỗi hội thoại chat dài quá 50 tin nhắn bị mất tin mới nhất khi gửi cho AI.
   - Nâng cấp kiểm tra căn cứ tài liệu bằng so sánh ngữ nghĩa thay vì đếm từ cứng, đồng thời tránh bắt nhầm các ký hiệu như `[CLO1]`.
   - Nâng cấp chấm câu trả lời ngắn và tự luận theo 3 tầng: **khớp từ đồng nghĩa (0 token) → so sánh ngữ nghĩa (có phát hiện câu phủ định tiếng Việt kể cả viết không dấu) → AI chấm theo tiêu chí**.
   - Thêm ngưỡng độ tin cậy khi hỏi đáp tài liệu: nếu tài liệu không đủ liên quan sẽ chủ động từ chối trả lời thay vì bịa, và nếu AI lỗi tạm thời khi chấm bài thì đánh dấu **"Chờ chấm lại"** để không mất bài làm của sinh viên.

8. **Phân chương tiết kiệm token, tự sửa tóm tắt, quản lý CLO & tài liệu lớn (`T-H08`):**
   - **Tiết kiệm token khi tải file:** Khi tải tài liệu lên, hệ thống giữ đúng 4 quy tắc phân chương cũ (giáo trình tự tách theo mục lục, bài giảng 1 file = 1 chương, đề cương trích CLO không ghi đè chương, chưa có đề cương chạy theo nội dung) nhưng chỉ dựng khung chương ở trạng thái **"Chờ tóm tắt"** (tốn 0 token). Sinh viên học tới chương nào mới bấm tóm tắt chương đó.
   - Chặn file quá **50MB** hoặc quá **500 trang** ngay trước khi lưu lên kho lưu trữ.
   - Tài liệu lớn được chia nhỏ thành từng lô chạy nền và lưu mốc từng lô — nếu lỗi mạng giữa chừng có thể chạy tiếp từ lô đang dở.
   - Cho phép sinh viên bấm sửa trực tiếp nội dung tóm tắt và lưu lại; nếu sau đó bấm AI tóm tắt lại sẽ hiện hộp thoại hỏi xác nhận để tránh lỡ tay ghi đè mất phần đã tự sửa.
   - Thêm đầy đủ chức năng thêm, sửa, xóa và trích xuất tự động **Chuẩn đầu ra môn học (CLO)** từ đề cương.

9. **Sinh bài tập không khóa cứng, lọc trùng & mở khóa Bài tập tổng kết (`T-H09`):**
   - Khi tạo thêm bài tập cho cùng một chương sẽ **không xóa mất đề cũ và lịch sử điểm cũ**.
   - Lọc câu hỏi trùng bằng ngữ nghĩa và tự sinh bù nếu bị loại bớt để trả về đủ số câu yêu cầu (tối đa 30 câu/lần).
   - Ưu tiên bám theo bản tóm tắt chương do sinh viên đã chỉnh sửa tay; khóa chặt kho câu hỏi theo từng tài khoản để không lẫn giữa các sinh viên.
   - Mở tự do **Bài ôn tập** (không khóa); riêng **Bài tập tổng kết** chỉ mở khi sinh viên đã tóm tắt đủ 100% các chương và hoàn thành bài tập của chương cuối.

10. **Xuất file PDF & Word (DOCX) chuẩn tiếng Việt (`T-H10`):**
    - Hỗ trợ xuất bộ đề (chỉ câu hỏi hoặc kèm đáp án/giải thích) và xuất bản xem lại bài làm ra cả **PDF** lẫn **DOCX**.
    - Hiển thị chuẩn dấu tiếng Việt, chữ in đậm, công thức toán và bảng biểu; tự bỏ dấu tên file tải về cho gọn, không bị lỗi ký tự.

11. **Làm mới giao diện Chi tiết môn học & Chi tiết chương (`T-H11`):**
    - Bỏ tab **Lịch thi** bên trong chi tiết môn học (vẫn giữ trang `/exams` riêng).
    - Bỏ các nút bấm lặp lại thừa trên thanh cảnh báo thiếu CLO (chỉ giữ chữ nhắc nhở).
    - Đồng bộ lại con số đếm hiển thị trên tab **Bài tập** cho khớp tổng số đề thực tế.
    - Xóa nút thừa *"Sinh đề luyện tập AI"*, đổi tên nhóm thành **Bài ôn tập** và **Bài tập tổng kết**, thêm hộp thoại gợi ý làm Bài tập tổng kết hiện đúng 1 lần duy nhất khi đủ điều kiện.
    - Tắt lỗi gọi lại API danh sách tài liệu mỗi 3 giây không dừng; sửa nút tải về giả; vá thêm 4 lỗi nhỏ phát sinh lúc dùng thử (sinh đủ số câu khi né câu cũ, sửa loại đề ôn chương, sửa lỗi đọc gói người dùng ở API CLO).

---

## 2. Cá nhân hóa & Trải nghiệm Học tập Hàng ngày (Nhóm Trung bình: `T-M01` → `T-M07`)

12. **Theo dõi điểm yếu & ưu tiên ôn bù (`T-M01`):**
    - Sau khi chấm bài, hệ thống tự thống kê chương/chủ đề yếu (điểm dưới 60% với ít nhất 3 câu) và chỉ gỡ nhãn yếu khi làm lại đạt từ 75% trở lên.
    - Tự động đẩy các phần yếu lên đầu lộ trình học đang hoạt động của sinh viên.

13. **Hoàn thiện giao diện làm bài, luyện đề, lưu nháp & xuất file (`T-M02`):**
    - Gắn nút tải **PDF / DOCX** trên trang Luyện đề và trang Kết quả bài làm (tự động gia hạn phiên đăng nhập nếu token vừa hết hạn khi bấm tải).
    - Lưu nháp câu trả lời riêng cho từng tài khoản và tự dọn nháp cũ quá 7 ngày.
    - Hoàn thiện trạng thái **"Chờ chấm lại"** trên trang làm bài: khóa các ô trả lời, hiện điểm phần trắc nghiệm/câu ngắn đã chấm, ẩn nút Nộp bài và hiện nút Chấm lại.
    - Hỗ trợ tạo đề ôn bù theo tỉ lệ **70% phần yếu + 30% củng cố**, chặn nhập số thập phân ở ô số câu, tách hiệu ứng xoay tải riêng từng dòng bộ đề.
    - Gắn thẻ nhắc ôn phần yếu ở Trang chủ, Kết quả bài làm và Lộ trình học.

14. **Giao diện Hỏi đáp AI hiện độ tin cậy & cảnh báo (`T-M03`):**
    - Gắn nhãn độ tin cậy 3 màu (xanh / vàng / đỏ) trên câu trả lời của trợ lý AI.
    - Hiện khung cảnh báo đỏ rõ ràng khi AI không chắc chắn hoặc không tìm thấy căn cứ đủ mạnh trong tài liệu.
    - Khi AI chạy ở chế độ dự phòng vẫn giữ định dạng văn bản đẹp và hiển thị đầy đủ các thẻ trích dẫn nguồn.

15. **Tinh chỉnh luồng bài tập trong trang Chi tiết chương (`T-M04` + các sửa đổi lặt vặt theo góp ý):**
    - Rút gọn thành **1 nút chính duy nhất** đi qua 4 trạng thái gọn gàng: chưa tóm tắt thì ẩn → tóm tắt xong hiện **"Tạo bài tập"** → tạo xong ở nguyên tại trang (không tự chuyển trang, không hiện thanh thông báo xanh rườm rà), đổi nút thành **"Làm bài ngay"** → bấm làm bài xong quay lại nút chuyển thành **"Tạo bài tập mới"** (không hiện kèm nút phụ hay nút *"Tiếp tục làm bài"*).
    - Đặt tên phiên bản ngắn gọn **`Chương X: Phiên bản N`** tăng dần để không bị trùng tên giống hệt nhau khi tạo nhiều đề cho cùng 1 chương (áp dụng cho cả đề mới và đề cũ đang có).
    - Bỏ luôn link thừa *"Bổ sung CLO"* trên thanh cảnh báo ở trang chi tiết chương.

16. **Kho tài liệu chỉ để xem & quản lý (`T-M05`):**
    - Bỏ toàn bộ khung kéo-thả tải file và chọn loại tài liệu ở trang Kho tài liệu (`/documents`); giữ nguyên ô tìm kiếm, bộ lọc, xem danh sách theo môn và nút đi vào từng khóa học để tải tài liệu lên.

17. **Thiết kế lại Tab Tóm tắt môn học theo phong cách NotebookLM (`T-M06` + các sửa đổi theo góp ý):**
    - Đưa khung **Chuẩn đầu ra môn học (CLO)** lên trên cùng của tab.
    - **Khi chưa bấm Tạo tóm tắt:** chỉ hiện khung CLO và ô *"Chưa có tóm tắt tổng quan môn học"*, không hiện sẵn danh sách *"Cấu trúc các chương trọng tâm"*.
    - **Sau khi đã bấm Tạo tóm tắt:** hiện thanh 3 tab ngang gồm:
      1. **Tổng quan khung tài liệu:** tiêu đề lớn kiểu NotebookLM kèm dòng số nguồn và ngày cập nhật, đoạn tổng quan cô đọng 4–6 câu có **in đậm** khái niệm cốt lõi; danh sách chương bên dưới làm gọn chỉ giữ tên chương, đặt nhãn trạng thái cố định góc trên sát phải, bỏ đoạn mô tả ngắn bên dưới.
      2. **Tóm tắt chương hiện tại:** chọn nhanh từng chương để xem hoặc bấm tóm tắt ngay.
      3. **Tổng hợp cụm chương đã học:** chọn chương bằng **1 danh sách thả xuống gọn ghi nhãn `"Chọn chương"`**; khi tổng hợp cụm chương sẽ không ghi đè làm mất bản tổng quan khung tài liệu ở Tab 1.

18. **Tab "Sử dụng AI" trong trang Cài đặt (`T-M07` + các chỉnh sửa gọn theo góp ý):**
    - Thêm mục **"Sử dụng AI"** trong Cài đặt (`?tab=usage`), chỉ gọi API thống kê khi người dùng bấm vào tab này (tab mặc định vẫn là *Bảo mật*).
    - Hiển thị thanh tiến độ **Token hôm nay** (đã bỏ dòng mô tả dài bên dưới theo góp ý).
    - Rút gọn khu vực tổng quan thành **3 thẻ**: *Lượt gọi*, *Tổng token (30 ngày)*, *Chi phí ước tính* (đã bỏ 2 ô tách riêng Token vào / Token ra).
    - Chỉ giữ bảng **Theo tính năng** (đã bỏ bảng theo nhà cung cấp AI cho gọn).

---

## 3. Chăm chút Trải nghiệm, Giao diện & Kiểm thử Cuối (Nhóm Thấp: `T-L01` → `T-L04`)

19. **Chỉnh phím `Tab` ở trang Đăng nhập & Đăng ký (`T-L01` + chỉnh sửa theo góp ý):**
    - Khi bấm phím `Tab` trên trang Đăng nhập và Đăng ký, con trỏ **chỉ nhảy qua lại giữa các ô nhập chữ** (Họ tên, Email, Mật khẩu, Xác nhận mật khẩu, mã OTP), bỏ qua hoàn toàn nút con mắt ẩn/hiện mật khẩu, checkbox, nút bấm và các đường link. Bấm chuột và bấm `Enter` để gửi form vẫn hoạt động bình thường.

20. **Đổi font chữ, làm dịu màu tím & nới khung trang co giãn theo màn hình (`T-L02` + chỉnh sửa theo góp ý):**
    - Đổi toàn bộ font chữ hệ thống từ `Be Vietnam Pro` sang **`Inter`** (hỗ trợ đầy đủ dấu tiếng Việt), cỡ chữ tự co giãn mượt theo kích thước màn hình.
    - Giữ nguyên màu nền toàn trang, chỉ làm nhạt màu nền tím của các ô tóm tắt và các thẻ **Khái niệm cốt lõi** cho dịu mắt hơn (giữ nguyên file `docs/DESIGN.md`, không sửa theo yêu cầu).
    - Nới rộng chiều ngang trang để bớt khoảng trắng thừa 2 bên (trần tối đa `1680px`): lề 2 bên là **`16px`** trên điện thoại, **`28px`** trên máy tính bảng, và **`72px`** trên laptop/màn hình lớn (tăng gấp 3 lần mức thử đầu cho thoáng mắt).
    - Nới rộng tương ứng cho các trang đọc một cột (Chi tiết chương, Làm bài, Thông báo, Hồ sơ, Bảng giá).
    - Phóng to hài hòa theo độ rộng màn hình các mục trên thanh menu trên cùng (*Trang chủ, Khóa học, Lộ trình học, Thời khóa biểu, Công cụ AI*) và ô tìm kiếm khóa học.

21. **Sửa các lỗi lặt vặt & chạy test mượt trên Windows (`T-L03`):**
    - Xóa mã môn học giả bị gán cứng ở trang Lịch thi; nếu người dùng chưa có môn học nào sẽ hiện thông báo nhắc tạo môn trước.
    - Sửa điều kiện biên thời gian hồi phục của công tắc ngắt mạch AI (`>=`).
    - Viết script chạy test frontend bằng Node để lệnh `npm test` chạy trực tiếp được trên Windows PowerShell (124/124 bài kiểm thử đều đạt).

22. **Sửa test cũ & vá thêm lỗi thật ở Backend (`T-L04`):**
    - Dọn sạch tham chiếu tới tính năng Đồ án đã xóa trong 3 bộ test cũ (Tiến độ học, Lịch học, Lịch nhắc email) và cập nhật 8 bộ test bị lệch theo thiết kế mới; cô lập toàn bộ mock để test không gọi nhầm ra mạng Gemini thật.
    - Trong quá trình chạy kiểm thử tự động đã phát hiện và vá luôn **6 lỗi thật ở Backend**, nổi bật là lỗi gọi thiếu kết nối Redis trong tác vụ tóm tắt nền (`summary_tasks`) và các lỗi thiếu thuộc tính khi dữ liệu đầu vào tối giản.
    - Toàn bộ **22 bộ test trọng tâm Backend đạt 254/254** và **Frontend đạt 124/124**, dựng lại toàn bộ Docker hoạt động bình thường trên `http://localhost:3000` và `http://localhost:8000/health`.

---

## 4. Những Phần CHƯA Làm hoặc Tạm Bỏ Qua

1. **`T-M08` — Tối ưu hiệu năng & truy vấn N+1 phía Backend *(Đã thống nhất bỏ qua)*:**
   - **Nội dung gốc của `T-M08`:** Không đổi giao diện hay tính năng, chỉ tối ưu 3 truy vấn lấy dữ liệu vốn đã có sẵn từ nhánh `main` để tiết kiệm RAM khi dữ liệu rất lớn:
     1. Danh sách hội thoại chat: đếm số tin nhắn và lấy 1 tin xem trước ngay trong SQL thay vì tải toàn bộ tin nhắn vào RAM.
     2. Kiểm tra mở khóa Bài tập tổng kết: truy vấn gọn danh sách mã đề đã làm thay vì tải 500 bản ghi lượt làm bài.
     3. Tổng quan khung tài liệu: giới hạn số đoạn văn bản đọc ngay trong SQL thay vì tải cả tài liệu 500 trang rồi mới cắt bằng code.
   - **Lý do chưa làm:** Với quy mô dữ liệu hiện tại hệ thống chạy ổn định và người dùng đã chọn **bỏ qua `T-M08`** để chuyển sang hoàn thiện các mục giao diện và kiểm thử cuối. Có thể làm bổ sung sau nếu cần mở rộng tải lớn.

2. **Lỗi chưa truyền gói người dùng (`plan_code`) ở 5 dịch vụ gọi AI *(Chưa vá theo yêu cầu)*:**
   - Ở 5 luồng backend (sinh câu hỏi, tóm tắt chương, tóm tắt theo lô, trích xuất CLO, tóm tắt tài liệu), chỗ kiểm tra hạn mức token ngày chưa truyền gói `pro` nên tài khoản Pro thực tế vẫn bị chặn ở mức Free (`100.000` token/ngày) và chuyển sang Ollama khi vượt mốc này, trong khi tab *Sử dụng AI* hiển thị hạn mức gói Pro là `300.000` token/ngày.
   - Đã thống nhất **không gộp sửa trong `T-M07`**, giữ lại như mục tùy chọn nếu sau này muốn vá (~10 dòng code).

3. **Các mục kiểm tra / dọn dẹp phụ chưa làm:**
   - Chưa chạy công cụ kiểm tra định dạng/kiểu tĩnh Python (`ruff`, `mypy`) vì chưa cài sẵn trên máy và container chạy.
   - Còn khoảng ~25 bài test rất cũ từ nhánh `main` chưa cập nhật theo quy tắc mới (ví dụ test cũ kỳ vọng vector 768 chiều, khóa bài giữa kỳ, xóa đề cũ khi sinh trùng...).
   - Giữ nguyên màu hex cũ ở một số trang cũ ngoài phạm vi nâng cấp (như `SettingsPage.vue`, `LoginPage.vue`) và giữ nguyên `docs/DESIGN.md` theo yêu cầu.
