# Xây dựng công cụ trích xuất đặc trưng cấu trúc điều kiện trong chương trình C

> **Đồ án Chuyên ngành — Khoa Công nghệ Thông tin**  
> **Trường Kỹ thuật và Công nghệ — Đại học Trà Vinh (Năm 2026)**

Công cụ phân tích tĩnh mã nguồn ngôn ngữ C dựa trên **Cây cú pháp trừu tượng (Abstract Syntax Tree — AST)** do thư viện **Tree-sitter (`tree-sitter-c`)** sinh ra. Hệ thống tự động nhận diện các cấu trúc điều kiện, rẽ nhánh và trích xuất đầy đủ **22 đặc trưng bắt buộc** theo đặc tả `Feature_Specification.xlsx`, xuất dữ liệu chuẩn hóa dạng `CSV` / `JSONL` và cung cấp giao diện trực quan hóa bằng **Streamlit**.

---

## 1. Thông tin tác giả và liên hệ

| Thông tin | Chi tiết |
|---|---|
| **Sinh viên thực hiện** | Trần Kim Tài |
| **Mã số sinh viên (MSSV)** | `110123042` |
| **Lớp** | `DA23TTA` |
| **Email** | `110123042@st.tvu.edu.vn` |
| **Điện thoại** | `0356314679` |
| **Giảng viên hướng dẫn** | ThS. Nguyễn Ngọc Đan Thanh |
| **Đơn vị** | Khoa Công nghệ Thông tin, Trường Kỹ thuật và Công nghệ, Đại học Trà Vinh |

---

## 2. Mục tiêu và tính năng chính

- **Phân tích tĩnh dựa trên AST:** Phân tích mã nguồn C trực tiếp bằng `tree-sitter` và `tree-sitter-c` mà không cần biên dịch hay thực thi, loại bỏ nhiễu từ chú thích, chuỗi ký tự và chỉ thị tiền xử lý.
- **Nhận diện đầy đủ cấu trúc điều kiện và rẽ nhánh:** `if`, `if-else`, chuỗi `else-if`, cấu trúc lồng nhau, nhiều `if` độc lập, `switch-case-default` và toán tử điều kiện ba ngôi `?:`.
- **Trích xuất 22 đặc trưng chuẩn (5 nhóm):**
  1. **Cấu trúc rẽ nhánh & độ sâu (8):** `if_count`, `if_else_count`, `else_if_count`, `switch_count`, `case_count`, `default_count`, `ternary_count`, `max_nesting_depth`.
  2. **Toán tử so sánh trong điều kiện (6):** `lt_count`, `le_count`, `gt_count`, `ge_count`, `eq_count`, `ne_count`.
  3. **Toán tử logic trong điều kiện (3):** `and_count`, `or_count`, `not_count`.
  4. **Biểu thức điều kiện (3):** `condition_count`, `simple_condition_count`, `compound_condition_count`.
  5. **Hằng số / ngưỡng trong điều kiện (2):** `constant_count`, `unique_constant_count`.
- **Xuất dữ liệu chuẩn hóa:** Sinh đồng thời `features.csv` (mức chương trình, 25 cột) và `conditions.jsonl` (mức biểu thức điều kiện, 9 trường chuẩn) liên kết qua `submission_id` và `problem_id`.
- **Kiểm thử tự động & Giao diện trực quan hóa:** Đối chiếu tự động Expected – Actual trên 44 chương trình kiểm thử; giao diện web Streamlit gồm 3 bước (Nạp dữ liệu → Phân tích cú pháp & xem sơ đồ cây AST dạng SVG/PNG → Xuất kết quả).

---

## 3. Cấu trúc thư mục repository

```text
cn-da23tta-trankimtai-trichxuatdactrung-chuongtrinhC/
├── README.md                                    # Tài liệu hướng dẫn chính tại thư mục gốc
├── progress-report/                             # Báo cáo tiến độ hằng tuần (Tuần 1 – Tuần 4)
├── setup/                                       # Tệp cài đặt, hướng dẫn triển khai và dữ liệu thử mẫu
│   ├── SETUP_GUIDE.md                           # Hướng dẫn cài đặt chi tiết kèm sơ đồ triển khai
│   ├── requirements.txt                         # Danh sách thư viện Python phụ thuộc
│   ├── install_and_run.bat                      # Script cài đặt và chạy nhanh trên Windows
│   └── sample_results/                          # Kết quả mẫu đối chiếu (features.csv, conditions.jsonl, T06)
├── thesis/                                      # Tài liệu đồ án (báo cáo, tóm tắt, tài liệu tham khảo)
│   ├── abs/
│   ├── doc/
│   ├── html/
│   ├── pdf/
│   └── refs/
└── src/
    └── c-conditional-feature-extractor-starter/ # Mã nguồn ứng dụng chính
        ├── app.py                               # Ứng dụng giao diện web Streamlit chính
        ├── requirements.txt                     # Danh sách thư viện Python phụ thuộc
        ├── .streamlit/                          # Cấu hình giao diện Streamlit
        ├── app/                                 # Thành phần giao diện & trình xem cây AST (SVG/JS/CSS)
        │   ├── ast_viewer.py
        │   ├── ast_viewer.js
        │   └── style.css
        ├── src/                                 # Các mô-đun xử lý lõi
        │   ├── parser.py                        # Khởi tạo Tree-sitter parser cho ngôn ngữ C
        │   ├── models.py                        # Định nghĩa 22 đặc trưng chuẩn và mô tả
        │   ├── extractor.py                     # Thuật toán duyệt DFS trích xuất đặc trưng & điều kiện
        │   ├── utils.py                         # Hàm hỗ trợ duyệt nút AST và chuẩn hóa biểu thức
        │   ├── exporter.py                      # Xuất dữ liệu features.csv và conditions.jsonl
        │   ├── statistics.py                    # Tổng hợp thống kê mô tả bằng Pandas
        │   ├── samples.py                       # 11 chương trình C mẫu minh họa trên giao diện
        │   └── cli.py                           # Điều phối dòng lệnh (file / test / dataset)
        ├── baseline/                            # Parser mẫu khởi đầu
        ├── dataset/                             # Bộ dữ liệu CodeNet-C-Branching Student v1.0
        │   ├── DATASET_DESCRIPTION.md
        │   ├── descriptions/                    # Đề bài 12 bài toán lập trình C
        │   ├── metadata/                        # problems.csv và submissions.csv
        │   └── source/                          # 1.200 tệp mã nguồn C (12 bài × 100 bài nộp)
        ├── specification/
        │   └── Feature_Specification.xlsx       # Tài liệu đặc tả chính thức 22 đặc trưng & quy tắc R01–R11
        ├── schemas/                             # Lược đồ quy tắc mở rộng AST
        ├── samples/                             # Các chương trình C mẫu khảo sát
        ├── tests/                               # Bộ kiểm thử độc lập gồm 44 chương trình C
        │   ├── cases/                           # T01.c – T44.c
        │   └── expected/                        # T01.json – T44.json
        ├── scripts/
        │   └── verify_dataset.py                # Kiểm tra tính toàn vẹn bộ dữ liệu đầu vào
        └── output/                              # Kết quả đầu ra (features.csv, conditions.jsonl, run_metrics.json)
```

---

## 4. Yêu cầu môi trường và hướng dẫn cài đặt

### 4.1. Yêu cầu môi trường
- **Hệ điều hành:** Windows 10/11 (hoặc Linux/macOS)
- **Python:** `3.12` trở lên
- **Thư viện chính:** `tree-sitter==0.26.0`, `tree-sitter-c==0.24.2`, `pandas>=2.2,<3.0`, `streamlit>=1.40,<2.0`, `pytest>=8.0,<10.0`

### 4.2. Các bước cài đặt

Mở Terminal / Command Prompt tại thư mục gốc repository, di chuyển vào thư mục mã nguồn và cài đặt thư viện:

```bash
cd src/c-conditional-feature-extractor-starter

# 1. Tạo và kích hoạt môi trường ảo (khuyến nghị)
python -m venv .venv

# Windows (Command Prompt)
.venv\Scripts\activate

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# 2. Cài đặt các thư viện phụ thuộc
python -m pip install -r requirements.txt
```

---

## 5. Hướng dẫn sử dụng

Tất cả các lệnh dưới đây được thực thi tại thư mục `src/c-conditional-feature-extractor-starter/`.

### 5.1. Kiểm tra tính toàn vẹn bộ dữ liệu

```bash
python scripts/verify_dataset.py
```

### 5.2. Chạy qua dòng lệnh (CLI)

- **Chế độ 1 — Phân tích một tệp mã nguồn C bất kỳ:**
  ```bash
  python -m src.cli --mode file --file tests/cases/T06.c
  ```

- **Chế độ 2 — Chạy bộ kiểm thử tự động 44 ca (Expected – Actual):**
  ```bash
  python -m src.cli --mode test
  ```

- **Chế độ 3 — Trích xuất toàn bộ 1.200 chương trình CodeNet và xuất tệp kết quả:**
  ```bash
  python -m src.cli --mode dataset
  ```
  Kết quả được lưu tại thư mục `output/`:
  - `output/features.csv`: 1.200 dòng vector đặc trưng (`submission_id`, `problem_id`, `status` + 22 đặc trưng chuẩn).
  - `output/conditions.jsonl`: 3.528 bản ghi chi tiết biểu thức điều kiện (9 trường chuẩn theo đặc tả).
  - `output/run_metrics.json`: Thống kê hiệu năng và trạng thái chạy corpus.

### 5.3. Khởi chạy giao diện web trực quan hóa (Streamlit)

```bash
streamlit run app.py
```

Sau khi khởi chạy, mở trình duyệt tại địa chỉ hiển thị trên terminal (mặc định `http://localhost:8501`) để:
1. Tải tệp `.c`, nhập mã nguồn trực tiếp, hoặc chọn dữ liệu có sẵn (chương trình mẫu, 44 ca kiểm thử, bộ dữ liệu 1.200 bài CodeNet).
2. Xem mã nguồn, sơ đồ cây cú pháp AST tương tác (thu phóng, lọc nhánh, tải SVG/PNG), biểu đồ thống kê đặc trưng và bảng chi tiết biểu thức điều kiện.
3. Xem trước và tải xuống kết quả `features.csv` và `conditions.jsonl`.

---

## 6. Bộ dữ liệu và kết quả thực nghiệm chính

- **Bộ dữ liệu thực nghiệm:** `CodeNet-C-Branching Student v1.0` — gồm **12 bài toán** (6 từ AIZU, 6 từ AtCoder), **1.200 chương trình C** (600 `Accepted`, 600 `Wrong Answer`, 100 bài/bài toán).
- **Kiểm thử độ chính xác (44 ca `T01`–`T44`):** Đạt **44/44 ca PASS (100%)**, khớp **968/968 giá trị đặc trưng** trong tổng thời gian **179,2 ms** (trung bình **4,07 ms/bài**).
- **Thực nghiệm trên toàn bộ corpus (1.200 chương trình C):**
  - Tỷ lệ xử lý thành công: **1.200/1.200 (100%)**, không phát sinh lỗi gián đoạn.
  - Tổng thời gian xử lý: **16,19 giây** (trung bình **13,49 ms/bài**).
  - Tổng số cấu trúc rẽ nhánh ghi nhận: **3.594** (3.454 `if`, 66 `switch`, 74 toán tử `?:`).
  - Tổng số biểu thức điều kiện: **3.528** (**1.998** điều kiện đơn — 56,63%; **1.530** điều kiện ghép — 43,37%).
  - Tổng lượt toán tử so sánh: **6.199**; tổng lượt toán tử logic: **2.719**; tổng lượt hằng số trong điều kiện: **4.713**.

---

## 7. Nguồn dữ liệu và trích dẫn

- **IBM Project CodeNet:** R. Puri *et al.*, *"Project CodeNet: A large-scale AI for code dataset for learning a diversity of coding tasks,"* arXiv:2105.12655, 2021. DOI: `10.48550/arXiv.2105.12655`.
- **Dataset DOI:** `10.5281/zenodo.4814770`.
- **Tree-sitter:** [https://tree-sitter.github.io/tree-sitter/](https://tree-sitter.github.io/tree-sitter/).
- **Chuẩn ngôn ngữ C:** ISO/IEC 9899:2024 (*Information technology — Programming languages — C*).
