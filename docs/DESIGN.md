---
name: EduSense Academic AI
version: 2.3
theme-identity: 'Deep Violet & Obsidian Black — One Hue Family'

colors:
  # ─────────────────────────────────────────────────────────────
  # PURPLE RAMP — Trục màu duy nhất của thương hiệu (hue ≈ 253–258°)
  # Mọi sắc tím trong hệ thống (cả Light & Dark) đều lấy từ thang này.
  # ─────────────────────────────────────────────────────────────
  # Thang được sắp theo độ sáng GIẢM DẦN (số càng lớn càng đậm), hue ≈ 250–263°.
  purple-50: '#F6F3FF'
  purple-75: '#F3EFFE'
  purple-100: '#EDE8FD'
  purple-200: '#D6CDFF'
  purple-250: '#C9BEFF'
  purple-300: '#B9A8FB'
  purple-400: '#9D80FF'
  purple-425: '#9078FC'
  purple-450: '#8B5CF6'
  purple-475: '#7C5CF7'
  purple-500: '#6D4AF2'
  purple-525: '#7547E6'
  purple-550: '#6842EC'
  purple-600: '#5B34E6'
  purple-700: '#4E28D4'
  purple-800: '#4300CF'
  purple-850: '#3F2F7A'
  purple-875: '#3C1875'
  purple-900: '#2A1188'
  purple-925: '#2A1B54'
  purple-950: '#14121F'

  # ─────────────────────────────────────────────────────────────
  # LIGHT MODE — Neutral nhuộm tím (undertone hue ≈ 250°)
  # Cấu trúc key đồng bộ 1:1 với Dark Mode để xuất CSS Variables.
  # ─────────────────────────────────────────────────────────────
  light:
    # Surface & Background
    background: '#F9F8FD'
    surface: '#FFFFFF'
    surface-dim: '#F0EEF7'
    surface-elevated: '#FFFFFF'          # Card nổi, Modal, Popover
    surface-container-low: '#F7F6FC'
    surface-container: '#F0EEF7'
    surface-container-high: '#E8E5F2'
    surface-container-highest: '#DEDAE8'
    inverse-surface: '#14121F'
    inverse-on-surface: '#F4F3F8'

    # Text Hierarchy
    text-primary: '#0F0E17'              # Tiêu đề & thân bài (18.14:1 trên background)
    text-secondary: '#484554'            # Nhãn dữ liệu, ngày, tác giả (8.81:1)
    text-muted: '#6E6A80'                # Placeholder, chú thích phụ (4.92:1 trên background) — xem Surface Pairing

    # Borders & Outlines
    border: '#E5E2F0'                    # Viền trang trí (card, divider) — KHÔNG dùng cho input
    outline: '#8A84A3'                   # Viền thành phần tương tác (input, checkbox) — 3.55:1 trên trắng

    # Primary Brand
    primary: '#5B34E6'                   # Nền nút chính
    on-primary: '#FFFFFF'
    primary-hover: '#4E28D4'
    primary-strong: '#4300CF'            # Active / selected
    primary-text: '#5B34E6'              # Chữ / link / icon tím trên nền sáng (6.46:1)
    primary-glow: '#8B5CF6'              # CHỈ trang trí
    primary-container: '#EDE8FD'
    on-primary-container: '#2A1188'
    primary-border: '#D6CDFF'            # Viền citation chip, badge AI
    inverse-primary: '#C9BEFF'

    # Secondary (Slate-Obsidian) — Dùng cho icon, viền nút phụ, không dùng làm chữ đoạn văn
    secondary: '#5F5C6E'
    on-secondary: '#FFFFFF'
    secondary-container: '#E5E0F5'
    on-secondary-container: '#1E1B29'

    # Tertiary — Tím điện tử cho nhãn AI / Reasoning
    tertiary: '#7547E6'
    on-tertiary: '#FFFFFF'
    tertiary-container: '#F6F3FF'        # Cố ý khác primary-container: nền khối Reasoning
    on-tertiary-container: '#3C1875'
    tertiary-glow: '#8B5CF6'           # CHỈ trang trí: sparkle, biểu đồ, gradient

    # Semantic — Cùng một cung màu quanh tím
    success: '#0B7A68'
    on-success: '#FFFFFF'
    success-container: '#E8F6F2'
    on-success-container: '#065F4B'
    success-border: '#B7E3D8'

    warning: '#B4560A'
    on-warning: '#FFFFFF'
    warning-container: '#FBF3E6'
    on-warning-container: '#7C3A07'
    warning-border: '#F0D9B5'

    error: '#C4254F'
    on-error: '#FFFFFF'
    error-container: '#FBEDF2'
    on-error-container: '#8F1A3A'
    error-border: '#F2C6D3'

    info: '#4A4AD8'
    on-info: '#FFFFFF'
    info-container: '#ECEDFD'
    on-info-container: '#2F2FA8'
    info-border: '#C9CBF5'

    # Disabled (miễn trừ tương phản theo WCAG, giữ undertone tím)
    disabled-bg: '#E8E5F2'
    disabled-on: '#7A7590'
    disabled-border: '#DEDAE8'

    # Selection & Overlay
    selection: '#D6CDFF'                 # Nền ::selection (purple-200) — nhìn thấy được trên nền sáng
    on-selection: '#0F0E17'              # 12.81:1 trên selection
    scrim: 'rgba(15, 14, 23, 0.48)'      # Lớp phủ sau Modal / Drawer (từ #0F0E17)

  # ─────────────────────────────────────────────────────────────
  # DARK MODE — Night-Owl Study Mode (Đồng bộ 100% key với Light Mode)
  # Lưu ý: primary có HAI vai trò nên tách rõ:
  #   - primary      : nền nút (chữ trắng lên trên — 5.87:1; hover 5.37:1)
  #   - primary-text : chữ / icon / link tím trên nền tối (5.53:1)
  # ─────────────────────────────────────────────────────────────
  dark:
    # Surface & Background
    background: '#0B0A12'
    surface: '#14121F'
    surface-dim: '#0E0C17'
    surface-elevated: '#1E1B2E'
    surface-container-low: '#191626'
    surface-container: '#252238'
    surface-container-high: '#2F2B46'
    surface-container-highest: '#3A3554'
    inverse-surface: '#F4F3F8'
    inverse-on-surface: '#14121F'

    # Text Hierarchy
    text-primary: '#F4F3F8'
    text-secondary: '#A39FB5'            # 7.20:1 trên surface
    text-muted: '#938FA8'                # 4.94:1 trên surface-container

    # Borders & Outlines
    border: '#2E2A44'                    # Viền trang trí
    outline: '#6B6685'                   # Viền input/checkbox — 3.40:1 trên surface

    # Primary Brand
    primary: '#6842EC'
    on-primary: '#FFFFFF'
    primary-hover: '#6D4AF2'             # Trắng/hover = 5.37:1 (v2.1 dùng #7C5CF7 chỉ đạt 4.44:1)
    primary-strong: '#5B34E6'
    primary-text: '#9078FC'
    primary-glow: '#9D80FF'
    primary-container: '#2A1B54'
    on-primary-container: '#D6CDFF'      # 10.15:1 trên primary-container
    primary-border: '#3F2F7A'
    inverse-primary: '#5B34E6'

    # Secondary
    secondary: '#938FA8'
    on-secondary: '#14121F'
    secondary-container: '#252238'
    on-secondary-container: '#E5E0F5'

    # Tertiary
    tertiary: '#9D80FF'
    on-tertiary: '#14121F'
    tertiary-container: '#1E1B2E'        # Cố ý khác primary-container: nền khối Reasoning
    on-tertiary-container: '#D6CDFF'
    tertiary-glow: '#9D80FF'

    # Semantic — Đã tinh chỉnh on-* dùng màu tối đậm để đạt chuẩn AA trên nền semantic sáng
    success: '#34D3A6'
    on-success: '#062E22'
    success-container: '#0F2A26'
    on-success-container: '#6EE7C0'
    success-border: '#1B4D44'

    warning: '#F2A93B'
    on-warning: '#2E1802'
    warning-container: '#2E2210'
    on-warning-container: '#FCD08A'
    warning-border: '#573F1B'

    error: '#FF6B8E'
    on-error: '#330714'
    error-container: '#33121F'
    on-error-container: '#FFA3B8'
    error-border: '#612039'

    info: '#8F93FF'
    on-info: '#101238'
    info-container: '#1B1C45'
    on-info-container: '#B4B7FF'
    info-border: '#33367A'

    # Disabled
    disabled-bg: '#1E1B2E'
    disabled-on: '#5F5C6E'
    disabled-border: '#2E2A44'

    # Selection & Overlay
    selection: '#4E28D4'                 # Nền ::selection (purple-700)
    on-selection: '#FFFFFF'              # 8.15:1 trên selection
    scrim: 'rgba(11, 10, 18, 0.72)'      # Lớp phủ sau Modal / Drawer (từ #0B0A12)

  # Màu cú pháp cho Khối Code (nền cố định #0B0A12 ở cả Light & Dark).
  # Chỉ tái sử dụng màu đã có trong hệ; tương phản trên #0B0A12 ghi bên phải.
  syntax:
    text: '#E6E3F5'                     # 15.63:1
    comment: '#938FA8'                  # 6.32:1 (in nghiêng)
    keyword: '#9D80FF'                  # 6.53:1
    type: '#C9BEFF'                     # 11.53:1
    function: '#B4B7FF'                 # 10.46:1
    string: '#6EE7C0'                   # 12.99:1
    number: '#FCD08A'                   # 13.62:1
    error: '#FF6B8E'                    # 7.26:1

  # Trình đọc PDF: mặt giấy luôn trắng ở CẢ Light & Dark, nên token PDF không đổi theo theme.
  pdf:
    paper: '#FFFFFF'
    highlight: 'rgba(214, 205, 255, 0.65)'   # purple-200 @65% ≈ #E4DEFF trên giấy; chữ đen 14.78:1
    highlight-underline: '#5B34E6'           # Gạch chân 2px — tín hiệu chính (6.82:1 trên giấy)
    selection: '#D6CDFF'                     # ::selection trong text layer PDF (kể cả Dark Mode)
    on-selection: '#0F0E17'

gradients:
  # Gradient thương hiệu — an toàn cho chữ trắng (tối thiểu 5.53:1 ở điểm sáng nhất)
  brand: 'linear-gradient(135deg, #5B34E6 0%, #7547E6 100%)'
  # Gradient trang trí — CHỈ cho nền hero, sparkle, thanh tiến độ; không đặt chữ nhỏ lên trên
  glow: 'linear-gradient(135deg, #5B34E6 0%, #8B5CF6 100%)'
  dark-glow: 'linear-gradient(135deg, #6D4AF2 0%, #9D80FF 100%)'
  # Shimmer cho trạng thái Skeleton Loading
  skeleton-light: 'linear-gradient(90deg, #F0EEF7 25%, #E8E5F2 50%, #F0EEF7 75%)'
  skeleton-dark: 'linear-gradient(90deg, #1E1B2E 25%, #252238 50%, #1E1B2E 75%)'

typography:
  display-lg:
    fontFamily: Be Vietnam Pro
    fontSize: 36px
    fontWeight: '700'
    lineHeight: 44px
    letterSpacing: -0.02em
  display-lg-mobile:
    fontFamily: Be Vietnam Pro
    fontSize: 28px
    fontWeight: '700'
    lineHeight: 36px
    letterSpacing: -0.02em
  headline-lg:
    fontFamily: Be Vietnam Pro
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
    letterSpacing: -0.015em
  headline-md:
    fontFamily: Be Vietnam Pro
    fontSize: 20px
    fontWeight: '600'
    lineHeight: 28px
    letterSpacing: -0.01em
  headline-sm:
    fontFamily: Be Vietnam Pro
    fontSize: 16px
    fontWeight: '600'
    lineHeight: 24px
    letterSpacing: 0em
  body-lg:
    fontFamily: Be Vietnam Pro
    fontSize: 16px
    fontWeight: '400'
    lineHeight: 26px
    letterSpacing: 0em
  body-md:
    fontFamily: Be Vietnam Pro
    fontSize: 14px
    fontWeight: '400'
    lineHeight: 22px
    letterSpacing: 0em
  body-sm:
    fontFamily: Be Vietnam Pro
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 20px
    letterSpacing: 0.01em
  label-lg:
    fontFamily: Be Vietnam Pro
    fontSize: 14px
    fontWeight: '500'
    lineHeight: 20px
    letterSpacing: 0.005em
  label-md:
    fontFamily: Be Vietnam Pro
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 18px
    letterSpacing: 0.02em
  caption:
    fontFamily: Be Vietnam Pro
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 16px
    letterSpacing: 0.02em
  code:
    fontFamily: JetBrains Mono
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 20px
    letterSpacing: 0em

rounded:
  sm: 0.25rem        # 4px  — Tag nhỏ, checkbox
  DEFAULT: 0.375rem  # 6px
  md: 0.5rem         # 8px  — Nút bấm, Ô nhập liệu, Dropdown
  lg: 0.625rem       # 10px — Quiz Option Card
  xl: 0.75rem        # 12px — Card chuẩn, Hộp câu hỏi, Khối code
  2xl: 1rem          # 16px — Modal, Panel ngoài, Split viewport
  full: 9999px       # Pill — CHỈ Badge, Status chip, Citation

spacing:
  gutter: 1rem
  gutter-md: 1.5rem
  gutter-lg: 2rem
  margin: 1rem
  margin-md: 2rem
  margin-lg: 3rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2rem
  space-2xl: 3rem

breakpoints:
  sm: '640px'        # Mobile landscape
  md: '768px'        # Tablet dọc (vẫn dùng chế độ Tab / Bottom Sheet; chỉ đổi cỡ chữ/lưới)
  lg: '1024px'       # Từ đây trở lên: Split-screen 50/50 (dưới 1024px luôn là Tab / Bottom Sheet)
  xl: '1280px'       # Desktop chuẩn (Split-screen 55% PDF / 45% AI)
  2xl: '1536px'      # Màn hình rộng

zIndex:
  base: 0
  sticky: 10           # Thanh công cụ PDF, Sticky Table Header
  drawer: 30           # Bottom sheet AI trên Mobile / Sidebar
  modal: 40            # Hộp thoại nộp bài, xác nhận xóa
  dropdown: 50         # Menu chọn mô hình AI, bộ lọc (render qua portal, luôn nằm trên drawer/modal)
  citation-popover: 60 # Popup xem trước trích dẫn RAG (luôn nằm trên drawer/modal)
  toast: 70            # Thông báo hệ thống góc màn hình

motion:
  fast: '150ms cubic-bezier(0.4, 0, 0.2, 1)'     # Hover nút, đổi màu viền, chip
  normal: '220ms cubic-bezier(0.4, 0, 0.2, 1)'   # Đóng/mở khối Reasoning, chuyển tab
  slow: '350ms cubic-bezier(0.16, 1, 0.3, 1)'    # Mở Modal, trượt Drawer / Split-pane
  reduced: '0ms linear'                          # Thay thế fast/normal/slow khi prefers-reduced-motion: reduce

elevation:
  focus-ring: '0 0 0 3px rgba(91, 52, 230, 0.18)'
  focus-ring-dark: '0 0 0 3px rgba(157, 128, 255, 0.28)'
  primary-hover: '0 4px 14px rgba(91, 52, 230, 0.28)'
  card: '0 1px 2px rgba(15, 14, 23, 0.04), 0 1px 3px rgba(91, 52, 230, 0.06)'
  card-dark: '0 1px 3px rgba(0, 0, 0, 0.35), 0 0 0 1px rgba(46, 42, 68, 0.6)'
  popover: '0 8px 24px rgba(15, 14, 23, 0.12)'
  modal: '0 16px 48px rgba(15, 14, 23, 0.18)'
  popover-dark: '0 8px 24px rgba(0, 0, 0, 0.55), 0 0 0 1px #3F2F7A'
  modal-dark: '0 16px 48px rgba(0, 0, 0, 0.6), 0 0 0 1px #3F2F7A'
---

## Brand & Visual Identity

EduSense là hệ thống trợ lý học tập và gia sư AI thế hệ mới dành cho sinh viên đại học Việt Nam. Bản sắc hình ảnh được xây dựng trên **Tím Hoàng Gia (Deep Violet `#5B34E6`)** và **Đen Huyền Ảo (Obsidian Black `#0F0E17` / `#0B0A12`)**.

- **Tím Hoàng Gia**: trí tuệ nhân tạo, khát vọng học thuật, chiều sâu tư duy.
- **Đen Obsidian**: sự chuẩn mực, kỷ luật, độ tương phản cao, loại bỏ xao nhãng.
- **Phong cách thẩm mỹ**: **Dark-Infused Academic Modernism**, hỗ trợ trọn vẹn hai chế độ với cấu trúc token ánh xạ 1:1:
  - *Ban ngày (`light`)*: nền ngọc trai ngả oải hương `#F9F8FD`, chữ đen `#0F0E17`, điểm nhấn tím.
  - *Đêm (`dark` - Night-Owl)*: nền `#0B0A12`, card `#14121F`, viền trầm, điểm nhấn tím phát sáng.

### Nguyên tắc "Một dải màu" (One Hue Family)

Đây là nguyên tắc nền tảng của toàn bộ hệ màu, mọi quyết định màu sắc phải tuân theo:

1. **Tím là trục duy nhất.** Mọi sắc tím (primary, tertiary, container, viền, glow ở cả Light và Dark mode) đều lấy từ thang mở rộng `purple-50 → purple-950`. Không tự pha thêm tím ngoài thang.
2. **Neutral luôn ngả tím.** Không dùng xám trung tính thuần (`#888`, `#CCC`, `#F5F5F5`...). Mọi xám đều phải mang undertone tím (hue ≈ 250°).
3. **Semantic nằm sát vòng màu của tím.** Thay vì bộ đỏ-cam-xanh lục-xanh dương mặc định, mỗi màu trạng thái được dịch về phía tím:
   - *Info* → indigo (240°), anh em ruột của tím, không dùng xanh dương thuần.
   - *Error* → crimson (344°), nghiêng về phía hồng của tím, không dùng đỏ thuần.
   - *Success* → teal (170°), phía lạnh đối xứng.
   - *Warning* → amber (27°), **điểm ấm duy nhất**, chỉ xuất hiện khi thật sự cần cảnh báo.
4. **Container và viền trạng thái pha undertone tím**, nên một thẻ cảnh báo đặt trên nền `#F9F8FD` hay `#0B0A12` vẫn trông thuộc cùng một hệ.
5. **Quy tắc 60 – 30 – 10:**
   - **60%** neutral ngả tím (nền, surface, chữ, viền).
   - **30%** tím (nút chính, link, điểm nhấn AI, trạng thái chọn).
   - **≤10%** màu trạng thái (đúng/sai/cảnh báo/thông tin). Không dùng màu trạng thái để trang trí.

## Colors & Design Tokens

Tất cả cặp màu chữ/nền và thành phần UI bên dưới đã được **đo tỉ lệ tương phản thực tế**. Mục tiêu: **WCAG 2.2 AA** — 4.5:1 cho chữ thường, 3:1 cho chữ lớn và thành phần UI (viền input, icon, nền nút).

### 1. Dải Tím chủ đạo (Primary Purple Brand)
- **Primary (`#5B34E6` / Dark `#6842EC`)**: nền nút hành động chính (Bắt đầu thi, Gửi câu hỏi cho AI, Nộp bài), focus ring.
- **Primary Text (`#5B34E6` / Dark `#9078FC`)**: chữ, link, icon mang màu thương hiệu đặt trực tiếp trên nền sáng/tối.
- **Primary Hover (`#4E28D4` / Dark `#6D4AF2`)**: trạng thái hover của nút chính.
- **Primary Strong (`#4300CF` / Dark `#5B34E6`)**: trạng thái active / pressed.
- **Primary Container (`#EDE8FD` / Dark `#2A1B54`)**: nền thẻ AI, menu đang chọn, vùng trích dẫn tài liệu. Chữ trên đó dùng `on-primary-container` (`#2A1188` / Dark `#D6CDFF`).
- **Tertiary (`#7547E6` / Dark `#9D80FF`)**: tím điện tử dùng cho nhãn "Reasoning" và điểm nhấn phụ của AI. Container riêng (`#F6F3FF` / Dark `#1E1B2E`), cố ý khác `primary-container` để khối Reasoning tách khỏi thẻ trả lời AI.
- **Tertiary Glow (`#8B5CF6` / Dark `#9D80FF`)**: **chỉ trang trí** (sparkle, biểu đồ, gradient). Không đặt chữ nhỏ lên hoặc dùng làm màu chữ.

### 2. Dải Đen & Trung tính (Obsidian & Neutral Hierarchy)
- **Chữ chính `text-primary` (`#0F0E17` / Dark `#F4F3F8`)**: tiêu đề và thân bài (18.14:1 trên nền sáng).
- **Chữ phụ `text-secondary` (`#484554` / Dark `#A39FB5`)**: nhãn dữ liệu, ngày tháng, tác giả (8.81:1 / Dark 7.20:1).
- **Chữ mờ `text-muted` (`#6E6A80` / Dark `#938FA8`)**: placeholder trong ô input, chú thích phụ (4.92:1 / Dark 5.93:1 trên surface).
- **Secondary (`#5F5C6E` / Dark `#938FA8`)**: dành riêng cho **icon** và viền nút phụ, không dùng cho đoạn văn.
- **Viền trang trí `border` (`#E5E2F0` / Dark `#2E2A44`)**: đường ngăn card, divider.
- **Viền tương tác `outline` (`#8A84A3` / Dark `#6B6685`)**: viền input, checkbox, radio, nút phụ (3.55:1 trên trắng / Dark 3.40:1 trên surface, đạt chuẩn 3:1 của WCAG 1.4.11).

> **Quy tắc viền:** viền *trang trí* dùng `border`; viền của thành phần người dùng *phải nhìn thấy để thao tác* dùng `outline`. Không đảo ngược.

**Quy tắc đặt màu lên nền (Surface Pairing):** một số token chỉ đạt chuẩn khi đặt trên các nền sáng/tối nhất. Tránh đặt chúng lên `surface-container-high` và `surface-container-highest`.

| Token | Được đặt trên (✅) | Không đặt trên (❌) |
|---|---|---|
| Light `text-muted #6E6A80` | `background` 4.92 · `surface` 5.20 · `surface-container` 4.53 | `surface-container-high` 4.19 |
| Dark `text-muted #938FA8` | `surface` 5.93 · `surface-elevated` 5.38 · `surface-container` 4.94 | `container-high` 4.33 · `container-highest` 3.71 |
| Dark `primary-text #9078FC` | `surface` 5.53 · `surface-elevated` 5.02 · `surface-container` 4.60 | `container-high` 4.04 |
| Light `outline #8A84A3` | `surface` 3.55 · `background` 3.36 | `surface-container-high` 2.86 |
| Dark `outline #6B6685` | `surface` 3.40 · `surface-elevated` 3.09 | `surface-container` 2.83 |

Khi một card phải nằm trong vùng `container-high/highest`: chữ phụ chuyển sang `text-secondary`, và ô input trong vùng đó vẫn dùng nền `surface` để giữ viền `outline` đạt 3:1.

### 3. Bảng màu Trạng thái Học thuật (Academic Semantics)
Mỗi trạng thái gồm 5 token đồng bộ ở cả Light và Dark: `solid`, `on-*`, `*-container`, `on-*-container`, `*-border`.

| Trạng thái | Light Solid / Container / On-Container / Border | Dark Solid / Container / On-Container / Border | Dùng cho |
|---|---|---|---|
| **Success** (teal) | `#0B7A68` / `#E8F6F2` / `#065F4B` / `#B7E3D8` | `#34D3A6` / `#0F2A26` / `#6EE7C0` / `#1B4D44` | Đáp án đúng, đạt điểm, hoàn thành mục tiêu, nguồn đối chiếu chính xác (Grounded) |
| **Warning** (amber) | `#B4560A` / `#FBF3E6` / `#7C3A07` / `#F0D9B5` | `#F2A93B` / `#2E2210` / `#FCD08A` / `#573F1B` | Deadline sắp đến, bài cần ôn lại (Spaced Repetition), kiến thức ngoài giáo trình |
| **Error** (crimson) | `#C4254F` / `#FBEDF2` / `#8F1A3A` / `#F2C6D3` | `#FF6B8E` / `#33121F` / `#FFA3B8` / `#612039` | Đáp án sai, lỗi định dạng, tài liệu không hợp lệ, vượt giới hạn hỏi AI |
| **Info** (indigo) | `#4A4AD8` / `#ECEDFD` / `#2F2FA8` / `#C9CBF5` | `#8F93FF` / `#1B1C45` / `#B4B7FF` / `#33367A` | Gợi ý làm bài, ghi chú bài giảng, thông tin cấu hình |

**Quy tắc dùng:**
- Chữ trên nền solid luôn dùng token `on-*` (Light là `#FFFFFF`, Dark là màu tối đậm như `#062E22` để đảm bảo tương phản AA trên nền pastel sáng).
- Chữ trên nền container luôn dùng `on-*-container`.
- Chữ báo lỗi/cảnh báo nằm trực tiếp trên nền trang (ví dụ: dòng báo lỗi dưới ô input) dùng trực tiếp token `error` (`#C4254F` ở Light / `#FF6B8E` ở Dark).
- Luôn kèm **icon** (tích, gạch chéo, tam giác, chữ i) để không phụ thuộc hoàn toàn vào màu sắc.

### 4. Vì sao có cả `primary` và `primary-text`?
Ở Dark Mode, tím sáng (`#9078FC`) đọc rất rõ khi làm *chữ* trên nền tối `#14121F` (5.53:1), nhưng nếu đặt chữ trắng `#FFFFFF` lên nền `#9078FC` thì lại trượt chuẩn AA. Ngược lại, tím đậm hơn (`#6842EC`) làm *nền nút* rất tốt với chữ trắng (5.87:1; trạng thái hover `#6D4AF2` vẫn đạt 5.37:1). Việc tách `primary` (cho nền nút) và `primary-text` (cho chữ/link/icon) ở cả hai chế độ giúp code CSS đồng nhất và đạt chuẩn AA ở cả trạng thái mặc định lẫn hover.

### 5. Gradient
- **`gradients.brand`** (`#5B34E6 → #7547E6`): nền nút nổi bật, banner. An toàn cho chữ trắng ở mọi điểm (≥ 5.53:1).
- **`gradients.glow`** & **`gradients.dark-glow`**: **chỉ trang trí** (hero, thanh tiến độ học, nền sparkle). Không đặt chữ nhỏ lên trên.
- **`gradients.skeleton-light`** & **`gradients.skeleton-dark`**: dùng cho hiệu ứng shimmer khi đang tải tài liệu PDF hoặc chờ AI tạo câu hỏi.
- Mỗi màn hình chỉ có **tối đa 1 vùng gradient lớn**.

### 6. Bảng tương phản đã kiểm chứng (WCAG 2.2 AA)

| Cặp màu | Tỉ lệ | Chuẩn |
|---|---|---|
| Light: `text-primary #0F0E17` / `background #F9F8FD` | 18.14:1 | ✅ AAA |
| Light: `text-secondary #484554` / `background #F9F8FD` | 8.81:1 | ✅ AAA |
| Light: `text-muted #6E6A80` / `background #F9F8FD` | 4.92:1 | ✅ AA |
| Light: Trắng / `primary #5B34E6` | 6.82:1 | ✅ AA |
| Light: Trắng / `tertiary #7547E6` | 5.53:1 | ✅ AA |
| Light: Trắng / `success` · `warning` · `error` · `info` | 5.25 · 4.91 · 5.64 · 6.44 | ✅ AA |
| Light: `success` · `warning` · `error` · `info` trên `#F9F8FD` | 4.97 · 4.65 · 5.34 · 6.09 | ✅ AA |
| Light: `on-primary-container #2A1188` / `#EDE8FD` | 11.45:1 | ✅ AAA |
| Light: Viền `outline #8A84A3` / `#FFFFFF` | 3.55:1 | ✅ UI 3:1 |
| Dark: Trắng / `primary #6842EC` | 5.87:1 | ✅ AA |
| Dark: Trắng / `primary-hover #6D4AF2` | 5.37:1 | ✅ AA |
| Dark: `primary #6842EC` / `surface #14121F` (ranh giới nút) | 3.15:1 | ✅ UI 3:1 |
| Dark: `primary-text #9078FC` / `surface #14121F` | 5.53:1 | ✅ AA |
| Dark: `text-secondary #A39FB5` / `surface #14121F` | 7.20:1 | ✅ AAA |
| Dark: `text-muted #938FA8` / `surface-container #252238` | 4.94:1 | ✅ AA |
| Dark: `on-primary-container #D6CDFF` / `#2A1B54` | 10.15:1 | ✅ AAA |
| Dark: Viền `outline #6B6685` / `surface #14121F` | 3.40:1 | ✅ UI 3:1 |
| Dark: `success` · `warning` · `error` · `info` trên `surface #14121F` | 9.70 · 9.25 · 6.82 · 6.85 | ✅ AA |
| Dark: `on-success` · `on-warning` · `on-error` · `on-info` / solid tương ứng | 7.75 · 8.43 · 6.56 · 6.68 | ✅ AA |
| Light: `on-tertiary-container #3C1875` / `tertiary-container #F6F3FF` | 12.14:1 | ✅ AAA |
| Dark: `on-tertiary-container #D6CDFF` / `tertiary-container #1E1B2E` | 11.22:1 | ✅ AAA |
| Dark: `text-secondary #A39FB5` / `tertiary-container #1E1B2E` | 6.54:1 | ✅ AA |
| Thumb thanh cuộn `outline` / nền: Light `#8A84A3` · Dark `#6B6685` | 3.36 · 3.62 | ✅ UI 3:1 |
| Màu cú pháp (`colors.syntax`) / `#0B0A12` | 6.32 – 15.63 | ✅ AA |
| Light `on-selection #0F0E17` / `selection #D6CDFF` | 12.81:1 | ✅ AAA |
| Dark `on-selection #FFFFFF` / `selection #4E28D4` | 8.15:1 | ✅ AAA |
| PDF: chữ `#0F0E17` / `highlight` trên giấy trắng (≈ `#E4DEFF`) | 14.78:1 | ✅ AAA |
| PDF: gạch chân `#5B34E6` / giấy trắng | 6.82:1 | ✅ UI 3:1 |
| Prose: `text-primary` / header bảng `surface-container` (Light · Dark) | 16.68 · 13.94 | ✅ AAA |
| Prose: `text-secondary` / nền blockquote `surface-container-low` (Light · Dark) | 8.67 · 6.91 | ✅ AA |

### 7. Selection, Highlight PDF & Scrim

**Bôi đen văn bản (`::selection`)**
- Light: nền `selection #D6CDFF`, chữ `on-selection #0F0E17`. Dark: nền `selection #4E28D4`, chữ `on-selection #FFFFFF`.
- **Không dùng `primary-container` làm nền bôi đen.** `#EDE8FD` chỉ cách nền trắng 1.20:1 và `#2A1B54` chỉ cách `surface` tối 1.22:1, người học gần như không thấy vùng đang chọn trước khi bấm nút nổi "Hỏi AI về đoạn này".

**Trình đọc PDF**
- Mặt giấy luôn `pdf.paper #FFFFFF` ở cả hai theme. Text layer của PDF dùng `pdf.selection` (kiểu Light) kể cả khi giao diện đang ở Dark Mode, vì chữ nằm trên nền trắng.
- Highlight khi click RAG Citation: nền `pdf.highlight` + gạch chân `2px solid pdf.highlight-underline`. Lớp tô chỉ cách giấy 1.30:1 nên **gạch chân mới là tín hiệu chính**; luôn dùng cả hai. Hiển thị 2000ms rồi fade-out (reduced-motion: biến mất tức thời).

**Scrim (lớp nền sau Modal / Drawer)**
- Dùng `scrim` của theme hiện tại, kèm `backdrop-blur-md` cho Modal. Drawer dùng cùng scrim; có thể bỏ blur trên thiết bị yếu.
- Ở Dark Mode, Modal (`#1E1B2E`) gần như cùng độ sáng với nền sau khi phủ scrim (1.16:1), nên việc tách lớp dựa vào `elevation.modal-dark` (có viền 1px `#3F2F7A`), không dựa vào màu nền.

## Typography

Hệ thống dùng **Be Vietnam Pro** làm font duy nhất cho giao diện, tối ưu cho dấu thanh tiếng Việt (*hỏi, ngã, nặng*):

- **Tiêu đề & Module**: SemiBold (`600`) và Bold (`700`), letter-spacing co nhẹ (`-0.01em` đến `-0.02em`).
- **Nội dung bài học & đoạn văn AI**: `line-height` từ `1.57` đến `1.625` (`body-md`, `body-lg`) để dấu phức tạp không bị đè dòng trên.
- **Chữ nhỏ vẫn giữ sàn line-height cho dấu tiếng Việt**: `body-sm` 13/20 (1.54), `label-md` 12/18 (1.5). `caption` 12/16 chỉ dùng cho **một dòng**, không dùng cho đoạn nhiều dòng.
- **Khối mã nguồn**: `JetBrains Mono` (dự phòng `Cascadia Mono`, `Fira Code`), `13px–14px`, nền `#0B0A12`, chữ `colors.syntax.text` (`#E6E3F5`, 15.63:1). Màu cú pháp lấy từ `colors.syntax`; chú thích (comment) in nghiêng, không dùng màu làm phương tiện duy nhất để phân biệt.
- **Công thức Toán/Khoa học (LaTeX)**: render bằng KaTeX, căn lề độc lập, khoảng cách trên/dưới chuẩn `16px`, cho phép cuộn ngang (`overflow-x: auto`) nếu công thức dài trên màn hình nhỏ.

## Layout, Mật độ & Responsive (Density & Ergonomics)

Lưới harmonic 8-point, giải bài toán mật độ thông tin cao của ứng dụng học đại học.

### 1. Chế độ Mật độ Cao (Split-Screen Workspace) & Breakpoints
- **Desktop chuẩn (`xl: ≥1280px`)**: Chia 2 cột song song — Cột trái **55%** (trình đọc PDF, slide, giáo trình) và Cột phải **45%** (gia sư AI, khung chat, ghi chú). Thanh ngăn giữa rộng `4px`, hover đổi màu `primary-border`, cho phép kéo thả thay đổi tỉ lệ (tối thiểu 35% mỗi bên).
- **Laptop nhỏ (`lg: 1024px–1279px`)**: Chia 2 cột tỉ lệ **50% / 50%**.
- **Tablet & Mobile (`<1024px`)**: Không chia cột dọc. Chuyển sang chế độ **Chuyển Tab** (*Tài liệu* | *Trợ lý AI*) hoặc mở khung chat AI dưới dạng **Bottom Sheet / Drawer** (`zIndex.drawer: 30`) kéo lên từ cạnh dưới màn hình.
- **Chiều cao điều khiển chuẩn**: `40px` (Desktop), `44px` (Mobile — đảm bảo vùng chạm tối thiểu).
- **Vùng bấm mobile**: mọi phần tử tương tác nhỏ hơn 44px (Icon Button 36–40px, Citation Chip 24px, checkbox) phải mở rộng vùng bấm lên tối thiểu `44 × 44px` bằng pseudo-element trong suốt (`::after` với `inset` âm), không được làm to hình ảnh hiển thị.
- **Padding card chuẩn**: `16px`.
- **Thanh cuộn (Scrollbar)**: Thanh cuộn mảnh (`width: 6px`), bo tròn, track trong suốt. Thumb là thành phần tương tác nên dùng `outline` (`#8A84A3` / Dark `#6B6685`, đạt 3.36 / 3.62:1 trên nền), khi hover chuyển sang `text-muted`. Không dùng `border` (chỉ 1.21:1, gần như tàng hình).

### 2. Chế độ Tập trung (Focus Reading & Quiz)
- Vùng đọc tài liệu đơn hoặc làm bài thi có chiều rộng tối đa **`800px`**, căn giữa màn hình, chống mỏi mắt khi đọc dài.

### 3. Chuyển động & Giảm chuyển động (`prefers-reduced-motion`)
Khi hệ điều hành bật `prefers-reduced-motion: reduce`, toàn bộ giao diện chuyển sang `motion.reduced`:
- Mọi `motion.fast / normal / slow` → `0ms` (hoặc chỉ fade ≤ 100ms). Drawer và Modal xuất hiện tức thời hoặc fade, **không** trượt/scale.
- *Streaming Cursor*: hiển thị đứng yên, không nhấp nháy.
- *Skeleton Shimmer*: thay bằng nền tĩnh `surface-container` (Dark: `surface-elevated`), không chạy gradient.
- *Icon Reasoning*: không xoay; thay bằng nhãn chữ "Đang suy luận…".
- Cuộn tới trang PDF khi click citation dùng `scroll-behavior: auto`; highlight đoạn trích vẫn giữ 2000ms (đổi màu nền, không chuyển động).

## Shapes & Bán kính bo góc (Geometry)

Mỗi vai trò chỉ có **một** giá trị bán kính, tham chiếu theo token:

| Thành phần | Token | Giá trị |
|---|---|---|
| Tag nhỏ, Checkbox | `rounded.sm` | 4px |
| Nút bấm, Ô nhập liệu, Dropdown | `rounded.md` | 8px |
| Quiz Option Card | `rounded.lg` | 10px |
| Card chuẩn, Hộp câu hỏi, Khối code, Rubric | `rounded.xl` | 12px |
| Modal, Panel ngoài, Split viewport | `rounded.2xl` | 16px (kèm `backdrop-blur-md`) |
| Badge, Status chip, Citation | `rounded.full` | 9999px |

**Nghiêm cấm** dùng pill `9999px` cho nút thao tác chính. Góc 8px mang lại phong thái SaaS học thuật nghiêm túc.

## Quy chuẩn Thành phần (Component Specs)

### 1. Nút bấm (Buttons)
- **Primary**: cao `40px` (Mobile `44px`), padding `8px 18px`, bo `8px`, nền `primary`, chữ `on-primary`, weight `500`, chuyển động `motion.fast`.
  - *Hover*: nền `primary-hover`, shadow `elevation.primary-hover`.
  - *Active*: nền `primary-strong`.
  - *Focus-visible*: viền ngoài `2px` `primary` cách `2px` (offset) + `elevation.focus-ring` (Dark: `focus-ring-dark`).
  - *Disabled*: nền `disabled-bg`, chữ `disabled-on`, không shadow, `cursor: not-allowed`.
- **Secondary**: cao `40px`, bo `8px`, nền `surface`, viền `1px solid` `outline`, chữ `text-primary`. Hover nền `purple-50` (Dark: `surface-elevated`).
- **Ghost / Icon**: `36px × 36px` (Mobile `40px × 40px`, vùng bấm mở rộng 44px), bo `8px`, nền trong suốt, hover `primary-container` (Dark: `surface-elevated`), icon `secondary`.
- **Destructive**: nền `error`, chữ `on-error`, cùng kích thước Primary. Chỉ dùng cho hành động xóa không thể hoàn tác.

### 2. Ô nhập liệu (Inputs & Search)
- Cao `40px` (Mobile `44px`), bo `8px`, nền `surface`, viền `1px solid` `outline`, chữ `text-primary`, placeholder `text-muted`.
- *Focus*: viền `primary` (Dark: `primary-glow`) + `elevation.focus-ring` (Dark: `focus-ring-dark`).
- *Error*: viền `error`. Dòng thông báo lỗi đặt bên dưới dùng chữ `error` (`#C4254F` / Dark `#FF6B8E`) kèm icon cảnh báo `14px`. (Nếu đặt thông báo lỗi trong hộp nền `error-container` thì chữ dùng `on-error-container`).
- *Disabled*: nền `disabled-bg`, chữ `disabled-on`, viền `disabled-border`.

### 3. Khối Phản hồi AI & Trạng thái Streaming (AI Study Assistant)
- **Card câu trả lời AI**: nền `surface`, viền trái dày `3px solid` `primary` (Dark: `primary-glow`), các viền còn lại `1px solid` `border`, bo `12px`. Kèm huy hiệu nền `primary-container`, chữ `on-primary-container` và icon Sparkle (`tertiary-glow`).
- **Khối Suy luận (AI Reasoning / Thinking Accordion)**:
  - Khung đóng/mở (`motion.normal`), nền `tertiary-container`, viền `1px solid` `primary-border`, bo `8px`, padding `8px 12px`.
  - Tiêu đề dùng `label-md` màu `on-tertiary-container`, kèm icon đồng hồ/tia chớp xoay nhẹ khi đang suy luận. Nội dung bên trong dùng `body-sm` màu `text-secondary`.
- **Trạng thái Streaming & Loading**:
  - *Streaming Cursor*: Khi AI đang gõ từng từ, hiển thị khối chữ nhật đứng `width: 6px; height: 16px`, bo `2px`, màu `primary` (Dark: `primary-glow`) nhấp nháy nhịp `800ms` ở cuối dòng (đứng yên khi bật reduced-motion).
  - *Skeleton Shimmer*: Dùng `gradients.skeleton-light` (Dark: `skeleton-dark`), bo `6px` cho các dòng văn bản đang tải.
- **Thẻ Trích dẫn Nguồn (RAG Citation Chip)**:
  - Pill `height: 24px` (vùng bấm mobile mở rộng 44px), padding `2px 10px`, bo `9999px`, nền `primary-container`, viền `1px solid` `primary-border`, chữ `on-primary-container` (`#2A1188` ở Light / `#D6CDFF` ở Dark).
  - Hover đổi nền sang `purple-200` (Dark: `purple-850`), hiện Popover (`zIndex.citation-popover: 60`, shadow `elevation.popover`) tóm tắt đoạn trích; click cuộn tới đúng trang PDF và highlight đoạn văn bản gốc trong `2000ms`.
- **Khối Code**: nền cố định `#0B0A12` (cả Light & Dark), màu cú pháp theo `colors.syntax`, viền `#2E2A44`, bo `12px`, thanh tiêu đề hiển thị ngôn ngữ và nút Copy ở góc trên phải.
- **Nhãn "Grounded" / "Ngoài giáo trình"**: dùng chip `success-container` / `warning-container` kèm viền `success-border` / `warning-border`.

### 4. Đánh giá & Bài kiểm tra (Quiz & Rubric Scoring)
- **Quiz Option Card**: chiều cao tối thiểu `min-height: 48px` (tự giãn chiều cao khi câu trả lời dài nhiều dòng hoặc chứa công thức KaTeX), padding `12px 16px`, bo `10px` (`rounded.lg`), viền `1px solid` (không đổi độ dày giữa các trạng thái), căn giữa theo trục dọc cho icon/radio ở đầu dòng.

| Trạng thái | Nền (Light / Dark) | Viền (Light / Dark) | Chữ (Light / Dark) | Icon |
|---|---|---|---|---|
| Mặc định | `surface` | `outline` | `text-primary` | Radio trống |
| Hover | `purple-50` / `surface-elevated` | `primary` / `primary-glow` | `text-primary` | Radio viền tím |
| Được chọn | `primary-container` | `primary` / `primary-glow` | `on-primary-container` | Chấm tím |
| Đáp án Đúng | `success-container` | `success` | `on-success-container` | Dấu tích |
| Đáp án Sai | `error-container` | `error` | `on-error-container` | Dấu gạch chéo |
| Disabled | `disabled-bg` | `disabled-border` | `disabled-on` | — |

**Độ dày viền không đổi giữa các trạng thái.** Viền `1.5px` bị trình duyệt làm tròn khác nhau theo tỉ lệ thu phóng (Windows 125%, 150%...), nên Quiz Option Card dùng `border: 1px solid` ở mọi trạng thái. Hover / Được chọn / Đúng / Sai đổi `border-color` và thêm `box-shadow: inset 0 0 0 1px <cùng màu viền>` (tổng 2px, nhấn mạnh hơn mà kích thước hộp không đổi). Focus-visible dùng `outline: 2px solid primary; outline-offset: 2px` thay vì box-shadow để không đè lên viền inset.

- **Bảng Chấm điểm Tự luận (Essay Rubric Table)**: lưới minh bạch từng tiêu chí (Cấu trúc, Luận cứ, Ngữ pháp), hiển thị điểm tối đa, điểm AI chấm và nhận xét cải thiện kèm dẫn chứng. Thanh điểm dùng gradient `brand`; nhãn đạt/chưa đạt dùng chip `success-container` / `warning-container`.

### 5. Biểu đồ & Tiến độ học tập
- Dữ liệu một chuỗi: dùng thang `purple-300 → purple-600`.
- Nhiều chuỗi: `purple-600`, `purple-400`, `purple-200`, `purple-900`. Chỉ thêm `success` hoặc `error` khi biểu đồ thật sự mang nghĩa đúng/sai.
- Không dùng màu cầu vồng. Phân biệt thêm bằng nhãn trực tiếp và kiểu nét đứt/liền, không chỉ phụ thuộc vào màu sắc.

### 6. Nội dung Markdown trong câu trả lời AI (AI Prose)
Áp dụng cho mọi nội dung Markdown sinh ra bên trong Card câu trả lời AI và Rubric:
- **Bảng (`<table>`)**: luôn bọc trong khung `overflow-x: auto` ở **mọi** kích thước màn hình (không chỉ `<768px`), khung bo `12px` viền `1px solid border`. Header nền `surface-container`, chữ `label-md` màu `text-primary`, căn trái. Hàng dữ liệu `body-sm`, padding `8px 12px`, phân cách `1px solid border`, không zebra. Cột số: `font-variant-numeric: tabular-nums`, căn phải. Mỗi ô `min-width: 96px`.
- **Danh sách (`ul/ol`)**: lề trái `24px`, khoảng cách giữa mục `4px`, lồng tối đa 3 cấp, marker dùng `primary-text`.
- **Trích dẫn (`blockquote`)**: nền `surface-container-low`, viền trái `3px solid outline` (cố ý KHÔNG dùng tím để không lẫn với viền trái `primary` của chính Card AI), chữ `text-secondary`, bo `8px`.
- **Đường kẻ (`hr`)**: `1px solid border`, margin `16px 0`.
- **Code nội dòng (`code`)**: nền `surface-container`, chữ `text-primary`, bo `rounded.sm`, cỡ `13px`. Không dùng nền đen như Khối Code.

### 7. Mã QR & mã vạch (nếu sản phẩm có hiển thị)
- Khung chứa luôn nền `#FFFFFF`, module màu `#0F0E17`, bo `rounded.lg`, **kể cả ở Dark Mode**. Tuyệt đối không đảo màu hay áp filter dark mode, vì nhiều app ngân hàng không quét được mã đảo màu.
- Padding tối thiểu `16px` để giữ vùng yên tĩnh (quiet zone) quanh mã; `12px` có thể không đủ với mã QR có nhiều module.
- Đặt trên Modal với `scrim` như mục 7 phần Colors.

## Changelog v2.2 → v2.3

| Hạng mục | v2.2 | v2.3 |
|---|---|---|
| Highlight PDF khi click citation | Chưa có token màu | `colors.pdf`: giấy trắng cố định, `highlight` 65% + gạch chân 2px `#5B34E6` |
| `::selection` | Chưa có | `selection` / `on-selection` cho Light và Dark; text layer PDF luôn dùng bản Light |
| Scrim cho Modal / Drawer | Chưa có | `scrim` Light `rgba(15,14,23,.48)` / Dark `rgba(11,10,18,.72)` |
| Bóng đổ overlay ở Dark | Chỉ có bản Light | `elevation.popover-dark`, `modal-dark` (viền 1px `#3F2F7A`) |
| Markdown trong câu trả lời AI | Chưa có | Mục AI Prose: bảng, list, blockquote, hr, inline code |
| Mã QR | Chưa có | Khung trắng cố định, padding ≥16px, không đảo màu |
| Viền Quiz Option Card | `1.5px` | `1px` + `inset box-shadow 1px` khi Hover/Selected/Đúng/Sai |

## Changelog v2.1 → v2.2

| Hạng mục | v2.1 | v2.2 |
|---|---|---|
| Dark `primary-hover` | `#7C5CF7`, chữ trắng chỉ 4.44:1 (trượt AA) | `primary #6842EC` (5.87:1) / hover `#6D4AF2` (5.37:1), đạt AA cả hai trạng thái |
| Quy tắc đặt màu lên nền | Chưa có | Bảng *Surface Pairing*: `text-muted`, `primary-text`, `outline` chỉ đặt trên nền đạt chuẩn |
| Thumb thanh cuộn | `border` (1.21:1, gần như tàng hình) | `outline` (3.36 / 3.62:1), hover `text-muted` |
| `zIndex` | popover 30 < drawer 40 (popover bị drawer che) | drawer 30 → modal 40 → dropdown 50 → popover 60 → toast 70 |
| Line-height chữ nhỏ | `body-sm` 13/18, `label-md` 12/16, `caption` 11/14 | 13/20, 12/18, 12/16 (caption chỉ một dòng) |
| `prefers-reduced-motion` | Chưa có | Token `motion.reduced` + mục 3 quy định cho cursor, shimmer, icon xoay, drawer |
| Số liệu tương phản | `text-muted` 5.02, `on-primary-container` dark 9.61 | Đã khớp số đo thực: 4.92 và 10.15; bảng bổ sung các cặp mới |
| Thang `purple-*` | `550` sáng hơn `500`, `875` sáng hơn `850` | Sắp theo độ sáng giảm dần; đổi tên: `500 #6D4AF2`, `525 #7547E6`, `550 #6842EC`, `850 #3F2F7A`, `875 #3C1875` |
| Tertiary | Dark trùng hẳn `primary-text` và `primary-container` | Container riêng (`#F6F3FF` / Dark `#1E1B2E`), dark `tertiary` = `#9D80FF` |
| Breakpoint `md` | Ghi chú lệch với phần Layout | Thống nhất: dưới 1024px luôn là Tab / Bottom Sheet |
| Vùng bấm mobile | Icon Button 40px, Citation Chip 24px | Vùng bấm mở rộng tối thiểu 44 × 44px |
| Màu cú pháp code | Chưa có | `colors.syntax` (tái sử dụng màu trong hệ, 6.32–15.63:1) |
| Citation Chip | Chiều cao đổi 26 → 24px ở v2.1 nhưng chưa ghi nhận | Ghi nhận, kèm vùng bấm 44px |

## Changelog v2.0 → v2.1

| Hạng mục | v2.0 | v2.1 |
|---|---|---|
| Cấu trúc YAML Light/Dark | Lệch tên token (`on-surface` vs `text-primary`, `outline-variant` vs `border`, thiếu `dark.disabled-*`) | Đồng bộ 100% key giữa `colors.light` và `colors.dark` |
| Thang màu `purple-*` | Một số mã màu (`#8B5CF6`, `#6D4AF2`, `#9078FC`...) nằm ngoài thang gốc | Mở rộng thang `purple-50 → purple-950` bao phủ toàn bộ sắc tím |
| Tương phản `dark.on-*` (Semantic) | Chưa định nghĩa rõ, nguy cơ dùng chữ trắng trên nền semantic sáng gây trượt AA | Bổ sung `on-success`, `on-warning`, `on-error`, `on-info` màu tối đậm cho Dark mode |
| Màu chữ RAG Citation (Dark) | Lệch giữa YAML (`#C9BEFF`) và mô tả (`#D6CDFF`) | Thống nhất `#D6CDFF` (`on-primary-container`) ở mọi nơi |
| Báo lỗi dưới Input | Dùng `on-error-container #8F1A3A` (chìm trên nền tối) | Chuyển sang dùng token `error` (`#C4254F` / Dark `#FF6B8E`) |
| Chiều cao Quiz Option Card | Cố định `height: 48px` (dễ tràn chữ khi có công thức toán) | Đổi thành `min-height: 48px` + `padding: 12px 16px` |
| Responsive, Z-Index, Motion | Chưa có | Bổ sung `breakpoints`, `zIndex`, `motion` và hành vi Split-Screen trên Tablet/Mobile |
| Trạng thái AI đặc thù | Chưa có | Bổ sung quy chuẩn khối Reasoning Accordion, Streaming Cursor và Skeleton Shimmer |