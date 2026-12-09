---
name: "dossier-format-transfer"
description: "Áp toàn bộ định dạng mẫu Project Documentation Dossier (EdVision C1SE.14) lên một file .docx có sẵn bằng python-docx + lxml, giữ nguyên 100% chữ của file đích."
---

# Chuyển định dạng "Project Documentation Dossier" (mẫu EdVision C1SE.14) sang file .docx khác

Skill này mô tả **chỉ hình thức trình bày vật lý** của file mẫu `EdVision_C1SE14_Project_Dossier.docx`, lấy trực tiếp từ `document.xml`, `styles.xml`, `numbering.xml`, `header1.xml`, `footer1.xml`, `settings.xml`, `theme/theme1.xml`. Không có nội dung kiến thức hay quy tắc văn phong nào của mẫu ở đây.

**Khi nào dùng:** người dùng đưa một file `.docx` và muốn nó "giống định dạng dossier mẫu", "áp format EdVision/C1SE", "chuẩn hóa định dạng theo hồ sơ mẫu". Nếu cần **tạo mới** tài liệu từ đầu thì dùng skill `dossier-docx-format` (docx-js).

**Quy ước đơn vị:** 1 cm = 567 twips (dxa); 1 pt = 20 twips; `w:sz` của chữ = nửa point (24 = 12 pt); `w:sz` của viền = 1/8 pt (4 = 0.5 pt); ảnh tính bằng EMU (1 cm = 360 000 EMU). Màu ghi dạng `#HEX`.

---

## 1. Thiết lập trang, section và khung viền trang

| Thuộc tính | Section 1 – Trang bìa | Section 2 – Toàn bộ phần còn lại |
|---|---|---|
| Kiểu ngắt (`w:type`) | không khai báo → `nextPage` | không khai báo (section cuối) |
| Khổ giấy `w:pgSz` | `w:w=11906` × `w:h=16838` = 21.0 × 29.7 cm (A4), Portrait, không có `w:orient` | giống bìa |
| Lề `w:pgMar` top / bottom | 1134 = 2.00 cm / 1134 = 2.00 cm | giống bìa |
| Lề left / right | 1701 = 3.00 cm / 1134 = 2.00 cm | giống bìa |
| `w:gutter` / vị trí gáy | 0 / mặc định (trái, không `gutterAtTop`, không `mirrorMargins`) | giống bìa |
| `w:header` / `w:footer` (khoảng cách tới mép) | 708 = 1.25 cm / 708 = 1.25 cm | 567 = 1.00 cm / 567 = 1.00 cm |
| `w:cols` | 1 cột, `w:space=720` | giống bìa |
| `w:docGrid` | `w:linePitch=360`, không có `w:type` | giống bìa |
| Header/Footer reference | **không có** (bìa trống header/footer) | `default` header + `default` footer |

- **Vùng in (text width):** 11906 − 1701 − 1134 = **9071 twips = 16.00 cm**. Mọi bảng, tab phải ở header đều canh theo 9071.
- `w:pgBorders`: **không có**. `w:background` / watermark: **không có** (settings có `w:displayBackgroundShape` nhưng document không khai báo nền).
- `w:pgNumType`: **không có** → số trang thập phân, đếm liên tục từ trang bìa (trang nội dung đầu tiên là "Page 2").
- Không dùng `w:titlePg`, không dùng `w:evenAndOddHeaders`.

## 2. Header, footer và đánh số trang

- `different_first_page` = **False**; `odd_and_even_pages` = **False**. Cơ chế "bìa không có header" là nhờ bìa nằm ở section riêng không có headerReference.
- **Header (`header1.xml`)** – 1 đoạn, không có bảng ẩn, không có ảnh/logo:
  - Viền dưới đoạn `w:pBdr/w:bottom`: `single`, `w:sz=4` (0.5 pt), `w:space=2` (2 pt), màu `#8EA9C8`.
  - Tab stop: `right` tại `w:pos=9071` (16.00 cm). Căn đoạn: mặc định (trái). Spacing kế thừa Normal (after 6 pt, dòng 1.15).
  - Run: Times New Roman (kế thừa), **9 pt** (`sz=18`), *nghiêng* (`w:i`, `w:iCs`), màu `#595959`.
  - Bố cục: `[TÊN DỰ ÁN] – Capstone Project 1` ⟶ `<w:tab/>` ⟶ `[MÃ NHÓM] · Project Documentation Dossier`.
  - Cố định: viền, tab, kiểu chữ, cụm "– Capstone Project 1" và "· Project Documentation Dossier". Biến động: `[TÊN DỰ ÁN]` (vd. "EdVision"), `[MÃ NHÓM]` (vd. "C1SE.14").
- **Footer (`footer1.xml`)** – 1 đoạn, căn **phải** (`w:jc=right`), không viền:
  - Run: 9 pt (`sz=18`), màu `#595959`, không nghiêng.
  - Nội dung: `Page ` + trường `PAGE` + ` of ` + trường `NUMPAGES` (trường phức `w:fldChar begin/separate/end`, `w:instrText`). Không dùng `STYLEREF`.
  - Toàn bộ là thành phần cố định; không có vị trí biến động.

## 3. Bố cục trang bìa và các khung cấu trúc đầu tài liệu

**Trang bìa** – mọi đoạn căn giữa (`w:jc=center`), không dùng bảng trang trí hay khung viền; khoảng trống tạo bằng `space_before/after` (không dùng đoạn trống):

| # | Khối | Spacing (twips → pt) | Chữ |
|---|---|---|---|
| 1 | Logo trường (ảnh inline PNG, khóa tỉ lệ) | before 400 (20 pt), after 60 (3 pt), line 240 auto (single) | rộng 5.92 cm × cao 1.75 cm (`cx=2132965`, `cy=629708` EMU), `dist*=0` |
| 2 | Tên khoa/trường (`INTERNATIONAL SCHOOL`) | after 360 (18 pt) | 13 pt đậm `#1F4E79` |
| 3 | Học phần (`CAPSTONE PROJECT 1 – CMU-SE 450`) | after 80 (4 pt) | 14 pt đậm, màu tự động |
| 4 | Nhóm (`Team [MÃ NHÓM]`) | after 700 (35 pt) | 13 pt thường |
| 5 | Tiêu đề lớn (`PROJECT DOCUMENTATION DOSSIER`) | after 160 (8 pt) | **20 pt** đậm `#1F4E79` |
| 6 | Tên dự án – mô tả | after 500 (25 pt) | 16 pt đậm |
| 7 | `Version x.y  \|  Month Year` | after 600 (30 pt) | 12 pt thường |
| 8 | Bảng thành viên 3 cột | xem bên dưới; sau bảng 1 đoạn đệm | 10 pt |
| 9 | `Mentor: [TÊN], [HỌC VỊ]` | before 300 (15 pt), after 80 (4 pt) | 12 pt đậm |
| 10 | `[ĐỊA ĐIỂM], [Tháng Năm]` | before 900 (45 pt), after 80 (4 pt) | 12 pt nghiêng |
| 11 | Đoạn rỗng mang `w:sectPr` của section 1 | – | – |

Bảng thành viên trên bìa: theo kiểu bảng dữ liệu (mục 6), cột `2721 / 1814 / 4536` twips = 4.80 / 3.20 / 8.00 cm; tiêu đề cột cố định `Team member | Student ID | Role`; cột Student ID căn giữa.

**Khung hành chính đầu tài liệu** (section 2, trang 2 trở đi) – chỉ cấu trúc, đã bỏ dữ liệu dự án:

| Khối | Heading | Caption (trên bảng) | Cột (twips) | Tiêu đề cột cố định |
|---|---|---|---|---|
| Thông tin dự án | H1 `Project Information` | `Table n. Project information` | 2539 / 6532 (4.48 / 11.52 cm), bảng key–value **không có hàng tiêu đề** | Nhãn cột trái: Project acronym, Project title, Duration, Lead institution, Partner organisation, Mentor, Scrum Master / Leader, Project web URL |
| Thành viên & trách nhiệm | H2 | `Table n. Team members and responsibilities` | 1665 / 1748 / 2807 / 2851 | Name / ID \| Role \| Responsibilities \| Contact |
| Phê duyệt tài liệu | H2 (+1 đoạn căn đều dẫn nhập) | `Table n. Document approvals` | 3084 / 2358 / 2177 / 1452 | Name \| Role \| Signature \| Date (cột Signature, Date để trống) |
| Lịch sử chỉnh sửa | H2 | `Table n. Consolidated revision history` | 1995 / 1179 / 1360 / 1995 / 2542 | Document \| Author(s) \| v1.0 \| Latest version \| Notes; hàng cuối tổng hợp in đậm |
| Mục lục | H1 `Table of Contents` | – | – | xem dưới |
| Ghi chú cách đọc | – | – | hộp ghi chú 1 ô (mục 7) ngay sau mục lục | nhãn đậm `How to read:` |
| Nhật ký rà soát (phụ lục) | H1 `Appendix A. …` | `Table n. Review log` | 453 / 1814 / 3174 / 2539 / 1091 | # \| Location \| Finding \| Action \| Status |
| Quy ước định dạng (phụ lục) | H1 `Appendix B. …` | `Table n. Formatting conventions` | 1814 / 7257 | Element \| Convention |

**Mục lục:** Heading 1 "Table of Contents" (sang trang mới) → `w:sdt` (alias `Table of Contents`) chứa trường `TOC \h \o "1-2"` (chỉ cấp 1–2, có hyperlink tới bookmark `_Toc…`, số trang bằng `PAGEREF … \h`). Đoạn mục lục: style `TOC1` / `TOC2` + tab `right` có dấu chấm dẫn (`w:leader=dot`) tại `w:pos=9061` (15.98 cm). Không có Danh mục hình/bảng (không có trường `TOC \c`).

## 4. Font, màu theme và styles

**Theme (`theme1.xml`, scheme "Office")** – chỉ để tham chiếu; không style nào dùng font/màu theme:

| Khóa | Giá trị |
|---|---|
| `majorFont` / `minorFont` (latin) | Calibri Light / Calibri (ea, cs rỗng) |
| `dk1` / `lt1` | sysClr windowText `#000000` / window `#FFFFFF` |
| `dk2` / `lt2` | `#44546A` / `#E7E6E6` |
| `accent1..6` | `#4472C4`, `#ED7D31`, `#A5A5A5`, `#FFC000`, `#5B9BD5`, `#70AD47` |
| `hlink` / `folHlink` | `#0563C1` / `#954F72` |

**docDefaults:** `rFonts` ascii = eastAsia = hAnsi = cs = **Times New Roman**; 12 pt (`sz=24`); lang en-US; đoạn: `after=120` (6 pt), `line=276 auto` (1.15). Không `contextualSpacing`, không `widowControl` khai báo (Word mặc định bật).

Bảng style (mọi font = Times New Roman kế thừa; không All Caps, Small Caps, giãn ký tự, gạch chân trừ Hyperlink):

| Style (`styleId`) | Chữ | Căn | Spacing / dòng | Thụt | Ngắt trang | Viền / nền |
|---|---|---|---|---|---|---|
| Normal | 12 pt, tự động | trái (đoạn thân đặt `jc=both` trực tiếp) | after 6 pt, 1.15 | 0 | – | – |
| Heading1 | **16 pt** đậm `#1F4E79` | trái | before 0, after 240 (12 pt), line 260 auto (≈1.08) | 0 | keepNext, keepLines; **pageBreakBefore đặt trực tiếp ở từng đoạn**; outlineLvl 0 | viền dưới `single` sz 8 (1 pt) space 4 pt `#1F4E79` |
| Heading2 | 14 pt đậm `#1F4E79` | trái | before 280 (14 pt), after 6 pt (kế thừa), line 260 | 0 | keepNext, keepLines; outlineLvl 1 | – |
| Heading3 | 12.5 pt (`sz=25`) đậm `#262626` | trái | before 200 (10 pt), after 100 (5 pt), line 260 | 0 | keepNext, keepLines; outlineLvl 2 | – |
| Heading4 (khai báo, không dùng) | 12 pt nghiêng `#2E74B5` | – | kế thừa | – | outlineLvl 3 | – |
| Heading5 / Heading6 (không dùng) | 12 pt `#2E74B5` / `#1F4D78` | – | kế thừa | – | outlineLvl 4 / 5 | – |
| Title (không dùng) | 28 pt (`sz=56`) | – | kế thừa | – | – | – |
| Caption | 10.5 pt (`sz=21`) *nghiêng* `#404040` | **giữa** | before 60 (3 pt), after 160 (8 pt), dòng 1.15 | 0 | (keepNext đặt trực tiếp cho caption bảng) | – |
| TOC1 | 12 pt | trái | after 100 (5 pt) | 0 | – | tab phải 9061 leader dot (trực tiếp) |
| TOC2 | 12 pt | trái | after 100 (5 pt) | left 240 (0.42 cm) | – | như TOC1 |
| ListParagraph | như Normal (không thụt, không contextualSpacing) | – | – | thụt lấy từ numbering | – | – |
| Strong1 (custom, không dùng) | đậm | – | – | – | – | – |
| FootnoteText / EndnoteText | 10 pt | – | after 0, line 240 (single) | – | – | – |
| FootnoteReference / EndnoteReference (ký tự) | superscript | – | – | – | – | – |
| Hyperlink (ký tự) | `#0563C1`, gạch chân `single` (màu theo chữ) | – | – | – | – | – |
| TableNormal (mặc định) | – | – | – | tblInd 0; cell margin trái/phải 108 (bị ghi đè trực tiếp) | – | – |

Tên đề mục **gõ số thủ công** trong chữ (`1.`, `1.1.`, `1.1.1.`, `Appendix A.`), không gắn `numPr`. Tối đa 3 cấp đề mục.

## 5. Đánh số tự động và danh sách

Đề mục: **không** có danh sách đa cấp gắn với Heading. `numbering.xml` có 4 abstractNum, trong đó dùng 3:

| numId → abstractNum | Dùng cho | Cấp 0 | Thụt | Ghi chú |
|---|---|---|---|---|
| 3 → 0 | Bullet **trong ô bảng** (472 đoạn) | `bullet`, ký tự `•` (U+2022), không khai báo font (dùng Times New Roman của đoạn), `lvlJc=left` | left 227 (0.40 cm), hanging 170 (0.30 cm) | cấp 1–8: `lvlText=""` (bỏ trống) |
| 2 → 3 | Bullet **ngoài thân văn bản** | `•` (U+2022) | left 567 (1.00 cm), hanging 283 (0.50 cm) | cấp 1–8 bỏ trống |
| 4 → 2 | Tài liệu tham khảo | `decimal`, `lvlText="[%1]"`, start 1 | left 567 (1.00 cm), hanging 567 (1.00 cm) | trích dẫn kiểu IEEE |
| 1 → 1 | (không dùng) | `●` U+25CF / `○` U+25CB / `■` U+25A0 lặp | left 720 + 720×cấp, hanging 360 | mẫu Word mặc định |

- Ký tự ngăn cách số–chữ: không khai báo `w:suff` → **tab** (mặc định); tab stop ngầm = vị trí `left`.
- Phần số/bullet không có `rPr` riêng (không đậm/nghiêng/màu riêng).
- Đoạn danh sách: style `ListParagraph`; ngoài bảng `after=40` (2 pt), dòng 1.15; trong bảng `before=20, after=20, line=250` như đoạn ô. Mẫu hay dùng `**Cụm đậm:** phần giải thích`.
- Script đi kèm bổ sung cấp 1–8 (`–`, `▪`, `•` lặp; left tăng 360 twips/cấp) **ngoài mẫu** để danh sách nhiều cấp của file đích không mất ký hiệu.

## 6. Bảng

**Thuộc tính chung (`w:tblPr`) – 202 bảng dữ liệu/key–value:**

| Thuộc tính | Giá trị |
|---|---|
| Căn bảng (`w:jc`) / thụt (`w:tblInd`) | không khai báo → **trái**, thụt 0 |
| `w:tblW` | 9071 dxa (16.00 cm, bằng vùng in) |
| `w:tblLayout` | không khai báo → **autofit**, nhưng mọi `w:tcW` đặt cứng bằng dxa; tổng `w:gridCol` luôn = 9071 |
| `w:tblStyle` | không dùng (định dạng trực tiếp) |
| Viền `top/left/bottom/right/insideH/insideV` | `single`, `w:sz=4` (0.5 pt), `w:space=0`, màu `#A6B4C4` |
| `w:tblCellMar` (bảng) | left 10, right 10 dxa (bị ghi đè bởi `tcMar`) |
| `w:tcMar` (mỗi ô) | top 50 (2.5 pt ≈ 0.09 cm), bottom 50, left 90 (4.5 pt ≈ 0.16 cm), right 90 |
| `w:tblLook` | `04A0` (firstRow=1, firstColumn=1, noVBand=1) |
| Ô gộp | không dùng `gridSpan` / `vMerge` |

**Hàng tiêu đề:** `w:trPr` = `w:cantSplit` + **`w:tblHeader`** (lặp ở mỗi trang); ô nền `#1F4E79` (`w:shd val=clear color=auto`), `w:vAlign=center`; chữ **đậm trắng** `#FFFFFF`, Times New Roman, cùng cỡ với thân bảng; không viết hoa; căn ngang theo cột (cột số/ID căn giữa, cột chữ căn trái).

**Hàng dữ liệu:** `w:cantSplit` (đa số hàng); zebra – hàng dữ liệu thứ 2, 4, 6… nền `#F5F8FC`, hàng lẻ không nền; căn dọc mặc định (top). Đoạn trong ô: `before=20` (1 pt), `after=20` (1 pt), `line=250 auto` (≈1.04), **không căn đều**; căn giữa cho cột ngắn dạng số/ngày/giờ/ID (`No.`, `#`, `Priority`, `Student ID`, `Est. (h)`, `Start`…), căn trái cho cột chữ.

**Cỡ chữ theo số cột** (thống kê 218 bảng): 1–3 cột → 10 pt (`sz=20`); 4 cột → 9.5 pt (`sz=19`); ≥5 cột → 9 pt (`sz=18`); chữ mã trong ô: Consolas 8.5 pt (`sz=17`).

**Bảng key–value:** 2 cột, không hàng tiêu đề, cột nhãn nền `#DCE6F1` chữ đậm, cột giá trị không nền, không zebra. Biến thể có hàng tiêu đề navy (vd. `Question | Answer`, 2902/6169) giữ cột nhãn `#DCE6F1`.

**Sau mỗi bảng có caption:** 1 đoạn đệm rỗng `after=0`, `line=160 exact` (8 pt). Bảng ≤ 3 hàng loại "phân bổ giờ" 7 cột: mọi đoạn trừ hàng cuối có `keepNext` (giữ bảng liền một trang).

## 7. Hình ảnh, caption và khối callout

**Hình:** 93 hình + 1 logo, tất cả **inline** (`wp:inline`, `distT/B/L/R=0`, `noChangeAspect=1`), không viền ảnh (`a:ln` không có), không anchor. Đoạn chứa hình: căn giữa, `keepNext`, `before=120` (6 pt), `after=40` (2 pt), `line=240 auto` (single). Kích thước: rộng tối đa 16.01 cm (= vùng in); phần lớn nằm trong khung **13.49 cm × 9.5 cm** (rộng = 13.49 hoặc cao = 9.5); sơ đồ dọc cao tối đa 19.0 cm.

**Caption** (style `Caption`, chữ thường, không dùng trường `SEQ`):

| | Bảng | Hình |
|---|---|---|
| Vị trí | **Trên** bảng, đoạn có `keepNext` | **Dưới** hình (đoạn hình có `keepNext`) |
| Tiền tố | `Table n. ` – run **đậm** (`b`, `bCs`) | `Figure n. ` – run đậm |
| Phần tên | run thường (nghiêng theo style), viết hoa chữ đầu câu | như bảng |
| Đánh số | liên tục toàn tài liệu 1…201, không theo chương | 1…93 |
| Khoảng cách | before 3 pt, after 8 pt (style) | như bảng |

**Hộp ghi chú / callout** (16 hộp: `How to read:`, `Note:`, `To confirm:`…) – bảng 1 ô:
- `w:tblW` 9071; viền **chỉ cạnh trái** `single` `w:sz=18` (2.25 pt) màu `#C9A227`; các cạnh khác không khai báo (không viền); `tblCellMar` left/right 10.
- Ô: nền `#FFF8E1`; `tcMar` top 60 (3 pt), left 140 (7 pt), bottom 60 (3 pt), right 120 (6 pt); không `tblHeader`, không `cantSplit`.
- Đoạn: không pPr riêng (Normal: after 6 pt, 1.15); chữ 10 pt; nhãn đầu (`How to read: `) **đậm**. Không có caption, không có đoạn đệm sau hộp.

## 8. Thành phần đặc thù

- **Khối mã nguồn:** mỗi dòng là 1 đoạn; nền đoạn `w:shd clear auto fill=#F2F4F7`; thụt `left=200`, `right=200` (0.35 cm); `line=240 auto`; dòng đầu `before=80` (4 pt) `after=0`; dòng giữa `after=0`; dòng cuối không khai báo after (6 pt). Font **Consolas** (ascii/eastAsia/hAnsi/cs) **8.5 pt** (`sz=17`). Không viền.
- **Hyperlink:** chỉ có liên kết nội bộ trong mục lục (`w:hyperlink w:anchor="_Toc…" w:history="1"`, run `rStyle=Hyperlink` + `noProof`). Không có liên kết ngoài.
- **Footnote/Endnote:** chỉ có separator mặc định; không có chú thích thực tế.
- **OMML (`m:oMath`)**, ký tự `w:sym`, checkbox, content control (ngoài TOC): **không có**. `mathPr`: font Cambria Math, defJc centerGroup.
- **Highlight vàng** (`w:highlight val=yellow`, 34 run): đánh dấu dữ liệu chờ xác nhận – giữ nguyên khi chuyển định dạng.
- **Settings:** `defaultTabStop=720` (1.27 cm), compatibilityMode 15, `themeFontLang en-US`, decimal `.`, list separator `,`.

## 9. Quy tắc thực thi và khóa bảo toàn nội dung

**Quy tắc bất biến:** giữ nguyên 100% nội dung văn bản, số liệu, từ ngữ, thứ tự đoạn/bảng/hình và văn phong của file đích. Chỉ được sửa thuộc tính định dạng XML (`pPr`, `rPr`, `tblPr`, `trPr`, `tcPr`, `sectPr`, styles, numbering, header/footer, kích thước ảnh). Không xóa, gộp, tách, dịch, sửa chính tả hay di chuyển chữ; được phép tách 1 run thành 2 run (để in đậm tiền tố caption/nhãn) vì chữ không đổi, và được chèn **đoạn rỗng** làm đoạn đệm sau bảng.

**Quy trình khi skill được kích hoạt:**
1. Lưu script ở khối mã dưới thành `apply_dossier_format.py` (ngoài thư mục chứa file của người dùng); làm việc trên **bản sao** file đích.
2. Hỏi (hoặc lấy từ tài liệu) tên dự án và mã nhóm cho header; nếu không có, script chèn placeholder `[TÊN DỰ ÁN]`, `[MÃ NHÓM]` và báo lại.
3. Chạy:
   ```bash
   python3 apply_dossier_format.py input.docx output.docx \
       --header-left "EduSense – Capstone Project 1" \
       --header-right "C1SE.64 · Project Documentation Dossier"
   # file chỉ có 1 section mà có trang bìa:   --cover-until "Da Nang"   (chuỗi của đoạn cuối trang bìa)
   # đề mục chưa gán Heading style:            --detect-headings          (nhận '1.', '1.1.', '1.1.1.')
   # thu ảnh vào khung phổ biến 13.49×9.5 cm:   --fit-box
   # giữ section ngang của file đích:          --keep-landscape
   # giữ màu của file đích (không navy):       --keep-colors   (xem mục 10)
   ```
4. Script tự so sánh dấu vân tay chữ (mọi đoạn có chữ, số bảng, số ảnh) trước/sau; **khác một ký tự là dừng, không lưu**.
5. Đọc phần báo cáo cuối: caption sai vị trí, bảng thiếu caption, bullet gõ tay, ảnh anchor… chỉ **báo**, không tự di chuyển/sửa chữ. Chuyển kết quả sang PDF (`soffice --headless --convert-to pdf`) và xem vài trang để soát. Mục lục cần Word "Update Field" để cập nhật số trang.

**Script nhận diện phần tử của file đích như sau:**

| Phần tử file đích | Nhận diện | Áp định dạng |
|---|---|---|
| Section đầu khi có ≥ 2 section | trang bìa | lề 708, bỏ header/footer, khung bìa mục 3 theo thứ tự đoạn |
| Heading 1–3 | style `Heading1..3`, tên style "heading n", `outlineLvl` 0–2, hoặc số đề mục (`--detect-headings`) | style mẫu, xóa font/cỡ/màu trực tiếp; H1 thêm `pageBreakBefore`; giữ `numPr` nếu file đích tự đánh số đề mục |
| Caption | style Caption hoặc chữ bắt đầu `Table/Figure/Bảng/Hình n.`/`n:` | style Caption, tiền tố đậm, `keepNext` nếu đứng trên bảng |
| Đoạn chỉ có ảnh | `w:drawing` không chữ | căn giữa, keepNext, 6/2 pt; thu nhỏ ảnh > 16 cm rộng hoặc > 19 cm cao |
| Danh sách | `numPr` trực tiếp hoặc qua style | bullet → numbering mẫu (thân / ô bảng); danh sách số giữ numId gốc |
| Mã nguồn | mọi run font monospace hoặc style tên "code"/"preformatted" | khối code mục 8 |
| Bảng 1×1 | 1 hàng 1 cột | hộp ghi chú mục 7 |
| Bảng 2 cột không tiêu đề, cột trái đậm/tô nền | key–value | nền nhãn `#DCE6F1` |
| Bảng khác | hàng đầu là tiêu đề (đánh dấu `tblHeader`, đậm, tô nền, hoặc ≥ 3 cột) | bảng dữ liệu mục 6, scale cột về 9071 |
| Đoạn còn lại | – | Normal, căn đều, xóa font/cỡ/màu/spacing/thụt trực tiếp; giữ đậm/nghiêng/gạch chân/highlight/hyperlink |

## 10. Chế độ "Dossier tổng hợp" (ghép nhiều tài liệu của dự án, giữ màu file gốc)

Dùng khi người dùng gửi lần lượt các tài liệu của dự án (proposal, SRS, test plan…) để ghép thành MỘT file `<Dự án>-<Mã nhóm>-Project-Dossier.docx` theo bố cục EdVision. Tài liệu đầu tiên tạo khung; các tài liệu sau được **thêm thành chương mới** (Heading 1 `n. <Tên tài liệu>`), mỗi lần chỉ lấy hình thức, không viết lại chữ.

**Quy tắc bổ sung khi ghép chương Architecture / Database (nhiều bảng, đề mục gõ tay, nhiều đoạn một dòng):**
- Đoạn in đậm toàn bộ, không có style, dạng `3.k tên` (ví dụ `3.1 users`) là tiểu mục gõ tay: chuyển thành Heading 3 với số `n.3.k.` cùng cấp các mục anh em. Chỉ coi là đậm khi `w:b` không có `w:val="0"/"false"`.
- Heading 5 = bản sao Heading 4 của dossier (đậm, đen, không nghiêng) với `outlineLvl 4`; Heading 4/5 trong chương thêm `keepNext` + `keepLines` trực tiếp để đề mục không nằm cuối trang.
- Nguồn có nhiều đoạn một dòng bị ngắt cứng làm dòng lệch (ví dụ khối `Precondition…`): gộp thành các đoạn liền, căn đều. Sau mỗi lần ghép chạy quét `jc` toàn dossier.
- Tham chiếu `Section x.y` trong chữ đổi theo số chương hiện tại (dùng biến CH, không gõ cứng số chương); `Section 3` → `Section n.3`.
- Bảng không caption ở nguồn: không thêm chữ, không chiếm số Table; chỉ báo số lượng và đề nghị thêm. Caption hình dạng `Figure n:` chuẩn hóa thành `Figure n.` với trường `SEQ figure`.
- Hình cao có `keepNext` có thể tạo trang thưa (≈ 0.5 trang) giữa chương: chấp nhận nếu sơ đồ phải giữ cỡ dễ đọc, nhưng nêu trong báo cáo; trang cuối chương chỉ còn 1 hàng bảng là hợp lệ.
- Khi front matter bị tràn (Revision History dài + mục lục dài): bảng revision cỡ 9 pt (`sz=18`), cột `1600,1750,3650,2071`, tcMar trên/dưới 10, đoạn trong ô before/after 0 line 240; bảng Document Approvals tcMar 20; TOC1/TOC2 after 0, line 240, cỡ 11.5 pt (`sz=23`). Khi thêm chương nữa mà vẫn tràn, báo người dùng thay vì tiếp tục nén.
- Hình ngang (landscape) trong chương: ảnh co theo bề rộng 14003 và chiều cao trống; bảng co 9071 → 14003; bỏ ngắt section trước nếu hai section liên tiếp cùng hướng (tránh trang thừa).
- Chương mà nguồn dùng đánh số tự động (`numPr` numId của đề mục, ví dụ User Interface): đọc `ilvl` để đếm thứ tự (ilvl 0 → Heading 2 `n.k.`, ilvl 1 → Heading 3 `n.k.j.`), gõ số vào chữ, bỏ `numPr`; đề mục cấp 0 có thể không có style (chỉ đậm + numPr) nên không dựa vào tên style.
- References dạng BẢNG (No | Reference | Note): chuyển thành danh sách `[n]` APA ở bản đã ghép (script riêng thay đoạn giữ chỗ): tiêu đề = cột Note của nhóm (in nghiêng, giữ nguyên), `(n.d.)` nếu trang không nêu năm, tên trang lấy bằng WebFetch, URL là hyperlink thật; sắp theo chữ cái. Caption của bảng References bị bỏ (bảng không còn) và số Table không chỉ định lại cho nó. Nếu Note và URL lệch nhau (ví dụ Note nói Inter nhưng URL là Be Vietnam Pro) thì giữ chữ của nhóm và báo.
- Caption bảng đặt DƯỚI bảng ở nguồn: không di chuyển; chỉ liệt kê (số caption) và đề nghị chuyển lên trên bảng.
- Front matter không thể co lại nữa (Revision History + mục lục tràn sang trang 4 khi dossier có ≥ 7 chương): bỏ `pageBreakBefore` của H1 `Table of Contents` để mục lục chảy tiếp ngay sau những hàng Revision còn lại (không để trang 4 thưa), thay vì nén chữ xuống dưới 9 pt; báo rõ với người dùng và nêu phương án thay thế.
- Nhãn chương trong Revision History ngắn (`Interface`, `Database`, `Stories`) để không xuống dòng; Hình chụp màn hình cao (UI) giữ cỡ đọc được (rộng 16 cm) nên có nhiều trang thưa nửa trang giữa chương: chấp nhận và liệt kê số trang trong báo cáo.

**Quy tắc người dùng đã chốt (áp cho mọi tài liệu gửi sau):**
- **Giữ nguyên màu của tài liệu nguồn** (chữ, nền ô, viền) – chạy script với `--keep-colors`: không tô navy/zebra, tiêu đề đen, viền bảng đen, màu chữ/nền ô của file nguồn được giữ; chỉ áp font, cỡ, lề, giãn dòng, bố cục, cấu trúc bảng của mẫu. Phần tự tạo (bảng Team members, bìa) dùng đúng màu trung tính của nguồn (nhãn đậm, không nền).
- File gộp là tài liệu tổng hợp: người dùng gửi từng file, lấy nội dung ghép vào như mẫu EdVision. Nhớ điều này cho các lượt sau.
- Nếu chưa rõ, hỏi trước khi làm (màu, front matter, trang ngang, tên file).

**Quy trình 3 giai đoạn** (script `apply_dossier_format.py` chạy ở giai đoạn 2):
1. *Tái cấu trúc* (python-docx/lxml trên bản sao): bỏ bìa, mục lục, danh mục hình/bảng của tài liệu nguồn (chỉ phần do trường tự sinh); bỏ các ngắt section trung gian ở phần đầu; gán `pStyle` Heading cho tiêu đề hành chính (PROJECT INFORMATION = H1; TEAM MEMBERS AND RESPONSIBILITIES, DOCUMENT APPROVALS, REVISION HISTORY = H2). Style id của nguồn là số ("2", "3") nên phải đổi sang `Heading2`/`Heading3` *trước* khi chạy script, nếu không classify coi là đoạn thân. Chèn H1 `1. Project Proposal`; đề mục cấp 1 của nguồn thành H2 đánh số **tự động** bằng abstractNum 1 cấp `lvlText="1.%1."` (ind left 680 hanging 680) để không thêm chữ; đề mục cấp 2 nguồn thành H3 và bỏ numPr. Bảng TEAM MEMBERS AND RESPONSIBILITIES (Name | Student ID | Role and responsibilities | Contact, cột 2000/1300/2800/2971) dựng từ dữ liệu của nguồn, thiết kế như bảng Project Information/Document Approvals (viền đen, nhãn đậm, không nền). Thêm 1 dòng `Dossier 1.0` vào Revision History bằng cách nhân bản dòng cuối. Không thêm caption cho bảng front matter (tránh trùng số với bảng của chương).
2. *Áp format:* `python3 apply_dossier_format.py in.docx out.docx --no-cover --keep-colors --keep-landscape --force-footer --header-left "<Dự án> – Capstone Project 1" --header-right "<Mã nhóm> · Project Documentation Dossier"`.
3. *Hoàn thiện:* (a) chèn bìa: logo + `INTERNATIONAL SCHOOL` (13 pt đậm, giữ màu nguồn) + `CAPSTONE PROJECT 1 – CMU-SE 450` + `Team <Mã nhóm>` + `PROJECT DOCUMENTATION DOSSIER` + tên dự án + `Version x.y | Month Year`, bỏ bảng Team member, rồi dùng lại nguyên các đoạn dưới bìa của nguồn (Submitted by, tên in đậm căn giữa, Approved by, khối Panel Representative và Mentor có dòng Name/Signature/Date); section bìa A4, lề 1701/1134, header/footer 708, không header/footer reference, giữ `pgBorders` nếu nguồn có (viền đôi `thinThickSmallGap`); (b) mục lục chung `TOC \h \o "1-2"` trong `w:sdt`, mỗi mục có bookmark `_Toc…`, hyperlink + `PAGEREF`; điền sẵn số trang bằng cách render PDF (`soffice`), dò trang bằng `pdftotext` rồi dựng lại; nhãn số của H2 tự động (`1.n.`) phải gõ vào mục lục; (c) thụt đoạn bullet gõ tay `- ` (left 284, hanging 284) và `+ ` (left 624, hanging 284) để giữ phân cấp mà không đổi chữ; (d) `keepNext` cho đoạn dẫn nhập ngay trước bảng ký (tránh tiêu đề mồ côi cuối trang).

**Cấu trúc tham chiếu:** file `EdVision_C1SE14_Project_Dossier.docx` là mẫu chuẩn về cấu trúc và cách trình bày của mọi chương (thứ tự khung mẫu: 1 Project Proposal, 2 Product Requirements, 3 Project Plan, 4 Product Backlog…, Appendix). Thứ tự chương thực tế theo thứ tự người dùng gửi file (ví dụ Project Plan = chương 2 trong dossier EduSense); nếu lệch mẫu thì nêu khi báo cáo.

**Ghép chương tiếp theo vào dossier đã có (từ tài liệu thứ 2 trở đi):** làm trên file dossier **mới nhất người dùng có** (có thể đã sửa tay, style id đổi), không chạy lại toàn bộ. (1) *Tiền xử lý tài liệu mới*: bỏ bìa, Project Information, Document Approvals, mục lục, danh mục bảng/hình (trùng với front matter); lưu lại dòng lịch sử chỉnh sửa của nó; đổi cấp đề mục (H1 nguồn → Heading2, H2 → Heading3, H3 → Heading4); số đề mục nguồn đánh tự động hoặc gõ tay đều **chuyển thành số gõ tay theo chương** (`1. Introduction` → `2.1. Introduction`, `1.1.` → `2.1.1.`, `4.2.1.` → `2.4.2.1.`; đề mục không có số gõ tay thì thêm số theo thứ tự), chèn H1 `n. <Tên tài liệu>`; chạy script với `--no-cover --keep-colors`. Heading4 dùng bản đen (không xanh `2E74B5`). (2) *Nhập vào dossier* (python-docx/lxml): sao chép phần thân; ánh xạ style theo **tên** style (id của dossier đã đổi); sao chép numbering sang id mới (dấu “•” cỡ 15 pt như người dùng đã chỉnh); sao chép ảnh qua `get_or_add_image`; đổi ảnh nổi (`wp:anchor`) thành `wp:inline`; bỏ bookmark cũ; chèn trước `sectPr` cuối. (3) *Cập nhật front matter*: thêm các dòng lịch sử của tài liệu mới vào Revision History (Version ghi `<Tên tài liệu> x.y`, giữ nguyên ngày/tác giả của nguồn) và thêm dòng `Dossier x.y`; đổi `Version` trên bìa cho khớp; dựng lại mục lục (bookmark + PAGEREF, điền số trang bằng render PDF 2 lượt, kiểm tra số trang ổn định). (4) *Kiểm tra*: mọi đoạn chữ của tài liệu mới còn đủ (bỏ tiền tố số ở đề mục khi so sánh), chương cũ không đổi, **không còn đoạn dài ngoài bảng nào căn trái (đặc biệt đoạn danh sách – đây là lỗi đã xảy ra ở chương 2)**, render PDF xem các trang mới. Không dùng chế độ đối chiếu bằng chỉ số đoạn tuyệt đối vì đoạn trong bảng cũng được đếm – so theo tập hợp/đếm chuỗi.

**Trang ngang / khổ lớn:** mặc định để trang ngang ở **A4 ngang** (`w=16838 h=11906`, `orient=landscape`). Chỉ dùng A3 (`w=23811 h=16838`) khi người dùng yêu cầu rõ; khi đổi khổ phải *tự co bảng và ảnh theo bề rộng mới*: bề rộng chữ = w − 1701 − 1134 (A4 ngang = 14003; A3 ngang = 20976); nhân `gridCol`, `tblW`, `tcW` (cộng theo `gridSpan`) theo tỉ lệ; ảnh co/giãn theo đúng tỉ lệ `cx:cy` để vừa bề rộng và chiều cao trống (A4 ngang ≤ ≈ 5 000 000 EMU cao sau tiêu đề + caption), sửa cả `wp:extent` và `a:ext`; đổi `tab right` của header section đó thành bề rộng mới; chữ bảng ngang A4 10 pt, A3 11 pt. Ảnh là bitmap nên chữ trong sơ đồ không rõ hơn khi phóng – báo người dùng nếu ảnh nguồn bị cắt/mờ.

**Căn đều văn bản:** mọi đoạn văn bản dài ngoài bảng phải `jc=both`, kể cả đoạn **danh sách** (`ListParagraph` hoặc style số của nguồn, đoạn có `numPr`) – đây là chỗ hay sót vì style danh sách không có `jc`. Khi thêm `w:jc` vào `pPr` phải chèn đúng thứ tự schema (trước `textDirection`/`outlineLvl`/`rPr`/`sectPr`). Ngoại lệ hợp lệ, phải nêu lý do khi báo cáo: bìa, tiêu đề, caption, mục lục (căn giữa/trái); chữ trong ô bảng (căn trái vì ô hẹp, căn đều gây giãn chữ xấu); dòng cuối của đoạn luôn căn trái (quy tắc Word); đoạn kết thúc bằng ngắt dòng thủ công.

**Không để trang trống / thừa (quy tắc người dùng đã chốt, áp cho mọi chương):** trang chỉ được bắt đầu mới ở **một chỗ duy nhất: Heading 1 của chương/tài liệu kế tiếp** (ví dụ viết xong `1.14. References` thì sang trang mới cho `2. Project Plan`; chương 2 hết thì sang trang mới cho chương 3). **Bên trong một chương không được có ngắt trang**, nên trang cuối của một chương là trang duy nhất được phép còn trống một phần. Nguồn gốc thường gặp của trang thừa: (a) ngắt trang thủ công `<w:br w:type="page"/>` do tài liệu nguồn đặt trong *đoạn đệm rỗng sau bảng* hoặc giữa các mục – cách xử lý: xóa đúng run chứa `w:br`, **giữ lại đoạn đệm** (line 160 exact) để không đổi chữ/số đoạn; (b) `pageBreakBefore` đặt trực tiếp trên đoạn không phải H1 của chương; (c) chuỗi `keepNext` quá dài (đề mục + caption + bảng), `cantSplit` làm cả khối nhảy trang; (d) dòng cuối của bảng rơi riêng sang trang mới. Quy trình bắt buộc sau mỗi lần ghép/sửa: render PDF, đếm số dòng chữ mỗi trang (`pdftotext -layout`, bỏ dòng trống); trang nào ít dòng bất thường (≈ dưới 1/3 trang) mà **không phải trang cuối chương** thì tìm nguyên nhân (liệt kê mọi `w:br type=page`, `pageBreakBefore`, `keepNext` quanh chỗ đó) và sửa. **Bỏ một ngắt có thể làm lộ ngắt tiếp theo thành trang thừa mới** – phải lặp lại render–kiểm tra cho tới khi không còn trang thừa, rồi tính lại số trang trong mục lục (2 lượt, kiểm tra ổn định). Ngoại lệ hợp lệ duy nhất: ngắt section bắt buộc (đổi trang dọc ↔ ngang) và H1 của chương mới. Khi báo cáo nêu rõ đã bỏ những ngắt nào và vì sao.

**Không in đậm tùy tiện (quy tắc người dùng đã chốt):** đậm chỉ đúng chỗ mẫu EdVision dùng: tiêu đề, tiền tố caption `Table n.`/`Figure n.`, hàng tiêu đề bảng, nhãn cột trái của bảng key–value, nhãn đầu hộp ghi chú, hàng tổng hợp, và **nhãn của mục danh sách dạng `**Nhãn:** mô tả`** – ở danh sách chỉ đậm phần nhãn *đến trước dấu hai chấm*; dấu `:` và phần mô tả là chữ thường. Nếu một mục nào đó của nguồn bị đậm cả đoạn trong khi các mục anh em chỉ đậm nhãn (lỗi nguồn, ví dụ mục `Document Management & AI Integration:` ở 2.1.3 của Project Plan), phải sửa theo đúng mẫu của các mục bên cạnh bằng cách **tách run** tại dấu hai chấm (nhãn đậm, phần còn lại `b`/`bCs` tắt, copy `rPr` từ mục anh em) – chữ không đổi. Sau khi ghép chương, quét bắt buộc: liệt kê mọi đoạn thân/danh sách ngoài bảng có run đậm dài (> ~60 ký tự) hoặc đậm > 50% độ dài đoạn, khác với heading/caption/nhãn, rồi đối chiếu với các mục cùng danh sách trước khi quyết định sửa; không tự đậm thêm bất cứ chữ nào, không bỏ đậm ở chỗ nguồn đậm có chủ đích (từ khóa/nhãn ngắn). Nếu không chắc đậm có chủ đích hay không, hỏi người dùng.

**Đánh số caption nối tiếp toàn dossier (quy tắc người dùng đã chốt, theo file mẫu EdVision):** `Table n.` và `Figure n.` đánh **liên tục xuyên suốt cả dossier**, không reset theo chương/tài liệu: Table 1…N rồi chương sau tiếp N+1…, Figure cũng vậy (mẫu: Table 1…201, Figure 1…93). (1) *Bảng phần đầu tài liệu cũng có caption và chiếm số* như mẫu, đặt phía trên bảng, style Caption, `keepNext`, tiền tố đậm: `Table 1. Project information`, `Table 2. Team members and responsibilities`, `Table 3. Document approvals`, `Table 4. Consolidated revision history`; các caption của chương bắt đầu từ Table 5 (không còn quy tắc "front matter không caption"). (2) *Mọi caption phải cùng dạng trường `SEQ`*: `Table ` + trường `SEQ table` (hoặc `SEQ figure`) có kết quả lưu sẵn là số + `. ` + tên. Tài liệu nguồn thường đã dùng `SEQ` (Word tự đánh số); nếu chương mới chỉ là chữ thường mà chương cũ là `SEQ`, khi người dùng bấm Update Field chương cũ sẽ đánh lại từ 1 và lệch số. Khi nhập chương mới: lấy một caption `SEQ` sẵn có của dossier làm khuôn (deepcopy; đổi số trong run kết quả sau `fldChar separate`, đổi tên ở run cuối, giữ `pPr` của đoạn gốc) rồi thay các caption dạng chữ thường; caption đã là `SEQ` chỉ cần đặt lại số lưu sẵn. Duyệt theo thứ tự tài liệu để cấp số tuần tự. (3) *Tham chiếu chéo trong văn bản* ("see Table 6", "Figure 2") phải đổi theo để vẫn trỏ đúng bảng/hình cũ; liệt kê mọi chỗ như vậy (kể cả trong ô bảng) bằng regex `\b(Tables?|Figures?)\s+\d+` trước khi dồn số, đổi đúng số, rồi báo người dùng đây là chữ số bị đổi do dồn số (và nêu nếu tham chiếu có vẻ vốn đã trỏ sai). (4) Kiểm tra bằng PDF: `pdftotext | grep -E '^\s*(Table|Figure) [0-9]+\.'` phải ra dãy liên tục không trùng, không nhảy số.

**Style Heading 4 (đề mục 2.4.2.1…):** khi nhập style từ file nguồn, `basedOn`/`next` phải trỏ tới **styleId của Normal trong dossier** (file người dùng sửa tay có thể đặt Normal = "1", không phải "Normal"); nếu để `basedOn="Normal"` mà id không tồn tại thì đề mục rơi về font sans-serif mặc định, nghiêng, to hơn Heading 3. Định nghĩa chuẩn cho dossier: Times New Roman 12 pt, **đậm, không nghiêng**, màu đen, `keepNext` + `keepLines`, before 160 / after 80, line 260, `outlineLvl 3`. Mọi style copy từ nguồn đều phải ánh xạ lại `basedOn`/`next` theo *tên* style.

**Mục References của từng chương (quy tắc người dùng đã chốt, áp dụng từ tài liệu thứ 3 trở đi; chương 1–2 giữ như cũ):** danh sách tài liệu tham khảo dạng IEEE: (1) đánh số tự động `[1]`, `[2]`… (abstractNum `decimal`, `lvlText="[%1]"`, `ind left=567 hanging=567`, 1 cấp, numId mới), thay cho bullet/gạch đầu dòng của nguồn; style ListParagraph, after 40; (2) mỗi URL là **liên kết ngoại thật** (`w:hyperlink r:id` + quan hệ `External` qua `part.relate_to(url, RT.HYPERLINK, is_external=True)`), chữ xanh `0563C1` gạch chân (`rStyle` Hyperlink + color + u single); chỉ bọc đúng chuỗi URL (dấu `<` `>` bao quanh và chữ xung quanh giữ chữ thường, tách run, chữ không đổi); (3) **tên tài liệu/bài viết in nghiêng** nếu tài liệu có tiêu đề rõ (mẫu: `Tác giả. (Năm). *Tiêu đề*. Nguồn. Retrieved from URL`); mục chỉ có URL trần thì chỉ đánh số + liên kết; (4) căn **trái** (không căn đều) vì URL rất dài, căn đều sẽ giãn chữ xấu – đây là ngoại lệ căn đều, phải nêu lý do khi báo cáo; (5) **Nội dung mỗi mục viết theo chuẩn APA (người dùng chốt, từ tài liệu thứ 3 trở đi; thay cho quy tắc cũ 'không đổi kiểu trích dẫn'):** `Tác giả. (Năm, Tháng Ngày). *Tiêu đề viết hoa chữ đầu câu*. Tên trang/nguồn. Retrieved from URL` – URL trần, KHÔNG dấu `< >`, KHÔNG `[online]`/`Available at:`; tiêu đề in nghiêng; số thứ tự `[n]` giữ như (1). Thiếu tác giả → đưa tiêu đề lên vị trí tác giả (`*Tiêu đề* (n.d.). Nguồn. Retrieved from URL`); thiếu năm → `(n.d.)`. Mục chỉ có URL trần thì mở trang bằng WebFetch lấy tiêu đề, tên trang/nhà xuất bản và tác giả/ngày nếu trang nêu rõ; không bịa gì không có trên trang; tên tác giả/tiêu đề do nhóm đã ghi thì giữ nguyên. Sắp theo thứ tự chữ cái của phần đầu mục (tác giả hoặc tiêu đề). Báo rõ cho người dùng các mục phải điền `(n.d.)` hoặc thiếu tác giả để họ bổ sung. Chương 1–2 (bảng References gốc) giữ như cũ. Kiểm tra: danh sách mới chỉ khác ở các chữ APA thêm/bỏ, các URL giữ nguyên, số trang/mục lục không đổi. (6) Nếu References của nguồn là một BẢNG (No | Source | Note): chuyển thành danh sách `[n]` theo (1)–(5), bỏ nhãn cột/số thứ tự cũ (thay bằng số tự động); tạo `w:num` mới với `lvlOverride/startOverride=1` trên abstractNum `[%1]` có sẵn để đánh số lại từ [1]. (6) Nếu References của nguồn là một BẢNG (No | Source | Note): chuyển thành danh sách `[n]` – mỗi dòng `Note` (in nghiêng, là tiêu đề) + dấu cách/chấm + URL (hyperlink thật); bỏ nhãn cột/số thứ tự của bảng (thay bằng số tự động), chỉ thêm dấu chấm ngăn cách; báo rõ cho người dùng. Danh sách tạo `w:num` mới với `lvlOverride/startOverride=1` trên abstractNum `[%1]` có sẵn để đánh số lại từ [1].

**Bảng story/bảng có hàng đầu là câu dài (tblHeader nhưng không phải tiêu đề cột):** nếu nguồn không đậm hàng đó thì sau khi chạy script phải bỏ đậm lại (không để cả câu in đậm). **Bullet gõ tay `• ` trong ô bảng:** giữ chữ, thêm thụt treo (left=hanging≈125 twips ở cỡ 10 pt) để dòng xuống thẳng hàng chữ. **Bảng không có caption ở nguồn:** không tự thêm chữ; chỉ báo và đề nghị thêm. **Revision History tràn trang:** ưu tiên (1) nhãn chương ngắn (`Stories`, `Plan`, `Backlog`) để không xuống dòng, (2) nới cột Comments / thu cột Date, (3) giảm tcMar trên/dưới của riêng bảng này (20 twips), (4) TOC1/TOC2 after 70; sau đó kiểm tra trang 3 (Revision) và mục lục không có trang thừa.

**Khi người dùng gửi lại file đã sửa tay:** làm việc trên chính file người dùng gửi (style id có thể đã đổi, ví dụ heading `2/3/28/29`, danh sách `75`), chỉ sửa đúng những gì được yêu cầu, không chạy lại toàn bộ pipeline, không đụng phần họ đã chỉnh; kiểm tra lại bằng PDF.

**Báo cáo cuối cho người dùng, nêu rõ các quyết định tự đặt:** dòng Version/Date trên bìa, dòng Dossier 1.0, cột Contact thêm vào Team members, đề mục H3 có số gõ tay không khớp `1.x`, bullet gõ tay được thụt, mục lục cần Update Field, bảng front matter không caption; **các ngắt trang thủ công của nguồn đã bỏ** (vị trí, lý do), **chỗ in đậm đã chỉnh về mẫu**, và số trang tổng sau khi bỏ trang thừa.

## Mã nguồn `apply_dossier_format.py` (python-docx ≥ 1.1 + lxml)

```python
#!/usr/bin/env python3
"""Áp định dạng "Project Documentation Dossier" (mẫu EdVision C1SE.14) lên một file .docx đích.

Chỉ thay đổi thuộc tính định dạng XML; toàn bộ chữ (w:t) của phần thân giữ nguyên thứ tự và nội dung.
Script tự kiểm tra dấu vân tay văn bản trước/sau và từ chối lưu nếu có bất kỳ khác biệt nào.

Cách dùng:
  python3 apply_dossier_format.py INPUT.docx OUTPUT.docx \
      [--header-left "EdVision – Capstone Project 1"] [--header-right "C1SE.14 · Project Documentation Dossier"] \
      [--cover-until "Da Nang"] [--no-cover] [--detect-headings] [--fit-box] [--keep-landscape] [--toc-levels 1-2] [--keep-colors]
"""
import argparse, copy, random, re, sys
from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import qn, nsdecls

# ---------------------------------------------------------------- 0. THÔNG SỐ MẪU
NAVY, GRID, ZEBRA, KEYCOL = "1F4E79", "A6B4C4", "F5F8FC", "DCE6F1"
KEEP_COLORS = False   # --keep-colors: giữ nguyên màu chữ/nền ô/viền của file đích (không áp bảng màu navy của mẫu)
NOTE_BG, NOTE_BAR, CODE_BG, MUTED, HDR_RULE = "FFF8E1", "C9A227", "F2F4F7", "595959", "8EA9C8"
PAGE_W, PAGE_H = 11906, 16838                       # A4 dọc (twips)
MAR = dict(top=1134, right=1134, bottom=1134, left=1701, gutter=0)
HF_COVER, HF_BODY = 708, 567
CONTENT_W = PAGE_W - MAR["left"] - MAR["right"]     # 9071 twips = 16.0 cm
EMU_PER_TWIP = 635
MAX_IMG_W = CONTENT_W * EMU_PER_TWIP                # 16.0 cm
MAX_IMG_H = 6840000                                 # 19.0 cm (ảnh cao nhất trong mẫu)
BOX_W, BOX_H = 4856400, 3420000                     # 13.49 × 9.5 cm (khung ảnh phổ biến của mẫu)
MONO = ("consolas", "courier new", "courier", "menlo", "monaco", "lucida console", "source code pro", "monospace")
CAPTION_RE = re.compile(r"^\s*((?:Table|Figure|Bảng|Hình|Biểu đồ|Sơ đồ|Fig\.)\s+\d+(?:[.\-]\d+)*\s*[.:]\s?)", re.I)
HEAD_RE = [(re.compile(r"^\s*(\d+\.\d+\.\d+\.?)\s+\S"), "Heading3"),
           (re.compile(r"^\s*(\d+\.\d+\.?)\s+\S"), "Heading2"),
           (re.compile(r"^\s*((?:\d+\.)|(?:Appendix [A-Z]\.)|(?:Phụ lục [A-Z0-9]+\.?))\s+\S"), "Heading1")]
NUM_CELL_RE = re.compile(r"^[\d\s.,:/%()+\-–—hHkK$€₫✓✗xX]{1,14}$")
CENTER_HEADERS = {"no.", "no", "#", "stt", "tt", "priority", "student id", "mssv"}
LABEL_RE = re.compile(r"^\s*([^:\n]{1,30}:\s?)")

STYLES_XML = {
 "Normal": '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style>',
 "Heading1": '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:pBdr><w:bottom w:val="single" w:sz="8" w:space="4" w:color="1F4E79"/></w:pBdr><w:spacing w:after="240" w:line="260" w:lineRule="auto"/><w:outlineLvl w:val="0"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="1F4E79"/><w:sz w:val="32"/><w:szCs w:val="32"/></w:rPr></w:style>',
 "Heading2": '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:unhideWhenUsed/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="280" w:line="260" w:lineRule="auto"/><w:outlineLvl w:val="1"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="1F4E79"/><w:sz w:val="28"/><w:szCs w:val="28"/></w:rPr></w:style>',
 "Heading3": '<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:unhideWhenUsed/><w:qFormat/><w:pPr><w:keepNext/><w:keepLines/><w:spacing w:before="200" w:after="100" w:line="260" w:lineRule="auto"/><w:outlineLvl w:val="2"/></w:pPr><w:rPr><w:b/><w:bCs/><w:color w:val="262626"/><w:sz w:val="25"/><w:szCs w:val="25"/></w:rPr></w:style>',
 "Heading4": '<w:style w:type="paragraph" w:styleId="Heading4"><w:name w:val="heading 4"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:semiHidden/><w:unhideWhenUsed/><w:qFormat/><w:pPr><w:outlineLvl w:val="3"/></w:pPr><w:rPr><w:i/><w:iCs/><w:color w:val="2E74B5"/></w:rPr></w:style>',
 "Heading5": '<w:style w:type="paragraph" w:styleId="Heading5"><w:name w:val="heading 5"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:semiHidden/><w:unhideWhenUsed/><w:qFormat/><w:pPr><w:outlineLvl w:val="4"/></w:pPr><w:rPr><w:color w:val="2E74B5"/></w:rPr></w:style>',
 "Heading6": '<w:style w:type="paragraph" w:styleId="Heading6"><w:name w:val="heading 6"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="9"/><w:semiHidden/><w:unhideWhenUsed/><w:qFormat/><w:pPr><w:outlineLvl w:val="5"/></w:pPr><w:rPr><w:color w:val="1F4D78"/></w:rPr></w:style>',
 "Title": '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:uiPriority w:val="10"/><w:qFormat/><w:rPr><w:sz w:val="56"/><w:szCs w:val="56"/></w:rPr></w:style>',
 "Strong1": '<w:style w:type="paragraph" w:customStyle="1" w:styleId="Strong1"><w:name w:val="Strong1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:rPr><w:b/><w:bCs/></w:rPr></w:style>',
 "ListParagraph": '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:basedOn w:val="Normal"/><w:qFormat/></w:style>',
 "Hyperlink": '<w:style w:type="character" w:styleId="Hyperlink"><w:name w:val="Hyperlink"/><w:uiPriority w:val="99"/><w:unhideWhenUsed/><w:rPr><w:color w:val="0563C1"/><w:u w:val="single"/></w:rPr></w:style>',
 "FootnoteText": '<w:style w:type="paragraph" w:styleId="FootnoteText"><w:name w:val="footnote text"/><w:basedOn w:val="Normal"/><w:uiPriority w:val="99"/><w:semiHidden/><w:unhideWhenUsed/><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr><w:rPr><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:style>',
 "EndnoteText": '<w:style w:type="paragraph" w:styleId="EndnoteText"><w:name w:val="endnote text"/><w:basedOn w:val="Normal"/><w:uiPriority w:val="99"/><w:semiHidden/><w:unhideWhenUsed/><w:pPr><w:spacing w:after="0" w:line="240" w:lineRule="auto"/></w:pPr><w:rPr><w:sz w:val="20"/><w:szCs w:val="20"/></w:rPr></w:style>',
 "FootnoteReference": '<w:style w:type="character" w:styleId="FootnoteReference"><w:name w:val="footnote reference"/><w:uiPriority w:val="99"/><w:semiHidden/><w:unhideWhenUsed/><w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style>',
 "EndnoteReference": '<w:style w:type="character" w:styleId="EndnoteReference"><w:name w:val="endnote reference"/><w:uiPriority w:val="99"/><w:semiHidden/><w:unhideWhenUsed/><w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style>',
 "Caption": '<w:style w:type="paragraph" w:styleId="Caption"><w:name w:val="caption"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/><w:pPr><w:spacing w:before="60" w:after="160"/><w:jc w:val="center"/></w:pPr><w:rPr><w:i/><w:iCs/><w:color w:val="404040"/><w:sz w:val="21"/><w:szCs w:val="21"/></w:rPr></w:style>',
 "TOC1": '<w:style w:type="paragraph" w:styleId="TOC1"><w:name w:val="toc 1"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:autoRedefine/><w:uiPriority w:val="39"/><w:unhideWhenUsed/><w:pPr><w:spacing w:after="100"/></w:pPr></w:style>',
 "TOC2": '<w:style w:type="paragraph" w:styleId="TOC2"><w:name w:val="toc 2"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:autoRedefine/><w:uiPriority w:val="39"/><w:unhideWhenUsed/><w:pPr><w:spacing w:after="100"/><w:ind w:left="240"/></w:pPr></w:style>',
}
DOC_DEFAULTS_XML = ('<w:docDefaults %s><w:rPrDefault><w:rPr><w:rFonts w:ascii="Times New Roman" w:eastAsia="Times New Roman" '
    'w:hAnsi="Times New Roman" w:cs="Times New Roman"/><w:sz w:val="24"/><w:szCs w:val="24"/>'
    '<w:lang w:val="en-US" w:eastAsia="en-US" w:bidi="ar-SA"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr>'
    '<w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>') % nsdecls("w")

# Thứ tự phần tử con theo schema OOXML (sai thứ tự -> Word báo lỗi file)
ORDER = {
 "pPr": "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange",
 "rPr": "rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid vanish webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang eastAsianLayout specVanish oMath",
 "tblPr": "tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing tblInd tblBorders shd tblLayout tblCellMar tblLook tblCaption tblDescription",
 "tcPr": "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark",
 "sectPr": "headerReference footerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter docGrid printerSettings",
}
ORDER = {k: v.split() for k, v in ORDER.items()}


def local(el):
    return el.tag.split("}")[1]


def ensure(parent, tag):
    """Tìm hoặc tạo phần tử con w:tag đúng vị trí theo schema."""
    el = parent.find(qn("w:" + tag))
    if el is not None:
        return el
    el = parent.makeelement(qn("w:" + tag), {})
    order = ORDER.get(local(parent))
    if order is None:                     # phần tử không có ràng buộc thứ tự (tabs, pBdr, tcMar...)
        parent.append(el)
        return el
    idx = order.index(tag)
    for i, ch in enumerate(parent):
        try:
            if order.index(local(ch)) > idx:
                parent.insert(i, el)
                return el
        except ValueError:
            continue
    parent.append(el)
    return el


def drop(parent, *tags):
    for t in tags:
        for el in parent.findall(qn("w:" + t)):
            parent.remove(el)


def setattrs(el, **kw):
    for k, v in kw.items():
        if v is None:
            el.attrib.pop(qn("w:" + k), None)
        else:
            el.set(qn("w:" + k), str(v))
    return el


def get_pPr(p):
    pPr = p.find(qn("w:pPr"))
    if pPr is None:
        pPr = p.makeelement(qn("w:pPr"), {})
        p.insert(0, pPr)
    return pPr


def get_rPr(r):
    rPr = r.find(qn("w:rPr"))
    if rPr is None:
        rPr = r.makeelement(qn("w:rPr"), {})
        r.insert(0, rPr)
    return rPr


def ptext(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def has_drawing(el):
    return any(True for _ in el.iter(qn("w:drawing"))) or any(True for _ in el.iter(qn("w:pict")))


def in_cell(el):
    return any(a.tag in (qn("w:tc"), qn("w:txbxContent")) for a in el.iterancestors())


def runs_of(p):
    return [r for r in p.iter(qn("w:r"))]


def is_mono_run(r):
    f = r.find(qn("w:rPr") + "/" + qn("w:rFonts"))
    if f is None:
        return False
    name = (f.get(qn("w:ascii")) or f.get(qn("w:hAnsi")) or "").lower()
    return any(m in name for m in MONO)


def spacing(pPr, before=None, after=None, line=None, rule=None):
    sp = ensure(pPr, "spacing")
    for a in ("before", "after", "line", "lineRule", "beforeAutospacing", "afterAutospacing", "beforeLines", "afterLines"):
        sp.attrib.pop(qn("w:" + a), None)
    setattrs(sp, before=before, after=after, line=line, lineRule=rule)
    if not sp.attrib:
        pPr.remove(sp)


def jc(pPr, val):
    drop(pPr, "jc")
    if val:
        setattrs(ensure(pPr, "jc"), val=val)


def flag(pPr, tag, on=True):
    drop(pPr, tag)
    if on:
        ensure(pPr, tag)


def clean_pPr(pPr, keep=("pStyle", "numPr", "sectPr", "rPr", "pageBreakBefore", "tabs", "pPrChange", "bidi")):
    for ch in list(pPr):
        if local(ch) not in keep:
            pPr.remove(ch)


TYPO = ("rFonts", "sz", "szCs", "color", "kern", "w", "spacing", "caps", "smallCaps", "shd", "effect", "bdr")


def clean_rPr(rPr, extra=()):
    tags = tuple(t for t in TYPO if not (KEEP_COLORS and t in ("color", "shd")))
    drop(rPr, *tags, *extra)


def set_run(r, sz=None, bold=None, italic=None, color=None, font=None, clean=True, extra=()):
    rPr = get_rPr(r)
    if clean and not is_mono_run(r):
        clean_rPr(rPr, extra)
    elif clean:
        clean_rPr(rPr, tuple(x for x in extra))
        font = font or "Consolas"
    if font:
        setattrs(ensure(rPr, "rFonts"), ascii=font, eastAsia=font, hAnsi=font, cs=font)
    if bold is not None:
        drop(rPr, "b", "bCs")
        if bold:
            ensure(rPr, "b"); ensure(rPr, "bCs")
    if italic is not None:
        drop(rPr, "i", "iCs")
        if italic:
            ensure(rPr, "i"); ensure(rPr, "iCs")
    if color and not KEEP_COLORS:
        setattrs(ensure(rPr, "color"), val=color)
    if sz:
        setattrs(ensure(rPr, "sz"), val=sz); setattrs(ensure(rPr, "szCs"), val=sz)
    if len(rPr) == 0 and not rPr.attrib:
        r.remove(rPr)


def split_prefix_bold(p, nchars):
    """In đậm đúng nchars ký tự đầu của đoạn; tách run nếu cần (không đổi chữ)."""
    remaining = nchars
    for r in list(p.iter(qn("w:r"))):
        if remaining <= 0:
            break
        ts = r.findall(qn("w:t"))
        if not ts:
            if r.find(qn("w:fldChar")) is not None or r.find(qn("w:instrText")) is not None:
                set_run(r, bold=True, clean=False)
            continue
        text = "".join(t.text or "" for t in ts)
        if len(text) <= remaining or len(ts) != 1 or len(r) > 2:
            set_run(r, bold=True, clean=False)
            remaining -= len(text)
            continue
        head, tail = text[:remaining], text[remaining:]
        r2 = copy.deepcopy(r)
        ts[0].text = head
        ts[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        t2 = r2.find(qn("w:t"))
        t2.text = tail
        t2.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        r.addnext(r2)
        set_run(r, bold=True, clean=False)
        remaining = 0


# ---------------------------------------------------------------- 1. STYLES / THEME / SETTINGS
def apply_styles(doc):
    st = doc.styles.element
    old = st.find(qn("w:docDefaults"))
    new = parse_xml(DOC_DEFAULTS_XML)
    if old is not None:
        old.addprevious(new); st.remove(old)
    else:
        st.insert(0, new)
    alias = {}
    for sid, xml in STYLES_XML.items():
        new = parse_xml(xml.replace("<w:style ", "<w:style %s " % nsdecls("w"), 1))
        name = new.find(qn("w:name")).get(qn("w:val")).lower()
        stype = new.get(qn("w:type"))
        old = None
        for s in st.findall(qn("w:style")):
            n = s.find(qn("w:name"))
            if s.get(qn("w:styleId")) == sid:
                old = s
            elif n is not None and n.get(qn("w:val")).lower() == name and s.get(qn("w:type")) == stype:
                alias[s.get(qn("w:styleId"))] = sid
                n.set(qn("w:val"), n.get(qn("w:val")) + " (old)")
        if old is not None:
            num = old.find(qn("w:pPr") + "/" + qn("w:numPr"))   # giữ đánh số tự động sẵn có của heading
            if num is not None:
                spPr = ensure_ppr_in_style(new)
                spPr.replace(ensure(spPr, "numPr"), copy.deepcopy(num))
            old.addprevious(new); st.remove(old)
        else:
            st.append(new)
    return alias


def ensure_ppr_in_style(style):
    pPr = style.find(qn("w:pPr"))
    if pPr is None:
        pPr = style.makeelement(qn("w:pPr"), {})
        rPr = style.find(qn("w:rPr"))
        (rPr.addprevious(pPr) if rPr is not None else style.append(pPr))
    return pPr


def apply_theme(doc):
    A = "http://schemas.openxmlformats.org/drawingml/2006/main"
    colors = dict(dk2="44546A", lt2="E7E6E6", accent1="4472C4", accent2="ED7D31", accent3="A5A5A5",
                  accent4="FFC000", accent5="5B9BD5", accent6="70AD47", hlink="0563C1", folHlink="954F72")
    for part in doc.part.package.iter_parts():
        if not str(part.partname).startswith("/word/theme/"):
            continue
        root = parse_xml(part.blob)
        for k, v in colors.items():
            el = root.find(".//{%s}clrScheme/{%s}%s" % (A, A, k))
            if el is not None:
                for ch in list(el):
                    el.remove(ch)
                el.append(el.makeelement("{%s}srgbClr" % A, {"val": v}))
        for tag, face in (("majorFont", "Calibri Light"), ("minorFont", "Calibri")):
            lat = root.find(".//{%s}%s/{%s}latin" % (A, tag, A))
            if lat is not None:
                lat.set("typeface", face)
        from lxml import etree
        blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        if hasattr(part, "_element"):
            part._element = parse_xml(blob)
        else:
            part._blob = blob


def apply_settings(doc):
    s = doc.settings.element
    for t in ("evenAndOddHeaders", "mirrorMargins", "gutterAtTop"):
        for el in s.findall(qn("w:" + t)):
            s.remove(el)
    dts = s.find(qn("w:defaultTabStop"))
    if dts is not None:
        dts.set(qn("w:val"), "720")


# ---------------------------------------------------------------- 2. NUMBERING
def setup_numbering(doc):
    numbering = doc.part.numbering_part.element
    absids = [int(a.get(qn("w:abstractNumId"))) for a in numbering.findall(qn("w:abstractNum"))]
    numids = [int(n.get(qn("w:numId"))) for n in numbering.findall(qn("w:num"))]
    na, nn = max(absids + [-1]) + 1, max(numids + [0]) + 1
    ext_chars = ["\u2013", "\u25AA", "\u2022", "\u2013", "\u25AA", "\u2022", "\u2013", "\u25AA"]  # cấp 1–8: suy rộng ngoài mẫu

    def abstract(aid, left0, hang0):
        lv = []
        for i in range(9):
            ch = "\u2022" if i == 0 else ext_chars[i - 1]
            left = left0 + i * 360
            lv.append('<w:lvl w:ilvl="%d"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="%s"/>'
                      '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="%d" w:hanging="%d"/></w:pPr></w:lvl>' % (i, ch, left, hang0))
        return parse_xml('<w:abstractNum %s w:abstractNumId="%d"><w:nsid w:val="%08X"/><w:multiLevelType w:val="hybridMultilevel"/>%s</w:abstractNum>'
                         % (nsdecls("w"), aid, random.getrandbits(32), "".join(lv)))

    first_num = numbering.find(qn("w:num"))
    ids = {}
    for key, (l, h) in {"body": (567, 283), "cell": (227, 170)}.items():
        a = abstract(na, l, h)
        (first_num.addprevious(a) if first_num is not None else numbering.append(a))
        n = parse_xml('<w:num %s w:numId="%d"><w:abstractNumId w:val="%d"/></w:num>' % (nsdecls("w"), nn, na))
        numbering.append(n)
        ids[key] = nn
        na += 1; nn += 1
    return ids


def numfmt_of(doc, numId, ilvl):
    numbering = doc.part.numbering_part.element
    num = numbering.find("%s[@%s='%s']" % (qn("w:num"), qn("w:numId"), numId))
    if num is None:
        return None
    for ov in num.findall(qn("w:lvlOverride")):
        if ov.get(qn("w:ilvl")) == str(ilvl) and ov.find(qn("w:lvl")) is not None:
            f = ov.find(qn("w:lvl") + "/" + qn("w:numFmt"))
            return f.get(qn("w:val")) if f is not None else None
    aid = num.find(qn("w:abstractNumId")).get(qn("w:val"))
    ab = numbering.find("%s[@%s='%s']" % (qn("w:abstractNum"), qn("w:abstractNumId"), aid))
    if ab is None:
        return None
    lvl = ab.find("%s[@%s='%s']" % (qn("w:lvl"), qn("w:ilvl"), ilvl))
    if lvl is None:
        return None
    f = lvl.find(qn("w:numFmt"))
    return f.get(qn("w:val")) if f is not None else None


def effective_numpr(doc, p, styles_by_id):
    pPr = p.find(qn("w:pPr"))
    if pPr is not None and pPr.find(qn("w:numPr")) is not None:
        np_ = pPr.find(qn("w:numPr"))
        nid = np_.find(qn("w:numId")); il = np_.find(qn("w:ilvl"))
        if nid is not None:
            return nid.get(qn("w:val")), (il.get(qn("w:val")) if il is not None else "0")
    sid = pPr.find(qn("w:pStyle")).get(qn("w:val")) if pPr is not None and pPr.find(qn("w:pStyle")) is not None else None
    seen = set()
    while sid and sid not in seen:
        seen.add(sid)
        s = styles_by_id.get(sid)
        if s is None:
            break
        np_ = s.find(qn("w:pPr") + "/" + qn("w:numPr"))
        if np_ is not None and np_.find(qn("w:numId")) is not None:
            il = np_.find(qn("w:ilvl"))
            return np_.find(qn("w:numId")).get(qn("w:val")), (il.get(qn("w:val")) if il is not None else "0")
        b = s.find(qn("w:basedOn"))
        sid = b.get(qn("w:val")) if b is not None else None
    return None


# ---------------------------------------------------------------- 3. SECTIONS, HEADER, FOOTER
def format_sectpr(sp, cover, keep_landscape):
    pgSz = ensure(sp, "pgSz")
    landscape = pgSz.get(qn("w:orient")) == "landscape"
    if landscape and keep_landscape:
        setattrs(pgSz, w=PAGE_H, h=PAGE_W, orient="landscape")
    else:
        setattrs(pgSz, w=PAGE_W, h=PAGE_H, orient=None)
    hf = HF_COVER if cover else HF_BODY
    setattrs(ensure(sp, "pgMar"), header=hf, footer=hf, **MAR)
    drop(sp, "type", "pgBorders", "pgNumType", "titlePg", "lnNumType", "vAlign", "rtlGutter")
    cols = ensure(sp, "cols")
    for a in list(cols.attrib):
        del cols.attrib[a]
    for ch in list(cols):
        cols.remove(ch)
    setattrs(cols, space=720)
    setattrs(ensure(sp, "docGrid"), linePitch=360, type=None, charSpace=None)
    if cover:
        drop(sp, "headerReference", "footerReference")


HDR_RUN = '<w:r><w:rPr><w:i/><w:iCs/><w:color w:val="595959"/><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr>%s</w:r>'
FTR_RPR = '<w:rPr><w:color w:val="595959"/><w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr>'


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def header_xml(left, right):
    return ('<w:p %s><w:pPr><w:pBdr><w:bottom w:val="single" w:sz="4" w:space="2" w:color="%s"/></w:pBdr>'
            '<w:tabs><w:tab w:val="right" w:pos="%d"/></w:tabs></w:pPr>%s%s</w:p>'
            % (nsdecls("w"), HDR_RULE, CONTENT_W,
               HDR_RUN % ('<w:t xml:space="preserve">%s</w:t>' % esc(left)),
               HDR_RUN % ('<w:tab/><w:t xml:space="preserve">%s</w:t>' % esc(right))))


def footer_xml():
    def fld(code):
        return ''.join('<w:r>%s%s</w:r>' % (FTR_RPR, x) for x in (
            '<w:fldChar w:fldCharType="begin"/>', '<w:instrText xml:space="preserve">%s</w:instrText>' % code,
            '<w:fldChar w:fldCharType="separate"/>', '<w:t>1</w:t>', '<w:fldChar w:fldCharType="end"/>'))
    t = lambda s: '<w:r>%s<w:t xml:space="preserve">%s</w:t></w:r>' % (FTR_RPR, s)
    return '<w:p %s><w:pPr><w:jc w:val="right"/></w:pPr>%s%s%s%s</w:p>' % (nsdecls("w"), t("Page "), fld("PAGE"), t(" of "), fld("NUMPAGES"))


def restyle_hf_paragraphs(el, header):
    ps = [p for p in el.findall(qn("w:p"))]
    for i, p in enumerate(ps):
        pPr = get_pPr(p)
        if header:
            drop(pPr, "pBdr", "tabs")
            if i == len(ps) - 1:
                setattrs(ensure(ensure(pPr, "pBdr"), "bottom"), val="single", sz=4, space=2, color=HDR_RULE)
            setattrs(ensure(ensure(pPr, "tabs"), "tab"), val="right", pos=CONTENT_W)
        else:
            jc(pPr, "right")
        for r in runs_of(p):
            set_run(r, sz=18, color=MUTED, italic=True if header else None)


def apply_header_footer(doc, cover_idx, args, report):
    secs = doc.sections
    body_secs = [s for i, s in enumerate(secs) if i not in cover_idx]
    for k, sec in enumerate(body_secs):
        for kind in ("header", "footer"):
            hf = getattr(sec, kind)
            own = not hf.is_linked_to_previous
            if k > 0 and own and not ptext(hf._element).strip() and not has_drawing(hf._element):
                hf.is_linked_to_previous = True          # dùng chung header/footer với section trước như mẫu
                continue
            if k > 0 and not own:
                continue
            if hf.is_linked_to_previous:
                hf.is_linked_to_previous = False         # section nội dung đầu tiên sau bìa phải có header riêng
            el = hf._element
            text = ptext(el).strip()
            if kind == "header":
                if args.header_left or args.header_right or not text:
                    for ch in list(el):
                        el.remove(ch)
                    left = args.header_left or "[TÊN DỰ ÁN] \u2013 Capstone Project 1"
                    right = args.header_right or "[MÃ NHÓM] \u00b7 Project Documentation Dossier"
                    el.append(parse_xml(header_xml(left, right)))
                    if not (args.header_left or args.header_right):
                        report.append("Header: chèn placeholder [TÊN DỰ ÁN]/[MÃ NHÓM] – cần thay bằng --header-left/--header-right.")
                else:
                    restyle_hf_paragraphs(el, True)
                    report.append("Header: giữ chữ sẵn có, chỉ đổi định dạng.")
            else:
                only_fields = re.fullmatch(r"[\s\d/|\-–ofPageTrang]*", text or "") is not None
                if not text or only_fields or args.force_footer:
                    for ch in list(el):
                        el.remove(ch)
                    el.append(parse_xml(footer_xml()))
                else:
                    restyle_hf_paragraphs(el, False)
                    report.append("Footer: có chữ riêng nên giữ chữ, chỉ đổi định dạng (dùng --force-footer để thay bằng 'Page X of Y').")


# ---------------------------------------------------------------- 4. TABLES
def scale_grid(tbl):
    grid = tbl.find(qn("w:tblGrid"))
    cols = grid.findall(qn("w:gridCol")) if grid is not None else []
    ws = [int(c.get(qn("w:w")) or 0) for c in cols]
    if not cols:
        return []
    if sum(ws) <= 0:
        ws = [1] * len(cols)
    tot = sum(ws)
    new = [round(w * CONTENT_W / tot) for w in ws]
    new[-1] += CONTENT_W - sum(new)
    for c, w in zip(cols, new):
        c.set(qn("w:w"), str(w))
    for tr in tbl.findall(qn("w:tr")):
        gi = 0
        gb = tr.find(qn("w:trPr") + "/" + qn("w:gridBefore"))
        if gb is not None:
            gi += int(gb.get(qn("w:val")))
        for tc in tr.findall(qn("w:tc")):
            tcPr = tc.find(qn("w:tcPr"))
            if tcPr is None:
                tcPr = tc.makeelement(qn("w:tcPr"), {}); tc.insert(0, tcPr)
            span_el = tcPr.find(qn("w:gridSpan"))
            span = int(span_el.get(qn("w:val"))) if span_el is not None else 1
            setattrs(ensure(tcPr, "tcW"), w=sum(new[gi:gi + span]), type="dxa")
            gi += span
    return new


def tbl_pr(tbl, note=False):
    tblPr = tbl.find(qn("w:tblPr"))
    if tblPr is None:
        tblPr = tbl.makeelement(qn("w:tblPr"), {}); tbl.insert(0, tblPr)
    keep = ("tblCaption", "tblDescription", "bidiVisual")
    for ch in list(tblPr):
        if local(ch) not in keep:
            tblPr.remove(ch)
    setattrs(ensure(tblPr, "tblW"), w=CONTENT_W, type="dxa")
    b = ensure(tblPr, "tblBorders")
    if note:
        b.append(setattrs(b.makeelement(qn("w:left"), {}), val="single", sz=18, space=0, color=NOTE_BAR))
    else:
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            b.append(setattrs(b.makeelement(qn("w:" + side), {}), val="single", sz=4, space=0, color=GRID))
    m = ensure(tblPr, "tblCellMar")
    m.append(setattrs(m.makeelement(qn("w:left"), {}), w=10, type="dxa"))
    m.append(setattrs(m.makeelement(qn("w:right"), {}), w=10, type="dxa"))
    setattrs(ensure(tblPr, "tblLook"), val="04A0", firstRow=1, lastRow=0, firstColumn=1, lastColumn=0, noHBand=0, noVBand=1)


def cell_pr(tc, fill=None, mar=(50, 90, 50, 90), vcenter=False):
    tcPr = tc.find(qn("w:tcPr"))
    for ch in list(tcPr):
        if local(ch) == "shd" and KEEP_COLORS:
            continue
        if local(ch) not in ("tcW", "gridSpan", "hMerge", "vMerge", "textDirection", "noWrap"):
            tcPr.remove(ch)
    if fill and not KEEP_COLORS:
        setattrs(ensure(tcPr, "shd"), val="clear", color="auto", fill=fill)
    m = ensure(tcPr, "tcMar")
    for side, w in zip(("top", "left", "bottom", "right"), mar):
        m.append(setattrs(m.makeelement(qn("w:" + side), {}), w=w, type="dxa"))
    if vcenter:
        setattrs(ensure(tcPr, "vAlign"), val="center")


def is_bold_row(tr):
    rs = [r for r in tr.iter(qn("w:r")) if ptext(r).strip()]
    return bool(rs) and all(r.find(qn("w:rPr") + "/" + qn("w:b")) is not None and
                            r.find(qn("w:rPr") + "/" + qn("w:b")).get(qn("w:val")) not in ("0", "false") for r in rs)


def format_cell_paragraphs(doc, tc, sz, bold=None, color=None, align=None, numids=None, styles_by_id=None, keep_next=False):
    for p in tc.findall(qn("w:p")):
        pPr = get_pPr(p)
        np_ = effective_numpr(doc, p, styles_by_id)
        clean_pPr(pPr, keep=("numPr", "rPr", "sectPr", "pPrChange", "bidi"))
        if np_ and np_[0] != "0":
            fmt = numfmt_of(doc, *np_)
            drop(pPr, "numPr")
            npel = ensure(pPr, "numPr")
            il = npel.makeelement(qn("w:ilvl"), {qn("w:val"): np_[1]})
            ni = npel.makeelement(qn("w:numId"), {qn("w:val"): str(numids["cell"]) if fmt == "bullet" else np_[0]})
            npel.append(il); npel.append(ni)
            setattrs(ensure(pPr, "pStyle"), val="ListParagraph")
        if keep_next:
            ensure(pPr, "keepNext")
        spacing(pPr, before=20, after=20, line=250, rule="auto")
        if align == "center":
            jc(pPr, "center")
        for r in runs_of(p):
            if is_mono_run(r):
                set_run(r, sz=17, font="Consolas", bold=bold, color=color)
            else:
                set_run(r, sz=sz, bold=bold, color=color)
        pr = pPr.find(qn("w:rPr"))
        if pr is not None:
            clean_rPr(pr)
        if len(pPr) == 0:
            p.remove(pPr)


def column_align(rows, hdr_rows, ncols):
    out = []
    for ci in range(ncols):
        htxt = " ".join(ptext(r.findall(qn("w:tc"))[ci]).strip().lower() for r in hdr_rows if len(r.findall(qn("w:tc"))) > ci)
        vals = [ptext(r.findall(qn("w:tc"))[ci]).strip() for r in rows if len(r.findall(qn("w:tc"))) > ci]
        vals = [v for v in vals if v]
        num = bool(vals) and all(NUM_CELL_RE.match(v) for v in vals)
        out.append("center" if (htxt in CENTER_HEADERS or num) else None)
    return out


def format_table(doc, tbl, numids, styles_by_id, report):
    rows = tbl.findall(qn("w:tr"))
    grid = scale_grid(tbl)
    ncols = len(grid)
    if ncols == 1 and len(rows) == 1:                       # HỘP GHI CHÚ / CALLOUT
        tbl_pr(tbl, note=True)
        for tr in rows:
            drop(tr, "trPr")
            for tc in tr.findall(qn("w:tc")):
                cell_pr(tc, fill=NOTE_BG, mar=(60, 140, 60, 120))
                for i, p in enumerate(tc.findall(qn("w:p"))):
                    pPr = p.find(qn("w:pPr"))
                    if pPr is not None:
                        clean_pPr(pPr, keep=("numPr", "rPr", "pStyle"))
                        if len(pPr) == 0:
                            p.remove(pPr)
                    for r in runs_of(p):
                        set_run(r, sz=20)
                    m = LABEL_RE.match(ptext(p)) if i == 0 else None
                    if m:
                        split_prefix_bold(p, len(m.group(1)))
        return "note"
    tbl_pr(tbl)
    marked = []
    for tr in rows:
        if tr.find(qn("w:trPr") + "/" + qn("w:tblHeader")) is not None:
            marked.append(tr)
        else:
            break
    def shaded(tc):
        sh = tc.find(qn("w:tcPr") + "/" + qn("w:shd"))
        return sh is not None and (sh.get(qn("w:fill")) or "auto").upper() not in ("AUTO", "FFFFFF", ZEBRA)

    def label(tc):
        return is_bold_row(tc) or tc.find(qn("w:tcPr") + "/" + qn("w:shd")) is not None
    kv_shape = (not marked and ncols == 2 and len(rows) > 0
                and all(len(r.findall(qn("w:tc"))) == 2 and label(r.findall(qn("w:tc"))[0]) for r in rows)
                and not all(is_bold_row(r) for r in rows))
    if marked:
        hdr = marked
    elif kv_shape:
        hdr = []
    elif rows and (ncols >= 3 or is_bold_row(rows[0]) or rows[0].find(".//" + qn("w:shd")) is not None) and len(rows) > 1:
        hdr = [rows[0]]
    else:
        hdr = []
    kv = (not hdr) and ncols == 2
    data = [r for r in rows if r not in hdr]
    label_col = (bool(hdr) and ncols == 2 and bool(data)
                 and all(len(r.findall(qn("w:tc"))) == 2 and shaded(r.findall(qn("w:tc"))[0]) for r in data))
    sz = 20 if ncols <= 3 else (19 if ncols == 4 else 18)
    aligns = column_align(data, hdr, ncols)
    small = getattr(format_table, "keep_small", False) and len(rows) <= 3
    for ri, tr in enumerate(rows):
        trPr = tr.find(qn("w:trPr"))
        if trPr is None:
            trPr = tr.makeelement(qn("w:trPr"), {})
            tpe = tr.find(qn("w:tblPrEx"))
            (tpe.addnext(trPr) if tpe is not None else tr.insert(0, trPr))
        for ch in list(trPr):
            if local(ch) not in ("gridBefore", "gridAfter", "wBefore", "wAfter"):
                trPr.remove(ch)
        trPr.append(trPr.makeelement(qn("w:cantSplit"), {}))
        is_hdr = tr in hdr
        if is_hdr:
            trPr.append(trPr.makeelement(qn("w:tblHeader"), {}))
        di = data.index(tr) if not is_hdr else -1
        keep_next = small and ri < len(rows) - 1
        for ci, tc in enumerate(tr.findall(qn("w:tc"))):
            al = aligns[ci] if ci < len(aligns) else None
            if is_hdr:
                cell_pr(tc, fill=NAVY, vcenter=True)
                format_cell_paragraphs(doc, tc, sz, bold=True, color="FFFFFF", align=al, numids=numids, styles_by_id=styles_by_id, keep_next=keep_next)
            elif (kv or label_col) and ci == 0:
                cell_pr(tc, fill=KEYCOL)
                format_cell_paragraphs(doc, tc, sz, bold=True, align=al, numids=numids, styles_by_id=styles_by_id, keep_next=keep_next)
            else:
                cell_pr(tc, fill=(ZEBRA if (di % 2 == 1 and not kv and not label_col) else None))
                format_cell_paragraphs(doc, tc, sz, align=al, numids=numids, styles_by_id=styles_by_id, keep_next=keep_next)
            for inner in tc.iter(qn("w:tbl")):
                report.append("Bảng lồng trong ô: chỉ đổi font, không áp khung mẫu.")
    return "kv" if kv else "data"


def spacer_p():
    return parse_xml('<w:p %s><w:pPr><w:spacing w:after="0" w:line="160" w:lineRule="exact"/></w:pPr></w:p>' % nsdecls("w"))


def is_empty_p(el):
    return el is not None and el.tag == qn("w:p") and not ptext(el) and not has_drawing(el) \
        and el.find(qn("w:pPr") + "/" + qn("w:sectPr")) is None and not list(el.iter(qn("w:fldChar")))


# ---------------------------------------------------------------- 5. BODY PARAGRAPHS
def classify(doc, p, styles_by_id, args):
    pPr = p.find(qn("w:pPr"))
    sid = pPr.find(qn("w:pStyle")).get(qn("w:val")) if pPr is not None and pPr.find(qn("w:pStyle")) is not None else None
    txt = ptext(p)
    if re.fullmatch(r"Heading[1-9]", sid or ""):
        return sid
    ol = pPr.find(qn("w:outlineLvl")) if pPr is not None else None
    if ol is not None and ol.get(qn("w:val")) in ("0", "1", "2"):
        return "Heading%d" % (int(ol.get(qn("w:val"))) + 1)
    if sid and sid.startswith("TOC"):
        return "toc"
    if sid == "Caption" or (len(txt) < 250 and CAPTION_RE.match(txt)):
        return "caption"
    if has_drawing(p) and not txt.strip():
        return "figure"
    rs = [r for r in runs_of(p) if ptext(r)]
    sname = (styles_by_id.get(sid).find(qn("w:name")).get(qn("w:val")).lower()
             if sid and styles_by_id.get(sid) is not None and styles_by_id.get(sid).find(qn("w:name")) is not None else "")
    if rs and (all(is_mono_run(r) for r in rs) or "code" in sname or "preformatted" in sname):
        return "code"
    np_ = effective_numpr(doc, p, styles_by_id)
    if np_ and np_[0] != "0":
        return "list"
    if not txt.strip():
        return "empty"
    if args.detect_headings and len(txt) < 120 and not txt.rstrip().endswith((";", ",")):
        all_bold = all(r.find(qn("w:rPr") + "/" + qn("w:b")) is not None for r in rs)
        if all_bold or len(txt) <= 80:
            for rx, h in HEAD_RE:
                if rx.match(txt):
                    return h
    return "body"


def format_body(doc, numids, styles_by_id, args, skip, report):
    body = doc.element.body
    paras = [p for p in body.iter(qn("w:p")) if not in_cell(p) and id(p) not in skip]
    code_run = []
    kinds = {}
    for p in paras:
        kinds[id(p)] = classify(doc, p, styles_by_id, args)
    for p in paras:
        k = kinds[id(p)]
        pPr = get_pPr(p)
        nxt = p.getnext()
        if k.startswith("Heading"):
            lvl = int(k[-1])
            keep = ("numPr", "rPr", "sectPr", "pPrChange")
            clean_pPr(pPr, keep=keep)
            setattrs(ensure(pPr, "pStyle"), val=k)
            if lvl == 1:
                flag(pPr, "pageBreakBefore")
            for r in runs_of(p):
                set_run(r, extra=("b", "bCs", "i", "iCs", "u"))
            if lvl > 3:
                report.append("Heading %d xuất hiện – mẫu chỉ dùng tối đa 3 cấp (đã giữ nguyên cấp, áp style Heading%d mẫu)." % (lvl, lvl))
        elif k == "caption":
            clean_pPr(pPr, keep=("rPr", "sectPr", "pPrChange"))
            setattrs(ensure(pPr, "pStyle"), val="Caption")
            m = CAPTION_RE.match(ptext(p))
            nxt_tbl = nxt is not None and nxt.tag == qn("w:tbl")
            prv = p.getprevious()
            if nxt_tbl and (not m or m.group(1).split()[0].lower() in ("table", "bảng")):
                flag(pPr, "keepNext")
            for r in runs_of(p):
                set_run(r, extra=("i", "iCs", "b", "bCs"))
            if m:
                split_prefix_bold(p, len(m.group(1)))
                lab = m.group(1).split()[0].lower()
                is_tbl_cap = lab in ("table", "bảng")
                if is_tbl_cap and not nxt_tbl:
                    report.append("Caption bảng không đứng ngay TRÊN bảng: '%s' (không tự di chuyển)." % ptext(p)[:50])
                if not is_tbl_cap and not (prv is not None and has_drawing(prv)):
                    report.append("Caption hình không đứng ngay DƯỚI hình: '%s' (không tự di chuyển)." % ptext(p)[:50])
        elif k == "figure":
            clean_pPr(pPr, keep=("rPr", "sectPr", "pPrChange"))
            flag(pPr, "keepNext")
            spacing(pPr, before=120, after=40, line=240, rule="auto")
            jc(pPr, "center")
            fit_images(p, args, report)
        elif k == "toc":
            drop(pPr, "tabs", "spacing", "ind", "jc")
            t = ensure(ensure(pPr, "tabs"), "tab")
            setattrs(t, val="right", leader="dot", pos=CONTENT_W - 10)
        elif k == "code":
            code_run.append(p)
            if not (nxt is not None and kinds.get(id(nxt)) == "code"):
                for i, cp in enumerate(code_run):
                    cpPr = get_pPr(cp)
                    clean_pPr(cpPr, keep=("rPr", "sectPr", "pPrChange", "tabs"))
                    setattrs(ensure(cpPr, "shd"), val="clear", color="auto", fill=CODE_BG)
                    first, last = i == 0, i == len(code_run) - 1
                    spacing(cpPr, before=80 if first else None, after=None if last else 0, line=240, rule="auto")
                    setattrs(ensure(cpPr, "ind"), left=200, right=200)
                    for r in runs_of(cp):
                        set_run(r, sz=17, font="Consolas")
                code_run = []
        elif k == "list":
            np_ = effective_numpr(doc, p, styles_by_id)
            fmt = numfmt_of(doc, *np_)
            clean_pPr(pPr, keep=("rPr", "sectPr", "pPrChange"))
            setattrs(ensure(pPr, "pStyle"), val="ListParagraph")
            npel = ensure(pPr, "numPr")
            npel.append(npel.makeelement(qn("w:ilvl"), {qn("w:val"): np_[1]}))
            npel.append(npel.makeelement(qn("w:numId"), {qn("w:val"): str(numids["body"]) if fmt == "bullet" else np_[0]}))
            spacing(pPr, after=40)
            jc(pPr, "both")          # danh sách ngoài bảng cũng căn đều
            for r in runs_of(p):
                set_run(r)
        elif k == "empty":
            prv = p.getprevious()
            if prv is not None and prv.tag == qn("w:tbl"):
                clean_pPr(pPr, keep=("rPr", "sectPr"))
                spacing(pPr, after=0, line=160, rule="exact")
        else:  # body
            st = pPr.find(qn("w:pStyle"))
            if st is not None and st.get(qn("w:val")) not in ("Normal", "Strong1", "Title", "FootnoteText", "EndnoteText"):
                pPr.remove(st)
            clean_pPr(pPr)
            jc(pPr, "both")
            for r in runs_of(p):
                set_run(r)
            if re.match(r"^\s*[•\-–*·]\s", ptext(p)):
                report.append("Bullet gõ tay (không dùng numbering): '%s' – giữ nguyên chữ." % ptext(p)[:40])
        pr = pPr.find(qn("w:rPr"))
        if pr is not None:
            clean_rPr(pr)
        if len(pPr) == 0:
            p.remove(pPr)
    return kinds


def fit_images(p, args, report):
    A = "http://schemas.openxmlformats.org/drawingml/2006/main"
    WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
    for d in p.iter("{%s}inline" % WP, "{%s}anchor" % WP):
        if d.tag.endswith("anchor"):
            report.append("Ảnh nổi (anchor) – mẫu chỉ dùng ảnh inline; cần chuyển thủ công (In Line with Text).")
        ext = d.find("{%s}extent" % WP)
        cx, cy = int(ext.get("cx")), int(ext.get("cy"))
        mw, mh = (BOX_W, BOX_H) if args.fit_box else (MAX_IMG_W, MAX_IMG_H)
        s = min(1.0, mw / cx, mh / cy)
        if s < 1.0:
            ncx, ncy = int(cx * s), int(cy * s)
            ext.set("cx", str(ncx)); ext.set("cy", str(ncy))
            for x in d.iter("{%s}ext" % A):
                if x.get("cx") is not None:
                    x.set("cx", str(ncx)); x.set("cy", str(ncy))


# ---------------------------------------------------------------- 6. COVER
COVER_SLOTS = [  # (after, sz, bold, italic, color) theo thứ tự đoạn chữ trên bìa mẫu
    (360, 26, True, False, NAVY),   # INTERNATIONAL SCHOOL
    (80, 28, True, False, None),    # CAPSTONE PROJECT 1 – CMU-SE 450
    (700, 26, False, False, None),  # Team C1SE.xx
    (160, 40, True, False, NAVY),   # PROJECT DOCUMENTATION DOSSIER
    (500, 32, True, False, None),   # <Dự án> – <Mô tả>
    (600, None, False, False, None),  # Version x.y | Month Year
]


def format_cover(doc, cover_elems, numids, styles_by_id, report):
    texts = [e for e in cover_elems if e.tag == qn("w:p") and ptext(e).strip()]
    last = texts[-1] if texts else None
    slot = 0
    for e in cover_elems:
        if e.tag == qn("w:tbl"):
            format_table(doc, e, numids, styles_by_id, report)
            nx = e.getnext()
            if not is_empty_p(nx):
                e.addnext(spacer_p())
            else:
                spacing(get_pPr(nx), after=0, line=160, rule="exact")
            continue
        if e.tag != qn("w:p"):
            continue
        pPr = get_pPr(e)
        clean_pPr(pPr, keep=("rPr", "sectPr", "pPrChange"))
        txt = ptext(e).strip()
        if has_drawing(e) and not txt:
            spacing(pPr, before=400, after=60, line=240, rule="auto"); jc(pPr, "center")
            continue
        if not txt:
            prv = e.getprevious()
            if prv is not None and prv.tag == qn("w:tbl"):
                spacing(pPr, after=0, line=160, rule="exact")
            elif len(pPr) == 0:
                e.remove(pPr)
            continue
        jc(pPr, "center")
        if re.match(r"^(Mentor|Supervisor|GVHD|Giảng viên|Advisor)", txt, re.I):
            spacing(pPr, before=300, after=80)
            for r in runs_of(e): set_run(r, bold=True, italic=False)
        elif e is last:
            spacing(pPr, before=900, after=80)
            for r in runs_of(e): set_run(r, italic=True, bold=False)
        elif slot < len(COVER_SLOTS):
            after, sz, b, i, col = COVER_SLOTS[slot]
            spacing(pPr, after=after)
            for r in runs_of(e): set_run(r, sz=sz, bold=b, italic=i, color=col)
            slot += 1
        else:
            spacing(pPr, after=80)
            for r in runs_of(e): set_run(r)
    report.append("Bìa: %d đoạn chữ được gán theo khung bìa mẫu." % len(texts))


# ---------------------------------------------------------------- 7. TOC FIELD
def fix_toc(doc, levels):
    for it in doc.element.body.iter(qn("w:instrText")):
        if it.text and it.text.strip().upper().startswith("TOC") and "\\o" in it.text:
            it.text = re.sub(r'\\o\s+"[^"]*"', '\\\\o "%s"' % levels, it.text)


# ---------------------------------------------------------------- 8. MAIN + KIỂM TRA BẢO TOÀN
def fingerprint(doc):
    body = doc.element.body
    paras = [ptext(p) for p in body.iter(qn("w:p"))]
    return [t for t in paras if t], len(list(body.iter(qn("w:tbl")))), len(list(body.iter(qn("w:drawing"))))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("dst")
    ap.add_argument("--header-left"); ap.add_argument("--header-right")
    ap.add_argument("--cover-until", help="chuỗi nhận diện đoạn CUỐI của trang bìa khi file chỉ có 1 section")
    ap.add_argument("--no-cover", action="store_true")
    ap.add_argument("--detect-headings", action="store_true", help="nhận diện đề mục theo số '1.', '1.1.', '1.1.1.'")
    ap.add_argument("--fit-box", action="store_true", help="thu ảnh vào khung 13.49 × 9.5 cm")
    ap.add_argument("--keep-landscape", action="store_true")
    ap.add_argument("--force-footer", action="store_true")
    ap.add_argument("--toc-levels", default="1-2")
    ap.add_argument("--keep-colors", action="store_true", help="giữ màu chữ/nền ô/viền của file đích; dùng bảng màu trung tính (đen/xám) cho phần do script tạo")
    ap.add_argument("--keep-small-tables", action="store_true", help="keepNext cho bảng ≤ 3 hàng (mẫu chỉ dùng ở bảng phân bổ giờ 7 cột)")
    args = ap.parse_args()

    format_table.keep_small = args.keep_small_tables
    global KEEP_COLORS, GRID, HDR_RULE, NAVY
    if args.keep_colors:
        KEEP_COLORS, GRID, HDR_RULE, NAVY = True, "000000", "7F7F7F", "000000"
        for k in list(STYLES_XML):
            STYLES_XML[k] = STYLES_XML[k].replace("1F4E79", "000000").replace("262626", "000000").replace("2E74B5", "000000").replace("1F4D78", "000000")
    doc = Document(args.src)
    before = fingerprint(doc)
    report = []
    body = doc.element.body

    # (a) xác định bìa
    if args.cover_until and len(doc.sections) == 1:
        for p in body.findall(qn("w:p")):
            if args.cover_until in ptext(p):
                pPr = get_pPr(p)
                sp = copy.deepcopy(body.find(qn("w:sectPr")))
                for ch in list(sp):
                    if local(ch) in ("headerReference", "footerReference"):
                        sp.remove(ch)
                pPr.append(sp)
                break
        else:
            report.append("--cover-until: không tìm thấy đoạn chứa chuỗi đã cho; bỏ qua bìa.")
    has_cover = (not args.no_cover) and len(doc.sections) >= 2
    cover_idx = {0} if has_cover else set()
    cover_elems = []
    if has_cover:
        for el in body:
            cover_elems.append(el)
            if el.tag == qn("w:p") and el.find(qn("w:pPr") + "/" + qn("w:sectPr")) is not None:
                break

    # (b) styles, theme, settings, numbering
    alias = apply_styles(doc)
    for ps in doc.element.iter(qn("w:pStyle")):
        if ps.get(qn("w:val")) in alias:
            ps.set(qn("w:val"), alias[ps.get(qn("w:val"))])
    styles_by_id = {s.get(qn("w:styleId")): s for s in doc.styles.element.findall(qn("w:style"))}
    apply_theme(doc); apply_settings(doc)
    numids = setup_numbering(doc)

    # (c) sections + header/footer (header của bìa, nếu có, chuyển sang section nội dung đầu tiên)
    if has_cover and len(doc.sections) > 1:
        s0, s1 = doc.sections[0]._sectPr, doc.sections[1]._sectPr
        for ref in s0.findall(qn("w:headerReference")) + s0.findall(qn("w:footerReference")):
            typ = ref.get(qn("w:type"))
            if not any(x.get(qn("w:type")) == typ for x in s1.findall(ref.tag)):
                s0.remove(ref); s1.insert(0, ref)
    for i, sec in enumerate(doc.sections):
        format_sectpr(sec._sectPr, i in cover_idx, args.keep_landscape)
    apply_header_footer(doc, cover_idx, args, report)

    # (d) bìa, bảng, đoạn
    skip = {}
    if has_cover:
        format_cover(doc, cover_elems, numids, styles_by_id, report)
        for e in cover_elems:
            skip[id(e)] = e
            for p in e.iter(qn("w:p")):
                skip[id(p)] = p
            for t in e.iter(qn("w:tbl")):
                skip[id(t)] = t
    counts = {}
    for tbl in [t for t in body.iter(qn("w:tbl")) if not in_cell(t) and id(t) not in skip]:
        kind = format_table(doc, tbl, numids, styles_by_id, report)
        counts[kind] = counts.get(kind, 0) + 1
        nx = tbl.getnext()
        if kind != "note":
            if is_empty_p(nx):
                pPr = get_pPr(nx); clean_pPr(pPr, keep=("rPr",))
                spacing(pPr, after=0, line=160, rule="exact")
            else:
                tbl.addnext(spacer_p())
        prv = tbl.getprevious()
        if kind != "note" and not (prv is not None and prv.tag == qn("w:p") and CAPTION_RE.match(ptext(prv))):
            report.append("Bảng thiếu caption 'Table n.' phía trên (cột đầu: '%s')." % ptext(tbl.find(qn("w:tr")))[:40])
    skip.update({id(p): p for p in body.iter(qn("w:p")) if is_empty_p(p) and p.getprevious() is not None
                 and p.getprevious().tag == qn("w:tbl")})
    kinds = format_body(doc, numids, styles_by_id, args, skip, report)
    fix_toc(doc, args.toc_levels)

    after = fingerprint(doc)
    if before != after:
        for i, (a, b) in enumerate(zip(before[0], after[0])):
            if a != b:
                sys.exit("LỖI BẢO TOÀN NỘI DUNG tại đoạn %d:\n  trước: %r\n  sau:   %r" % (i, a[:80], b[:80]))
        sys.exit("LỖI BẢO TOÀN NỘI DUNG: số đoạn/bảng/ảnh thay đổi %s -> %s" % (
            (len(before[0]),) + before[1:], (len(after[0]),) + after[1:]))
    doc.save(args.dst)
    tally = {}
    for k in kinds.values():
        tally[k] = tally.get(k, 0) + 1
    print("OK – đã lưu", args.dst)
    print("Đoạn văn:", dict(sorted(tally.items())), "| Bảng:", counts, "| Bìa:", "có" if has_cover else "không")
    print("Kiểm tra bảo toàn: %d đoạn có chữ, %d bảng, %d ảnh – KHỚP 100%%." % (len(after[0]), after[1], after[2]))
    for line in dict.fromkeys(report):
        print(" -", line)


if __name__ == "__main__":
    main()
```