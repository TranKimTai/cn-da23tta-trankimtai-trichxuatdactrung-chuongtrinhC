import argparse
import json
import sys
import time
from pathlib import Path
import pandas as pd

from src.parser import parse_source_code
from src.models import FEATURE_NAMES, RECOMMENDED_ADVANCED_FEATURES, EXTENDED_DOMAIN_SCHEMAS
from src.extractor import (
    extract_features_and_conditions,
    extract_all_features_and_conditions,
    extract_generic_ast_rules,
)
from src.exporter import export_results


def format_standard_condition(submission_id: str, problem_id: str, rec: dict) -> dict:
    """Chuẩn hóa bản ghi điều kiện gồm đúng 9 trường theo Mục 9.2 Phiếu hướng dẫn."""
    # Extractor dùng "else-if" nội bộ; schema đầu ra yêu cầu "else_if".
    condition_type = "else_if" if rec["type"] == "else-if" else rec["type"]
    return {
        "submission_id": submission_id,
        "problem_id": problem_id,
        "line": rec["line"],
        "type": condition_type,
        "depth": rec["depth"],
        "expression": rec["expression"],
        "comparison_operators": list(rec["comparison_operators"]),
        "logical_operators": list(rec["logical_operators"]),
        "constants": list(rec["constants"]),
    }


def extract_from_source_code(
    source_code: str,
    submission_id: str = "s_demo",
    problem_id: str = "p_demo",
    status: str = "Accepted",
) -> tuple[dict, list[dict]]:
    """Trích xuất đặc trưng từ chuỗi mã nguồn C (độc lập với CodeNet)."""
    src_bytes = source_code.encode("utf-8")
    tree = parse_source_code(src_bytes)
    feats, conds = extract_features_and_conditions(tree.root_node, src_bytes)

    feature_row = {
        "submission_id": submission_id,
        "problem_id": problem_id,
        "status": status,
        **{k: feats[k] for k in FEATURE_NAMES},
    }
    condition_rows = [format_standard_condition(submission_id, problem_id, c) for c in conds]
    return feature_row, condition_rows


def extract_from_file(
    file_path: str | Path,
    submission_id: str | None = None,
    problem_id: str = "p_demo",
    status: str = "Accepted",
) -> tuple[dict, list[dict]]:
    """Trích xuất đặc trưng từ đường dẫn một tệp .c bất kỳ."""
    p = Path(file_path)
    sub_id = submission_id or p.stem
    code_text = p.read_text(encoding="utf-8", errors="replace")
    return extract_from_source_code(code_text, submission_id=sub_id, problem_id=problem_id, status=status)


TEST_GROUP_LABELS = {
    "expected": "22 đặc trưng chuẩn",
    "expected_advanced": "5 đặc trưng nâng cao",
    "expected_loops": "5 đặc trưng vòng lặp",
    "expected_functions": "5 đặc trưng hàm/kiểu dữ liệu",
}


def _compare_expected_group(group, expected, actual, required_features):
    """Đối chiếu đủ khóa và giá trị số, không ép float thành int."""
    diffs = []
    if not isinstance(expected, dict):
        return {"checked": 0, "passed": False,
                "diffs": [f"{group}: nhóm kỳ vọng phải là một JSON object."]}

    for key in required_features:
        if key not in expected:
            diffs.append(f"{group}.{key}: thiếu giá trị kỳ vọng")

    checked = 0
    for key, exp_val in expected.items():
        if key not in actual:
            diffs.append(f"{group}.{key}: không có đặc trưng trong kết quả thực tế")
            continue
        checked += 1
        actual_val = actual[key]
        if type(exp_val) not in (int, float) or type(actual_val) not in (int, float):
            diffs.append(f"{group}.{key}: giá trị kỳ vọng và thực tế phải là số")
        elif actual_val != exp_val:
            diffs.append(f"{group}.{key}: expected={exp_val}, actual={actual_val}")

    return {"checked": checked, "passed": not diffs, "diffs": diffs}


def run_test_suite(cases_dir: str = "tests/cases", expected_dir: str = "tests/expected") -> list[dict]:
    """Kiểm thử bộ chuẩn và mọi nhóm mở rộng được khai báo trong tệp kỳ vọng."""
    c_dir = Path(cases_dir)
    e_dir = Path(expected_dir)
    if not c_dir.exists():
        return []

    results = []
    for c_path in sorted(c_dir.glob("*.c")):
        case_id = c_path.stem
        exp_path = e_dir / f"{case_id}.json"
        code_text = c_path.read_text(encoding="utf-8", errors="replace")
        src_bytes = code_text.encode("utf-8")
        t0 = time.perf_counter()
        tree = parse_source_code(src_bytes)

        # Một lần phân tích bộ chuẩn và nâng cao, giữ chung danh sách điều kiện.
        actual_feats, actual_advanced, actual_conds = extract_all_features_and_conditions(
            tree.root_node, src_bytes
        )
        extract_ms = (time.perf_counter() - t0) * 1000.0
        expected_dict = {}
        diffs = []
        group_results = {}
        if exp_path.exists():
            try:
                exp_data = json.loads(exp_path.read_text(encoding="utf-8-sig"))
                if not isinstance(exp_data, dict):
                    raise ValueError("Tệp kỳ vọng phải chứa một JSON object.")

                # Giữ tương thích với JSON cũ lưu trực tiếp từ điển đặc trưng.
                if "expected" not in exp_data and all(
                    key in FEATURE_NAMES for key in exp_data
                ):
                    exp_data = {"expected": exp_data}

                base_expected = exp_data.get("expected")
                expected_dict = base_expected if isinstance(base_expected, dict) else {}
                group_results["expected"] = _compare_expected_group(
                    "expected", base_expected, actual_feats, FEATURE_NAMES
                )

                # Chỉ kiểm tra nhóm mở rộng nếu tệp JSON có khai báo nhóm đó.
                if "expected_advanced" in exp_data:
                    group_results["expected_advanced"] = _compare_expected_group(
                        "expected_advanced", exp_data["expected_advanced"],
                        actual_advanced, RECOMMENDED_ADVANCED_FEATURES
                    )
                for domain in ("loops", "functions"):
                    group = f"expected_{domain}"
                    if group in exp_data:
                        rules = EXTENDED_DOMAIN_SCHEMAS[domain]["rules"]
                        actual, _ = extract_generic_ast_rules(tree.root_node, src_bytes, rules)
                        group_results[group] = _compare_expected_group(
                            group, exp_data[group], actual, rules
                        )

                # Không bỏ qua các nhóm kỳ vọng chưa được hỗ trợ.
                for group in exp_data:
                    if group.startswith("expected_") and group not in TEST_GROUP_LABELS:
                        diffs.append(f"{group}: nhóm kỳ vọng chưa được hỗ trợ")

                for result in group_results.values():
                    diffs.extend(result["diffs"])
            except (OSError, UnicodeError, ValueError) as exc:
                diffs.append(f"Tệp kỳ vọng không hợp lệ: {exc}")
        else:
            diffs.append("Không tìm thấy tệp kỳ vọng (.json)")

        results.append({
            "case_id": case_id,
            "filename": c_path.name,
            "code": code_text,
            "has_error": tree.root_node.has_error,
            "extract_ms": extract_ms,
            "has_expected": exp_path.exists(),
            "expected": expected_dict,
            "actual": actual_feats,
            "advanced": actual_advanced,
            "conditions": actual_conds,
            "passed": exp_path.exists() and bool(group_results) and not diffs,
            "diffs": diffs,
            "group_results": group_results,
        })
    return results


def _resolve_codenet_path(row: pd.Series, file_index: dict[str, Path]) -> Path | None:
    """Tìm đường dẫn tệp .c trong thư mục dataset/ dựa trên metadata submissions.csv."""
    raw_path = str(row.get("source_path", "")).strip()
    sub_id = str(row.get("submission_id", "")).strip()
    prob_id = str(row.get("problem_id", "")).strip()
    status = str(row.get("status", "")).strip()

    candidates = [
        Path(raw_path),
        Path("dataset") / raw_path,
        Path("dataset/source") / prob_id / status / f"{sub_id}.c",
        Path("dataset/source") / prob_id / f"{sub_id}.c",
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    return file_index.get(sub_id)


def run_codenet_corpus(
    submissions_csv: str = "dataset/metadata/submissions.csv",
    output_dir: str = "output",
    progress_callback=None,
) -> dict:
    """Chạy bộ trích xuất trên toàn bộ 1.200 chương trình C của CodeNet và xuất CSV/JSONL."""
    meta_path = Path(submissions_csv)
    if not meta_path.exists():
        raise FileNotFoundError(f"Không tìm thấy tệp metadata: {submissions_csv}")

    meta_df = pd.read_csv(meta_path)
    dataset_dir = Path("dataset")
    file_index = {p.stem: p for p in dataset_dir.rglob("*.c")} if dataset_dir.exists() else {}

    features_list = []
    conditions_list = []
    failed_list = []
    syntax_error_ids = []
    total = len(meta_df)
    start_time = time.perf_counter()

    for idx, row in meta_df.iterrows():
        sub_id = str(row["submission_id"]).strip()
        prob_id = str(row["problem_id"]).strip()
        status = str(row["status"]).strip()
        c_path = _resolve_codenet_path(row, file_index)

        if c_path is not None and c_path.is_file():
            try:
                code_text = c_path.read_text(encoding="utf-8", errors="replace")
                src_bytes = code_text.encode("utf-8")
                tree = parse_source_code(src_bytes)
                if tree.root_node.has_error:
                    syntax_error_ids.append(sub_id)
                feats, conds = extract_features_and_conditions(tree.root_node, src_bytes)
                f_row = {
                    "submission_id": sub_id,
                    "problem_id": prob_id,
                    "status": status,
                    **{k: feats[k] for k in FEATURE_NAMES},
                }
                c_rows = [format_standard_condition(sub_id, prob_id, c) for c in conds]
                features_list.append(f_row)
                conditions_list.extend(c_rows)
            except Exception as exc:
                failed_list.append({"submission_id": sub_id, "error": str(exc)})
        else:
            failed_list.append({"submission_id": sub_id, "error": "Không tìm thấy tệp .c"})

        if progress_callback is not None and ((idx + 1) % 50 == 0 or (idx + 1) == total):
            progress_callback(idx + 1, total)

    elapsed = time.perf_counter() - start_time
    if features_list:
        export_results(features_list, conditions_list, output_dir=output_dir)
        metrics = {
            "total": total,
            "success": len(features_list),
            "failed": len(failed_list),
            "syntax_errors": len(syntax_error_ids),
            "elapsed_sec": elapsed,
            "conditions_count": len(conditions_list),
        }
        metrics_path = Path(output_dir) / "run_metrics.json"
        metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "total": total,
        "success": len(features_list),
        "failed": len(failed_list),
        "failed_details": failed_list,
        "syntax_errors": len(syntax_error_ids),
        "syntax_error_ids": syntax_error_ids,
        "elapsed_sec": elapsed,
        "features_df": pd.DataFrame(features_list),
        "conditions_count": len(conditions_list),
    }


def main():
    parser = argparse.ArgumentParser(description="CLI Trích xuất đặc trưng cấu trúc điều kiện trong chương trình C")
    parser.add_argument("--mode", choices=["test", "dataset", "file"], required=True, help="Chế độ chạy: test | dataset | file")
    parser.add_argument("--file", type=str, help="Đường dẫn tệp .c khi chạy chế độ --mode file")
    args = parser.parse_args()

    if args.mode == "test":
        res = run_test_suite()
        if not res:
            print("Thư mục tests/cases/ hiện chưa có tệp .c nào.")
            return
        passed = sum(1 for r in res if r["passed"])
        print(f"Kết quả kiểm thử: {passed}/{len(res)} ca đạt PASS.")
        for r in res:
            status = "PASS" if r["passed"] else f"FAIL ({'; '.join(r['diffs'])})"
            print(f" - {r['case_id']}: {status}")
        print("\nKết quả theo nhóm đặc trưng:")
        for group, label in TEST_GROUP_LABELS.items():
            checked_group = [r["group_results"][group] for r in res if group in r["group_results"]]
            if checked_group:
                group_passed = sum(1 for g in checked_group if g["passed"])
                comparisons = sum(g["checked"] for g in checked_group)
                print(f" - {label}: {group_passed}/{len(checked_group)} ca đạt "
                      f"({comparisons} giá trị đã đối chiếu)")
            else:
                print(f" - {label}: chưa có ca kiểm thử khai báo.")
        if passed < len(res):
            sys.exit(1)

    elif args.mode == "dataset":
        summary = run_codenet_corpus()
        msg = (
            f"Hoàn tất Corpus: {summary['success']}/{summary['total']} thành công, "
            f"{summary['failed']} lỗi đọc/xử lý, "
            f"{summary['syntax_errors']} tệp có cảnh báo cú pháp AST, "
            f"thời gian: {summary['elapsed_sec']:.2f}s."
        )
        print(msg)

    elif args.mode == "file":
        if not args.file:
            print("Vui lòng truyền tham số --file <đường_dẫn_tệp.c>")
            return
        f_row, c_rows = extract_from_file(args.file)
        print(json.dumps(f_row, ensure_ascii=False, indent=2))
        print(f"Số biểu thức điều kiện: {len(c_rows)}")


if __name__ == "__main__":
    main()