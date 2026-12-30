# Hướng dẫn cài đặt và triển khai hệ thống (Setup Guide)

Tài liệu này hướng dẫn cài đặt môi trường, triển khai cục bộ và tái lập toàn bộ kết quả thực nghiệm đã báo cáo trong Đồ án Chuyên ngành:

> **Đề tài:** Xây dựng công cụ trích xuất đặc trưng cấu trúc điều kiện trong chương trình C  
> **Sinh viên thực hiện:** Trần Kim Tài (`110123042` — Lớp `DA23TTA`)  
> **Giảng viên hướng dẫn:** ThS. Nguyễn Ngọc Đan Thanh  
> **Liên hệ:** `kimtaitran278@gmail.com` | `0356314679`

---

## 1. Thành phần trong thư mục `setup/`

| Tệp / Thư mục | Vai trò |
|---|---|
| `SETUP_GUIDE.md` | Hướng dẫn cài đặt chi tiết, sơ đồ triển khai và quy trình tái lập kết quả |
| `requirements.txt` | Danh sách thư viện Python đúng phiên bản đã kiểm thử |
| `install_and_run.bat` | Tập lệnh cài đặt tự động và khởi chạy ứng dụng Streamlit trên Windows |
| `sample_results/features.csv` | Tập kết quả 1.200 vector đặc trưng (22 đặc trưng chuẩn) đã báo cáo |
| `sample_results/conditions.jsonl` | Tập kết quả 3.528 biểu thức điều kiện chi tiết đã báo cáo |
| `sample_results/run_metrics.json` | Chỉ số hiệu năng và thống kê trạng thái chạy corpus CodeNet |
| `sample_results/T06.c` & `T06.json` | Mã nguồn và kết quả kỳ vọng của ca kiểm thử tiêu biểu `T06` (Mục 4.3.3 báo cáo) |

> **Lưu ý về dữ liệu đầu vào:** Toàn bộ 1.200 chương trình C (`CodeNet-C-Branching Student v1.0`) và 44 ca kiểm thử (`T01`–`T44`) đã được lưu đầy đủ trong `../src/c-conditional-feature-extractor-starter/dataset/` và `../src/c-conditional-feature-extractor-starter/tests/` để tránh nhân đôi dung lượng lưu trữ.

---

## 2. Sơ đồ triển khai hệ thống (Deployment Diagram)

Hệ thống được triển khai theo mô hình ứng dụng cục bộ (Local Standalone + Local Web UI) chạy trên nền Python 3.12+, không yêu cầu cơ sở dữ liệu ngoài hay máy chủ biên dịch C:

```mermaid
flowchart TB
    subgraph ENV["Máy trạm cục bộ (Windows 10/11 — Python 3.12+)"]
        subgraph VENV["Môi trường ảo Python (.venv)"]
            TS["Tree-sitter 0.26.0<br/>tree-sitter-c 0.24.2"]
            PD["Pandas &amp; Altair"]
            ST["Streamlit Web Server<br/>(localhost:8501)"]
        end

        subgraph CORE["Mã nguồn ứng dụng (src/c-conditional-feature-extractor-starter/)"]
            PARSER["src/parser.py<br/>Phân tích cú pháp → AST"]
            EXTRACTOR["src/extractor.py &amp; models.py<br/>Duyệt DFS trích xuất 22 đặc trưng"]
            CLI["src/cli.py &amp; exporter.py<br/>Kiểm thử &amp; Xuất CSV/JSONL"]
            APP["app.py &amp; app/ast_viewer<br/>Giao diện 3 bước &amp; Sơ đồ AST"]
        end

        subgraph DATA["Dữ liệu đầu vào"]
            DS["dataset/ (1.200 tệp .c CodeNet)"]
            TESTS["tests/ (44 ca kiểm thử T01–T44)"]
        end

        subgraph OUT["Kết quả đầu ra (output/)"]
            CSV["features.csv (1.200 dòng)"]
            JSONL["conditions.jsonl (3.528 bản ghi)"]
            METRICS["run_metrics.json"]
        end
    end

    USER["Người dùng / Hội đồng đánh giá<br/>(Trình duyệt Web hoặc Terminal)"]

    DATA --> PARSER
    TS --> PARSER
    PARSER --> EXTRACTOR
    EXTRACTOR --> CLI
    EXTRACTOR --> APP
    PD --> APP
    ST --> APP
    CLI --> OUT
    APP --> OUT
    USER <-->|"HTTP localhost:8501"| ST
    USER <-->|"python -m src.cli"| CLI
```

---

## 3. Yêu cầu hệ thống

- **Hệ điều hành:** Windows 10 / Windows 11 (64-bit), hoặc Linux/macOS.
- **Python:** Phiên bản `3.12` trở lên (cần bật tùy chọn **Add Python to PATH** khi cài Python trên Windows).
- **Kết nối Internet:** Chỉ cần trong lần đầu tiên để `pip` tải các gói trong `requirements.txt` từ PyPI; sau khi cài xong hệ thống vận hành hoàn toàn ngoại tuyến (offline).
- **Trình duyệt web:** Google Chrome, Microsoft Edge hoặc Firefox để sử dụng giao diện Streamlit.

---

## 4. Hướng dẫn cài đặt và khởi chạy

### Cách 1: Cài đặt và chạy tự động trên Windows (Khuyến nghị)

1. Mở thư mục `setup/`.
2. Nhấp đúp chuột vào tệp **`install_and_run.bat`** (hoặc chạy trong CMD tại thư mục `setup/`):
   ```cmd
   install_and_run.bat
   ```
3. Tập lệnh sẽ tự động thực hiện tuần tự 5 bước:
   - Kiểm tra phiên bản Python trên máy.
   - Tạo môi trường ảo `.venv` trong `src/c-conditional-feature-extractor-starter/` (nếu chưa có).
   - Cài đặt các thư viện trong `requirements.txt`.
   - Kiểm tra toàn vẹn bộ dữ liệu (`scripts/verify_dataset.py`) và chạy kiểm thử 44 ca (`--mode test`).
   - Khởi chạy giao diện web Streamlit tại `http://localhost:8501`.

### Cách 2: Cài đặt thủ công qua Command Prompt (CMD)

Mở CMD tại thư mục gốc repository và thực hiện lần lượt các lệnh sau:

```cmd
cd src\c-conditional-feature-extractor-starter

:: Bước 1: Tạo và kích hoạt môi trường ảo Python
python -m venv .venv
.venv\Scripts\activate

:: Bước 2: Cài đặt các thư viện phụ thuộc
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

:: Bước 3: Kiểm tra tính toàn vẹn dữ liệu đầu vào
python scripts\verify_dataset.py
```

---

## 5. Tái lập kết quả đã báo cáo trước Hội đồng

Sau khi kích hoạt môi trường ảo tại `src/c-conditional-feature-extractor-starter/`, thực thi các lệnh dưới đây để đối chiếu trực tiếp với số liệu trong Chương 4 của báo cáo:

1. **Kiểm thử độ chính xác trên 44 ca kiểm thử độc lập (`T01`–`T44`):**
   ```cmd
   python -m src.cli --mode test
   ```
   - **Kết quả kỳ vọng:** `44/44 ca đạt PASS` (khớp `968/968` giá trị của 22 đặc trưng bắt buộc, tỷ lệ `100%`).

2. **Chạy trích xuất toàn bộ 1.200 chương trình `CodeNet-C-Branching Student v1.0`:**
   ```cmd
   python -m src.cli --mode dataset
   ```
   - **Kết quả kỳ vọng:** `1200/1200` chương trình xử lý thành công (`0` lỗi gián đoạn, `35` tệp có cảnh báo cú pháp AST vẫn được khôi phục), xuất `output/features.csv` (`1.200` dòng) và `output/conditions.jsonl` (`3.528` biểu thức điều kiện — khớp hoàn toàn với bản đối chiếu tại `setup/sample_results/`).
   - *Ghi chú thời gian xử lý:* Khi chạy trực tiếp qua CLI, thời gian trích xuất khoảng `~0,8–2 giây`; khi chạy kèm hiển thị tiến trình và trực quan hóa trên giao diện Streamlit, thời gian ghi nhận trong báo cáo (Mục 4.5.3) là `16,19 giây` (`13,49 ms/bài`).

3. **Phân tích nhanh một tệp mã nguồn C đơn lẻ (ví dụ ca `T06.c`):**
   ```cmd
   python -m src.cli --mode file --file tests/cases/T06.c
   ```

4. **Mở giao diện trực quan hóa Streamlit:**
   ```cmd
   streamlit run app.py
   ```
   Truy cập trình duyệt tại địa chỉ `http://localhost:8501`.
