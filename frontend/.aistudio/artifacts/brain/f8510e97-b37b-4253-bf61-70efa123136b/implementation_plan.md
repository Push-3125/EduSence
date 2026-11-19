# Chuẩn hóa Khu vực Đã Lưu Trữ trong Trang Khóa Học

Cập nhật trải nghiệm hiển thị tại mục **Đã lưu trữ** trong trang **Môn học của tôi (Khóa học)**: đảm bảo danh sách chỉ hiển thị các môn học đã được chuyển sang trạng thái lưu trữ (`archived`), và khi danh sách trống thì chỉ hiển thị biểu tượng cùng câu thông báo kho lưu trữ trống mà không hiển thị nút thêm môn học mới trong khung trống.

### User Review & Critical Decisions

> [!IMPORTANT]
> Các quyết định dưới đây đã được xác nhận trực tiếp từ phản hồi của bạn:

- **Quyết định đã xác nhận 1 (Vị trí ẩn nút Thêm môn học mới)**: Chỉ loại bỏ nút **"+ Thêm môn học mới"** bên trong khung thông báo trống (Empty State) khi người học đang ở tab **Đã lưu trữ**; giữ nguyên thanh tiêu đề phía trên cùng của trang.
- **Quyết định đã xác nhận 2 (Giao diện khung thông báo trống tại mục Đã lưu trữ)**: Khi mục **Đã lưu trữ** không có môn học nào (và không đang lọc theo từ khóa tìm kiếm), khung thông báo trống chỉ hiển thị biểu tượng lưu trữ (`Archive`) và nội dung thông báo *"Kho lưu trữ trống — Chưa có môn học nào được chuyển vào mục lưu trữ"*, hoàn toàn không có nút hành động tạo mới ở khu vực này.

---

### 1. Overview & Core Concept

- **Chức năng cốt lõi**: Tách biệt rõ ngữ nghĩa giữa khu vực **Đang học / Tất cả** (nơi người dùng khởi tạo và theo dõi các khóa học mới) và khu vực **Đã lưu trữ** (nơi chỉ lưu giữ các khóa học cũ đã hoàn thành hoặc tạm ngưng).
- **Đối tượng sử dụng**: Người muốn học trực tuyến trên EduSense cần tra cứu lại các khóa học đã lưu trữ mà không bị nhầm lẫn với thao tác tạo mới khóa học trong kho lưu trữ.
- **Giá trị mang lại**: Giao diện hợp lý về mặt ngữ cảnh — kho lưu trữ chỉ chứa các khóa học được chuyển trạng thái sang `archived` và hiển thị thông báo trống đúng bản chất của một kho lưu trữ.

---

### 2. User Experience & Visual Design

- **Luồng trải nghiệm người dùng (Key User Flows)**:
  1. **Khi chuyển sang tab "Đã lưu trữ" và chưa có môn học nào được lưu trữ**:
     - Hiển thị khung thông báo trống (Empty State) với biểu tượng `Archive` (không màu nền, kích thước `w-10 h-10`, màu tím chủ đạo `#6D28D9`).
     - Tiêu đề: **"Kho lưu trữ trống"**.
     - Nội dung mô tả: **"Chưa có môn học nào được chuyển vào mục lưu trữ. Các môn học sau khi lưu trữ sẽ xuất hiện tại đây."**
     - Không hiển thị nút **"+ Thêm môn học mới"** trong khung này.
  2. **Khi có môn học được bấm nút "Lưu trữ" từ tab "Đang học"**:
     - Trạng thái môn học chuyển thành `archived`.
     - Khi chuyển sang tab **"Đã lưu trữ"**, danh sách hiển thị đúng các môn học có trạng thái `archived` kèm nút khôi phục (Hủy lưu trữ) để đưa môn học trở lại danh sách đang học khi cần.
  3. **Khi đang ở tab "Đang học" hoặc "Tất cả" và danh sách trống**:
     - Giữ nguyên thông báo trống hiện tại kèm nút **"+ Thêm môn học mới"**.

- **Visual Identity & Theme**:
  - *Aesthetic Direction*: Giữ nguyên phong cách Bento UI hiện đại, tối giản và đồng nhất của EduSense.
  - *Color Palette & Mood*: Nền thẻ trắng (`#FFFFFF`), viền xám nhạt (`#E5E7EB`), chữ chính Slate (`#334155`), chữ phụ (`#64748B`), biểu tượng tím (`#6D28D9`).
  - *Typography & Hierarchy*: Tiêu đề trạng thái trống `text-sm font-bold text-[#334155]`, mô tả `text-xs text-[#64748B] max-w-sm mx-auto`.

---

### 3. Key Product Decisions & Trade-Offs

- **Quyết định 1: Phân nhánh nội dung Empty State theo tab trạng thái (`statusFilter`)**
  - *Cách tiếp cận*: Kiểm tra `statusFilter === 'archived'` để hiển thị biểu tượng `Archive`, tiêu đề *"Kho lưu trữ trống"*, mô tả phù hợp và ẩn nút **"+ Thêm môn học mới"** trong khung thông báo trống.
  - *Lý do*: Kho lưu trữ chỉ nhận các môn học được chuyển trạng thái từ danh sách đang học sang, việc mời người dùng "Thêm môn học mới" ngay trong kho lưu trữ gây mâu thuẫn logic sử dụng.
- **Quyết định 2: Bảo đảm lọc chặt chẽ trạng thái `archived`**
  - *Cách tiếp cận*: Kết hợp tham số truy vấn `status: 'archived'` gửi lên API và kiểm tra điều kiện lọc phía client để đảm bảo tab **Đã lưu trữ** chỉ hiển thị duy nhất các môn học có `status === 'archived'`.
  - *Lý do*: Đảm bảo tính nhất quán tuyệt đối ngay cả khi dữ liệu bộ nhớ đệm đang chuyển tiếp giữa các tab.

---

### 4. Technical Architecture & Data Strategy *(Technical Reference)*

- **Sơ đồ kiến trúc & luồng trạng thái**:

```
┌──────────────────────────────────────────────────────────────────────┐
│                        Trang Quản Lý Khóa Học                        │
│                                                                      │
│   ┌──────────────────────────────────────────────────────────────┐   │
│   │ Bộ lọc Tab trạng thái: [ Đang học ] [ Đã lưu trữ ] [ Tất cả ]│   │
│   └──────────────────────────────┬───────────────────────────────┘   │
│                                  │                                   │
│                                  ▼                                   │
│           Truy vấn dữ liệu khóa học theo trạng thái đã chọn          │
│                                  │                                   │
│                 ┌────────────────┴────────────────┐                  │
│                 ▼                                 ▼                  │
│     [ Có môn học thỏa điều kiện ]       [ Danh sách trống (0) ]      │
│                 │                                 │                  │
│                 ▼                                 ▼                  │
│     Hiển thị lưới thẻ môn học         Kiểm tra tab đang chọn:        │
│     (Chỉ hiện môn đã lưu trữ          ├─ Nếu là "Đã lưu trữ":        │
│      khi ở tab Đã lưu trữ)            │  • Icon Archive (w-10 h-10)  │
│                                       │  • "Kho lưu trữ trống"       │
│                                       │  • Không có nút Thêm mới     │
│                                       └─ Nếu là "Đang học"/"Tất cả": │
│                                          • Icon BookOpen             │
│                                          • Nút "+ Thêm môn học mới"  │
└──────────────────────────────────────────────────────────────────────┘
```

- **Tương tác & Quản lý trạng thái**:
  - Khi người dùng chọn tab **Đã lưu trữ** (`statusFilter === 'archived'`), danh sách hiển thị được lọc chỉ gồm các khóa học có `status === 'archived'`.
  - Nếu người dùng nhập từ khóa tìm kiếm trong tab **Đã lưu trữ** mà không khớp kết quả nào, hiển thị thông báo không tìm thấy từ khóa và nút **Xóa từ khóa** (vẫn không hiển thị nút **Thêm môn học mới**).
  - Nếu người dùng chưa lưu trữ môn học nào và không nhập từ khóa tìm kiếm, hiển thị duy nhất biểu tượng và câu thông báo kho lưu trữ trống.
