"""Giao diện Streamlit của đồ án trích xuất đặc trưng chương trình C.

Quy trình: bước 1 nạp nguồn và chọn miền, bước 2 xem AST/đặc trưng,
bước 3 xuất CSV/JSONL. Thuật toán chính nằm trong src/; file này điều phối
trạng thái, hiển thị và gọi các hàm xử lý. CSS nằm tại app/style.css;
bộ vẽ cây tại app/ast_viewer.py và app/ast_viewer.js.
"""
# Thư viện chuẩn: băm nội dung, xử lý HTML/JSON, đo thời gian, đường dẫn.
import hashlib
import html
import json
import math
import re
import runpy
import inspect
import time
from pathlib import Path
# Thư viện biểu đồ, bảng dữ liệu và giao diện tương tác.
import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
# Import bộ phân tích cú pháp và bộ trích xuất do dự án cung cấp.
from src.parser import parse_source_code
from src.models import (
    FEATURE_NAMES,
    FEATURE_GROUPS,
    FEATURE_DESCRIPTIONS,
    RECOMMENDED_ADVANCED_FEATURES,
    ADVANCED_FEATURE_SPECS,
    EXTENDED_DOMAIN_SCHEMAS,
)
from src.extractor import (
    extract_all_features_and_conditions,
    extract_generic_ast_rules,
)
from src.utils import collect_ast_branches
# Tính toán thống kê tại mô-đun nghiệp vụ, giao diện chỉ hiển thị kết quả.
from src import statistics as stats
from src.samples import BUILTIN_SAMPLES
from src.cli import (
    run_test_suite,
    run_codenet_corpus,
    format_standard_condition,
)

# Cấu hình trang rộng và ẩn sidebar mặc định trước khi tạo bất kỳ widget nào.
st.set_page_config(
    page_title="Công cụ trích xuất đặc trưng mã nguồn C",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Tệp lưu số liệu chạy thực nghiệm, không phải dữ liệu giao diện.
METRICS_FILE = Path("output/run_metrics.json")

# Giao diện được tách riêng để dễ bảo trì như các website môn học.
UI_STYLE_FILE = Path(__file__).resolve().parent / "app" / "style.css"
st.markdown("<style>" + UI_STYLE_FILE.read_text(encoding="utf-8") + "</style>", unsafe_allow_html=True)


# ================= THÀNH PHẦN GIAO DIỆN DÙNG CHUNG =================
def render_choice_buttons(label, options, *, key, format_func=str, index=0,
                          horizontal=False, label_visibility="visible", on_change=None,
                          state_key=None):
    """Hiển thị nhóm nút chọn một giá trị, cùng hiệu ứng với thanh chọn nguồn mã.

    Giá trị chọn được giữ bằng khóa trạng thái riêng, không phụ thuộc radio/CSS
    nội bộ của Streamlit. Mỗi nút có khóa widget riêng để tránh trùng khóa.
    Theo mặc định các nút xếp dọc; chỉ xếp ngang khi bố cục thật sự cần.
    """
    opts = list(options)
    if not opts:
        raise ValueError("Nhóm lựa chọn phải có ít nhất một giá trị.")
    value_key = state_key or key
    if st.session_state.get(value_key) not in opts:
        st.session_state[value_key] = opts[index]
    selected = st.session_state[value_key]
    # Gán lại để giữ lựa chọn khi người dùng chuyển sang bước/tab khác.
    st.session_state[value_key] = selected

    def select_option(value):
        """Callback: lưu giá trị trước khi Streamlit chạy lại giao diện."""
        if st.session_state.get(value_key) != value:
            st.session_state[value_key] = value
            if on_change is not None:
                on_change()

    if label_visibility != "collapsed":
        # Nhãn của nhóm lựa chọn: chỉnh khoảng đệm dưới chữ tại .choice-label trong CSS.
        st.markdown(f'<div class="choice-label">{html.escape(label)}</div>', unsafe_allow_html=True)
    # CSS chỉ tác động vào container nhóm nút, không đổi màu nút Phân tích/Xuất.
    # Riêng nhóm step1_dataset: tìm CHỈNH 3 NÚT NHÓM DỮ LIỆU trong style.css
    # để chỉnh cỡ chữ, khoảng đệm, gap ngang và tỷ lệ chiều rộng từng nút.
    with st.container(key=f"choice_{key}"):
        # Mốc HTML ẩn dùng để CSS nhận diện đúng nhóm nút trên mọi lần chạy.
        # Không dựa vào tên lớp st-emotion-cache do Streamlit tự sinh.
        layout_class = "horizontal" if horizontal else "vertical"
        st.markdown(
            f'<span class="choice-group-marker {layout_class}" '
            f'data-choice="{html.escape(key, quote=True)}"></span>',
            unsafe_allow_html=True,
        )
        # Nhóm bộ đặc trưng: 4 nút dọc. Nhóm dữ liệu: 3 nút ngang.
        columns = st.columns(len(opts), gap="small") if horizontal and len(opts) > 1 else None
        for pos, option in enumerate(opts):
            def draw_button():
                """Nút thực sự của Streamlit: bấm, hover, focus và trạng thái đã chọn."""
                st.button(
                    str(format_func(option)),
                    key=f"choice_btn_{key}_{pos}",
                    type="primary" if selected == option else "secondary",
                    use_container_width=True,
                    on_click=select_option,
                    args=(option,),
                )
            if columns is not None:
                with columns[pos]:
                    draw_button()
            else:
                draw_button()
    return selected


def load_local_ast_renderer():
    """Đọc đúng bộ vẽ AST trong thư mục app/ của đồ án đang chạy.

    run_path đọc file Python hiện tại, không dùng module app.ast_viewer cũ còn
    trong bộ nhớ. Kiểm tra phiên bản để tránh lỗi thiếu tham số orientation.
    """
    renderer_path = Path(__file__).resolve().parent / "app" / "ast_viewer.py"
    namespace = runpy.run_path(str(renderer_path))
    renderer = namespace["render_ast_html"]
    if namespace.get("AST_VIEWER_API_VERSION") != 3 or "orientation" not in inspect.signature(renderer).parameters:
        raise ValueError("Bộ vẽ AST đang dùng không cùng phiên bản giao diện (có thể thiếu orientation). Hãy cập nhật đồng thời app.py, app/ast_viewer.py và app/ast_viewer.js rồi chạy lại.")
    return renderer


# ================= CÁC HÀM TIỆN ÍCH =================
def calc_table_height(n_rows: int, max_height: int = 560) -> int:
    """Tính chiều cao bảng hiển thị theo số dòng thực tế để tận dụng không gian màn hình."""
    return min(38 + max(n_rows, 1) * 35, max_height)
def strip_icons(text: str) -> str:
    """Loại bỏ ký hiệu trang trí trong nhãn để tên biểu đồ và nhánh AST dễ đọc."""
    cleaned = re.sub(
        r"[\U00010000-\U0010ffff\u2600-\u27ff\u2300-\u23ff\u2b50\ufe0f]+",
        "",
        str(text),
    )
    return re.sub(r"\s+", " ", cleaned).strip()


def clean_group_chart_title(text: str) -> str:
    """Bỏ chữ tiếng Anh trong ngoặc, đổi ký hiệu và, chỉ viết hoa chữ cái đầu sau dấu hai chấm."""
    cleaned = strip_icons(text)
    cleaned = re.sub(r"\(\s*[A-Za-z0-9_/\s&-]+\s*[—–-]\s*", "(", cleaned)
    cleaned = re.sub(r"\s*&\s*", " và ", cleaned)
    if ":" in cleaned:
        prefix, rest = cleaned.split(":", 1)
        rest = rest.strip()
        if rest:
            rest = rest[0].upper() + rest[1:].lower()
        return f"{prefix.strip()}: {rest}"
    return cleaned


def translate_status_vi(status: str) -> str:
    """Chuyển trạng thái hiển thị sang tiếng Việt rõ nghĩa."""
    s = str(status)
    mapping = {
        "Accepted": "Đạt",
        "Wrong Answer": "Sai kết quả",
        "PASS": "Đạt",
        "FAIL": "Chưa đạt",
        "Unjudged": "Chưa chấm",
    }
    return mapping.get(s, s)


def format_json_like_guide(record: dict) -> str:
    """Định dạng JSON thụt lề 2 khoảng trắng và giữ mảng trên 1 dòng."""
    raw = json.dumps(record, ensure_ascii=False, indent=2)
    raw = re.sub(
        r"\[\s+([^\[\]]*?)\s+\]",
        lambda m: "[" + " ".join(line.strip() for line in m.group(1).splitlines()) + "]",
        raw,
    )
    return raw


def save_corpus_metrics(meta: dict) -> None:
    """Lưu số liệu thời gian và kết quả chạy corpus vào output/run_metrics.json; không làm gián đoạn giao diện nếu lưu thất bại."""
    try:
        METRICS_FILE.parent.mkdir(parents=True, exist_ok=True)
        METRICS_FILE.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def load_corpus_metrics() -> dict | None:
    """Đọc lại số liệu hiệu năng đã lưu; trả về None khi chưa có tệp hoặc dữ liệu không hợp lệ."""
    if METRICS_FILE.exists():
        try:
            return json.loads(METRICS_FILE.read_text(encoding="utf-8"))
        except Exception:
            return None
    return None


@st.cache_data(show_spinner=False)
def get_codenet_file_index() -> dict[str, Path]:
    """Lập chỉ mục các tệp C trong dataset theo mã bài nộp; cache để tránh quét ổ đĩa nhiều lần."""
    dataset_dir = Path("dataset")
    if not dataset_dir.exists():
        return {}
    return {p.stem: p for p in dataset_dir.rglob("*.c")}


def build_program_record(
    code_text: str,
    filename: str,
    submission_id: str = "",
    problem_id: str = "p_demo",
    status: str = "Unjudged",
    branching_type: str = "single",
    expected_dict: dict | None = None,
) -> dict:
    """Phân tích một mã nguồn một lượt, đo thời gian, giữ metadata và đóng gói đặc trưng cùng chi tiết điều kiện."""
    sub_id = submission_id or Path(filename).stem or "s_demo"
    t0 = time.perf_counter()
    src_bytes = code_text.encode("utf-8")
    tree = parse_source_code(src_bytes)
    has_error = tree.root_node.has_error
    feats, adv_feats, conds = extract_all_features_and_conditions(tree.root_node, src_bytes)
    extract_ms = (time.perf_counter() - t0) * 1000.0
    std_conds = [format_standard_condition(sub_id, problem_id, c) for c in conds]

    return {
        "filename": filename,
        "submission_id": sub_id,
        "problem_id": problem_id,
        "status": status,
        "branching_type": branching_type,
        "code": code_text,
        "has_error": has_error,
        "extract_ms": extract_ms,
        "features": feats,
        "advanced_features": adv_feats,
        "raw_conditions": conds,
        "std_conditions": std_conds,
        "expected": expected_dict,
    }


def get_program_record_by_id(sub_id: str) -> dict | None:
    """Tìm bản ghi đang nạp theo submission_id; nếu đang xem corpus thì đọc tệp và tạo bản ghi khi cần."""
    active_recs = st.session_state.active_records
    corpus_df = st.session_state.active_corpus_df

    if active_recs:
        for r in active_recs:
            if r["submission_id"] == sub_id:
                return r
        return active_recs[0]

    if corpus_df is not None and len(corpus_df) > 0:
        matched = corpus_df[corpus_df["submission_id"].astype(str) == str(sub_id)]
        row = matched.iloc[0] if len(matched) > 0 else corpus_df.iloc[0]
        sid = str(row["submission_id"])
        prob_id = str(row["problem_id"])
        status = str(row["status"])
        b_type = str(row.get("branching_type", "branching"))

        file_idx = get_codenet_file_index()
        c_path = file_idx.get(sid)
        if c_path is not None and c_path.is_file():
            code_txt = c_path.read_text(encoding="utf-8", errors="replace")
            return build_program_record(
                code_text=code_txt,
                filename=c_path.name,
                submission_id=sid,
                problem_id=prob_id,
                status=status,
                branching_type=b_type,
            )
        feats = {k: int(row[k]) for k in FEATURE_NAMES if k in row}
        return {
            "filename": f"{sid}.c",
            "submission_id": sid,
            "problem_id": prob_id,
            "status": status,
            "branching_type": b_type,
            "code": "// Không tìm thấy tệp mã nguồn .c trên ổ đĩa",
            "has_error": False,
            "extract_ms": 0.0,
            "features": feats,
            "advanced_features": {},
            "raw_conditions": [],
            "std_conditions": [],
            "expected": None,
        }
    return None


def render_program_code_box(record: dict):
    """Hiển thị tên tệp, metadata, trạng thái cú pháp và mã nguồn C có đánh số dòng."""
    status_label = "Phát hiện lỗi cú pháp" if record["has_error"] else "Không phát hiện lỗi cú pháp"
    status_class = "syntax-error" if record["has_error"] else "syntax-valid"
    st.markdown(
        f"""
        <div class="status-bar">
            <span>Tệp đang chọn: <code>{html.escape(record["filename"])}</code> (Mã bài: <code>{html.escape(record["submission_id"])}</code> | Bài toán: <code>{html.escape(record["problem_id"])}</code> | Trạng thái: <code>{html.escape(translate_status_vi(record["status"]))}</code>)</span>
            <span class="{status_class}">{status_label}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.code(record["code"], language="c", line_numbers=True)


# ================= KIẾN TRÚC MỞ RỘNG BỘ ĐẶC TRƯNG TRÊN TREE-SITTER =================
# Bảng ánh xạ miền cấu trúc: tên, mô tả và các loại nút dùng khi mở rộng.
EXTENSIBLE_DOMAINS = {
    "conditional": {
        "name": "Cấu trúc điều kiện — 22 đặc trưng chuẩn",
        "short": "Cấu trúc điều kiện",
        "desc": "Bộ trích xuất chính của đề tài: nhận diện if, if-else, else-if, switch-case, toán tử ?:, độ sâu lồng nhau, toán tử so sánh, toán tử logic, biểu thức điều kiện và hằng số.",
        "node_rules": {},
    },
    "loops": {
        "name": "Cấu trúc vòng lặp — mở rộng trên Tree-sitter",
        "short": "Cấu trúc vòng lặp",
        "desc": "Kiểm chứng khả năng tổng quát hóa: tự động đếm các nút cây cú pháp liên quan đến vòng lặp (for, while, do-while, break, continue) bằng cùng bộ phân tích cú pháp C.",
        "node_rules": EXTENDED_DOMAIN_SCHEMAS["loops"]["rules"],
    },
    "functions": {
        "name": "Cấu trúc hàm và kiểu dữ liệu — mở rộng trên Tree-sitter",
        "short": "Hàm và kiểu dữ liệu",
        "desc": "Kiểm chứng khả năng mở rộng sang miền kiến thức khác: đếm định nghĩa hàm, khai báo tham số, lời gọi hàm, câu lệnh return và khai báo kiểu struct trên cây cú pháp.",
        "node_rules": EXTENDED_DOMAIN_SCHEMAS["functions"]["rules"],
    },
    "custom_json": {
        "name": "Bộ đặc trưng tùy chỉnh từ tệp JSON",
        "short": "Tùy chỉnh JSON",
        "desc": "Cho phép nạp tệp cấu hình JSON ánh xạ giữa tên đặc trưng và loại nút cú pháp Tree-sitter để trích xuất mà không cần sửa mã nguồn.",
        "node_rules": {},
    },
}


def get_active_generic_rules(domain_key: str) -> dict[str, tuple[str, str]]:
    """Lấy ánh xạ tên đặc trưng sang nút Tree-sitter của miền mở rộng đang chọn."""
    if domain_key == "custom_json":
        return st.session_state.custom_json_rules
    return EXTENSIBLE_DOMAINS[domain_key]["node_rules"]


def extract_generic_ast_and_nodes(
    code_text: str,
    node_rules: dict[str, tuple[str, str]],
) -> tuple[dict[str, int], list[dict], float]:
    """Đếm tổng quát và trích xuất chi tiết các nút cây cú pháp theo bộ quy tắc đang chọn."""
    t0 = time.perf_counter()
    src_bytes = code_text.encode("utf-8")
    tree = parse_source_code(src_bytes)
    counts, matched_nodes = extract_generic_ast_rules(tree.root_node, src_bytes, node_rules)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return counts, matched_nodes, elapsed_ms


# ================= CÁC HÀM VẼ BIỂU ĐỒ ALTAIR =================
def _build_bar_chart(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    x_title: str | None,
    y_title: str,
    x_order: list | None = None,
    color_hex: str = "#007DA8",
    color_col: str | None = None,
    color_domain: list | None = None,
    color_range: list | None = None,
    label_col: str | None = None,
    tooltip_cols: list | None = None,
    height: int = 270,
    show_legend: bool = False,
    fractional_axis: bool = False,
) -> alt.Chart:
    """Tạo biểu đồ cột Altair từ nhãn và giá trị đặc trưng, dùng chung màu sắc và định dạng."""
    max_val = float(df[y_col].max()) if len(df) > 0 else 0.0
    y_upper = (max_val * 1.24 if max_val > 0 else 1.0) if fractional_axis else max(max_val * 1.24, 1.0)
    lbl_field = label_col or y_col
    lbl_type = "N" if label_col else "Q"
    tips = tooltip_cols or [x_col, y_col]

    x_enc = alt.X(
        f"{x_col}:N",
        sort=x_order,
        title=x_title,
        scale=alt.Scale(paddingInner=0.32, paddingOuter=0.2),
        axis=alt.Axis(labelAngle=0, labelLimit=180, labelFontSize=12, titleFontSize=12),
    )
    y_enc = alt.Y(
        f"{y_col}:Q",
        title=y_title,
        scale=alt.Scale(domain=[0, y_upper]),
        axis=alt.Axis(labelFontSize=11, titleFontSize=12, tickMinStep=1 if not fractional_axis else alt.Undefined,
                      format="~g" if fractional_axis else alt.Undefined),
    )

    if color_col and color_domain and color_range:
        c_enc = alt.Color(
            f"{color_col}:N",
            scale=alt.Scale(domain=color_domain, range=color_range),
            legend=alt.Legend(orient="top", title=None, labelFontSize=12) if show_legend else None,
        )
        bars = (
            alt.Chart(df)
            .mark_bar(cornerRadiusTopLeft=5, cornerRadiusTopRight=5)
            .encode(x=x_enc, y=y_enc, color=c_enc, tooltip=tips)
        )
    else:
        bars = (
            alt.Chart(df)
            .mark_bar(color=color_hex, cornerRadiusTopLeft=5, cornerRadiusTopRight=5)
            .encode(x=x_enc, y=y_enc, tooltip=tips)
        )

    labels = (
        alt.Chart(df)
        .mark_text(dy=-8, color="#0F172A", fontWeight="bold", fontSize=11)
        .encode(x=x_enc, y=y_enc, text=f"{lbl_field}:{lbl_type}")
    )

    return (
        alt.layer(bars, labels)
        .properties(height=height)
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#0F172A", titleColor="#0F172A", gridColor="#E2E8F0")
    )


def _build_horizontal_feature_chart(
    df: pd.DataFrame,
    y_col: str,
    x_col: str,
    y_order: list,
    x_title: str = "Số lần xuất hiện",
    color_hex: str = "#007DA8",
    tooltip_cols: list | None = None,
    height: int = 260,
    is_integer: bool = True,
) -> alt.Chart:
    """Tạo biểu đồ thanh ngang cho một nhóm đặc trưng để dễ đọc tên và giá trị."""
    max_val = float(df[x_col].max()) if len(df) > 0 else 0.0
    x_upper = max(max_val * 1.24, 2.0)
    tips = tooltip_cols or [y_col, x_col]

    x_axis_kwargs = {"labelFontSize": 11, "titleFontSize": 12}
    if is_integer:
        x_axis_kwargs["tickMinStep"] = 1
        x_axis_kwargs["format"] = "d"

    y_enc = alt.Y(
        f"{y_col}:N",
        sort=y_order,
        title=None,
        scale=alt.Scale(paddingInner=0.3, paddingOuter=0.18),
        axis=alt.Axis(labelFontSize=12, labelLimit=220, labelFontWeight=600),
    )
    x_enc = alt.X(
        f"{x_col}:Q",
        title=x_title,
        scale=alt.Scale(domain=[0, x_upper]),
        axis=alt.Axis(**x_axis_kwargs),
    )

    bars = (
        alt.Chart(df)
        .mark_bar(color=color_hex, cornerRadiusTopRight=5, cornerRadiusBottomRight=5)
        .encode(y=y_enc, x=x_enc, tooltip=tips)
    )
    labels = (
        alt.Chart(df)
        .mark_text(align="left", baseline="middle", dx=6, color="#0F172A", fontWeight="bold", fontSize=12)
        .encode(y=y_enc, x=x_enc, text=f"{x_col}:Q")
    )

    return (
        alt.layer(bars, labels)
        .properties(height=height)
        .configure_view(strokeWidth=0)
        .configure_axis(labelColor="#0F172A", titleColor="#0F172A", gridColor="#E2E8F0")
    )


# ================= BẢNG CHI TIẾT 22 ĐẶC TRƯNG VÀ HIỆU NĂNG =================
DETAIL_TABLE_GROUPS = [
    ("Nhóm 1", ["if_count", "if_else_count", "else_if_count", "switch_count", "case_count", "default_count", "ternary_count", "max_nesting_depth"]),
    ("Nhóm 2", ["lt_count", "le_count", "gt_count", "ge_count", "eq_count", "ne_count"]),
    ("Nhóm 3", ["and_count", "or_count", "not_count"]),
    ("Nhóm 4", ["condition_count", "simple_condition_count", "compound_condition_count"]),
    ("Nhóm 5", ["constant_count", "unique_constant_count"]),
]


def render_merged_detail_table_single(features: dict):
    """Hiển thị bảng chi tiết từng đặc trưng của một chương trình, gộp ô theo nhóm."""
    rows_html = []
    stt = 1
    for grp_label, keys in DETAIL_TABLE_GROUPS:
        valid_keys = [k for k in keys if k in features]
        if not valid_keys:
            continue
        span = len(valid_keys)
        for idx_in_grp, k in enumerate(valid_keys):
            val = int(features[k])
            desc = html.escape(FEATURE_DESCRIPTIONS.get(k, ""))
            val_cls = "col-val nonzero" if val > 0 else "col-val"
            grp_td = f'<td class="col-group" rowspan="{span}">{html.escape(grp_label)}</td>' if idx_in_grp == 0 else ""
            rows_html.append(
                f"<tr>"
                f'<td class="col-stt">{stt}</td>'
                f"{grp_td}"
                f'<td class="col-feat">{html.escape(k)}</td>'
                f'<td class="{val_cls}">{val}</td>'
                f'<td class="col-desc">{desc}</td>'
                f"</tr>"
            )
            stt += 1

    table_html = (
        '<div class="feature-table-wrap">'
        '<table class="feature-detail-table">'
        "<thead><tr>"
        '<th class="col-num">STT</th>'
        '<th class="col-center">Nhóm</th>'
        "<th>Tên đặc trưng</th>"
        '<th class="col-num">Giá trị đếm được</th>'
        "<th>Mô tả quy tắc tính</th>"
        "</tr></thead>"
        f'<tbody>{"".join(rows_html)}</tbody>'
        "</table></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)


def render_merged_detail_table_corpus(fdf: pd.DataFrame):
    """Hiển thị bảng đặc trưng tổng hợp trên nhiều chương trình theo từng nhóm."""
    rows_html = []
    stt = 1
    for grp_label, keys in DETAIL_TABLE_GROUPS:
        valid_keys = [k for k in keys if k in fdf.columns]
        if not valid_keys:
            continue
        span = len(valid_keys)
        for idx_in_grp, k in enumerate(valid_keys):
            values = stats.summarize_feature(fdf[k])
            sum_v = values["total"]
            mean_v = values["mean"]
            std_v = values["std"]
            max_v = values["max"]
            desc = html.escape(FEATURE_DESCRIPTIONS.get(k, ""))
            val_cls = "col-val nonzero" if sum_v > 0 else "col-val"
            grp_td = f'<td class="col-group" rowspan="{span}">{html.escape(grp_label)}</td>' if idx_in_grp == 0 else ""
            rows_html.append(
                f"<tr>"
                f'<td class="col-stt">{stt}</td>'
                f"{grp_td}"
                f'<td class="col-feat">{html.escape(k)}</td>'
                f'<td class="col-val">{int((fdf[k] > 0).sum())}</td>'
                f'<td class="{val_cls}">{sum_v}</td>'
                f'<td class="col-val">{mean_v:.2f}</td>'
                f'<td class="col-val">{std_v:.2f}</td>'
                f'<td class="col-val">{max_v}</td>'
                f'<td class="col-desc">{desc}</td>'
                f"</tr>"
            )
            stt += 1

    table_html = (
        '<div class="feature-table-wrap">'
        '<table class="feature-detail-table">'
        "<thead><tr>"
        '<th class="col-num">STT</th>'
        '<th class="col-center">Nhóm</th>'
        "<th>Tên đặc trưng</th>"
        '<th class="col-num">Số bài có giá trị &gt; 0</th>'
        '<th class="col-num">Tổng</th>'
        '<th class="col-num">Trung bình</th>'
        '<th class="col-num">Độ lệch chuẩn</th>'
        '<th class="col-num">Lớn nhất</th>'
        "<th>Mô tả quy tắc tính</th>"
        "</tr></thead>"
        f'<tbody>{"".join(rows_html)}</tbody>'
        "</table></div>"
    )
    st.markdown(table_html, unsafe_allow_html=True)


def render_single_file_performance_cards(record: dict, override_ms: float | None = None):
    """Hiển thị thanh 4 thẻ tốc độ xử lý và trạng thái phân tích ngay trên cùng."""
    st.markdown('<div class="kpi-section-label">Tốc độ xử lý và trạng thái phân tích</div>', unsafe_allow_html=True)
    extract_ms = float(override_ms if override_ms is not None else record.get("extract_ms", 0.0))
    code_str = record.get("code", "")
    loc_cnt = len(code_str.splitlines())
    byte_cnt = len(code_str.encode("utf-8"))
    has_err = bool(record.get("has_error", False))
    status_txt = "Có lỗi cú pháp" if has_err else "1/1 (100%)"
    status_cls = "err" if has_err else "ok"
    err_cnt = 1 if has_err else 0
    err_cls = "err" if has_err else "ok"

    if extract_ms > 0:
        time_txt = f"{extract_ms:.2f} ms"
        ms_per_loc = extract_ms / max(loc_cnt, 1)
        speed_txt = f"{ms_per_loc:.2f} ms / dòng"
        speed_lbl = f"Tốc độ xử lý ({loc_cnt} dòng C · {byte_cnt} byte)"
    else:
        time_txt = "Đọc từ tệp CSV"
        speed_txt = f"{loc_cnt} dòng C"
        speed_lbl = f"Quy mô tệp ({byte_cnt} byte)"

    p1, p2, p3, p4 = st.columns(4)
    with p1:
        st.markdown(
            f'<div class="perf-card"><div class="lbl">Tỷ lệ trích xuất thành công</div><div class="num {status_cls}">{status_txt}</div></div>',
            unsafe_allow_html=True,
        )
    with p2:
        st.markdown(
            f'<div class="perf-card"><div class="lbl">Số lỗi cú pháp AST</div><div class="num {err_cls}">{err_cnt}</div></div>',
            unsafe_allow_html=True,
        )
    with p3:
        st.markdown(
            f'<div class="perf-card"><div class="lbl">Thời gian phân tích và trích xuất</div><div class="num">{time_txt}</div></div>',
            unsafe_allow_html=True,
        )
    with p4:
        st.markdown(
            f'<div class="perf-card"><div class="lbl">{speed_lbl}</div><div class="num">{speed_txt}</div></div>',
            unsafe_allow_html=True,
        )


def render_performance_evaluation_cards(mode_name: str, run_meta: dict, df_all: pd.DataFrame, active_recs: list, standard_test: dict | None = None):
    """Hiển thị kết quả kiểm thử chuẩn hoặc hiệu năng phân tích ở đầu trang."""
    if mode_name == "test_suite" and active_recs:
        st.markdown('<div class="kpi-section-label">Kết quả kiểm thử 22 đặc trưng bắt buộc</div>', unsafe_allow_html=True)
        elapsed_sec = float(run_meta.get("elapsed_sec", st.session_state.active_elapsed_sec or 0.0))
        timing = stats.summarize_test_run(active_recs, elapsed_sec)
        if standard_test is None:
            standard_test, _ = stats.standard_test_comparison(active_recs)
        cases, passed = standard_test["cases"], standard_test["cases_passed"]
        matched, required = standard_test["matched"], standard_test["required"]
        unmatched = standard_test["unmatched"]
        acc_pct = passed / cases * 100 if cases else 0
        cls = "ok" if cases and unmatched == 0 else "err"
        metrics = [
            ("Ca kiểm thử đạt (22 đặc trưng)", f"{passed}/{cases} ({acc_pct:.1f}%)", cls),
            ("Giá trị đặc trưng khớp", f"{matched}/{required}", cls),
            ("Giá trị chưa khớp", str(unmatched), cls),
            ("Tổng thời gian chạy kiểm thử", f"{elapsed_sec * 1000:.1f} ms", ""),
            ("Thời gian xử lý trung bình", f"{timing['average_ms']:.2f} ms / bài", ""),
        ]
        for col, (label, value, status_cls) in zip(st.columns(5), metrics):
            with col:
                st.markdown(
                    f'<div class="perf-card"><div class="lbl">{label}</div><div class="num {status_cls}">{value}</div></div>',
                    unsafe_allow_html=True,
                )
        if timing["passed"] != passed:
            st.caption(f"Khi tính cả các tiêu chí mở rộng trong tệp đáp án: {timing['passed']}/{cases} ca đạt.")
    else:
        st.markdown('<div class="kpi-section-label">Tốc độ xử lý, độ chính xác và độ ổn định</div>', unsafe_allow_html=True)
        values = stats.summarize_run(run_meta, len(df_all))
        total, success, failed = values["total"], values["success"], values["failed"]
        succ_pct, elapsed_val = values["percent"], values["elapsed_sec"]
        if elapsed_val is None or float(elapsed_val) <= 0:
            elapsed_display = "Đọc từ CSV"
            avg_display = "Chạy trực tiếp để đo"
        else:
            elapsed_f = float(elapsed_val)
            elapsed_display = f"{elapsed_f * 1000:.1f} ms" if elapsed_f < 1.0 else f"{elapsed_f:.2f} giây"
            avg_display = f"{values['average_ms']:.2f} ms / bài" if values["average_ms"] is not None else "—"

        succ_cls = "ok" if failed == 0 and success > 0 else "err"
        err_cls = "ok" if failed == 0 else "err"

        p1, p2, p3, p4 = st.columns(4)
        with p1:
            st.markdown(
                f'<div class="perf-card"><div class="lbl">Tỷ lệ trích xuất thành công</div><div class="num {succ_cls}">{success}/{total} ({succ_pct:.2f}%)</div></div>',
                unsafe_allow_html=True,
            )
        with p2:
            st.markdown(
                f'<div class="perf-card"><div class="lbl">Số chương trình phát sinh lỗi</div><div class="num {err_cls}">{failed}</div></div>',
                unsafe_allow_html=True,
            )
        with p3:
            st.markdown(
                f'<div class="perf-card"><div class="lbl">Tổng thời gian xử lý</div><div class="num">{elapsed_display}</div></div>',
                unsafe_allow_html=True,
            )
        with p4:
            st.markdown(
                f'<div class="perf-card"><div class="lbl">Thời gian xử lý trung bình</div><div class="num">{avg_display}</div></div>',
                unsafe_allow_html=True,
            )
        syntax_errs = int(run_meta.get("syntax_errors") or 0)
        if syntax_errs > 0:
            st.caption(
                f"Lưu ý: Tree-sitter ghi nhận {syntax_errs}/{total} tệp có cảnh báo cú pháp AST (has_error) "
                "nhưng vẫn phục hồi cây cú pháp và trích xuất đặc trưng đầy đủ."
            )


def render_feature_group_horizontal_charts(
    group_data_map: dict[str, pd.DataFrame],
    x_col: str,
    x_title: str,
    tooltip_cols: list[str],
    is_integer: bool = True,
):
    """Chia các biểu đồ đặc trưng thành các hàng và cột để so sánh theo 5 nhóm."""
    group_items = list(group_data_map.items())
    palette = ["#007DA8", "#238F89", "#7C68B2", "#BC7618", "#426782", "#1683A8"]

    for row_start in range(0, len(group_items), 2):
        pair = group_items[row_start : row_start + 2]
        cols = st.columns(len(pair))
        max_rows_in_pair = max(len(df_g) for _, df_g in pair)
        chart_h = max(max_rows_in_pair * 34 + 54, 175)

        for idx_in_row, (g_title, df_g) in enumerate(pair):
            color_hex = "#0284C7" if "nâng cao" in g_title.lower() else palette[(row_start + idx_in_row) % len(palette)]
            has_float = any(
                isinstance(v, float) and not float(v).is_integer()
                for v in df_g[x_col].tolist()
            )
            grp_is_int = is_integer and (not has_float)
            with cols[idx_in_row]:
                with st.container(border=True):
                    st.markdown(f'<div class="chart-title">{g_title}</div>', unsafe_allow_html=True)
                    chart = _build_horizontal_feature_chart(
                        df=df_g,
                        y_col="Tên đặc trưng",
                        x_col=x_col,
                        y_order=df_g["Tên đặc trưng"].tolist(),
                        x_title=x_title,
                        color_hex=color_hex,
                        tooltip_cols=tooltip_cols,
                        height=chart_h,
                        is_integer=grp_is_int,
                    )
                    st.altair_chart(chart, use_container_width=True)



def render_advanced_5_cards_single(record: dict):
    """Hiển thị 5 đặc trưng nâng cao (tùy chọn mở rộng) cho 1 chương trình C."""
    adv = record.get("advanced_features") or {}
    if not adv:
        return
    st.markdown('<div class="kpi-section-label">5 đặc trưng nâng cao (tùy chọn theo đặc tả)</div>', unsafe_allow_html=True)
    a1, a2, a3, a4, a5 = st.columns(5)
    with a1:
        st.markdown(f'<div class="adv-card"><div class="lbl">Số câu lệnh if độc lập</div><div class="num">{int(adv.get("independent_if_count", 0))}</div></div>', unsafe_allow_html=True)
    with a2:
        st.markdown(f'<div class="adv-card"><div class="lbl">Chuỗi else-if dài nhất</div><div class="num">{int(adv.get("max_else_chain_length", 0))}</div></div>', unsafe_allow_html=True)
    with a3:
        st.markdown(f'<div class="adv-card"><div class="lbl">Mệnh đề tối đa / điều kiện</div><div class="num">{int(adv.get("max_condition_terms", 0))}</div></div>', unsafe_allow_html=True)
    with a4:
        st.markdown(f'<div class="adv-card"><div class="lbl">Trung bình mệnh đề / điều kiện</div><div class="num">{float(adv.get("avg_condition_terms", 0.0)):.2f}</div></div>', unsafe_allow_html=True)
    with a5:
        st.markdown(f'<div class="adv-card"><div class="lbl">Số điều kiện có phủ định (!)</div><div class="num">{int(adv.get("negated_condition_count", 0))}</div></div>', unsafe_allow_html=True)

    # Khoảng cách từ 5 thẻ nâng cao đến bảng giải thích do CSS quản lý.
    with st.container(key="advanced_rules_spacing"), st.expander("Xem bảng giải thích quy ước tính 5 đặc trưng nâng cao", expanded=False):
        rows = []
        for idx, k in enumerate(RECOMMENDED_ADVANCED_FEATURES, 1):
            spec = ADVANCED_FEATURE_SPECS.get(k, {})
            val = adv.get(k, 0)
            rows.append({
                "STT": idx,
                "Tên đặc trưng": k,
                "Nhóm": spec.get("group", "Nâng cao"),
                "Giá trị": f"{val:.2f}" if isinstance(val, float) else str(val),
                "Quy ước tính": spec.get("description", ""),
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render_advanced_5_cards_multi(recs_scope: list[dict]):
    """Hiển thị 5 đặc trưng nâng cao tổng hợp cho nhóm nhiều chương trình C."""
    valid_adv = [r.get("advanced_features") for r in recs_scope if r.get("advanced_features")]
    if not valid_adv:
        st.caption("Lưu ý: Tệp CSV đọc sẵn chỉ chứa 22 đặc trưng bắt buộc. Chọn trực tiếp từng tệp ở cột bên trái để xem đầy đủ 5 đặc trưng nâng cao.")
        return

    values = stats.summarize_advanced(valid_adv)
    tot_indep = values["independent_if_count"]
    max_chain = values["max_else_chain_length"]
    max_terms = values["max_condition_terms"]
    avg_terms = values["avg_condition_terms"]
    tot_neg = values["negated_condition_count"]

    st.markdown('<div class="kpi-section-label">5 đặc trưng nâng cao tổng hợp toàn nhóm</div>', unsafe_allow_html=True)
    a1, a2, a3, a4, a5 = st.columns(5)
    with a1:
        st.markdown(f'<div class="adv-card"><div class="lbl">Tổng số if độc lập</div><div class="num">{tot_indep}</div></div>', unsafe_allow_html=True)
    with a2:
        st.markdown(f'<div class="adv-card"><div class="lbl">Chuỗi else-if dài nhất</div><div class="num">{max_chain}</div></div>', unsafe_allow_html=True)
    with a3:
        st.markdown(f'<div class="adv-card"><div class="lbl">Mệnh đề tối đa / điều kiện</div><div class="num">{max_terms}</div></div>', unsafe_allow_html=True)
    with a4:
        st.markdown(f'<div class="adv-card"><div class="lbl">Trung bình mệnh đề / bài</div><div class="num">{avg_terms:.2f}</div></div>', unsafe_allow_html=True)
    with a5:
        st.markdown(f'<div class="adv-card"><div class="lbl">Tổng điều kiện có phủ định</div><div class="num">{tot_neg}</div></div>', unsafe_allow_html=True)


def render_single_file_22_features(record: dict):
    """Hiển thị tốc độ xử lý ở trên cùng, sau đó là 5 thẻ tóm tắt và biểu đồ 5 nhóm đặc trưng."""
    features = record["features"]

    # 1. Tốc độ xử lý và trạng thái phân tích luôn nằm trên cùng
    render_single_file_performance_cards(record)

    # 2. 5 thẻ tổng quan đặc trưng
    values = stats.summarize_program(features)
    total_struct = values["total_struct"]
    total_cmp = values["total_cmp"]
    total_log = values["total_log"]

    st.markdown('<div class="kpi-section-label">Tổng quan đặc trưng cấu trúc điều kiện</div>', unsafe_allow_html=True)
    sc1, sc2, sc3, sc4, sc5 = st.columns(5)
    with sc1:
        st.markdown(
            f'<div class="summary-card"><div class="lbl">Tổng rẽ nhánh / độ sâu tối đa</div><div class="num">{total_struct} / {features["max_nesting_depth"]}</div></div>',
            unsafe_allow_html=True,
        )
    with sc2:
        st.markdown(
            f'<div class="summary-card"><div class="lbl">Tổng toán tử so sánh</div><div class="num">{total_cmp}</div></div>',
            unsafe_allow_html=True,
        )
    with sc3:
        st.markdown(
            f'<div class="summary-card"><div class="lbl">Tổng toán tử logic</div><div class="num">{total_log}</div></div>',
            unsafe_allow_html=True,
        )
    with sc4:
        st.markdown(
            f'<div class="summary-card"><div class="lbl">Tổng biểu thức điều kiện</div><div class="num">{features["condition_count"]} ({features["simple_condition_count"]} đơn / {features["compound_condition_count"]} ghép)</div></div>',
            unsafe_allow_html=True,
        )
    with sc5:
        st.markdown(
            f'<div class="summary-card"><div class="lbl">Hằng số (phân biệt)</div><div class="num">{features["constant_count"]} ({features["unique_constant_count"]})</div></div>',
            unsafe_allow_html=True,
        )

    # 2b. 5 đặc trưng nâng cao (khi người dùng bật ở Bước 1)
    if st.session_state.get("enable_advanced_features", True):
        render_advanced_5_cards_single(record)

    # 3. Biểu đồ cột ngang cho 5 nhóm đặc trưng bắt buộc (+ Nhóm 6 đặc trưng nâng cao nếu đang bật)
    adv_single = record.get("advanced_features") or {}
    has_adv_chart = st.session_state.get("enable_advanced_features", True) and bool(adv_single)
    group_data_map = {
        (title if title == stats.ADVANCED_GROUP_TITLE else clean_group_chart_title(title)): data
        for title, data in stats.build_single_group_data(
            features, adv_single if has_adv_chart else None
        ).items()
    }

    chart_heading = (
        f"#### Biểu đồ thống kê {len(group_data_map)} nhóm đặc trưng (22 bắt buộc và 5 nâng cao)"
        if has_adv_chart
        else f"#### Biểu đồ thống kê {len(FEATURE_GROUPS)} nhóm đặc trưng (22 đặc trưng)"
    )
    st.markdown(chart_heading)

    render_feature_group_horizontal_charts(
        group_data_map=group_data_map,
        x_col="Giá trị",
        x_title="Giá trị đặc trưng",
        tooltip_cols=["Tên đặc trưng", "Giá trị", "Mô tả quy tắc tính"],
        is_integer=True,
    )

    with st.expander("Xem bảng số liệu chi tiết và mô tả quy tắc tính (22 đặc trưng)", expanded=False):
        render_merged_detail_table_single(features)


def render_generic_domain_single_panel(record: dict, domain_key: str):
    """Hiển thị thống kê CHỈ của miền cấu trúc mở rộng cho 1 tệp (tốc độ ở trên cùng, KHÔNG lẫn 22 đặc trưng điều kiện)."""
    rules = get_active_generic_rules(domain_key)
    if not rules:
        st.info("Chưa có quy tắc nút cú pháp nào trong bộ đặc trưng tùy chỉnh. Hãy quay lại Bước 1 để nạp tệp JSON.")
        return

    counts, _, elapsed_ms = extract_generic_ast_and_nodes(record["code"], rules)

    # 1. Tốc độ xử lý và trạng thái phân tích luôn nằm trên cùng
    render_single_file_performance_cards(record, override_ms=elapsed_ms)

    # 2. Thẻ tóm tắt riêng của miền đang chọn
    values = stats.summarize_generic_counts(counts)
    total_hits = values["total"]
    active_rules = values["active_rules"]
    top_feat, top_val = values["top_feature"], values["top_value"]

    st.markdown(f'<div class="kpi-section-label">Tổng quan miền: {html.escape(EXTENSIBLE_DOMAINS[domain_key]["short"])}</div>', unsafe_allow_html=True)
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.markdown(f'<div class="summary-card"><div class="lbl">Số quy tắc đang áp dụng</div><div class="num">{len(rules)}</div></div>', unsafe_allow_html=True)
    with m2:
        st.markdown(f'<div class="summary-card"><div class="lbl">Tổng số nút cấu trúc tìm thấy</div><div class="num">{total_hits}</div></div>', unsafe_allow_html=True)
    with m3:
        st.markdown(f'<div class="summary-card"><div class="lbl">Số loại đặc trưng có xuất hiện</div><div class="num">{active_rules} / {len(rules)}</div></div>', unsafe_allow_html=True)
    with m4:
        top_disp = f"{top_feat} ({top_val})" if total_hits > 0 else "—"
        st.markdown(f'<div class="summary-card"><div class="lbl">Đặc trưng xuất hiện nhiều nhất</div><div class="num" style="font-size:1.05rem !important;">{html.escape(top_disp)}</div></div>', unsafe_allow_html=True)

    # 3. Bảng và biểu đồ tách khung sạch sẽ (không chồng thanh công cụ lên chữ)
    df_ext = pd.DataFrame([
        {
            "STT": idx,
            "Tên đặc trưng": feat_name,
            "Loại nút AST": node_type,
            "Giá trị đếm được": counts[feat_name],
            "Mô tả": desc,
        }
        for idx, (feat_name, (node_type, desc)) in enumerate(rules.items(), 1)
    ])

    c_tbl, c_cht = st.columns([1.25, 1], gap="medium")
    with c_tbl:
        with st.container(border=True):
            st.markdown(f'<div class="chart-title">Bảng đặc trưng — {html.escape(EXTENSIBLE_DOMAINS[domain_key]["short"])}</div>', unsafe_allow_html=True)
            st.markdown('<div class="chart-sub">Đếm trực tiếp từ cây cú pháp AST của chương trình đang chọn</div>', unsafe_allow_html=True)
            st.dataframe(df_ext, use_container_width=True, hide_index=True)
    with c_cht:
        with st.container(border=True):
            st.markdown('<div class="chart-title">Biểu đồ số lần xuất hiện</div>', unsafe_allow_html=True)
            st.markdown('<div class="chart-sub">Phân bố số lượng từng đặc trưng trong chương trình</div>', unsafe_allow_html=True)
            chart = _build_horizontal_feature_chart(
                df=df_ext,
                y_col="Tên đặc trưng",
                x_col="Giá trị đếm được",
                y_order=df_ext["Tên đặc trưng"].tolist(),
                x_title="Số lần xuất hiện",
                color_hex="#007DA8",
                tooltip_cols=["Tên đặc trưng", "Loại nút AST", "Giá trị đếm được", "Mô tả"],
                height=max(len(df_ext) * 38 + 56, 210),
                is_integer=True,
            )
            st.altair_chart(chart, use_container_width=True)


def compute_generic_domain_batch(sub_ids: list[str], domain_key: str) -> tuple[pd.DataFrame, list[dict], float]:
    """Trích xuất miền cấu trúc mở rộng cho nhiều tệp cùng lúc (đọc trực tiếp mã nguồn, không trích xuất thừa 22 đặc trưng)."""
    rules = get_active_generic_rules(domain_key)
    active_recs = st.session_state.active_records
    corpus_df = st.session_state.active_corpus_df

    rec_by_id = {str(r["submission_id"]): r for r in active_recs} if active_recs else {}
    meta_by_id: dict[str, tuple[str, str]] = {}
    file_idx: dict[str, Path] = {}
    if not rec_by_id and corpus_df is not None and len(corpus_df) > 0:
        for _, row in corpus_df.iterrows():
            meta_by_id[str(row["submission_id"])] = (str(row["problem_id"]), str(row["status"]))
        file_idx = get_codenet_file_index()

    t0 = time.perf_counter()
    rows = []
    all_nodes = []
    for sid in sub_ids:
        sid_str = str(sid)
        if sid_str in rec_by_id:
            rec = rec_by_id[sid_str]
            code_text = rec["code"]
            filename = rec["filename"]
            prob_id = rec["problem_id"]
            status = rec["status"]
        elif sid_str in meta_by_id:
            prob_id, status = meta_by_id[sid_str]
            c_path = file_idx.get(sid_str)
            if c_path is None or not c_path.is_file():
                continue
            code_text = c_path.read_text(encoding="utf-8", errors="replace")
            filename = c_path.name
        else:
            continue

        counts, matched, _ = extract_generic_ast_and_nodes(code_text, rules)
        rows.append({
            "submission_id": sid_str,
            "filename": filename,
            "problem_id": prob_id,
            "status": status,
            **counts,
        })
        for m in matched:
            all_nodes.append({
                "submission_id": sid_str,
                "problem_id": prob_id,
                **m,
            })
    elapsed_sec = time.perf_counter() - t0
    return pd.DataFrame(rows), all_nodes, elapsed_sec


def render_generic_domain_multi_panel(sub_ids: list[str], domain_key: str):
    """Hiển thị thống kê tổng hợp cho nhiều tệp thuộc miền mở rộng."""
    rules = get_active_generic_rules(domain_key)
    if not rules:
        st.info("Chưa có quy tắc nút cú pháp nào trong bộ đặc trưng tùy chỉnh.")
        return

    if len(sub_ids) > 150:
        with st.spinner(f"Đang trích xuất miền mở rộng trên {len(sub_ids):,} chương trình C..."):
            df_batch, _, elapsed_sec = compute_generic_domain_batch(sub_ids, domain_key)
    else:
        df_batch, _, elapsed_sec = compute_generic_domain_batch(sub_ids, domain_key)
    if len(df_batch) == 0:
        st.info("Không có tệp hợp lệ để thống kê.")
        return

    meta_batch = {
        "total": len(df_batch),
        "success": len(df_batch),
        "failed": 0,
        "elapsed_sec": elapsed_sec,
    }
    render_performance_evaluation_cards("generic_batch", meta_batch, df_batch, [])

    feat_cols = list(rules.keys())
    tot_nodes, avg_nodes, df_sum = stats.summarize_generic_batch(df_batch, rules)

    st.markdown(f'<div class="kpi-section-label">Tổng quan nhóm chương trình — {html.escape(EXTENSIBLE_DOMAINS[domain_key]["short"])}</div>', unsafe_allow_html=True)
    s1, s2, s3, s4 = st.columns(4)
    with s1:
        st.markdown(f'<div class="summary-card"><div class="lbl">Số chương trình đã phân tích</div><div class="num">{len(df_batch)}</div></div>', unsafe_allow_html=True)
    with s2:
        st.markdown(f'<div class="summary-card"><div class="lbl">Số quy tắc đặc trưng</div><div class="num">{len(feat_cols)}</div></div>', unsafe_allow_html=True)
    with s3:
        st.markdown(f'<div class="summary-card"><div class="lbl">Tổng số nút cấu trúc tìm thấy</div><div class="num">{tot_nodes}</div></div>', unsafe_allow_html=True)
    with s4:
        st.markdown(f'<div class="summary-card"><div class="lbl">Trung bình nút / chương trình</div><div class="num">{avg_nodes}</div></div>', unsafe_allow_html=True)

    c_tbl, c_cht = st.columns([1.3, 1], gap="medium")
    with c_tbl:
        with st.container(border=True):
            st.markdown('<div class="chart-title">Bảng tổng hợp đặc trưng toàn nhóm</div>', unsafe_allow_html=True)
            st.dataframe(df_sum, use_container_width=True, hide_index=True)
    with c_cht:
        with st.container(border=True):
            st.markdown('<div class="chart-title">Biểu đồ tổng số lần xuất hiện</div>', unsafe_allow_html=True)
            chart = _build_horizontal_feature_chart(
                df=df_sum,
                y_col="Tên đặc trưng",
                x_col="Tổng",
                y_order=df_sum["Tên đặc trưng"].tolist(),
                x_title="Tổng số lần xuất hiện",
                color_hex="#007DA8",
                tooltip_cols=["Tên đặc trưng", "Tổng", "Trung bình", "Lớn nhất", "Mô tả"],
                height=max(len(df_sum) * 38 + 56, 210),
                is_integer=True,
            )
            st.altair_chart(chart, use_container_width=True)


def render_generic_domain_nodes_panel(record: dict, domain_key: str):
    """Hiển thị danh sách chi tiết từng nút AST tìm thấy của miền mở rộng."""
    rules = get_active_generic_rules(domain_key)
    if not rules:
        st.info("Chưa có quy tắc nút cú pháp nào được cấu hình.")
        return

    _, matched_nodes, _ = extract_generic_ast_and_nodes(record["code"], rules)
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(f'<div class="summary-card"><div class="lbl">Miền cấu trúc đang chọn</div><div class="num" style="font-size:1.05rem !important;">{html.escape(EXTENSIBLE_DOMAINS[domain_key]["short"])}</div></div>', unsafe_allow_html=True)
    with c2:
        st.markdown(f'<div class="summary-card"><div class="lbl">Tổng số nút tìm thấy</div><div class="num">{len(matched_nodes)}</div></div>', unsafe_allow_html=True)
    with c3:
        max_d = max((m["depth"] for m in matched_nodes), default=0)
        st.markdown(f'<div class="summary-card"><div class="lbl">Độ sâu tối đa trên cây AST</div><div class="num">{max_d}</div></div>', unsafe_allow_html=True)

    with st.expander(f"Đối chiếu nhanh mã nguồn gốc: {record['filename']}", expanded=False):
        st.code(record["code"], language="c", line_numbers=True)

    if matched_nodes:
        df_nodes = pd.DataFrame([
            {
                "STT": i,
                "Dòng": m["line"],
                "Tên đặc trưng": m["feature"],
                "Loại nút AST": m["node_type"],
                "Độ sâu AST": m["depth"],
                "Trích đoạn mã nguồn": m["snippet"],
                "Mô tả": m["description"],
            }
            for i, m in enumerate(matched_nodes, 1)
        ])
        st.dataframe(df_nodes, use_container_width=True, hide_index=True, height=calc_table_height(len(df_nodes), 540))
    else:
        st.info(f"Chương trình `{record['filename']}` không chứa nút cấu trúc nào thuộc miền **{EXTENSIBLE_DOMAINS[domain_key]['short']}**.")


def render_single_file_conditions(record: dict):
    """Hiển thị tóm tắt và bảng chi tiết từng biểu thức điều kiện của 1 chương trình."""
    raw_conds = record["raw_conditions"]
    feats = record["features"]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(f'<div class="summary-card"><div class="lbl">Tổng biểu thức điều kiện</div><div class="num">{len(raw_conds)}</div></div>', unsafe_allow_html=True)
    with c2:
        st.markdown(f'<div class="summary-card"><div class="lbl">Điều kiện đơn / ghép</div><div class="num">{feats.get("simple_condition_count", 0)} / {feats.get("compound_condition_count", 0)}</div></div>', unsafe_allow_html=True)
    with c3:
        st.markdown(f'<div class="summary-card"><div class="lbl">Độ sâu lồng lớn nhất</div><div class="num">{feats.get("max_nesting_depth", 0)}</div></div>', unsafe_allow_html=True)
    with c4:
        st.markdown(f'<div class="summary-card"><div class="lbl">Hằng số (phân biệt)</div><div class="num">{feats.get("constant_count", 0)} ({feats.get("unique_constant_count", 0)})</div></div>', unsafe_allow_html=True)

    # Tách hàng 4 thẻ điều kiện khỏi khung đối chiếu; chỉnh --metric-expander-gap trong CSS.
    with st.container(key="conditions_preview_spacing"), st.expander(f"Đối chiếu nhanh mã nguồn gốc: {record['filename']}", expanded=False):
        st.code(record["code"], language="c", line_numbers=True)

    if raw_conds:
        cond_df = pd.DataFrame([
            {
                "STT": i,
                "Dòng": r["line"],
                "Loại cấu trúc": r["type"],
                "Độ sâu": r["depth"],
                "Phân loại": "Ghép" if r.get("is_compound") else "Đơn",
                "Biểu thức điều kiện": r["expression"],
                "Toán tử so sánh": ", ".join(r["comparison_operators"]) or "—",
                "Toán tử logic": ", ".join(r["logical_operators"]) or "—",
                "Hằng số": ", ".join(r["constants"]) or "—",
            }
            for i, r in enumerate(raw_conds, 1)
        ])
        st.dataframe(cond_df, use_container_width=True, hide_index=True, height=calc_table_height(len(cond_df), 540))
    else:
        st.info(f"Chương trình `{record['filename']}` không chứa biểu thức điều kiện nào (`if`, `else-if`, `?:`).")


def render_corpus_visualizations(
    fdf: pd.DataFrame,
    df_all: pd.DataFrame,
    recs_scope: list[dict] | None = None,
    mode_name: str = "",
):
    """Hiển thị biểu đồ thống kê tập chương trình theo bài toán, loại rẽ nhánh và trạng thái chấm."""
    if len(fdf) == 0:
        st.info("Không có bản ghi nào khớp bộ lọc hiện tại để hiển thị biểu đồ.")
        return

    # Chuẩn bị dữ liệu 5 đặc trưng nâng cao theo đúng tập fdf đang lọc
    valid_adv_list: list[dict] = []
    if st.session_state.get("enable_advanced_features", True) and recs_scope:
        fdf_ids = set(fdf["submission_id"].astype(str).tolist())
        valid_adv_list = [
            r["advanced_features"]
            for r in recs_scope
            if str(r.get("submission_id")) in fdf_ids and r.get("advanced_features")
        ]

    has_adv_chart = len(valid_adv_list) > 0
    total_grp_cnt = len(FEATURE_GROUPS) + (1 if has_adv_chart else 0)
    chart_heading = (
        f"#### Biểu đồ thống kê {total_grp_cnt} nhóm đặc trưng (22 bắt buộc và 5 nâng cao)"
        if has_adv_chart
        else f"#### Biểu đồ thống kê {len(FEATURE_GROUPS)} nhóm đặc trưng (22 đặc trưng)"
    )
    st.markdown(chart_heading)

    metric_opt = render_choice_buttons(
        "Chỉ số hiển thị trên trục ngang:",
        options=["Tổng hợp toàn nhóm", "Trung bình mỗi chương trình"],
        horizontal=True,
        key="m3_group_chart_metric",
    )
    use_mean = metric_opt.startswith("Trung bình")

    group_data_map = {
        (title if title == stats.ADVANCED_GROUP_TITLE else clean_group_chart_title(title)): data
        for title, data in stats.build_corpus_group_data(
            fdf, use_mean, valid_adv_list
        ).items()
    }

    render_feature_group_horizontal_charts(
        group_data_map=group_data_map,
        x_col="Giá trị",
        x_title="Trung bình / chương trình" if use_mean else "Giá trị tổng hợp (độ sâu/chuỗi lấy lớn nhất)",
        tooltip_cols=["Tên đặc trưng", "Tổng", "Trung bình", "Lớn nhất", "Mô tả quy tắc tính"],
        is_integer=not use_mean,
    )

    st.markdown("#### Biểu đồ phân bố chuyên sâu toàn tập dữ liệu")
    row_ex1, row_ex2 = st.columns(2)

    with row_ex1:
        with st.container(border=True):
            st.markdown('<div class="chart-title">Phân bố độ sâu lồng nhau</div>', unsafe_allow_html=True)
            st.markdown('<div class="chart-sub">Số lượng và tỷ lệ (%) chương trình theo từng cấp độ lồng nhau</div>', unsafe_allow_html=True)

            depth_counts = stats.depth_distribution(fdf)

            chart_d = _build_bar_chart(
                df=depth_counts,
                x_col="Độ sâu",
                y_col="Số chương trình",
                x_title="Độ sâu lồng nhau (cấp)",
                y_title="Số lượng chương trình",
                x_order=depth_counts["Độ sâu"].tolist(),
                color_hex="#007DA8",
                label_col="Nhãn",
                tooltip_cols=["Độ sâu", "Số chương trình", "Tỷ lệ (%)"],
                height=260,
            )
            st.altair_chart(chart_d, use_container_width=True)

    with row_ex2:
        with st.container(border=True):
            st.markdown('<div class="chart-title">Tỷ lệ điều kiện đơn và điều kiện ghép</div>', unsafe_allow_html=True)
            st.markdown('<div class="chart-sub">So sánh số lượng và tỷ lệ (%) giữa biểu thức điều kiện đơn và ghép</div>', unsafe_allow_html=True)

            cond_type_df = stats.condition_distribution(fdf)
            chart_ct = _build_bar_chart(
                df=cond_type_df,
                x_col="Loại điều kiện",
                y_col="Số lượng",
                x_title=None,
                y_title="Số biểu thức điều kiện",
                x_order=["Điều kiện đơn", "Điều kiện ghép"],
                color_col="Loại điều kiện",
                color_domain=["Điều kiện đơn", "Điều kiện ghép"],
                color_range=["#007DA8", "#BE7721"],
                label_col="Nhãn",
                tooltip_cols=["Loại điều kiện", "Số lượng", "Tỷ lệ (%)"],
                height=260,
            )
            st.altair_chart(chart_ct, use_container_width=True)

    with st.expander("Xem bảng số liệu chi tiết 5 nhóm (22 đặc trưng)", expanded=False):
        render_merged_detail_table_corpus(fdf)

    if fdf["problem_id"].nunique() > 1:
        with st.container(border=True):
            st.markdown('<div class="chart-title">Phân bố đặc trưng trung bình theo từng bài toán</div>', unsafe_allow_html=True)
            chosen_feat_key = st.selectbox(
                "Chọn đặc trưng muốn so sánh giữa các bài toán:",
                options=list(FEATURE_NAMES),
                format_func=lambda k: f"{k} — {FEATURE_DESCRIPTIONS.get(k, '')}",
                key="m3_prob_chart_feat",
            )
            prob_agg = stats.problem_feature_means(fdf, chosen_feat_key)
            chart_p = _build_bar_chart(
                df=prob_agg,
                x_col="Bài toán",
                y_col="Trung bình",
                x_title="Mã bài toán",
                y_title=f"Trung bình / bài ({chosen_feat_key})",
                x_order=prob_agg["Bài toán"].tolist(),
                color_hex="#007DA8",
                tooltip_cols=["Bài toán", "Trung bình"],
                height=275,
            )
            st.altair_chart(chart_p, use_container_width=True)

        with st.expander("Thống kê trung bình theo từng bài toán", expanded=False):
            p_df = stats.problem_summary(fdf)
            st.dataframe(p_df, use_container_width=True, hide_index=True, height=calc_table_height(len(p_df), 460))

    if mode_name == "corpus_1200" and "branching_type" in fdf.columns and fdf["branching_type"].notna().any():
        with st.container(border=True):
            st.markdown('<div class="chart-title">Phân bố đặc trưng trung bình theo nhóm bài toán (branching_type)</div>', unsafe_allow_html=True)
            branch_feat = st.selectbox(
                "Chọn đặc trưng muốn so sánh giữa các loại rẽ nhánh:",
                options=list(FEATURE_NAMES),
                format_func=lambda k: f"{k} — {FEATURE_DESCRIPTIONS.get(k, '')}",
                key="m3_branch_chart_feat",
            )
            branch_agg = stats.branching_feature_means(fdf, branch_feat)
            chart_branch = _build_bar_chart(
                df=branch_agg,
                x_col="Nhóm bài toán",
                y_col="Trung bình",
                x_title="Nhóm bài toán (branching_type)",
                y_title=f"Trung bình / bài ({branch_feat})",
                x_order=branch_agg["Nhóm bài toán"].tolist(),
                color_hex="#007DA8",
                tooltip_cols=["Nhóm bài toán", "Trung bình"],
                height=275,
                fractional_axis=True,
            )
            st.altair_chart(chart_branch, use_container_width=True)

        with st.expander("Thống kê trung bình theo loại rẽ nhánh", expanded=False):
            b_df = stats.branching_summary(fdf)
            st.dataframe(b_df, use_container_width=True, hide_index=True, height=calc_table_height(len(b_df), 460))

    if set(fdf["status"].unique()) >= {"Accepted", "Wrong Answer"}:
        with st.container(border=True):
            st.markdown('<div class="chart-title">So sánh trung bình đặc trưng giữa nhóm bài đạt và bài sai kết quả</div>', unsafe_allow_html=True)
            status_feat = st.selectbox(
                "Chọn đặc trưng muốn so sánh giữa bài đạt và bài sai kết quả:",
                options=list(FEATURE_NAMES),
                format_func=lambda k: f"{k} — {FEATURE_DESCRIPTIONS.get(k, '')}",
                key="m3_status_chart_feat",
            )
            ac_wa_df, _ = stats.status_comparison_chart_data(fdf, selected_keys=[status_feat])
            chart_ac_wa = _build_bar_chart(
                df=ac_wa_df,
                x_col="Trạng thái",
                y_col="Trung bình",
                x_title="Trạng thái chấm bài",
                y_title=f"Trung bình / bài ({status_feat})",
                x_order=["Bài đạt", "Bài sai kết quả"],
                color_col="Trạng thái",
                color_domain=["Bài đạt", "Bài sai kết quả"],
                color_range=["#1E3A8A", "#DC2626"],
                tooltip_cols=["Đặc trưng", "Trạng thái", "Trung bình"],
                height=275,
                fractional_axis=True,
            )
            st.altair_chart(chart_ac_wa, use_container_width=True)

        with st.expander("Thống kê mô tả giữa nhóm bài đạt và bài sai kết quả", expanded=False):
            cmp_st = stats.status_comparison_table(fdf)
            st.dataframe(cmp_st, use_container_width=True, hide_index=True)


def merge_ast_toolbar(html_code: str, show_legend: bool = True) -> str:
    """Gộp chú giải màu vào thanh điều khiển sẵn có trong iframe AST.

    Không sửa SVG, kích thước vùng cây, zoom hay JavaScript. CSS của iframe
    được đọc từ vùng AST_TOOLBAR_CSS trong app/style.css để dễ tự chỉnh.
    """
    if '<div id="toolbar">' not in html_code:
        return html_code  # Giữ tương thích nếu bộ vẽ có cấu trúc HTML khác.
    if show_legend:
        legend = (
            '<span class="ast-toolbar-legend" aria-label="Chú giải màu nút AST">'
            '<span><i class="legend-swatch branch-swatch"></i><b>Cam:</b> nhánh điều kiện</span>'
            '<span><i class="legend-swatch expression-swatch"></i><b>Xanh dương:</b> biểu thức</span>'
            '<span><i class="legend-swatch leaf-swatch"></i><b>Xanh lá:</b> nút lá</span>'
            '</span>'
        )
        # Chèn sau số nút và trước các nút zoom, trong cùng một toolbar.
        toolbar_at = html_code.index('<div id="toolbar">')
        info_end = html_code.find('</span>', toolbar_at)
        if info_end >= 0:
            info_end += len('</span>')
            html_code = html_code[:info_end] + legend + html_code[info_end:]

    # CSS của trang cha không tự truyền vào iframe. Đọc đúng phần dành cho AST,
    # đồng thời lấy các biến khoảng cách từ :root để người dùng chỉ chỉnh một file.
    css_text = UI_STYLE_FILE.read_text(encoding="utf-8")
    start_mark = '/* AST_TOOLBAR_CSS_BEGIN */'
    end_mark = '/* AST_TOOLBAR_CSS_END */'
    if start_mark in css_text and end_mark in css_text:
        toolbar_css = css_text.split(start_mark, 1)[1].split(end_mark, 1)[0]
        variable_css = []
        for name, default in (("--ast-toolbar-item-gap", "8px"),
                              ("--ast-legend-item-gap", "10px")):
            value = re.search(r"(?m)^\s*" + re.escape(name) + r"\s*:\s*([0-9]+(?:\.[0-9]+)?px)\s*;", css_text)
            variable_css.append(f"{name}: {value.group(1) if value else default};")
        iframe_style = '<style>:root{' + ''.join(variable_css) + '}' + toolbar_css + '</style>'
        html_code = html_code.replace('</head>', iframe_style + '</head>', 1)
    return html_code


def render_ast_view(curr_rec: dict):
    """Đọc cây cú pháp từ bộ phân tích, cho chọn nhánh và tùy chọn hiển thị rồi nhúng bộ vẽ SVG nội bộ."""
    source_bytes = curr_rec["code"].encode("utf-8")
    tree = parse_source_code(source_bytes)
    root = tree.root_node

    # Lấy các nhánh từ cùng cây cú pháp, không sửa cấu trúc hoặc đếm lại đặc trưng.
    branch_items = collect_ast_branches(root, source_bytes)
    branch_map = {strip_icons(item["label"]): item["node"] for item in branch_items}
    all_labels = list(branch_map.keys())

    # Khóa riêng cho nội dung và tên tệp giúp tránh giữ nhầm nhánh khi đổi chương trình.
    code_sig = hashlib.md5(source_bytes).hexdigest()[:8]
    file_branch_key = f"ast_branches_{curr_rec['submission_id']}_{curr_rec['filename']}_{code_sig}"
    if file_branch_key not in st.session_state:
        st.session_state[file_branch_key] = [all_labels[0]] if all_labels else []

    ctrl_col1, ctrl_col2, ctrl_col3 = st.columns([2.6, 1.2, 1.2], vertical_alignment="bottom")

    with ctrl_col1:
        current_selected = [lbl for lbl in st.session_state[file_branch_key] if lbl in branch_map]
        popover_key = f"popover_{file_branch_key}"

        # Giữ nhãn và key cố định để popover không bị tạo lại khi chọn nhánh.
        def select_all_tree():
            st.session_state[file_branch_key] = [all_labels[0]] if all_labels else []
            for idx in range(len(all_labels)):
                st.session_state[f"chk_{file_branch_key}_{idx}"] = (idx == 0)

        def clear_branch_selection():
            st.session_state[file_branch_key] = []
            for idx in range(len(all_labels)):
                st.session_state[f"chk_{file_branch_key}_{idx}"] = False

        with st.popover(
            "Chọn nhánh AST muốn xem",
            key=popover_key,
            on_change="rerun",
            use_container_width=True,
        ):
            st.caption("Tích chọn nhánh cần xem. Nhấn lại mũi tên hoặc nhấn ra ngoài để đóng.")
            q1, q2 = st.columns(2)
            with q1:
                st.button("Xem toàn bộ cây AST", key=f"all_{file_branch_key}",
                          on_click=select_all_tree, use_container_width=True)
            with q2:
                st.button("Bỏ chọn tất cả", key=f"clr_{file_branch_key}",
                          on_click=clear_branch_selection, use_container_width=True)

            new_selected = []
            for idx, lbl in enumerate(all_labels):
                chk_key = f"chk_{file_branch_key}_{idx}"
                if chk_key not in st.session_state:
                    st.session_state[chk_key] = lbl in current_selected
                if st.checkbox(lbl, key=chk_key):
                    new_selected.append(lbl)

            # Checkbox tự kích hoạt rerun; không gọi rerun thêm lần nữa.
            st.session_state[file_branch_key] = new_selected
            if all_labels and all_labels[0] in new_selected:
                st.caption("Đang xem toàn bộ cây AST")
            else:
                st.caption(f"Đang chọn {len(new_selected)} nhánh AST")

    with ctrl_col2:
        with st.popover("Tùy chỉnh hiển thị sơ đồ", use_container_width=True):
            show_fields_opt = st.checkbox("Hiển thị nhãn trường cú pháp", value=True)
            highlight_nodes_opt = st.checkbox("Tô màu phân biệt nhóm nút", value=True)
            hide_comments_opt = st.checkbox("Ẩn nút chú thích", value=True)
            # Chỉ đổi hướng trình bày, không thay đổi các nút hay cấu trúc Tree-sitter.
            layout_opt = st.selectbox(
                "Hướng bố trí cây",
                options=["Từ trên xuống", "Từ trái sang phải", "Phân cấp gọn (dạng danh sách)"],
                key=f"ast_graph_layout_{file_branch_key}",
            )

    with ctrl_col3:
        with st.popover(f"Xem nhanh mã nguồn ({curr_rec['filename']})", use_container_width=True):
            st.code(curr_rec["code"], language="c", line_numbers=True)

    selected_branch_labels = [lbl for lbl in st.session_state[file_branch_key] if lbl in branch_map]
    if selected_branch_labels:
        nodes_to_render = (
            [root]
            if all_labels[0] in selected_branch_labels
            else [branch_map[lbl] for lbl in selected_branch_labels]
        )
        try:
            render_ast_html = load_local_ast_renderer()
            html_code = render_ast_html(
                nodes_to_render, source_bytes,
                show_fields=show_fields_opt,
                highlight=highlight_nodes_opt,
                hide_comments=hide_comments_opt,
                filename=curr_rec["submission_id"] or "ast_diagram",
                orientation={
                    "Phân cấp gọn (dạng danh sách)": "compact",
                    "Từ trên xuống": "vertical",
                    "Từ trái sang phải": "horizontal",
                }[layout_opt],
            )
            # Gộp chú giải với số nút và công cụ zoom/tải, giữ nguyên cây SVG.
            html_code = merge_ast_toolbar(html_code, show_legend=highlight_nodes_opt)
            # Giữ nguyên chiều cao khung xem cây 850px và các tùy chọn zoom.
            components.html(html_code, height=850, scrolling=False)
        except (ValueError, TypeError, OSError, KeyError) as exc:
            # Bản cập nhật thiếu file hoặc cây quá lớn: vẫn xem được cú pháp dạng văn bản.
            st.warning(f"Không thể vẽ sơ đồ AST: {exc}")
            with st.expander("Xem cây cú pháp dạng văn bản", expanded=True):
                st.code("\n\n".join(str(node) for node in nodes_to_render), language="text")
    else:
        st.markdown(
            """
            <div style="height: 450px; border: 1.5px dashed #CBD5E1; border-radius: 8px; background: #FFFFFF; display: flex; flex-direction: column; justify-content: center; align-items: center; color: #475569;">
                <p style="font-size: 1rem; font-weight: 600; color: #0F172A; margin-bottom: 6px;">Chưa có nhánh AST nào được chọn hiển thị</p>
                <p style="font-size: 0.88rem; color: #64748b; margin: 0;">Hãy nhấn vào mục chọn nhánh AST phía trên để chọn toàn bộ cây hoặc từng nhánh điều kiện.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_app_shell_header(current_step: int, active_domain: str, source_summary: str, has_data: bool):
    """Thanh tên đề tài và tiến trình. Không dùng hình logo hoặc tài nguyên từ website mẫu."""
    steps = [
        (1, "Nạp dữ liệu", "Chọn miền và nguồn mã"),
        (2, "Phân tích cú pháp", "Cây AST và đặc trưng"),
        (3, "Xuất kết quả", "CSV và JSONL"),
    ]
    step_html = []
    for idx, (num, label, detail) in enumerate(steps):
        cls = "shell-step done" if num < current_step else "shell-step active" if num == current_step else "shell-step"
        circle_txt = "✓" if num < current_step else f"{num:02d}"
        step_html.append(
            f'<div class="{cls}"><span class="shell-step-circle">{circle_txt}</span>'
            f'<div><div class="shell-step-label">{label}</div><div class="shell-step-meta">{detail}</div></div></div>'
        )
        if idx < len(steps) - 1:
            step_html.append('<div class="shell-step-line"></div>')
    dot_cls = "shell-status-dot" if has_data else "shell-status-dot empty"
    status_txt = f"{EXTENSIBLE_DOMAINS[active_domain]['short']} · {source_summary}" if has_data else "Chưa nạp dữ liệu"
    st.markdown(
        f"""
        <div class="app-shell-header">
          <div class="shell-masthead">
            <div>
              <div class="shell-kicker">ĐỒ ÁN CHUYÊN NGÀNH</div>
              <div class="shell-brand-title">Trích xuất đặc trưng cấu trúc điều kiện trong chương trình C</div>
              <div class="shell-brand-sub">Công cụ phân tích tĩnh mã nguồn bằng Tree-sitter</div>
            </div>
            <div class="shell-status"><span class="{dot_cls}"></span><b>{html.escape(status_txt)}</b></div>
          </div>
          <div class="shell-stepper">{''.join(step_html)}</div>
        </div>
        """, unsafe_allow_html=True,
    )
    pages = {
        1: ("Chọn dữ liệu phân tích", "Chọn bộ đặc trưng và nguồn mã C. Sau khi nạp dữ liệu, chuyển sang bước phân tích.", "Cấu hình đầu vào"),
        2: ("Phân tích mã nguồn", "Chọn tệp cần xem; đối chiếu mã nguồn, cây cú pháp, đặc trưng và các biểu thức điều kiện.", "Không gian phân tích"),
        3: ("Xuất kết quả phân tích", "Chọn phạm vi dữ liệu và tải tệp kết quả để tiếp tục thống kê hoặc nghiên cứu.", "CSV / JSONL"),
    }
    title, desc, meta = pages[current_step]
    st.markdown(
        f'<div class="workspace-heading"><div><div class="workspace-kicker">BƯỚC {current_step:02d} / 03</div>'
        f'<div class="workspace-title">{title}</div><div class="workspace-desc">{desc}</div></div>'
        f'<div class="workspace-meta">{meta}</div></div>', unsafe_allow_html=True,
    )


def render_multi_features_panel(
    df_scope: pd.DataFrame,
    recs_scope: list[dict],
    mode_name: str,
    run_meta: dict,
    is_subset: bool,
):
    """Hiển thị thống kê và biểu đồ đặc trưng của nhóm tệp đã chọn hoặc cả tập dữ liệu."""
    if is_subset:
        if recs_scope:
            sub_elapsed_sec = sum(float(r.get("extract_ms", 0.0)) for r in recs_scope) / 1000.0
            passed_cnt = sum(1 for r in recs_scope if r["status"] == "PASS")
            meta_to_show = {
                "total": len(recs_scope),
                "success": len(recs_scope),
                "passed": passed_cnt,
                "failed": (len(recs_scope) - passed_cnt) if mode_name == "test_suite" else 0,
                "elapsed_sec": sub_elapsed_sec,
            }
        else:
            full_total = int(run_meta.get("total", len(df_scope)))
            full_elapsed = run_meta.get("elapsed_sec")
            est_elapsed = (float(full_elapsed) * len(df_scope) / full_total) if (full_elapsed and full_total > 0) else None
            meta_to_show = {
                "total": len(df_scope),
                "success": len(df_scope),
                "failed": 0,
                "elapsed_sec": est_elapsed,
            }
    else:
        meta_to_show = run_meta

    # 1. Đối chiếu đúng 22 đặc trưng và gộp kết quả với hiệu năng kiểm thử.
    standard = None
    if mode_name == "test_suite" and recs_scope:
        standard, feature_check_table = stats.standard_test_comparison(recs_scope)
    render_performance_evaluation_cards(mode_name, meta_to_show, df_scope, recs_scope, standard_test=standard)

    if standard is not None:
        with st.expander("Xem kết quả đối chiếu theo từng đặc trưng (22 đặc trưng)", expanded=False):
            st.caption(f"Đã đối chiếu {standard['checked']}/{standard['required']} giá trị. Giá trị thiếu đáp án hoặc thiếu kết quả được tính là chưa khớp.")
            st.dataframe(feature_check_table, use_container_width=True, hide_index=True, height=calc_table_height(len(feature_check_table), 820))

    if df_scope["problem_id"].nunique() > 1 or df_scope["status"].nunique() > 1:
        fc1, fc2 = st.columns(2)
        with fc1:
            sel_prob = st.selectbox(
                "Lọc theo mã bài toán:",
                options=["Tất cả"] + sorted(df_scope["problem_id"].unique().tolist()),
                key=f"m3_prob_flt_{'sub' if is_subset else 'all'}",
            )
        with fc2:
            raw_statuses = sorted(df_scope["status"].unique().tolist())
            sel_stat = st.selectbox(
                "Lọc theo trạng thái:",
                options=["Tất cả"] + raw_statuses,
                format_func=lambda s: "Tất cả" if s == "Tất cả" else translate_status_vi(s),
                key=f"m3_stat_flt_{'sub' if is_subset else 'all'}",
            )
        fdf = stats.filter_corpus(
            df_scope,
            problem_id=None if sel_prob == "Tất cả" else sel_prob,
            status=None if sel_stat == "Tất cả" else sel_stat,
        )
    else:
        fdf = df_scope

    values = stats.summarize_corpus(fdf)
    tot_struct_all = values["total_struct"]
    max_depth_all = values["max_depth"]
    tot_cmp_all = values["total_cmp"]
    tot_log_all = values["total_log"]
    tot_cond_all = values["condition_count"]
    tot_simp_all = values["simple_count"]
    tot_comp_all = values["compound_count"]

    st.markdown('<div class="kpi-section-label">Tổng quan đặc trưng cấu trúc điều kiện</div>', unsafe_allow_html=True)
    # Ở chế độ kiểm thử, số ca đã nằm trên hàng kết quả, không lặp lại.
    overview = [
        ("Tổng rẽ nhánh / độ sâu tối đa", f"{tot_struct_all} / {max_depth_all}"),
        ("Tổng toán tử so sánh", str(tot_cmp_all)),
        ("Tổng toán tử logic", str(tot_log_all)),
        ("Tổng biểu thức điều kiện", f"{tot_cond_all} ({tot_simp_all} đơn / {tot_comp_all} ghép)"),
    ]
    if mode_name == "test_suite":
        overview.append(("Tổng hằng số trong điều kiện", str(int(fdf["constant_count"].sum()))))
    else:
        overview.insert(0, ("Số chương trình C", f"{len(fdf)} / {len(df_scope)}"))
    for col, (label, value) in zip(st.columns(5), overview):
        with col:
            st.markdown(f'<div class="summary-card"><div class="lbl">{label}</div><div class="num">{value}</div></div>', unsafe_allow_html=True)

    if st.session_state.get("enable_advanced_features", True):
        render_advanced_5_cards_multi(recs_scope)

    render_corpus_visualizations(fdf, df_scope, recs_scope=recs_scope, mode_name=mode_name)

    if mode_name == "test_suite" and recs_scope:
        with st.expander("Xem kết quả từng ca kiểm thử", expanded=False):
            eval_rows = []
            for r in recs_scope:
                act_d = r["features"]
                eval_rows.append({
                    "Mã ca kiểm thử": r["submission_id"],
                    "Tên tệp": r["filename"],
                    "if_count": act_d["if_count"],
                    "else_if_count": act_d["else_if_count"],
                    "switch_count": act_d["switch_count"],
                    "ternary_count": act_d["ternary_count"],
                    "max_nesting_depth": act_d["max_nesting_depth"],
                    "condition_count": act_d["condition_count"],
                    "Kết quả đối chiếu": translate_status_vi(r["status"]),
                    "Ghi chú": r["branching_type"],
                })
            st.dataframe(pd.DataFrame(eval_rows), use_container_width=True, hide_index=True, height=calc_table_height(len(eval_rows), 480))


def render_multi_conditions_panel(
    recs_scope: list[dict],
    corpus_df_scope: pd.DataFrame | None,
    scope_count: int,
    key_prefix: str,
):
    """Hiển thị biểu thức điều kiện của nhiều tệp, có phạm vi và bộ lọc phù hợp."""
    if corpus_df_scope is not None:
        out_jsonl = Path("output/conditions.jsonl")
        if out_jsonl.exists():
            allowed_ids = set(corpus_df_scope["submission_id"].astype(str).tolist())
            all_conds = []
            for line in out_jsonl.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rec_j = json.loads(line)
                if str(rec_j.get("submission_id")) in allowed_ids:
                    all_conds.append(rec_j)
            cdf_cond = pd.DataFrame(all_conds)
        else:
            cdf_cond = pd.DataFrame()
    else:
        all_conds = []
        for r in recs_scope:
            for c in r["raw_conditions"]:
                all_conds.append({
                    "submission_id": r["submission_id"],
                    "problem_id": r["problem_id"],
                    "line": c["line"],
                    "type": c["type"],
                    "depth": c["depth"],
                    "expression": c["expression"],
                    "comparison_operators": c["comparison_operators"],
                    "logical_operators": c["logical_operators"],
                    "constants": c["constants"],
                })
        cdf_cond = pd.DataFrame(all_conds)

    if len(cdf_cond) > 0:
        values = stats.summarize_condition_records(cdf_cond, scope_count)
        tot_c, comp_c, simp_c, max_d = (
            values["total"], values["compound"], values["simple"], values["max_depth"]
        )

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            st.markdown(f'<div class="summary-card"><div class="lbl">Tổng biểu thức điều kiện</div><div class="num">{tot_c}</div></div>', unsafe_allow_html=True)
        with k2:
            st.markdown(f'<div class="summary-card"><div class="lbl">Điều kiện đơn / ghép</div><div class="num">{simp_c} / {comp_c}</div></div>', unsafe_allow_html=True)
        with k3:
            st.markdown(f'<div class="summary-card"><div class="lbl">Độ sâu lồng lớn nhất</div><div class="num">{max_d}</div></div>', unsafe_allow_html=True)
        with k4:
            st.markdown(f'<div class="summary-card"><div class="lbl">Trung bình điều kiện / chương trình</div><div class="num">{values["average"]}</div></div>', unsafe_allow_html=True)

        fc1, fc2 = st.columns(2)
        with fc1:
            p_opts = ["Tất cả"] + sorted(cdf_cond["problem_id"].unique().tolist())
            sel_cp = st.selectbox("Lọc theo mã bài toán:", options=p_opts, key=f"{key_prefix}_prob_flt")
        with fc2:
            t_opts = ["Tất cả"] + sorted(cdf_cond["type"].unique().tolist())
            sel_ct = st.selectbox("Lọc theo loại cấu trúc:", options=t_opts, key=f"{key_prefix}_type_flt")

        f_cond = cdf_cond.copy()
        if sel_cp != "Tất cả":
            f_cond = f_cond[f_cond["problem_id"] == sel_cp]
        if sel_ct != "Tất cả":
            f_cond = f_cond[f_cond["type"] == sel_ct]

        if len(f_cond) > 300:
            st.caption(
                f"Đang hiển thị 300 / {len(f_cond):,} biểu thức điều kiện đầu tiên để tối ưu tốc độ giao diện. "
                "Vào Bước 3 (Xuất kết quả) để tải đầy đủ tệp conditions.jsonl."
            )
        disp_df = pd.DataFrame([
            {
                "STT": i,
                "Mã bài": row["submission_id"],
                "Bài toán": row["problem_id"],
                "Dòng": row["line"],
                "Loại cấu trúc": row["type"],
                "Độ sâu": row["depth"],
                "Phân loại": "Ghép" if any(op in ("&&", "||") for op in row["logical_operators"]) else "Đơn",
                "Biểu thức điều kiện": row["expression"],
                "Toán tử so sánh": ", ".join(row["comparison_operators"]) or "—",
                "Toán tử logic": ", ".join(row["logical_operators"]) or "—",
                "Hằng số": ", ".join(row["constants"]) or "—",
            }
            for i, (_, row) in enumerate(f_cond.head(300).iterrows(), 1)
        ])
        st.dataframe(disp_df, use_container_width=True, hide_index=True, height=calc_table_height(len(disp_df), 540))
    else:
        st.info("Không có dữ liệu biểu thức điều kiện trong phạm vi đang chọn.")


def render_multi_export_panel(
    recs_scope: list[dict],
    corpus_df_scope: pd.DataFrame | None,
    is_subset: bool,
):
    """Tạo CSV và JSONL cho tập dữ liệu hoặc nhóm tệp đã chọn; chỉ giới hạn số dòng xem trước, không giới hạn dữ liệu tải xuống."""
    scope_lbl = f"nhóm {len(corpus_df_scope) if corpus_df_scope is not None else len(recs_scope)} tệp đang chọn" if is_subset else "toàn tập dữ liệu"
    file_suffix = f"_selected_{len(corpus_df_scope) if corpus_df_scope is not None else len(recs_scope)}" if is_subset else ""

    st.markdown(f"#### 1. Tệp `features.csv` ({scope_lbl})")
    include_adv_csv = False
    if corpus_df_scope is None and st.session_state.get("enable_advanced_features", True):
        include_adv_csv = st.checkbox(
            "Kèm 5 cột đặc trưng nâng cao vào tệp features.csv",
            value=False,
            key=f"chk_exp_adv_multi_{'sub' if is_subset else 'all'}",
        )

    if corpus_df_scope is not None:
        export_csv_df = corpus_df_scope.drop(columns=["branching_type"], errors="ignore")
    else:
        export_csv_df = pd.DataFrame([
            {
                "submission_id": r["submission_id"],
                "problem_id": r["problem_id"],
                "status": r["status"],
                **{k: r["features"][k] for k in FEATURE_NAMES},
                **({k: r.get("advanced_features", {}).get(k, 0) for k in RECOMMENDED_ADVANCED_FEATURES} if include_adv_csv else {}),
            }
            for r in recs_scope
        ])

    st.dataframe(export_csv_df.head(100), use_container_width=True, hide_index=True, height=calc_table_height(min(len(export_csv_df), 100), 460))
    st.download_button(
        f"Tải xuống features{file_suffix}.csv ({len(export_csv_df)} dòng)",
        data=export_csv_df.to_csv(index=False).encode("utf-8"),
        file_name=f"features{file_suffix}.csv",
        mime="text/csv",
        type="primary",
        key=f"dl_csv_{'sub' if is_subset else 'all'}_{len(export_csv_df)}",
    )

    st.markdown('<div class="compact-divider" role="separator"></div>', unsafe_allow_html=True)
    st.markdown(f"#### 2. Tệp `conditions.jsonl` ({scope_lbl})")
    if corpus_df_scope is not None:
        out_jsonl = Path("output/conditions.jsonl")
        if out_jsonl.exists():
            if is_subset:
                allowed_ids = set(corpus_df_scope["submission_id"].astype(str).tolist())
                matched_recs = []
                for line in out_jsonl.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    obj = json.loads(line)
                    if str(obj.get("submission_id")) in allowed_ids:
                        matched_recs.append(obj)
                preview_txt = "\n\n".join(format_json_like_guide(rec) for rec in matched_recs[:20])
                jsonl_bytes = "\n".join(json.dumps(rec, ensure_ascii=False) for rec in matched_recs).encode("utf-8")
                st.code(preview_txt if preview_txt else "// Không có biểu thức điều kiện", language="json")
                st.download_button(
                    f"Tải xuống conditions{file_suffix}.jsonl ({len(matched_recs)} bản ghi)",
                    data=jsonl_bytes,
                    file_name=f"conditions{file_suffix}.jsonl",
                    mime="application/jsonl",
                    type="primary",
                    key=f"dl_jsonl_sub_{len(matched_recs)}",
                )
            else:
                raw_lines = [json.loads(line) for line in out_jsonl.read_text(encoding="utf-8").splitlines()[:20] if line.strip()]
                preview_txt = "\n\n".join(format_json_like_guide(rec) for rec in raw_lines)
                st.code(preview_txt, language="json")
                st.download_button(
                    "Tải xuống toàn bộ conditions.jsonl",
                    data=out_jsonl.read_bytes(),
                    file_name="conditions.jsonl",
                    mime="application/jsonl",
                    type="primary",
                    key="dl_jsonl_all_corpus",
                )
        else:
            st.info("Chưa có tệp `output/conditions.jsonl`. Hãy quay lại Bước 1 và chạy trích xuất 1.200 bài trước.")
    else:
        all_std_conds = []
        for r in recs_scope:
            all_std_conds.extend(r["std_conditions"])
        preview_conds = all_std_conds[:30]
        pretty_display_text = "\n\n".join(format_json_like_guide(rec) for rec in preview_conds)
        jsonl_download_text = "\n".join(json.dumps(rec, ensure_ascii=False) for rec in all_std_conds)

        st.code(pretty_display_text if pretty_display_text else "// Không có biểu thức điều kiện", language="json")
        st.download_button(
            f"Tải xuống conditions{file_suffix}.jsonl ({len(all_std_conds)} bản ghi)",
            data=jsonl_download_text.encode("utf-8"),
            file_name=f"conditions{file_suffix}.jsonl",
            mime="application/jsonl",
            type="primary",
            key=f"dl_jsonl_{'sub' if is_subset else 'all'}_{len(all_std_conds)}",
        )


def render_generic_export_panel(sub_ids: list[str], domain_key: str):
    """Xuất đầy đủ tệp CSV và JSONL tương ứng với miền cấu trúc mở rộng đang chọn."""
    if len(sub_ids) > 150:
        with st.spinner(f"Đang tổng hợp dữ liệu xuất cho {len(sub_ids):,} chương trình C..."):
            df_batch, all_nodes, _ = compute_generic_domain_batch(sub_ids, domain_key)
    else:
        df_batch, all_nodes, _ = compute_generic_domain_batch(sub_ids, domain_key)
    dom_short = EXTENSIBLE_DOMAINS[domain_key]["short"]

    st.markdown(f"#### 1. Tệp `features_{domain_key}.csv` (miền {dom_short.lower()})")
    if len(df_batch) > 0:
        export_df = df_batch.drop(columns=["filename"], errors="ignore")
        st.dataframe(export_df.head(100), use_container_width=True, hide_index=True, height=calc_table_height(min(len(export_df), 100), 460))
        st.download_button(
            f"Tải xuống features_{domain_key}.csv ({len(export_df)} dòng)",
            data=export_df.to_csv(index=False).encode("utf-8"),
            file_name=f"features_{domain_key}.csv",
            mime="text/csv",
            type="primary",
            key=f"dl_ext_csv_{domain_key}_{len(export_df)}",
        )
    else:
        st.info("Không có dữ liệu để xuất CSV.")

    st.markdown('<div class="compact-divider" role="separator"></div>', unsafe_allow_html=True)
    st.markdown(f"#### 2. Tệp `nodes_{domain_key}.jsonl` (chi tiết nút cấu trúc tìm thấy)")
    preview_nodes = all_nodes[:25]
    pretty_txt = "\n\n".join(format_json_like_guide(rec) for rec in preview_nodes)
    jsonl_txt = "\n".join(json.dumps(rec, ensure_ascii=False) for rec in all_nodes)
    st.code(pretty_txt if pretty_txt else "// Không tìm thấy nút cấu trúc nào thuộc miền đang chọn", language="json")
    st.download_button(
        f"Tải xuống nodes_{domain_key}.jsonl ({len(all_nodes)} bản ghi)",
        data=jsonl_txt.encode("utf-8"),
        file_name=f"nodes_{domain_key}.jsonl",
        mime="application/jsonl",
        type="primary",
        key=f"dl_ext_jsonl_{domain_key}_{len(all_nodes)}",
    )


# ================= KHỞI TẠO TRẠNG THÁI ỨNG DỤNG =================
def _empty_tab_state() -> dict:
    """Tạo trạng thái rỗng dùng cho mỗi nguồn mã để không lẫn dữ liệu giữa các tab."""
    return {
        "records": [],
        "corpus_df": None,
        "mode_name": "",
        "elapsed_sec": 0.0,
        "run_meta": {},
        "selected_sub_id": "",
        "selected_sub_ids": [],
    }


# Trạng thái quy trình, miền đặc trưng và tùy chọn nâng cao qua mỗi lần Streamlit chạy lại.
if "workflow_step" not in st.session_state:
    st.session_state.workflow_step = 1
if "active_domain" not in st.session_state:
    st.session_state.active_domain = "conditional"
if "enable_advanced_features" not in st.session_state:
    st.session_state.enable_advanced_features = True
if "custom_json_rules" not in st.session_state:
    st.session_state.custom_json_rules = {
        "if_count": ("if_statement", "Câu lệnh if"),
        "for_count": ("for_statement", "Vòng lặp for"),
        "while_count": ("while_statement", "Vòng lặp while"),
        "call_count": ("call_expression", "Lời gọi hàm"),
    }
if "active_view" not in st.session_state:
    st.session_state.active_view = "code"
if "m1_active_source_tab" not in st.session_state:
    st.session_state.m1_active_source_tab = "tab1"

# Dữ liệu phân tích đang hoạt động và lựa chọn tệp dùng chung cho bước 2, 3.
if "active_records" not in st.session_state:
    st.session_state.active_records = []
if "active_corpus_df" not in st.session_state:
    st.session_state.active_corpus_df = None
if "active_mode_name" not in st.session_state:
    st.session_state.active_mode_name = ""
if "active_elapsed_sec" not in st.session_state:
    st.session_state.active_elapsed_sec = 0.0
if "active_run_meta" not in st.session_state:
    st.session_state.active_run_meta = {}
if "selected_sub_id" not in st.session_state:
    st.session_state.selected_sub_id = ""
if "selected_sub_ids" not in st.session_state:
    st.session_state.selected_sub_ids = []
if "left_select_mode" not in st.session_state:
    st.session_state.left_select_mode = "Chọn 1 tệp"
if "multi_chk_ver" not in st.session_state:
    st.session_state.multi_chk_ver = 0

# Mỗi cách nạp mã có trạng thái riêng, tránh trộn dữ liệu giữa các tab.
if "m1_tab_states" not in st.session_state:
    st.session_state.m1_tab_states = {
        "tab1": _empty_tab_state(),
        "tab2": _empty_tab_state(),
        "tab3": _empty_tab_state(),
    }

# Các khóa phiên để làm mới widget, lưu nội dung nhập và phân trang corpus.
if "tab1_uploader_ver" not in st.session_state:
    st.session_state.tab1_uploader_ver = 0
if "tab2_sub_states" not in st.session_state:
    st.session_state.tab2_sub_states = {}
if "tab3_text" not in st.session_state:
    st.session_state.tab3_text = ""
if "corp_page" not in st.session_state:
    st.session_state.corp_page = 1


def sync_tab_to_active(tab_key: str, reset_view_to_code: bool = False) -> None:
    """Đưa trạng thái của nguồn đang chọn sang không gian phân tích chung, tùy chọn quay về mục mã nguồn."""
    st_data = st.session_state.m1_tab_states.get(tab_key, _empty_tab_state())
    st.session_state.active_records = st_data["records"]
    st.session_state.active_corpus_df = st_data["corpus_df"]
    st.session_state.active_mode_name = st_data["mode_name"]
    st.session_state.active_elapsed_sec = st_data["elapsed_sec"]
    st.session_state.active_run_meta = st_data["run_meta"]
    st.session_state.selected_sub_id = st_data["selected_sub_id"]
    st.session_state.selected_sub_ids = list(
        st_data.get("selected_sub_ids") or ([st_data["selected_sub_id"]] if st_data["selected_sub_id"] else [])
    )
    if reset_view_to_code:
        st.session_state.active_view = "code"


def update_selected_submission(sub_id: str) -> None:
    """Cập nhật một mã bài nộp được chọn trong danh sách tệp và đồng bộ lựa chọn."""
    active_tab = st.session_state.m1_active_source_tab
    st.session_state.selected_sub_id = sub_id
    st.session_state.m1_tab_states[active_tab]["selected_sub_id"] = sub_id
    if active_tab == "tab2":
        choice = st.session_state.get("tab2_dataset_radio", "")
        sub_key = choice[:2] if choice else ""
        if sub_key in st.session_state.tab2_sub_states:
            st.session_state.tab2_sub_states[sub_key]["selected_sub_id"] = sub_id


def update_selected_submissions_multi(sub_ids: list[str]) -> None:
    """Đồng bộ danh sách mã bài nộp được chọn khi phân tích nhiều tệp."""
    seen = set()
    cleaned = []
    for s in sub_ids:
        if s not in seen:
            seen.add(s)
            cleaned.append(s)
    active_tab = st.session_state.m1_active_source_tab
    st.session_state.selected_sub_ids = cleaned
    st.session_state.m1_tab_states[active_tab]["selected_sub_ids"] = cleaned
    if cleaned and st.session_state.selected_sub_id not in cleaned:
        st.session_state.selected_sub_id = cleaned[0]
        st.session_state.m1_tab_states[active_tab]["selected_sub_id"] = cleaned[0]
    if active_tab == "tab2":
        choice = st.session_state.get("tab2_dataset_radio", "")
        sub_key = choice[:2] if choice else ""
        if sub_key in st.session_state.tab2_sub_states:
            st.session_state.tab2_sub_states[sub_key]["selected_sub_ids"] = cleaned
            if cleaned:
                st.session_state.tab2_sub_states[sub_key]["selected_sub_id"] = st.session_state.selected_sub_id


def toggle_multi_sub_id(sid: str, chk_key: str) -> None:
    """Bật hoặc tắt một bài nộp trong danh sách nhiều tệp theo giá trị checkbox."""
    checked = bool(st.session_state.get(chk_key, False))
    cur = list(st.session_state.selected_sub_ids)
    if checked:
        if sid not in cur:
            cur.append(sid)
    else:
        cur = [x for x in cur if x != sid]
    update_selected_submissions_multi(cur)


def delete_single_uploaded_file(sub_id: str) -> None:
    """Xóa một bản ghi tải lên và cập nhật trạng thái lựa chọn, chỉ thao tác dữ liệu phiên làm việc."""
    t1 = st.session_state.m1_tab_states["tab1"]
    rem = [r for r in t1["records"] if r["submission_id"] != sub_id]
    if not rem:
        st.session_state.m1_tab_states["tab1"] = _empty_tab_state()
    else:
        rem_ids = [r["submission_id"] for r in rem]
        tot_elapsed = sum(float(r.get("extract_ms", 0.0)) for r in rem) / 1000.0
        new_sel = t1["selected_sub_id"] if t1["selected_sub_id"] in rem_ids else rem_ids[0]
        new_multi = [x for x in t1.get("selected_sub_ids", []) if x in rem_ids]
        if not new_multi:
            new_multi = [new_sel]
        st.session_state.m1_tab_states["tab1"] = {
            "records": rem,
            "corpus_df": None,
            "mode_name": "upload",
            "elapsed_sec": tot_elapsed,
            "run_meta": {
                "total": len(rem),
                "success": len(rem),
                "failed": 0,
                "elapsed_sec": tot_elapsed,
            },
            "selected_sub_id": new_sel,
            "selected_sub_ids": new_multi,
        }
    st.session_state.multi_chk_ver += 1
    if st.session_state.m1_active_source_tab == "tab1":
        sync_tab_to_active("tab1")


def clear_all_uploaded_files() -> None:
    """Xóa danh sách tệp đã tải lên trong phiên làm việc và làm mới widget upload."""
    st.session_state.tab1_uploader_ver += 1
    st.session_state.m1_tab_states["tab1"] = _empty_tab_state()
    st.session_state.multi_chk_ver += 1
    if st.session_state.m1_active_source_tab == "tab1":
        sync_tab_to_active("tab1")


def describe_active_source() -> str:
    """Tạo nhãn mô tả nguồn dữ liệu hiện tại để hiển thị trên thanh đầu trang."""
    mode = st.session_state.active_mode_name
    cdf = st.session_state.active_corpus_df
    recs = st.session_state.active_records
    if mode == "upload" and recs:
        return f"Tải từ máy ({len(recs)} tệp)"
    if mode == "single_sample" and recs:
        return f"{recs[0]['filename']}"
    if mode == "test_suite" and recs:
        passed = sum(1 for r in recs if r["status"] == "PASS")
        return f"Kiểm thử ({passed}/{len(recs)} đạt)"
    if mode == "corpus_1200" and cdf is not None:
        return f"CodeNet ({len(cdf)} bài)"
    if mode == "custom" and recs:
        return "ma_nguon_tu_nhap.c"
    return "Chưa nạp dữ liệu"


def _get_loaded_count() -> int:
    """Đếm số chương trình đang nạp từ bản ghi riêng lẻ hoặc bảng corpus."""
    if st.session_state.active_corpus_df is not None:
        return len(st.session_state.active_corpus_df)
    return len(st.session_state.active_records)


def _go_to_step(step_num: int, reset_view: bool = False):
    """Cập nhật bước hiện tại của quy trình ba bước và tùy chọn đặt lại trang con phân tích."""
    st.session_state.workflow_step = step_num
    if reset_view:
        st.session_state.active_view = "code"


if _get_loaded_count() == 0 and st.session_state.workflow_step > 1:
    st.session_state.workflow_step = 1


# ==============================================================================
# THANH TIÊU ĐỀ TÍCH HỢP TIẾN TRÌNH 3 BƯỚC
# ==============================================================================
render_app_shell_header(
    current_step=st.session_state.workflow_step,
    active_domain=st.session_state.active_domain,
    source_summary=describe_active_source(),
    has_data=(_get_loaded_count() > 0),
)


# ==============================================================================
# BƯỚC 1: CẤU HÌNH BỘ ĐẶC TRƯNG VÀ NẠP DỮ LIỆU ĐẦU VÀO
# ==============================================================================
if st.session_state.workflow_step == 1:
    # Một khung chung chứa cả hai cột, không tạo hai thẻ có viền riêng.
    with st.container(border=True, key="step1_workspace"):
        col_cfg, col_src = st.columns([1.05, 1.95], gap="small")

        with col_cfg:
            # Cột trái: không có viền riêng; nằm trong cùng khung với cột nguồn mã.
            # gap=14 là khoảng cách dự phòng của Streamlit 1.66.1; CSS dùng --panel-gap.
            with st.container(border=False, key="step1_config_panel", gap=14):
                st.markdown(
                    """
                    <div class="panel-head" id="workspace-left-step1">
                        <span class="panel-title">1. Bộ đặc trưng</span>
                        <span class="panel-pill">Cây cú pháp AST</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                domain_keys = list(EXTENSIBLE_DOMAINS.keys())
                # List box thả xuống; giữ active_domain độc lập với vòng đời widget
                # để lựa chọn không mất khi chuyển sang Bước 2/3 rồi quay lại.
                domain_widget_key = "step1_domain_listbox"
                if st.session_state.get(domain_widget_key) != st.session_state.active_domain:
                    st.session_state[domain_widget_key] = st.session_state.active_domain

                def sync_domain_listbox():
                    st.session_state.active_domain = st.session_state[domain_widget_key]

                domain_labels = {
                    "conditional": "Cấu trúc điều kiện (22 đặc trưng)",
                    "loops": "Cấu trúc vòng lặp",
                    "functions": "Cấu trúc hàm và kiểu dữ liệu",
                    "custom_json": "Bộ đặc trưng tùy chỉnh (JSON)",
                }
                chosen_domain = st.selectbox(
                    "Chọn bộ đặc trưng",
                    options=domain_keys,
                    format_func=lambda k: domain_labels.get(k, EXTENSIBLE_DOMAINS[k]["name"]),
                    key=domain_widget_key,
                    on_change=sync_domain_listbox,
                )
                st.session_state.active_domain = chosen_domain
                st.markdown(
                    f'<div class="dataset-desc-box">{html.escape(EXTENSIBLE_DOMAINS[chosen_domain]["desc"])}</div>',
                    unsafe_allow_html=True,
                )

                if chosen_domain == "conditional":
                    st.caption("Gồm 5 nhóm bắt buộc: cấu trúc rẽ nhánh và độ sâu (8), toán tử so sánh (6), toán tử logic (3), biểu thức điều kiện (3), hằng số (2).")
                    st.session_state.enable_advanced_features = st.checkbox(
                        "Bật thêm 5 đặc trưng nâng cao (tùy chọn mở rộng)",
                        value=st.session_state.enable_advanced_features,
                        key="step1_adv_features_chk",
                        help="Gồm: số if độc lập, độ dài chuỗi else-if tối đa, số mệnh đề nguyên tử tối đa/trung bình, số điều kiện phủ định.",
                    )
                elif chosen_domain == "custom_json":
                    sample_schema = {
                        "if_count": "if_statement",
                        "for_count": "for_statement",
                        "while_count": "while_statement",
                        "call_count": "call_expression",
                    }
                    st.caption('Định dạng JSON: `{"tên_đặc_trưng": "loại_nút_tree_sitter"}`')
                    json_up = st.file_uploader("Tải tệp cấu hình bộ đặc trưng (.json):", type=["json"], key="custom_schema_uploader")
                    if json_up is not None:
                        try:
                            parsed = json.loads(json_up.getvalue().decode("utf-8"))
                            if isinstance(parsed, dict) and parsed:
                                st.session_state.custom_json_rules = {
                                    str(k): (str(v), f"Nút cú pháp tùy chỉnh: {v}")
                                    for k, v in parsed.items()
                                }
                                st.success(f"Đã nạp {len(st.session_state.custom_json_rules)} quy tắc từ `{json_up.name}`.")
                        except Exception as e:
                            st.error(f"Tệp JSON không hợp lệ: {e}")
                    with st.expander("Xem và tải mẫu cấu hình JSON", expanded=False):
                        st.code(json.dumps(sample_schema, indent=2, ensure_ascii=False), language="json")
                        st.download_button(
                            "Tải tệp mẫu quy_tac_dac_trung.json",
                            data=json.dumps(sample_schema, indent=2, ensure_ascii=False).encode("utf-8"),
                            file_name="quy_tac_dac_trung.json",
                            mime="application/json",
                            use_container_width=True,
                        )

        with col_src:
            # Cột phải: dùng chung viền ngoài, chỉ có đường ngăn dọc giữa hai cột.
            with st.container(border=False, key="step1_source_panel", gap=14):
                st.markdown(
                    """
                    <div class="panel-head" id="workspace-right-step1">
                        <span class="panel-title">2. Mã nguồn đầu vào</span>
                        <span class="panel-pill">3 cách nạp</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                # Thanh ba nút chọn cách nạp: tải tệp, dữ liệu dự án, nhập thủ công.
                active_src_tab = st.session_state.m1_active_source_tab
                st1, st2, st3 = st.columns(3)
                with st1:
                    st.markdown('<span id="step1-source-tabs-marker"></span>', unsafe_allow_html=True)
                    if st.button(
                        "Tải tệp .c",
                        key="src_btn_tab1",
                        type="primary" if active_src_tab == "tab1" else "secondary",
                        use_container_width=True,
                    ):
                        st.session_state.m1_active_source_tab = "tab1"
                        sync_tab_to_active("tab1", reset_view_to_code=True)
                        st.rerun()
                with st2:
                    if st.button(
                        "Dữ liệu có sẵn",
                        key="src_btn_tab2",
                        type="primary" if active_src_tab == "tab2" else "secondary",
                        use_container_width=True,
                    ):
                        st.session_state.m1_active_source_tab = "tab2"
                        sync_tab_to_active("tab2", reset_view_to_code=True)
                        st.rerun()
                with st3:
                    if st.button(
                        "Nhập mã nguồn",
                        key="src_btn_tab3",
                        type="primary" if active_src_tab == "tab3" else "secondary",
                        use_container_width=True,
                    ):
                        st.session_state.m1_active_source_tab = "tab3"
                        sync_tab_to_active("tab3", reset_view_to_code=True)
                        st.rerun()

                if active_src_tab == "tab1":
                    uploaded_files = st.file_uploader(
                        "Chọn hoặc kéo thả một hay nhiều tệp mã nguồn C (.c):",
                        type=["c"],
                        accept_multiple_files=True,
                        key=f"c_file_uploader_{st.session_state.tab1_uploader_ver}",
                    )
                    # Đọc bytes, tạo bản ghi và đồng bộ danh sách tệp đã tải lên.
                    if uploaded_files:
                        existing_recs = list(st.session_state.m1_tab_states["tab1"]["records"])
                        existing_by_id = {r["submission_id"]: idx for idx, r in enumerate(existing_recs)}
                        added_ids = []
                        for f in uploaded_files:
                            code_str = f.getvalue().decode("utf-8", errors="replace")
                            rec = build_program_record(
                                code_text=code_str,
                                filename=f.name,
                                submission_id=Path(f.name).stem,
                                problem_id="p_tai_len",
                                status="Unjudged",
                            )
                            sid = rec["submission_id"]
                            if sid in existing_by_id:
                                existing_recs[existing_by_id[sid]] = rec
                            else:
                                existing_by_id[sid] = len(existing_recs)
                                existing_recs.append(rec)
                            added_ids.append(sid)

                        total_elapsed = sum(float(r.get("extract_ms", 0.0)) for r in existing_recs) / 1000.0
                        valid_ids = [r["submission_id"] for r in existing_recs]
                        prev_sel = st.session_state.m1_tab_states["tab1"].get("selected_sub_id", "")
                        kept_id = prev_sel if prev_sel in valid_ids else (added_ids[0] if added_ids else valid_ids[0])
                        prev_multi = [x for x in st.session_state.m1_tab_states["tab1"].get("selected_sub_ids", []) if x in valid_ids]
                        for sid in added_ids:
                            if sid not in prev_multi:
                                prev_multi.append(sid)
                        kept_multi = prev_multi if prev_multi else list(valid_ids)

                        st.session_state.m1_tab_states["tab1"] = {
                            "records": existing_recs,
                            "corpus_df": None,
                            "mode_name": "upload",
                            "elapsed_sec": total_elapsed,
                            "run_meta": {
                                "total": len(existing_recs),
                                "success": len(existing_recs),
                                "failed": 0,
                                "elapsed_sec": total_elapsed,
                            },
                            "selected_sub_id": kept_id,
                            "selected_sub_ids": kept_multi,
                        }
                        st.session_state.tab1_uploader_ver += 1
                        st.session_state.multi_chk_ver += 1
                        sync_tab_to_active("tab1", reset_view_to_code=True)
                        st.rerun()

                    up_recs = st.session_state.m1_tab_states["tab1"]["records"]
                    if up_recs:
                        st.success(f"Đã nạp **{len(up_recs)}** tệp `.c`: " + ", ".join(r["filename"] for r in up_recs[:8]) + ("..." if len(up_recs) > 8 else ""))
                        u1, u2, _ = st.columns([1.55, 1.0, 0.75])
                        with u1:
                            if st.button("Tiếp tục phân tích (Bước 2) →", type="primary", use_container_width=True, key="step1_up_next_btn"):
                                _go_to_step(2, reset_view=True)
                                st.rerun()
                        with u2:
                            if st.button("Xóa danh sách tệp", key="step1_clear_up", type="secondary", use_container_width=True):
                                clear_all_uploaded_files()
                                st.rerun()
                    else:
                        st.caption("Chưa có tệp mã nguồn được nạp. Bạn có thể chọn dữ liệu có sẵn để trải nghiệm công cụ ngay.")
                        # Đếm tài nguyên thực có trong dự án; các thẻ không dùng số liệu giả.
                        sample_count = len(BUILTIN_SAMPLES)
                        case_count = len(list(Path("tests/cases").glob("*.c")))
                        corpus_count = len(get_codenet_file_index())
                        st.markdown(
                            f'<div class="resource-heading">Dữ liệu có sẵn trong dự án</div>'
                            f'<div class="resource-grid">'
                            f'<div class="resource-card"><span class="resource-number">{sample_count:,}</span><span>Chương trình mẫu</span></div>'
                            f'<div class="resource-card"><span class="resource-number">{case_count:,}</span><span>Ca kiểm thử</span></div>'
                            f'<div class="resource-card"><span class="resource-number">{corpus_count:,}</span><span>Chương trình CodeNet</span></div>'
                            f'</div>', unsafe_allow_html=True,
                        )

                elif active_src_tab == "tab2":
                    # Callback khôi phục trạng thái riêng của nhóm dữ liệu vừa chọn.
                    def _on_tab2_radio_change():
                        """Đồng bộ nguồn dữ liệu khi đổi nhóm dữ liệu có sẵn."""
                        choice = st.session_state.get("tab2_dataset_radio", "")
                        sub_key = choice[:2] if choice else ""
                        saved_sub = st.session_state.tab2_sub_states.get(sub_key)
                        st.session_state.m1_tab_states["tab2"] = dict(saved_sub) if saved_sub is not None else _empty_tab_state()
                        sync_tab_to_active("tab2", reset_view_to_code=True)

                    _cases_dir_preview = Path("tests/cases")
                    _actual_test_count = len(list(_cases_dir_preview.glob("*.c"))) if _cases_dir_preview.exists() else 0
                    _tab2_labels = {
                        "1.": "1. Chương trình mẫu minh họa đơn lẻ",
                        "2.": f"2. Bộ kiểm thử đối chiếu kết quả chuẩn ({_actual_test_count} ca kiểm thử)",
                        "3.": "3. Tập dữ liệu thực nghiệm CodeNet (1.200 chương trình C)",
                    }
                    # Ba nhóm dữ liệu nằm trên cùng một hàng; chữ căn trái giống nhóm bộ đặc trưng.
                    # Giữ khóa tab2_dataset_radio để các hàm lưu/khôi phục dữ liệu vẫn tương thích.
                    demo_choice = render_choice_buttons(
                        "Chọn nhóm dữ liệu mẫu và thực nghiệm:",
                        options=["1.", "2.", "3."],
                        format_func=lambda k: _tab2_labels[k],
                        key="step1_dataset",
                        horizontal=True,
                        state_key="tab2_dataset_radio",
                        on_change=_on_tab2_radio_change,
                    )

                    # Nhóm 1: chương trình mẫu, ưu tiên kịch bản phù hợp miền đang chọn.
                    if demo_choice.startswith("1."):
                        st.markdown(
                            '<div class="dataset-desc-box dataset-action-description"><b>Mục đích:</b> các chương trình C ngắn tự biên soạn để minh họa nhanh từng dạng rẽ nhánh (<code>if</code>, <code>else-if</code>, <code>switch-case</code>, <code>?:</code>).</div>',
                            unsafe_allow_html=True,
                        )
                        c_sel, c_btn = st.columns([2.8, 1.3], vertical_alignment="bottom")
                        with c_sel:
                            sample_opts = list(BUILTIN_SAMPLES.keys())
                            dom_keyword_map = {
                                "conditional": ("else-if", "điều kiện", "cond_", "test 01"),
                                "loops": ("vòng lặp", "for, while", "loop_"),
                                "functions": ("struct", "hàm", "đệ quy", "func_"),
                                "custom_json": ("vòng lặp", "hàm", "nâng cao", "loop_"),
                            }
                            preferred_kws = dom_keyword_map.get(st.session_state.active_domain, ("else-if",))
                            default_idx = 0
                            for i_s, s_key in enumerate(sample_opts):
                                low_k = s_key.lower()
                                if any(kw in low_k for kw in preferred_kws):
                                    default_idx = i_s
                                    break
                            chosen_sample = st.selectbox(
                                "Chọn kịch bản mẫu (gợi ý tự động theo miền cấu trúc):",
                                options=sample_opts,
                                index=default_idx,
                                key=f"tab2_sample_selectbox_{st.session_state.active_domain}",
                            )
                        with c_btn:
                            if st.button("Nạp và phân tích (Bước 2) →", type="primary", use_container_width=True, key="btn_load_sample"):
                                t0 = time.perf_counter()
                                s_code = BUILTIN_SAMPLES[chosen_sample]
                                s_name = chosen_sample.split(" - ")[0].replace(" ", "_").lower() + ".c"
                                rec = build_program_record(s_code, s_name, submission_id=Path(s_name).stem, problem_id="p_mau")
                                elapsed = time.perf_counter() - t0
                                new_state = {
                                    "records": [rec],
                                    "corpus_df": None,
                                    "mode_name": "single_sample",
                                    "elapsed_sec": elapsed,
                                    "run_meta": {"total": 1, "success": 1, "failed": 0, "elapsed_sec": elapsed},
                                    "selected_sub_id": rec["submission_id"],
                                    "selected_sub_ids": [rec["submission_id"]],
                                }
                                st.session_state.tab2_sub_states["1."] = new_state
                                st.session_state.m1_tab_states["tab2"] = new_state
                                sync_tab_to_active("tab2", reset_view_to_code=True)
                                _go_to_step(2, reset_view=True)
                                st.rerun()

                    elif demo_choice.startswith("2."):
                        cases_dir = Path("tests/cases")
                        expected_dir = Path("tests/expected")
                        actual_c_files = sorted(cases_dir.glob("*.c")) if cases_dir.exists() else []
                        actual_exp_files = sorted(expected_dir.glob("*.json")) if expected_dir.exists() else []
                        st.markdown(
                            f'<div class="dataset-desc-box dataset-action-description"><b>Mục đích:</b> bộ kiểm thử đơn vị tự thiết kế gồm <b>{len(actual_c_files)} tệp C</b> trong <code>tests/cases/</code> kèm <b>{len(actual_exp_files)} tệp đáp án chuẩn</b> trong <code>tests/expected/</code> để kiểm chứng độ chính xác của bộ trích xuất.</div>',
                            unsafe_allow_html=True,
                        )
                        if st.button("Chạy đối chiếu và xem kết quả (Bước 2) →", type="primary", key="btn_run_testsuite"):
                            if not actual_c_files:
                                st.warning("Thư mục `tests/cases/` hiện chưa có tệp `.c` nào.")
                            else:
                                t0 = time.perf_counter()
                                suite_res = run_test_suite()
                                test_recs = []
                                for item in suite_res:
                                    if not item.get("has_expected", True):
                                        note = "Chưa có tệp đáp án chuẩn (.json)"
                                    elif item["diffs"]:
                                        note = "; ".join(item["diffs"])
                                    else:
                                        # Hiển thị rõ nhóm nào đã được đối chiếu;
                                        # các nhóm không khai báo không được tính là đã kiểm thử.
                                        group_labels = {
                                            "expected": "chuẩn",
                                            "expected_advanced": "nâng cao",
                                            "expected_loops": "vòng lặp",
                                            "expected_functions": "hàm/kiểu dữ liệu",
                                        }
                                        checked = item.get("group_results", {})
                                        note = "Khớp: " + ", ".join(
                                            f"{g['checked']} {group_labels.get(key, key)}"
                                            for key, g in checked.items()
                                        ) if checked else "Khớp kết quả kỳ vọng"
                                    raw_conds = item["conditions"]
                                    std_conds = [format_standard_condition(item["case_id"], "p_kiem_thu", c) for c in raw_conds]
                                    test_recs.append({
                                        "filename": item["filename"],
                                        "submission_id": item["case_id"],
                                        "problem_id": "p_kiem_thu",
                                        "status": "PASS" if item["passed"] else "FAIL",
                                        "branching_type": note,
                                        "code": item["code"],
                                        "has_error": bool(item.get("has_error", False)),
                                        "extract_ms": float(item.get("extract_ms", 0.0)),
                                        "features": item["actual"],
                                        "advanced_features": item.get("advanced", {}),
                                        "raw_conditions": raw_conds,
                                        "std_conditions": std_conds,
                                        "expected": item["expected"],
                                        "test_actual": item["actual"],
                                    })
                                elapsed = time.perf_counter() - t0
                                passed_cnt = sum(1 for r in test_recs if r["status"] == "PASS")
                                all_t_ids = [r["submission_id"] for r in test_recs]
                                new_state = {
                                    "records": test_recs,
                                    "corpus_df": None,
                                    "mode_name": "test_suite",
                                    "elapsed_sec": elapsed,
                                    "run_meta": {
                                        "total": len(test_recs),
                                        "success": len(test_recs),
                                        "passed": passed_cnt,
                                        "failed": len(test_recs) - passed_cnt,
                                        "elapsed_sec": elapsed,
                                    },
                                    "selected_sub_id": all_t_ids[0],
                                    "selected_sub_ids": all_t_ids,
                                }
                                st.session_state.multi_chk_ver += 1
                                st.session_state.tab2_sub_states["2."] = new_state
                                st.session_state.m1_tab_states["tab2"] = new_state
                                sync_tab_to_active("tab2", reset_view_to_code=True)
                                _go_to_step(2, reset_view=True)
                                st.rerun()

                    elif demo_choice.startswith("3."):
                        out_csv = Path("output/features.csv")
                        sub_csv = Path("dataset/metadata/submissions.csv")
                        st.markdown(
                            '<div class="dataset-desc-box dataset-action-description"><b>Mục đích:</b> bộ dữ liệu thực nghiệm <b>CodeNet</b> do giảng viên cung cấp (12 bài toán × 100 bài nộp = 1.200 chương trình C) dùng để đánh giá tốc độ, độ ổn định và phân bố đặc trưng.</div>',
                            unsafe_allow_html=True,
                        )
                        cc1, cc2, _ = st.columns([1.4, 1.5, 1.0])
                        with cc1:
                            btn_run_cli = st.button("Chạy trích xuất 1.200 bài →", type="primary", use_container_width=True, key="btn_run_codenet")
                        with cc2:
                            btn_load_csv = st.button("Đọc nhanh kết quả đã xuất sẵn →", type="secondary", use_container_width=True, key="btn_load_codenet_csv")

                        if btn_run_cli:
                            if not sub_csv.exists():
                                st.error("Không tìm thấy `dataset/metadata/submissions.csv`.")
                            else:
                                prog_bar = st.progress(0, text="Đang chạy trích xuất 1.200 chương trình...")
                                summary = run_codenet_corpus(
                                    progress_callback=lambda cur, tot: prog_bar.progress(cur / tot, text=f"Đã xử lý {cur}/{tot} chương trình...")
                                )
                                if summary["success"] == 0:
                                    st.error("Không tìm thấy các tệp `.c` trong thư mục `dataset/`.")
                                else:
                                    df_res = summary["features_df"]
                                    meta_df = pd.read_csv(sub_csv)
                                    if "branching_type" in meta_df.columns:
                                        df_res = df_res.merge(meta_df[["submission_id", "branching_type"]].drop_duplicates(), on="submission_id", how="left")
                                    run_meta = {
                                        "total": int(summary["total"]),
                                        "success": int(summary["success"]),
                                        "failed": int(summary["failed"]),
                                        "syntax_errors": int(summary.get("syntax_errors", 0)),
                                        "elapsed_sec": float(summary["elapsed_sec"]),
                                        "conditions_count": int(summary["conditions_count"]),
                                    }
                                    save_corpus_metrics(run_meta)
                                    first_id = str(df_res.iloc[0]["submission_id"])
                                    new_state = {
                                        "records": [],
                                        "corpus_df": df_res,
                                        "mode_name": "corpus_1200",
                                        "elapsed_sec": float(summary["elapsed_sec"]),
                                        "run_meta": run_meta,
                                        "selected_sub_id": first_id,
                                        "selected_sub_ids": [first_id],
                                    }
                                    st.session_state.corp_page = 1
                                    st.session_state.multi_chk_ver += 1
                                    st.session_state.tab2_sub_states["3."] = new_state
                                    st.session_state.m1_tab_states["tab2"] = new_state
                                    sync_tab_to_active("tab2", reset_view_to_code=True)
                                    _go_to_step(2, reset_view=True)
                                    st.rerun()

                        if btn_load_csv:
                            if not out_csv.exists():
                                st.warning("Chưa có tệp `output/features.csv`. Hãy bấm 'Chạy trích xuất 1.200 bài' trước.")
                            else:
                                df_res = pd.read_csv(out_csv)
                                total_meta = len(df_res)
                                if sub_csv.exists():
                                    meta_df = pd.read_csv(sub_csv)
                                    total_meta = len(meta_df)
                                    if "branching_type" in meta_df.columns and "branching_type" not in df_res.columns:
                                        df_res = df_res.merge(meta_df[["submission_id", "branching_type"]].drop_duplicates(), on="submission_id", how="left")
                                saved_meta = load_corpus_metrics()
                                run_meta = saved_meta or {
                                    "total": int(total_meta),
                                    "success": int(len(df_res)),
                                    "failed": max(int(total_meta) - int(len(df_res)), 0),
                                    "elapsed_sec": None,
                                }
                                first_id = str(df_res.iloc[0]["submission_id"])
                                new_state = {
                                    "records": [],
                                    "corpus_df": df_res,
                                    "mode_name": "corpus_1200",
                                    "elapsed_sec": float(run_meta.get("elapsed_sec") or 0.0),
                                    "run_meta": run_meta,
                                    "selected_sub_id": first_id,
                                    "selected_sub_ids": [first_id],
                                }
                                st.session_state.corp_page = 1
                                st.session_state.multi_chk_ver += 1
                                st.session_state.tab2_sub_states["3."] = new_state
                                st.session_state.m1_tab_states["tab2"] = new_state
                                sync_tab_to_active("tab2", reset_view_to_code=True)
                                _go_to_step(2, reset_view=True)
                                st.rerun()

                # Cách nạp thứ ba: người dùng nhập hoặc dán code C trực tiếp.
                elif active_src_tab == "tab3":
                    edited_code = st.text_area(
                        "Nhập hoặc dán chương trình C cần phân tích:",
                        value=st.session_state.tab3_text,
                        height=205,
                        placeholder='#include <stdio.h>\nint main() {\n    int x = 10;\n    if (x > 0 && x < 20) printf("OK");\n    return 0;\n}',
                        key="tab3_code_textarea",
                    )
                    b1, b2 = st.columns([1.9, 1.0], gap="small")
                    with b1:
                        if st.button("Phân tích và chuyển sang Bước 2 →", type="primary", use_container_width=True, key="btn_load_custom"):
                            if edited_code.strip():
                                t0 = time.perf_counter()
                                st.session_state.tab3_text = edited_code
                                rec = build_program_record(edited_code, "ma_nguon_tu_nhap.c", submission_id="ma_nguon_tu_nhap", problem_id="p_tu_nhap")
                                elapsed = time.perf_counter() - t0
                                st.session_state.m1_tab_states["tab3"] = {
                                    "records": [rec],
                                    "corpus_df": None,
                                    "mode_name": "custom",
                                    "elapsed_sec": elapsed,
                                    "run_meta": {"total": 1, "success": 1, "failed": 0, "elapsed_sec": elapsed},
                                    "selected_sub_id": rec["submission_id"],
                                    "selected_sub_ids": [rec["submission_id"]],
                                }
                                sync_tab_to_active("tab3", reset_view_to_code=True)
                                _go_to_step(2, reset_view=True)
                                st.rerun()
                            else:
                                st.warning("Vui lòng nhập mã nguồn C trước khi tiếp tục.")
                    with b2:
                        if st.button("Xóa trắng", type="secondary", use_container_width=True, key="btn_clear_custom"):
                            st.session_state.tab3_text = ""
                            st.session_state.m1_tab_states["tab3"] = _empty_tab_state()
                            sync_tab_to_active("tab3", reset_view_to_code=True)
                            st.rerun()

                if _get_loaded_count() > 0 and active_src_tab != "tab1":
                    st.markdown('<div class="compact-divider" role="separator"></div>', unsafe_allow_html=True)
                    r_left, r_right = st.columns([2.4, 1.3], vertical_alignment="center")
                    with r_left:
                        st.caption(f"Dữ liệu đang nạp sẵn: **{describe_active_source()}**.")
                    with r_right:
                        if st.button("Quay lại kết quả Bước 2 →", type="secondary", use_container_width=True, key="step1_resume_btn"):
                            _go_to_step(2)
                            st.rerun()

# ==============================================================================
# BƯỚC 2: PHÂN TÍCH CÚ PHÁP VÀ THỐNG KÊ ĐẶC TRƯNG
# ==============================================================================
elif st.session_state.workflow_step == 2:
    active_recs = st.session_state.active_records
    corpus_df = st.session_state.active_corpus_df
    total_loaded = len(corpus_df) if corpus_df is not None else len(active_recs)
    is_multi_mode = (total_loaded > 1) and (st.session_state.left_select_mode == "Chọn nhiều tệp")
    active_dom = st.session_state.active_domain

    # Các mục phân tích dùng chung dữ liệu đã nạp; không phân tích lại toàn bộ corpus khi đổi tab.
    output_views = [
        ("code", "Mã nguồn C"),
        ("ast", "Sơ đồ cây AST"),
        ("features", "Thống kê đặc trưng"),
        ("conditions", "Biểu thức điều kiện" if active_dom == "conditional" else "Chi tiết nút cấu trúc"),
    ]

    # Giữ chiều rộng hai cột ổn định khi chuyển giữa các mục phân tích.
    analysis_widths = [1.0, 3.5]
    # Khung phân tích chung cho cả 4 trang con, ngăn cột bằng một đường dọc.
    with st.container(border=True, key="step2_workspace"):
        col_left_input, col_right_output = st.columns(analysis_widths, gap="small")

        with col_left_input:
            with st.container(border=False, key="step2_file_panel"):
                st.markdown('<span id="left-panel-marker"></span>', unsafe_allow_html=True)
                st.markdown(
                    f"""
                    <div class="panel-head" id="workspace-left-step2">
                        <span class="panel-title">Tệp đầu vào</span>
                        <span class="panel-pill">{total_loaded} tệp</span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                if total_loaded > 1:
                    render_choice_buttons(
                        "Chế độ chọn tệp:",
                        options=["Chọn 1 tệp", "Chọn nhiều tệp"],
                        horizontal=False,
                        label_visibility="collapsed",
                        key="left_select_mode",
                    )
                    is_multi_mode = st.session_state.left_select_mode == "Chọn nhiều tệp"

                if corpus_df is not None:
                    sel_p = st.selectbox(
                        "Lọc bài toán:",
                        options=["Tất cả"] + sorted(corpus_df["problem_id"].unique().tolist()),
                        key="left_corp_prob",
                    )
                    sel_s = st.selectbox(
                        "Lọc trạng thái:",
                        options=["Tất cả", "Accepted", "Wrong Answer"],
                        format_func=lambda s: "Tất cả" if s == "Tất cả" else translate_status_vi(s),
                        key="left_corp_stat",
                    )
                    search_q = st.text_input(
                        "Tìm mã bài:",
                        value="",
                        placeholder="Ví dụ: s000...",
                        key="left_corp_search",
                    ).strip().lower()

                    sub_cdf = corpus_df
                    if sel_p != "Tất cả":
                        sub_cdf = sub_cdf[sub_cdf["problem_id"] == sel_p]
                    if sel_s != "Tất cả":
                        sub_cdf = sub_cdf[sub_cdf["status"] == sel_s]
                    if search_q:
                        sub_cdf = sub_cdf[sub_cdf["submission_id"].astype(str).str.lower().str.contains(search_q, na=False)]

                    matched_ids = sub_cdf["submission_id"].astype(str).tolist()
                    matched_count = len(matched_ids)
                    valid_all_ids = set(corpus_df["submission_id"].astype(str).tolist())
                    cur_multi_ids = [x for x in st.session_state.selected_sub_ids if x in valid_all_ids]

                    if is_multi_mode:
                        qa1, qa2 = st.columns(2)
                        with qa1:
                            if st.button(f"Chọn lọc ({matched_count})", key="corp_multi_sel_all", type="secondary", use_container_width=True, disabled=(matched_count == 0)):
                                update_selected_submissions_multi(matched_ids)
                                st.session_state.multi_chk_ver += 1
                                st.rerun()
                        with qa2:
                            if st.button("Bỏ chọn", key="corp_multi_clr", type="secondary", use_container_width=True, disabled=(len(cur_multi_ids) == 0)):
                                update_selected_submissions_multi([])
                                st.session_state.multi_chk_ver += 1
                                st.rerun()
                        st.caption(f"Đang chọn **{len(cur_multi_ids)}** / {total_loaded} tệp")
                    else:
                        st.caption(f"Khớp **{matched_count}** / {total_loaded} bài")

                    if matched_count == 0:
                        st.info("Không tìm thấy tệp phù hợp.")
                    else:
                        page_size = 25
                        total_pages = max(1, math.ceil(matched_count / page_size))
                        if st.session_state.corp_page > total_pages:
                            st.session_state.corp_page = 1
                        cur_page = st.session_state.corp_page
                        start_i = (cur_page - 1) * page_size
                        page_df = sub_cdf.iloc[start_i : start_i + page_size]

                        sel_set = set(cur_multi_ids)
                        corp_list_h = 356 if is_multi_mode else 396
                        with st.container(height=corp_list_h, border=False):
                            st.markdown('<span id="file-list-marker"></span>', unsafe_allow_html=True)
                            for _, row in page_df.iterrows():
                                sid = str(row["submission_id"])
                                pid = str(row["problem_id"])
                                stt_short = "Đạt" if str(row["status"]) == "Accepted" else "Sai"
                                label = f"{sid}.c  [{pid} · {stt_short}]"
                                if is_multi_mode:
                                    chk_k = f"chk_corp_{st.session_state.multi_chk_ver}_{sid}"
                                    st.checkbox(label, value=(sid in sel_set), key=chk_k, on_change=toggle_multi_sub_id, args=(sid, chk_k))
                                else:
                                    is_sel = (sid == st.session_state.selected_sub_id)
                                    if st.button(label, key=f"left_corp_btn_{sid}", type="primary" if is_sel else "secondary", use_container_width=True):
                                        update_selected_submission(sid)
                                        st.rerun()

                        if total_pages > 1:
                            pg1, pg2, pg3 = st.columns([1, 1.3, 1], vertical_alignment="center")
                            with pg1:
                                if st.button("‹", key="corp_pg_prev", disabled=(cur_page <= 1), use_container_width=True):
                                    st.session_state.corp_page = cur_page - 1
                                    st.rerun()
                            with pg2:
                                st.markdown(f'<div style="text-align:center;font-size:0.84rem;font-weight:700;color:#475569;">{cur_page}/{total_pages}</div>', unsafe_allow_html=True)
                            with pg3:
                                if st.button("›", key="corp_pg_next", disabled=(cur_page >= total_pages), use_container_width=True):
                                    st.session_state.corp_page = cur_page + 1
                                    st.rerun()
                else:
                    is_upload_mode = (st.session_state.active_mode_name == "upload")
                    recs_to_show = active_recs
                    if len(active_recs) > 8:
                        search_local = st.text_input("Tìm tên tệp:", value="", placeholder="Nhập tên tệp .c...", key="left_local_search").strip().lower()
                        if search_local:
                            recs_to_show = [r for r in active_recs if search_local in r["filename"].lower() or search_local in r["submission_id"].lower()]

                    valid_all_ids = {r["submission_id"] for r in active_recs}
                    cur_multi_ids = [x for x in st.session_state.selected_sub_ids if x in valid_all_ids]

                    if is_multi_mode:
                        qa1, qa2 = st.columns(2)
                        with qa1:
                            if st.button("Chọn tất cả", key="loc_multi_sel_all", type="secondary", use_container_width=True):
                                update_selected_submissions_multi([r["submission_id"] for r in recs_to_show])
                                st.session_state.multi_chk_ver += 1
                                st.rerun()
                        with qa2:
                            if st.button("Bỏ chọn", key="loc_multi_clr", type="secondary", use_container_width=True, disabled=(len(cur_multi_ids) == 0)):
                                update_selected_submissions_multi([])
                                st.session_state.multi_chk_ver += 1
                                st.rerun()
                        st.caption(f"Đang chọn **{len(cur_multi_ids)}** / {len(active_recs)} tệp")

                    if is_upload_mode and len(active_recs) > 0:
                        st.markdown('<span id="left-clear-all-marker"></span>', unsafe_allow_html=True)
                        if st.button("Xóa tất cả", key="left_btn_clear_all_uploads", type="secondary", use_container_width=True):
                            clear_all_uploaded_files()
                            _go_to_step(1)
                            st.rerun()

                    sel_set = set(cur_multi_ids)
                    list_height = (436 if is_multi_mode else 476) if len(recs_to_show) > 8 else None
                    list_container = st.container(height=list_height, border=False) if list_height else st.container()
                    with list_container:
                        st.markdown('<span id="file-list-marker"></span>', unsafe_allow_html=True)
                        for idx, r in enumerate(recs_to_show, 1):
                            sid = r["submission_id"]
                            lbl = f"{r['filename']}  [{translate_status_vi(r['status'])}]" if st.session_state.active_mode_name == "test_suite" else f"{idx}. {r['filename']}"

                            if is_upload_mode:
                                row_main, row_del = st.columns([6.2, 1], gap="small", vertical_alignment="center")
                                with row_main:
                                    if is_multi_mode:
                                        chk_k = f"chk_loc_{st.session_state.active_mode_name}_{st.session_state.tab1_uploader_ver}_{st.session_state.multi_chk_ver}_{sid}"
                                        st.checkbox(lbl, value=(sid in sel_set), key=chk_k, on_change=toggle_multi_sub_id, args=(sid, chk_k))
                                    else:
                                        is_sel = (sid == st.session_state.selected_sub_id) or (len(active_recs) == 1)
                                        if st.button(lbl, key=f"left_file_btn_{st.session_state.active_mode_name}_{sid}_{idx}", type="primary" if is_sel else "secondary", use_container_width=True):
                                            update_selected_submission(sid)
                                            st.rerun()
                                with row_del:
                                    st.markdown('<span class="left-del-x-marker"></span>', unsafe_allow_html=True)
                                    if st.button("×", key=f"left_del_one_{sid}_{idx}", help=f"Xóa tệp {r['filename']}"):
                                        delete_single_uploaded_file(sid)
                                        if _get_loaded_count() == 0:
                                            _go_to_step(1)
                                        st.rerun()
                            else:
                                if is_multi_mode:
                                    chk_k = f"chk_loc_{st.session_state.active_mode_name}_{st.session_state.tab1_uploader_ver}_{st.session_state.multi_chk_ver}_{sid}"
                                    st.checkbox(lbl, value=(sid in sel_set), key=chk_k, on_change=toggle_multi_sub_id, args=(sid, chk_k))
                                else:
                                    is_sel = (sid == st.session_state.selected_sub_id) or (len(active_recs) == 1)
                                    if st.button(lbl, key=f"left_file_btn_{st.session_state.active_mode_name}_{sid}_{idx}", type="primary" if is_sel else "secondary", use_container_width=True):
                                        update_selected_submission(sid)
                                        st.rerun()

                # Chỉ chừa khoảng cách trước nút đổi nguồn, không vẽ đường kẻ ngang.
                # Muốn chỉnh khoảng cách: tìm .left-panel-gap trong app/style.css.
                st.markdown('<div class="left-panel-gap" aria-hidden="true"></div>', unsafe_allow_html=True)
                if st.button("← Đổi nguồn dữ liệu (Bước 1)", type="secondary", use_container_width=True, key="step2_back_btn"):
                    _go_to_step(1)
                    st.rerun()

        with col_right_output:
            with st.container(border=False, key="step2_output_panel", gap=18):
                # gap=18 là khoảng cách dự phòng giữa các khối của Bước 2.
                # Chỉnh --section-gap trong app/style.css để đổi khoảng cách thực tế.
                # Thanh chuyển giữa mã nguồn, cây AST, đặc trưng, điều kiện và bước xuất.
                tb_cols = st.columns([1.0, 1.05, 1.2, 1.2, 1.15], gap="small")
                for idx, (v_key, v_label) in enumerate(output_views):
                    with tb_cols[idx]:
                        if idx == 0:
                            st.markdown('<span id="out-toolbar-marker"></span>', unsafe_allow_html=True)
                        if st.button(
                            v_label,
                            key=f"out_menu_{v_key}",
                            type="primary" if st.session_state.active_view == v_key else "secondary",
                            use_container_width=True,
                        ):
                            st.session_state.active_view = v_key
                            st.rerun()
                with tb_cols[4]:
                    if st.button("Xuất kết quả →", key="step2_next_btn", type="primary", use_container_width=True):
                        _go_to_step(3)
                        st.rerun()

                if corpus_df is not None:
                    all_valid_ids = corpus_df["submission_id"].astype(str).tolist()
                    valid_set = set(all_valid_ids)
                    df_all_full = corpus_df.copy()
                    if "branching_type" not in df_all_full.columns:
                        df_all_full["branching_type"] = "all"
                else:
                    all_valid_ids = [r["submission_id"] for r in active_recs]
                    valid_set = set(all_valid_ids)
                    df_all_full = pd.DataFrame([
                        {
                            "submission_id": r["submission_id"],
                            "filename": r["filename"],
                            "problem_id": r["problem_id"],
                            "status": r["status"],
                            "branching_type": r["branching_type"],
                            **r["features"],
                        }
                        for r in active_recs
                    ])

                if is_multi_mode:
                    chosen_ids = [x for x in st.session_state.selected_sub_ids if x in valid_set]
                else:
                    sid_one = st.session_state.selected_sub_id if st.session_state.selected_sub_id in valid_set else all_valid_ids[0]
                    chosen_ids = [sid_one]

                if len(chosen_ids) == 0:
                    st.info("Hãy tích chọn ít nhất 1 tệp ở cột **Tệp đầu vào** bên trái để xem kết quả phân tích.")
                else:
                    cur_view = st.session_state.active_view
                    chosen_set = set(chosen_ids)
                    is_multi_selected = len(chosen_ids) >= 2

                    if corpus_df is not None:
                        df_selected_sub = df_all_full[df_all_full["submission_id"].astype(str).isin(chosen_set)].copy()
                        recs_selected_sub = []
                    else:
                        recs_selected_sub = [r for r in active_recs if r["submission_id"] in chosen_set]
                        df_selected_sub = df_all_full[df_all_full["submission_id"].astype(str).isin(chosen_set)].copy()

                    # --- MỤC 1: MÃ NGUỒN C ---
                    if cur_view == "code":
                        if not is_multi_selected:
                            rec_one = get_program_record_by_id(chosen_ids[0])
                            if rec_one:
                                render_program_code_box(rec_one)
                        else:
                            pick_id = st.selectbox(
                                f"Đang chọn {len(chosen_ids)} tệp — chọn tệp để xem mã nguồn:",
                                options=chosen_ids,
                                format_func=lambda sid: f"{sid}.c" if not sid.endswith(".c") else sid,
                                key="multi_code_picker",
                            )
                            rec_pick = get_program_record_by_id(pick_id)
                            if rec_pick:
                                render_program_code_box(rec_pick)

                    # --- MỤC 2: SƠ ĐỒ CÂY AST ---
                    elif cur_view == "ast":
                        if not is_multi_selected:
                            rec_ast = get_program_record_by_id(chosen_ids[0])
                        else:
                            pick_ast_id = st.selectbox(
                                f"Đang chọn {len(chosen_ids)} tệp — chọn tệp muốn xem cây AST:",
                                options=chosen_ids,
                                format_func=lambda sid: f"{sid}.c" if not sid.endswith(".c") else sid,
                                key="multi_ast_picker",
                            )
                            rec_ast = get_program_record_by_id(pick_ast_id)

                        if rec_ast:
                            st.markdown(
                                f"""
                                <div class="status-bar ast-info-bar">
                                    <span>Sơ đồ cây cú pháp AST toàn chương trình: <code>{html.escape(rec_ast["filename"])}</code> (có thể lọc riêng từng nhánh bên dưới)</span>
                                    <span style="font-size:0.84rem;color:#475569;">Bài toán: <code>{html.escape(rec_ast["problem_id"])}</code> · Trạng thái: <code>{html.escape(translate_status_vi(rec_ast["status"]))}</code></span>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                            render_ast_view(rec_ast)

                    # --- MỤC 3: THỐNG KÊ ĐẶC TRƯNG (TÁCH BIỆT HOÀN TOÀN THEO MIỀN ĐANG CHỌN!) ---
                    elif cur_view == "features":
                        if active_dom == "conditional":
                            if total_loaded == 1:
                                rec_one = get_program_record_by_id(chosen_ids[0])
                                if rec_one:
                                    render_single_file_22_features(rec_one)
                            elif is_multi_selected:
                                if len(chosen_ids) < total_loaded:
                                    scope_opt = render_choice_buttons(
                                        "Phạm vi thống kê:",
                                        options=[
                                            f"1. Nhóm {len(chosen_ids)} tệp đang chọn bên trái",
                                            f"2. Toàn bộ tập dữ liệu đang nạp ({total_loaded} chương trình)",
                                        ],
                                        horizontal=True,
                                        key="out_feat_multi_scope_radio",
                                    )
                                    if scope_opt.startswith("1."):
                                        render_multi_features_panel(df_selected_sub, recs_selected_sub, st.session_state.active_mode_name, st.session_state.active_run_meta, is_subset=True)
                                    else:
                                        render_multi_features_panel(df_all_full, active_recs, st.session_state.active_mode_name, st.session_state.active_run_meta, is_subset=False)
                                else:
                                    render_multi_features_panel(df_all_full, active_recs, st.session_state.active_mode_name, st.session_state.active_run_meta, is_subset=False)
                            else:
                                rec_one = get_program_record_by_id(chosen_ids[0])
                                if rec_one:
                                    scope_opt = render_choice_buttons(
                                        "Phạm vi thống kê:",
                                        options=[
                                            f"1. Tệp đang chọn bên trái ({rec_one['filename']})",
                                            f"2. Tổng quan và hiệu năng toàn tập ({total_loaded} chương trình)",
                                        ],
                                        horizontal=True,
                                        key="out_feat_scope_radio",
                                    )
                                    if scope_opt.startswith("1."):
                                        render_single_file_22_features(rec_one)
                                    else:
                                        render_multi_features_panel(df_all_full, active_recs, st.session_state.active_mode_name, st.session_state.active_run_meta, is_subset=False)
                        else:
                            if total_loaded == 1:
                                rec_one = get_program_record_by_id(chosen_ids[0])
                                if rec_one:
                                    render_generic_domain_single_panel(rec_one, active_dom)
                            elif is_multi_selected:
                                if len(chosen_ids) < total_loaded:
                                    ext_scope = render_choice_buttons(
                                        "Phạm vi thống kê:",
                                        options=[
                                            f"1. Nhóm {len(chosen_ids)} tệp đang chọn bên trái",
                                            f"2. Toàn bộ tập dữ liệu đang nạp ({total_loaded} chương trình)",
                                        ],
                                        horizontal=True,
                                        key="ext_feat_multi_scope",
                                    )
                                    target_ids = chosen_ids if ext_scope.startswith("1.") else all_valid_ids
                                    render_generic_domain_multi_panel(target_ids, active_dom)
                                else:
                                    render_generic_domain_multi_panel(all_valid_ids, active_dom)
                            else:
                                rec_one = get_program_record_by_id(chosen_ids[0])
                                if rec_one:
                                    ext_scope = render_choice_buttons(
                                        "Phạm vi thống kê:",
                                        options=[
                                            f"1. Tệp đang chọn bên trái ({rec_one['filename']})",
                                            f"2. Toàn bộ tập dữ liệu đang nạp ({total_loaded} chương trình)",
                                        ],
                                        horizontal=True,
                                        key="ext_feat_single_scope",
                                    )
                                    if ext_scope.startswith("1."):
                                        render_generic_domain_single_panel(rec_one, active_dom)
                                    else:
                                        render_generic_domain_multi_panel(all_valid_ids, active_dom)

                    # --- MỤC 4: BIỂU THỨC ĐIỀU KIỆN HOẶC CHI TIẾT NÚT CẤU TRÚC ---
                    elif cur_view == "conditions":
                        if active_dom == "conditional":
                            if total_loaded == 1:
                                rec_one = get_program_record_by_id(chosen_ids[0])
                                if rec_one:
                                    render_single_file_conditions(rec_one)
                            elif is_multi_selected:
                                if len(chosen_ids) < total_loaded:
                                    cond_opt = render_choice_buttons(
                                        "Phạm vi biểu thức điều kiện:",
                                        options=[
                                            f"1. Nhóm {len(chosen_ids)} tệp đang chọn bên trái",
                                            f"2. Toàn bộ tập dữ liệu đang nạp ({total_loaded} chương trình)",
                                        ],
                                        horizontal=True,
                                        key="out_cond_multi_scope_radio",
                                    )
                                    if cond_opt.startswith("1."):
                                        render_multi_conditions_panel(recs_selected_sub, df_selected_sub if corpus_df is not None else None, len(chosen_ids), "m4_sub")
                                    else:
                                        render_multi_conditions_panel(active_recs, df_all_full if corpus_df is not None else None, total_loaded, "m4_all")
                                else:
                                    render_multi_conditions_panel(active_recs, df_all_full if corpus_df is not None else None, total_loaded, "m4_all")
                            else:
                                rec_one = get_program_record_by_id(chosen_ids[0])
                                if rec_one:
                                    cond_opt = render_choice_buttons(
                                        "Phạm vi biểu thức điều kiện:",
                                        options=[
                                            f"1. Tệp đang chọn bên trái ({rec_one['filename']})",
                                            f"2. Tổng quan biểu thức điều kiện toàn tập ({total_loaded} chương trình)",
                                        ],
                                        horizontal=True,
                                        key="out_cond_scope_radio",
                                    )
                                    if cond_opt.startswith("1."):
                                        render_single_file_conditions(rec_one)
                                    else:
                                        render_multi_conditions_panel(active_recs, df_all_full if corpus_df is not None else None, total_loaded, "m4_all")
                        else:
                            if not is_multi_selected:
                                rec_one = get_program_record_by_id(chosen_ids[0])
                            else:
                                pick_nid = st.selectbox(
                                    f"Đang chọn {len(chosen_ids)} tệp — chọn tệp để xem chi tiết nút cấu trúc:",
                                    options=chosen_ids,
                                    format_func=lambda sid: f"{sid}.c" if not sid.endswith(".c") else sid,
                                    key="ext_nodes_picker",
                                )
                                rec_one = get_program_record_by_id(pick_nid)
                            if rec_one:
                                render_generic_domain_nodes_panel(rec_one, active_dom)

# ==============================================================================
# BƯỚC 3: XUẤT KẾT QUẢ ĐẦU RA
# ==============================================================================
elif st.session_state.workflow_step == 3:
    active_recs = st.session_state.active_records
    corpus_df = st.session_state.active_corpus_df
    total_loaded = len(corpus_df) if corpus_df is not None else len(active_recs)
    is_multi_mode = (total_loaded > 1) and (st.session_state.left_select_mode == "Chọn nhiều tệp")
    active_dom = st.session_state.active_domain

    # Key của khung xuất cho phép thu khoảng cách riêng, không ảnh hưởng bảng khác.
    with st.container(border=True, key="step3_export_panel"):
        h1, h2, h3 = st.columns([2.8, 0.95, 1.05], gap="small", vertical_alignment="center")
        with h1:
            st.markdown('<span id="step3-header-marker"></span>', unsafe_allow_html=True)
            dom_pill = EXTENSIBLE_DOMAINS[active_dom]["short"]
            st.markdown(
                f'<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">'
                f'  <span class="panel-title">Xuất tệp kết quả đầu ra ({html.escape(dom_pill)})</span>'
                f'  <span class="panel-pill">{total_loaded} chương trình C</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with h2:
            if st.button("← Quay lại Bước 2", type="secondary", use_container_width=True, key="step3_back_btn"):
                _go_to_step(2)
                st.rerun()
        with h3:
            if st.button("Phân tích nguồn mới", type="primary", use_container_width=True, key="step3_restart_btn"):
                _go_to_step(1)
                st.rerun()

        if corpus_df is not None:
            all_valid_ids = corpus_df["submission_id"].astype(str).tolist()
            valid_set = set(all_valid_ids)
            df_all_full = corpus_df.copy()
            if "branching_type" not in df_all_full.columns:
                df_all_full["branching_type"] = "all"
        else:
            all_valid_ids = [r["submission_id"] for r in active_recs]
            valid_set = set(all_valid_ids)
            df_all_full = pd.DataFrame([
                {
                    "submission_id": r["submission_id"],
                    "filename": r["filename"],
                    "problem_id": r["problem_id"],
                    "status": r["status"],
                    "branching_type": r["branching_type"],
                    **r["features"],
                }
                for r in active_recs
            ])

        if is_multi_mode:
            chosen_ids = [x for x in st.session_state.selected_sub_ids if x in valid_set] or all_valid_ids
        else:
            sid_one = st.session_state.selected_sub_id if st.session_state.selected_sub_id in valid_set else all_valid_ids[0]
            chosen_ids = [sid_one]

        chosen_set = set(chosen_ids)
        is_multi_selected = len(chosen_ids) >= 2

        if active_dom != "conditional":
            if total_loaded == 1:
                target_exp_ids = chosen_ids
            else:
                exp_opt_ext = render_choice_buttons(
                    "Phạm vi xuất dữ liệu:",
                    options=[
                        f"1. Xuất toàn bộ tập dữ liệu ({total_loaded} chương trình)",
                        f"2. Chỉ xuất tệp đang chọn ({len(chosen_ids)} tệp)",
                    ],
                    horizontal=True,
                    key="step3_ext_scope",
                )
                target_exp_ids = all_valid_ids if exp_opt_ext.startswith("1.") else chosen_ids
            render_generic_export_panel(target_exp_ids, active_dom)
        else:
            if corpus_df is not None:
                df_selected_sub = df_all_full[df_all_full["submission_id"].astype(str).isin(chosen_set)].copy()
                recs_selected_sub = []
            else:
                recs_selected_sub = [r for r in active_recs if r["submission_id"] in chosen_set]
                df_selected_sub = df_all_full[df_all_full["submission_id"].astype(str).isin(chosen_set)].copy()

            export_single = False
            rec_one = None

            if total_loaded == 1:
                rec_one = get_program_record_by_id(chosen_ids[0])
                export_single = True
            elif is_multi_selected:
                if len(chosen_ids) < total_loaded:
                    exp_opt = render_choice_buttons(
                        "Phạm vi xuất dữ liệu:",
                        options=[
                            f"1. Xuất nhóm {len(chosen_ids)} tệp đã chọn ở Bước 2",
                            f"2. Xuất toàn bộ tập dữ liệu ({total_loaded} chương trình)",
                        ],
                        horizontal=True,
                        key="step3_exp_multi_scope",
                    )
                    if exp_opt.startswith("1."):
                        render_multi_export_panel(recs_selected_sub, df_selected_sub if corpus_df is not None else None, is_subset=True)
                    else:
                        render_multi_export_panel(active_recs, df_all_full if corpus_df is not None else None, is_subset=False)
                else:
                    render_multi_export_panel(active_recs, df_all_full if corpus_df is not None else None, is_subset=False)
            else:
                rec_one = get_program_record_by_id(chosen_ids[0])
                if rec_one:
                    exp_opt = render_choice_buttons(
                        "Phạm vi xuất dữ liệu:",
                        options=[
                            f"1. Xuất toàn bộ tập dữ liệu ({total_loaded} chương trình)",
                            f"2. Chỉ xuất tệp đang chọn ({rec_one['filename']})",
                        ],
                        horizontal=True,
                        key="step3_exp_single_scope",
                    )
                    export_single = exp_opt.startswith("2.")
                    if not export_single:
                        render_multi_export_panel(active_recs, df_all_full if corpus_df is not None else None, is_subset=False)

            # Xuất một tệp: giữ nguyên 22 cột bắt buộc; 5 cột nâng cao là tùy chọn.
            if export_single and rec_one is not None:
                st.markdown("#### 1. Tệp `features.csv`")
                inc_adv_single = False
                if st.session_state.get("enable_advanced_features", True) and rec_one.get("advanced_features"):
                    inc_adv_single = st.checkbox(
                        "Kèm 5 cột đặc trưng nâng cao vào tệp features.csv",
                        value=False,
                        key="chk_exp_adv_single",
                    )
                csv_df = pd.DataFrame([
                    {
                        "submission_id": rec_one["submission_id"],
                        "problem_id": rec_one["problem_id"],
                        "status": rec_one["status"],
                        **{k: rec_one["features"][k] for k in FEATURE_NAMES},
                        **({k: rec_one["advanced_features"].get(k, 0) for k in RECOMMENDED_ADVANCED_FEATURES} if inc_adv_single else {}),
                    }
                ])
                st.dataframe(csv_df, use_container_width=True, hide_index=True)
                st.download_button(
                    f"Tải xuống features.csv ({rec_one['submission_id']})",
                    data=csv_df.to_csv(index=False).encode("utf-8"),
                    file_name=f"features_{rec_one['submission_id']}.csv",
                    mime="text/csv",
                    type="primary",
                )

                st.markdown('<div class="compact-divider" role="separator"></div>', unsafe_allow_html=True)
                st.markdown("#### 2. Tệp `conditions.jsonl`")
                # JSON đẹp để xem trước; JSONL tải xuống luôn một đối tượng trên mỗi dòng.
                std_conds = rec_one["std_conditions"]
                pretty_display_text = "\n\n".join(format_json_like_guide(rec) for rec in std_conds)
                jsonl_download_text = "\n".join(json.dumps(rec, ensure_ascii=False) for rec in std_conds)

                st.code(pretty_display_text if pretty_display_text else "// Không có biểu thức điều kiện", language="json")
                st.download_button(
                    f"Tải xuống conditions.jsonl ({len(std_conds)} bản ghi)",
                    data=jsonl_download_text.encode("utf-8"),
                    file_name=f"conditions_{rec_one['submission_id']}.jsonl",
                    mime="application/jsonl",
                    type="primary",
                )


# ==============================================================================
# CHÂN TRANG: sát đáy trang ngắn; khoảng cách tối thiểu 16px, chỉnh trong CSS
# ==============================================================================
st.markdown(
    """
    <div class="app-footer-fixed" role="contentinfo">
        <div><strong>Đồ án chuyên ngành — 2026</strong> · Công cụ trích xuất đặc trưng cấu trúc điều kiện trong chương trình C</div>
        <div>Lớp: <strong>DA23TTA</strong> · MSSV: <strong>110123042</strong> · Sinh viên thực hiện: <strong>Trần Kim Tài</strong></div>
    </div>
    """,
    unsafe_allow_html=True,
)
