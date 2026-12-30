"""Tổng hợp và thống kê kết quả trích xuất đặc trưng chương trình C.

Mô-đun nghiệp vụ độc lập với Streamlit và Altair: nhận vector đặc trưng,
bảng Pandas hoặc bản ghi phân tích, trả về số liệu/bảng cho giao diện.
Không phân tích lại AST, không thay đổi dữ liệu đầu vào.
"""
import pandas as pd
from decimal import Decimal, ROUND_HALF_UP

from src.models import (
    FEATURE_NAMES, FEATURE_GROUPS, FEATURE_DESCRIPTIONS,
    RECOMMENDED_ADVANCED_FEATURES, ADVANCED_FEATURE_SPECS,
)

STRUCTURAL_COUNTS = ("if_count", "switch_count", "ternary_count")
STRUCTURAL_FEATURES = tuple(FEATURE_NAMES[:8])
STRUCTURAL_LABELS = dict(zip(STRUCTURAL_FEATURES, (
    "if", "if-else", "else-if", "switch", "case", "default", "?:", "Độ sâu tối đa"
)))
COMPARISON_COUNTS = ("lt_count", "le_count", "gt_count", "ge_count", "eq_count", "ne_count")
LOGICAL_COUNTS = ("and_count", "or_count", "not_count")
ADVANCED_GROUP_TITLE = "Nhóm 6: Đặc trưng nâng cao (5 đặc trưng)"


def summarize_program(features: dict) -> dict:
    """Tổng quan đặc trưng của một chương trình."""
    return {
        "total_struct": sum(features[k] for k in STRUCTURAL_COUNTS),
        "total_cmp": sum(features[k] for k in COMPARISON_COUNTS),
        "total_log": sum(features[k] for k in LOGICAL_COUNTS),
        "max_depth": features["max_nesting_depth"],
        "condition_count": features["condition_count"],
        "simple_count": features["simple_condition_count"],
        "compound_count": features["compound_condition_count"],
        "constant_count": features["constant_count"],
        "unique_constant_count": features["unique_constant_count"],
    }


def summarize_feature(series: pd.Series) -> dict:
    """Tổng, trung bình, độ lệch chuẩn mẫu và lớn nhất của một đặc trưng."""
    n = len(series)
    return {
        "total": int(series.sum()) if n else 0,
        "mean": round(float(series.mean()), 2) if n else 0.0,
        "std": round(float(series.std()), 2) if n > 1 else 0.0,
        "max": int(series.max()) if n else 0,
    }


def summarize_corpus(df: pd.DataFrame) -> dict:
    """Tổng hợp trên tập chương trình đang được lựa chọn."""
    return {
        "total_struct": int(sum(df[k].sum() for k in STRUCTURAL_COUNTS)),
        "max_depth": int(df["max_nesting_depth"].max()) if len(df) else 0,
        "total_cmp": int(sum(df[k].sum() for k in COMPARISON_COUNTS)),
        "total_log": int(sum(df[k].sum() for k in LOGICAL_COUNTS)),
        "condition_count": int(df["condition_count"].sum()),
        "simple_count": int(df["simple_condition_count"].sum()),
        "compound_count": int(df["compound_condition_count"].sum()),
    }


def filter_corpus(df: pd.DataFrame, problem_id=None, status=None) -> pd.DataFrame:
    """Lọc dữ liệu theo bài toán và trạng thái, không sửa bảng gốc."""
    result = df
    if problem_id is not None:
        result = result[result["problem_id"] == problem_id]
    if status is not None:
        result = result[result["status"] == status]
    return result.copy()


def summarize_advanced(advanced_records: list[dict]) -> dict:
    """Tập hợp nâng cao: tổng, cực đại hoặc trung bình tùy định nghĩa."""
    if not advanced_records:
        return {}
    return {
        "independent_if_count": sum(int(a.get("independent_if_count", 0)) for a in advanced_records),
        "max_else_chain_length": max(int(a.get("max_else_chain_length", 0)) for a in advanced_records),
        "max_condition_terms": max(int(a.get("max_condition_terms", 0)) for a in advanced_records),
        "avg_condition_terms": round(sum(float(a.get("avg_condition_terms", 0.0)) for a in advanced_records) / len(advanced_records), 2),
        "negated_condition_count": sum(int(a.get("negated_condition_count", 0)) for a in advanced_records),
    }


def build_single_group_data(features: dict, advanced: dict | None = None) -> dict[str, pd.DataFrame]:
    """Dữ liệu biểu đồ từng nhóm của một chương trình."""
    result = {
        title: pd.DataFrame([
            {"Tên đặc trưng": k, "Giá trị": int(features[k]),
             "Mô tả quy tắc tính": FEATURE_DESCRIPTIONS.get(k, "")}
            for k in keys
        ])
        for title, keys in FEATURE_GROUPS.items()
    }
    if advanced:
        rows = []
        for k in RECOMMENDED_ADVANCED_FEATURES:
            raw_value = advanced.get(k, 0)
            value = round(float(raw_value), 2) if isinstance(raw_value, float) else int(raw_value)
            rows.append({
                "Tên đặc trưng": k, "Giá trị": value,
                "Mô tả quy tắc tính": ADVANCED_FEATURE_SPECS.get(k, {}).get("description", ""),
            })
        result[ADVANCED_GROUP_TITLE] = pd.DataFrame(rows)
    return result


def build_corpus_group_data(df: pd.DataFrame, use_mean: bool = False,
                            advanced_records: list[dict] | None = None) -> dict[str, pd.DataFrame]:
    """Chuẩn bị số liệu biểu đồ tổng hợp hoặc trung bình của các nhóm."""
    result = {}
    for title, keys in FEATURE_GROUPS.items():
        rows = []
        for k in keys:
            stats = summarize_feature(df[k])
            plot_value = stats["mean"] if use_mean else (
                stats["max"] if k == "max_nesting_depth" else stats["total"]
            )
            rows.append({
                "Tên đặc trưng": k, "Giá trị": plot_value,
                "Tổng": stats["total"], "Trung bình": stats["mean"], "Lớn nhất": stats["max"],
                "Mô tả quy tắc tính": FEATURE_DESCRIPTIONS.get(k, ""),
            })
        result[title] = pd.DataFrame(rows)

    if advanced_records:
        rows = []
        aggregate = summarize_advanced(advanced_records)
        for k in RECOMMENDED_ADVANCED_FEATURES:
            vals = [float(a.get(k, 0)) for a in advanced_records]
            total = round(sum(vals), 2) if k == "avg_condition_terms" else int(sum(vals))
            mean = round(sum(vals) / len(vals), 2)
            maximum = round(max(vals), 2) if k == "avg_condition_terms" else int(max(vals))
            rows.append({
                "Tên đặc trưng": k, "Giá trị": mean if use_mean else aggregate[k],
                "Tổng": total, "Trung bình": mean, "Lớn nhất": maximum,
                "Mô tả quy tắc tính": ADVANCED_FEATURE_SPECS.get(k, {}).get("description", ""),
            })
        result[ADVANCED_GROUP_TITLE] = pd.DataFrame(rows)
    return result


def depth_distribution(df: pd.DataFrame) -> pd.DataFrame:
    """Tần suất và tỷ lệ chương trình theo độ sâu lồng nhau."""
    counts = df["max_nesting_depth"].value_counts().sort_index().reset_index()
    counts.columns = ["Độ sâu", "Số chương trình"]
    counts["Độ sâu"] = counts["Độ sâu"].astype(str)
    counts["Tỷ lệ (%)"] = counts["Số chương trình"].apply(
        lambda v: round(v / len(df) * 100, 1) if len(df) else 0.0
    )
    counts["Nhãn"] = [f"{n} ({p}%)" for n, p in zip(counts["Số chương trình"], counts["Tỷ lệ (%)"])]
    return counts


def condition_distribution(df: pd.DataFrame) -> pd.DataFrame:
    """Tổng số và tỷ lệ điều kiện đơn/ghép."""
    simple = int(df["simple_condition_count"].sum())
    compound = int(df["compound_condition_count"].sum())
    total = simple + compound
    rows = []
    for label, value in (("Điều kiện đơn", simple), ("Điều kiện ghép", compound)):
        percent = round(value / total * 100, 1) if total else 0.0
        rows.append({"Loại điều kiện": label, "Số lượng": value, "Tỷ lệ (%)": percent,
                     "Nhãn": f"{value} ({percent}%)"})
    return pd.DataFrame(rows)


def problem_feature_means(df: pd.DataFrame, feature: str) -> pd.DataFrame:
    """Trung bình một đặc trưng theo mã bài toán."""
    result = df.groupby("problem_id")[feature].mean().round(2).reset_index().sort_values("problem_id")
    result.columns = ["Bài toán", "Trung bình"]
    return result


def _group_mean(series: pd.Series) -> float:
    """Làm tròn 2 chữ số theo quy tắc half-up; giữ 3 chữ số nếu số dương quá nhỏ."""
    if len(series) == 0:
        return 0.0
    value = Decimal(int(series.sum())) / Decimal(len(series))
    rounded = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if value > 0 and rounded == 0:
        rounded = value.quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return float(rounded)


def branching_feature_means(df: pd.DataFrame, feature: str) -> pd.DataFrame:
    """Trung bình một đặc trưng theo loại rẽ nhánh, tính trên các bài nộp trong nhóm."""
    result = df.groupby("branching_type", sort=True)[feature].agg(_group_mean).reset_index()
    result.columns = ["Nhóm bài toán", "Trung bình"]
    return result


def _structural_group_summary(df: pd.DataFrame, group: str, include_conditions: bool = False) -> pd.DataFrame:
    keys = list(STRUCTURAL_FEATURES)
    if include_conditions:
        keys += ["condition_count", "simple_condition_count", "compound_condition_count", "constant_count"]
    rows = []
    scope = df.dropna(subset=[group])
    for key, subset in scope.groupby(group, sort=True):
        row = {group: key, "Số bài nộp": len(subset)}
        row.update({feature: _group_mean(subset[feature]) for feature in keys})
        rows.append(row)
    return pd.DataFrame(rows, columns=[group, "Số bài nộp", *keys])


def problem_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Đủ 8 đặc trưng cấu trúc và các cột điều kiện, hằng số đã có theo mã bài."""
    table = _structural_group_summary(df, "problem_id", include_conditions=True)
    if "branching_type" in df.columns:
        lookup = df[["problem_id", "branching_type"]].dropna().drop_duplicates("problem_id")
        table = table.merge(lookup, on="problem_id", how="left", validate="one_to_one")
        table = table[["problem_id", "branching_type", "Số bài nộp", *STRUCTURAL_FEATURES,
                       "condition_count", "simple_condition_count", "compound_condition_count", "constant_count"]]
    return table


def branching_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Giá trị trung bình trên số chương trình thực tế của mỗi nhóm bài toán."""
    return _structural_group_summary(df, "branching_type", include_conditions=True)


def standard_test_comparison(records: list[dict]) -> tuple[dict, pd.DataFrame]:
    """Đối chiếu riêng 22 đặc trưng bắt buộc; không tính bất kỳ nhóm mở rộng nào."""
    rows = []
    for k in FEATURE_NAMES:
        zero = positive = checked = matched = 0
        for record in records:
            e = (record.get("expected") or {}).get(k)
            a = (record.get("test_actual") or record.get("features") or {}).get(k)
            if type(e) in (int, float):
                zero += int(e == 0)
                positive += int(e > 0)
                if type(a) in (int, float):
                    checked += 1
                    matched += int(a == e)
        rows.append({"Đặc trưng": k, "Kỳ vọng bằng 0": zero, "Kỳ vọng lớn hơn 0": positive,
                     "Số ca đối chiếu": checked, "Số ca khớp": matched,
                     "Số ca chưa khớp": len(records) - matched,
                     "Tỷ lệ khớp (%)": round(matched / len(records) * 100, 2) if records else 0.0})
    table = pd.DataFrame(rows)
    passed = 0
    for record in records:
        expected = record.get("expected") or {}
        actual = record.get("test_actual") or record.get("features") or {}
        passed += int(all(type(expected.get(k)) in (int, float)
                          and type(actual.get(k)) in (int, float)
                          and expected[k] == actual[k] for k in FEATURE_NAMES))
    required = len(records) * len(FEATURE_NAMES)
    total_matched = int(table["Số ca khớp"].sum())
    return {"cases": len(records), "cases_passed": passed, "required": required,
            "checked": int(table["Số ca đối chiếu"].sum()), "matched": total_matched,
            "unmatched": required - total_matched}, table


def status_comparison_chart_data(df: pd.DataFrame, selected_keys: list[str] | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Dữ liệu so sánh trung bình Accepted và Wrong Answer cho biểu đồ."""
    keys = [
        ("if_count", "if"), ("if_else_count", "if-else"), ("else_if_count", "else-if"),
        ("max_nesting_depth", "Độ sâu tối đa"), ("simple_condition_count", "ĐK đơn"),
        ("compound_condition_count", "ĐK ghép"), ("constant_count", "Hằng số"),
    ]
    if selected_keys is not None:
        labels = dict(keys)
        labels.update(STRUCTURAL_LABELS)
        labels.update({"condition_count": "Tổng điều kiện", "simple_condition_count": "ĐK đơn",
                       "compound_condition_count": "ĐK ghép", "constant_count": "Hằng số",
                       "unique_constant_count": "Hằng số phân biệt", "lt_count": "<", "le_count": "<=",
                       "gt_count": ">", "ge_count": ">=", "eq_count": "==", "ne_count": "!=",
                       "and_count": "&&", "or_count": "||", "not_count": "!"})
        keys = [(k, labels.get(k, k)) for k in selected_keys]
    subsets = [(df[df["status"] == "Accepted"], "Bài đạt"),
               (df[df["status"] == "Wrong Answer"], "Bài sai kết quả")]
    rows = [
        {"Đặc trưng": label, "Trạng thái": status,
         "Trung bình": round(float(subset[k].mean()), 2) if len(subset) else 0.0}
        for k, label in keys for subset, status in subsets
    ]
    return pd.DataFrame(rows), [label for _, label in keys]


def status_comparison_table(df: pd.DataFrame) -> pd.DataFrame:
    """So sánh mô tả toàn bộ 22 đặc trưng theo trạng thái bài nộp."""
    accepted = df[df["status"] == "Accepted"]
    wrong = df[df["status"] == "Wrong Answer"]
    rows = []
    for idx, k in enumerate(FEATURE_NAMES, 1):
        a, w = summarize_feature(accepted[k]), summarize_feature(wrong[k])
        rows.append({
            "STT": idx, "Tên đặc trưng": k,
            "Bài đạt (trung bình)": a["mean"], "Bài đạt (lớn nhất)": a["max"],
            "Bài sai kết quả (trung bình)": w["mean"], "Bài sai kết quả (lớn nhất)": w["max"],
        })
    return pd.DataFrame(rows)


def summarize_generic_counts(counts: dict) -> dict:
    """Thống kê một bộ quy tắc AST mở rộng."""
    total = sum(counts.values())
    top = max(counts, key=counts.get) if counts and total > 0 else "Chưa xuất hiện"
    return {"total": total, "active_rules": sum(1 for v in counts.values() if v > 0),
            "top_feature": top, "top_value": counts.get(top, 0) if total > 0 else 0}


def summarize_generic_batch(df: pd.DataFrame, rules: dict) -> tuple[int, float, pd.DataFrame]:
    """Tổng hợp các đặc trưng mở rộng của nhóm chương trình."""
    total = int(sum(df[k].sum() for k in rules))
    avg = round(total / max(len(df), 1), 2)
    rows = []
    for idx, (feat_name, (node_type, desc)) in enumerate(rules.items(), 1):
        stats = summarize_feature(df[feat_name])
        rows.append({
            "STT": idx, "Tên đặc trưng": feat_name, "Loại nút AST": node_type,
            "Tổng": stats["total"], "Trung bình": stats["mean"],
            "Lớn nhất": stats["max"], "Mô tả": desc,
        })
    return total, avg, pd.DataFrame(rows)


def summarize_condition_records(df: pd.DataFrame, program_count: int) -> dict:
    """Tổng quan các bản ghi điều kiện có sẵn trong bảng chi tiết."""
    total = len(df)
    if total:
        compound = int(df["logical_operators"].apply(
            lambda ops: any(op in ("&&", "||") for op in ops)).sum())
        max_depth = int(df["depth"].max())
    else:
        compound = max_depth = 0
    return {"total": total, "compound": compound, "simple": total - compound,
            "max_depth": max_depth, "average": round(total / max(program_count, 1), 2)}


def summarize_test_run(records: list[dict], elapsed_sec: float) -> dict:
    """Thống kê kiểm thử, không phụ thuộc vào trạng thái giao diện."""
    total = len(records)
    passed = sum(1 for r in records if r["status"] == "PASS")
    return {"total": total, "passed": passed, "failed": total - passed,
            "percent": passed / total * 100.0 if total else 0.0,
            "average_ms": elapsed_sec * 1000.0 / total if total else 0.0}


def summarize_run(meta: dict, available: int) -> dict:
    """Tổng hợp số chương trình thành công và hiệu năng lần chạy."""
    total = int(meta.get("total", available))
    success = int(meta.get("success", available))
    failed = int(meta.get("failed", max(total - success, 0)))
    elapsed = meta.get("elapsed_sec")
    average_ms = float(elapsed) * 1000.0 / success if elapsed and float(elapsed) > 0 and success else None
    return {"total": total, "success": success, "failed": failed,
            "percent": success / total * 100.0 if total else 0.0,
            "elapsed_sec": elapsed, "average_ms": average_ms}
