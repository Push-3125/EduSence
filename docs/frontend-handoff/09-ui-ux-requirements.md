# 09. UI/UX Requirements & Bento Grid Design System — EduSense

> **Design System Chính Thức — Phương án 1: Modern Purple & Minimal cho EduSense**  
> *Định hướng nghệ thuật tối giản, hệ màu chuẩn thống nhất 70-20-10 và kiến trúc Bento Grid linh hoạt dành cho Google AI Studio khi xây dựng Frontend.*

---

## 1. Định hướng Nghệ thuật & Tinh thần Thiết kế (Art Direction)

> [!IMPORTANT]
> **NGUYÊN TẮC CỐT LÕI VỀ THẨM MỸ & THIẾT KẾ GIAO DIỆN**:
> 1. **CHỈ QUY ĐỊNH BẢNG MÀU CHÍNH THỨC**: Hệ thống chỉ quy định chuẩn Bảng màu (Phương án 1 — Modern Purple & Minimal) và Tỷ lệ phân bổ 70-20-10 để giữ bản sắc thương hiệu nhất quán.
> 2. **LAYOUT HOÀN TOÀN TỰ DO THIẾT KẾ**: Tài liệu **TUYỆT ĐỐI KHÔNG ÁP ĐẶT CỐ ĐỊNH** một kiểu bố cục nào. Google AI Studio và kỹ sư Frontend được **hoàn toàn tự do sáng tạo, sắp xếp và tùy biến layout** (vị trí thẻ card, số cột, luồng hiển thị), miễn là:
>    - **Phù hợp tối đa với sản phẩm E-Learning / Tự học thông minh**: Giao diện tập trung, không gian đọc tài liệu thoáng đãng, dễ tiếp thu kiến thức, giảm mỏi mắt khi học lâu.
>    - **Đầy đủ dữ liệu & trạng thái**: Đáp ứng trọn vẹn các thành phần dữ liệu, chức năng và 4 trạng thái tương tác đã đặc tả.
>    - Các mô tả bố cục (như Bento Grid) trong tài liệu này đóng vai trò là **khung tham khảo tối ưu (Design Reference & Recommendations)**, không phải khuôn mẫu bắt buộc.

EduSense lựa chọn và chốt chính thức **Phương án 1 — Modern Purple & Minimal** làm nền tảng trải nghiệm người dùng toàn diện:
- **Tập trung & Tinh gọn (Laser-focused & Minimalist)**: Giao diện học tập hiện đại, thoáng đãng, loại bỏ mọi chi tiết thừa thãi để người học hoàn toàn tập trung vào nội dung tài liệu và tri thức.
- **Khuyến nghị Phong cách Bento UI**: Bố cục dạng khay Bento phân chia thông tin thành các thẻ card modular, bo góc vừa phải, khoảng trắng hào phóng (generous whitespace), shadow nhẹ tự nhiên, hạn chế đường viền thô cứng và **tránh lạm dụng gradient**.
- **Đối tượng người dùng rộng mở**: Thiết kế trang nhã, phục vụ **mọi người muốn học** (học sinh phổ thông ôn thi, sinh viên đại học, người tự học chứng chỉ chuyên môn, chuyên gia nghiên cứu).

---

## 2. Bảng Màu Chính Thức (Official Color Palette)

Toàn bộ giao diện hệ thống được chuẩn hóa theo 6 vai trò màu sắc chính thức sau:

| Vai trò (Role) | Mã Hex | Tên gọi | Lớp Tailwind CSS | Mục đích sử dụng thực tế |
|---|:---:|---|---|---|
| **Primary** | **`#7C3AED`** | Violet 600 | `bg-[#7C3AED]` / `text-[#7C3AED]` | Màu thương hiệu chính: Nút hành động chính (CTA), tab kích hoạt, icon active, huy hiệu AI |
| **Deep Purple** | **`#6D28D9`** | Violet 700 | `hover:bg-[#6D28D9]` / `text-[#6D28D9]` | Trạng thái hover/active nút chính, text điểm nhấn đậm, viền kích hoạt focus ring |
| **Light Lavender** | **`#EDE9FE`** | Violet 100 | `bg-[#EDE9FE]` / `text-[#7C3AED]` | Nền tím nhạt: Chip trích dẫn citations, tag phân loại môn học, khung trích dẫn AI mini |
| **Background** | **`#F3F4F6`** | Gray 100 | `bg-[#F3F4F6]` | Nền canvas toàn bộ ứng dụng, tạo không gian trang giấy học thuật sạch sẽ, êm dịu |
| **Text / Heading** | **`#334155`** | Slate 700 | `text-[#334155]` | Toàn bộ tiêu đề H1/H2/H3, nhãn mục và nội dung đọc chính (êm dịu mắt hơn màu đen tuyền) |
| **Card / Surface** | **`#FFFFFF`** | Pure White | `bg-white` | Nền thẻ Bento Card, modal dialogs, drawer bên, dropdown menu |

### Bảng màu bổ trợ trạng thái hệ thống (Semantic State Colors):
- **Success (Thành công)**: `#10B981` (Emerald-500) — Điểm cao, nộp bài thành công, thanh toán VietQR hoàn tất.
- **Warning (Cảnh báo)**: `#F59E0B` (Amber-500) — Hạn nộp bài $< 72$ giờ, hạn ngạch AI hôm nay $\ge 80\%$.
- **Danger (Nguy hiểm / Lỗi)**: `#EF4444` (Red-500) — Báo lỗi form, xóa môn học, cảnh báo quá hạn.
- **Text Muted (Chữ phụ / Placeholder)**: `#94A3B8` (Slate-400) — Placeholder, metadata ngày giờ, icon mờ.

---

## 3. Quy Tắc Phân Bổ Màu Sắc: Tỷ Lệ Vàng 70 – 20 – 10

Để giữ vững phong cách tối giản học thuật (Minimalist Academic) và chống giao diện rập khuôn màu mè (Anti-slop), Google AI Studio **bắt buộc tuân thủ tỷ lệ phân bổ diện tích thị giác**:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        QUY TẮC PHÂN BỔ MÀU SẮC 70 - 20 - 10                            │
├────────────────────────────────┬───────────────────────────────┬───────────────────────┤
│ 70% KHÔNG GIAN CƠ BẢN          │ 20% CẤU TRÚC & TRUNG TÍNH     │ 10% ĐIỂM NHẤN AI & CTA│
│ Trắng (#FFFFFF) & Xám (#F3F4F6)│ Tím nhạt (#EDE9FE) & Slate-700│ Tím đậm (#7C3AED)     │
│ Nền canvas, mặt thẻ Bento      │ Tag chip, tiêu đề, nhãn phụ   │ Nút CTA, active state │
└────────────────────────────────┴───────────────────────────────┴───────────────────────┘
```

1. **70% — Trắng (`#FFFFFF`) và Xám nhạt (`#F3F4F6`)**:
   - Chiếm phần lớn diện tích thị giác màn hình.
   - Nền canvas toàn ứng dụng là xám nhạt `#F3F4F6`.
   - Các mặt phẳng nội dung (Bento Cards, Modal, Content Panels) dùng màu trắng `#FFFFFF`.
2. **20% — Tím nhạt (`#EDE9FE`) và Màu trung tính (`#334155`, `#94A3B8`)**:
   - Sử dụng cho chữ đọc chính (`#334155`), nhãn phụ, các đường chia mỏng nhẹ.
   - Màu tím nhạt Light Lavender `#EDE9FE` dùng làm nền cho các thẻ badge, chip trích dẫn tài liệu, ô quote giải thích của AI.
3. **10% — Tím đậm (`#7C3AED`, `#6D28D9`) và Màu nhấn**:
   - Chỉ xuất hiện có chủ đích tại các vị trí cần kích hoạt hành động: Nút bấm chính (*"Bắt đầu luyện tập"*, *"Tải tài liệu"*, *"Nâng cấp Pro"*), icon đang chọn, thanh tiến trình % và đốm lửa Streak.
   - **Tuyệt đối không dùng gradient cầu vồng**: Ưu tiên màu đơn sắc phẳng (Solid colors) hoặc gradient đơn sắc siêu nhẹ từ `#7C3AED` sang `#6D28D9` trong phạm vi nút bấm.

---

## 4. Kiến trúc Bố cục Bento Grid (Modular Bento UI)

EduSense triển khai chuẩn Bento Grid UI theo các nguyên tắc tạo hình nghiêm ngặt:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        KIẾN TRÚC BENTO GRID CHO EDUSENSE                               │
├─────────────────────────────────────────────────┬──────────────────────────────────────┤
│ [THẺ 1: HERO WORKSPACE & AI STREAK]             │ [THẺ 2: QUICK AI TUTOR ACCESS]       │
│ col-span-8 • row-span-2                         │ col-span-4 • row-span-2              │
│ Chào mừng cá nhân hóa, tiến độ học tập,         │ Khung chat mini hỏi nhanh với AI     │
│ kỳ thi sắp tới                                  │ dựa trên tài liệu đọc gần nhất       │
├────────────────────────────┬────────────────────┼──────────────────────────────────────┤
│ [THẺ 3: DEADLINE BENTO]    │ [THẺ 4: STATS]     │ [THẺ 5: AI QUOTA METER]              │
│ col-span-4 • row-span-1    │ col-span-4 • row-1 │ col-span-4 • row-span-1              │
│ 3 bài tập sắp đến hạn      │ Điểm GPA/Practice  │ Đồng hồ hạn ngạch token trong ngày   │
└────────────────────────────┴────────────────────┴──────────────────────────────────────┘
```

### 4.1. Quy chuẩn Tạo hình Thẻ Bento (Card Geometry, Border & Elevation)
- **Bo góc vừa phải (Moderate Radius)**:
  - Thẻ Bento tiêu chuẩn: `rounded-xl` (12px) hoặc `rounded-2xl` (16px). Tránh bo góc quá tròn gây mất diện tích hiển thị nội dung học thuật.
  - Nút bấm và ô nhập liệu: `rounded-lg` (8px) hoặc `rounded-xl` (12px).
  - Chip trích dẫn và nhãn badge: `rounded-full` hoặc `rounded-md` (6px).
- **Khoảng trắng thoáng đãng (Generous Whitespace)**:
  - Khoảng cách giữa các thẻ Bento: `gap-6` (24px) trên Desktop, `gap-4` (16px) trên Mobile.
  - Khoảng đệm bên trong thẻ (Inner Padding): `p-6` (24px) cho thẻ lớn, `p-5` (20px) cho thẻ con.
- **Độ nổi & Bóng đổ nhẹ nhàng (Subtle Shadow & Borderless Spirit)**:
  - **Hạn chế đường viền dày**: Không dùng viền đậm 2px bao quanh thẻ. Thẻ Bento trắng nằm trên nền xám `#F3F4F6` chỉ cần bóng đổ siêu nhẹ:
    ```css
    /* Chuẩn đổ bóng thẻ Bento EduSense */
    box-shadow: 0 1px 3px 0 rgba(0, 0, 0, 0.04), 0 1px 2px -1px rgba(0, 0, 0, 0.04);
    border: 1px solid rgba(229, 231, 235, 0.6); /* border rất nhạt 1px */
    ```
  - **Micro-interaction khi hover**:
    ```css
    transition: transform 0.2s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.2s ease;
    /* Khi hover: nhấc nhẹ 2px và tăng độ sâu của shadow */
    hover:translate-y-[-2px] hover:shadow-md
    ```

---

## 5. Hệ thống Typography & Phông chữ

- **Phông chữ Tiêu đề (Headings)**: `Plus Jakarta Sans` hoặc `Inter` (Font weight: 700 bold, chữ màu `#334155`).
- **Phông chữ Nội dung (Body Text)**: `Inter` hoặc `Be Vietnam Pro` (Font weight: 400 regular, 500 medium, line-height: 1.6, chữ màu `#334155`).
- **Phông chữ Công thức & Mã nguồn (KaTeX & Code)**: `JetBrains Mono` (Font size: 0.9em, font weight: 500).

### Thang đo Kích thước Chữ (Type Scale):
- **Display / Bento Hero**: `28px - 32px` (`font-bold text-[#334155]`) — Lời chào cá nhân hóa.
- **H1 / Page Title**: `22px - 24px` (`font-bold text-[#334155]`) — Tiêu đề trang chính.
- **H2 / Bento Card Title**: `16px - 18px` (`font-semibold text-[#334155]`) — Tiêu đề từng thẻ Bento.
- **Body Text**: `13px - 14px` (`font-normal text-[#334155]`) — Nội dung tin nhắn chat, tóm tắt.
- **Caption / Metadata**: `11px - 12px` (`font-medium text-[#94A3B8]`) — Số câu hỏi, ngày nộp, tên giảng viên.

---

## 6. Quy Chuẩn 4 Trạng Thái Giao Diện Bắt Buộc (The 4 UI States)

Google AI Studio khi sinh code cho từng màn hình phải luôn sinh đủ **4 trạng thái giao diện**:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        4 TRẠNG THÁI GIAO DIỆN BẮT BUỘC                 │
├─────────────────────┬──────────────────────────────────────────────────┤
│ 1. Loading State    │ Shimmer Skeletons mô phỏng thẻ Bento bo góc 16px │
├─────────────────────┼──────────────────────────────────────────────────┤
│ 2. Empty State      │ Minh họa ngữ cảnh + Nút hành động chính tím CTA  │
├─────────────────────┼──────────────────────────────────────────────────┤
│ 3. Error State      │ Inline error đỏ dưới form; Toast nổi báo lỗi API │
├─────────────────────┼──────────────────────────────────────────────────┤
│ 4. Success State    │ Toast xanh báo hoàn thành; Cập nhật Optimistic UI│
└─────────────────────┴──────────────────────────────────────────────────┘
```

1. **Loading State**: Sử dụng hiệu ứng Skeleton Shimmer (`animate-pulse bg-gray-200`) mô phỏng đúng cấu trúc Bento Cards sắp hiển thị. Không dùng màn hình trắng.
2. **Empty State**: Khi người học chưa có dữ liệu môn học hay tài liệu, hiển thị icon trung tính (`text-[#94A3B8]`), dòng giải thích và **nút hành động chính tím `#7C3AED`** (ví dụ: *"Tải tài liệu đầu tiên"*). Tuyệt đối **không hiển thị dữ liệu giả lập (Zero Mock Data)**.
3. **Error State**: Lỗi form hiển thị chữ đỏ `#EF4444` dưới ô input; lỗi API mạng hiển thị Toast nổi góc trên bên phải kèm nút *"Thử lại"*; lỗi cạn quota (429) mở modal nâng cấp Pro.
4. **Success State**: Toast xanh ngọc `#10B981` thông báo thành công, giao diện cập nhật ngay lập tức.

---

## 7. Khả Năng Tiếp Cận & Chuẩn Trải Nghiệm (WCAG 2.2 AA)

1. **Độ tương phản màu sắc (Contrast Ratio)**:
   - Chữ chính `#334155` trên nền trắng `#FFFFFF` đạt tỷ lệ **9.6:1** (vượt xa chuẩn AA 4.5:1).
   - Nút chính Tím `#7C3AED` với chữ trắng `#FFFFFF` đạt tỷ lệ **4.65:1** (đạt chuẩn AA cho nút bấm).
2. **Hào quang tiêu điểm (Focus Rings)**:
   - Khi di chuyển bàn phím (`focus-visible`), hiển thị viền kép rõ nét: `outline-none ring-2 ring-[#7C3AED] ring-offset-2`.
3. **Vùng chạm cảm ứng di động**:
   - Mọi nút bấm và biểu tượng tương tác trên màn hình cảm ứng có diện tích tối thiểu **$44\times 44\text{px}$**.
