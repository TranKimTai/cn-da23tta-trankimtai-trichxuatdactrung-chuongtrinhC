"""
Mô-đun trích xuất đặc trưng cấu trúc điều kiện trong chương trình C từ cây cú pháp AST (Tree-sitter).

Hỗ trợ:
1. Các hàm tiện ích AST tương thích trực tiếp với src/utils.py
   (get_field, get_node_text, unwrap_parentheses_text, find_else_if_node, is_default_label).
2. 22 đặc trưng cấu trúc điều kiện bắt buộc (theo Feature_Specification.xlsx v1.0).
3. 5 đặc trưng nâng cao được đề xuất (independent_if_count, max_else_chain_length,
   max_condition_terms, avg_condition_terms, negated_condition_count).
4. Trích xuất tổng quát theo bộ quy tắc nút Tree-sitter tùy chỉnh (Vòng lặp, Hàm/Struct, JSON).
5. Hàm giao diện độc lập extract_features(source_code_or_path) không phụ thuộc CodeNet.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import re

from src.models import (
    FEATURE_NAMES,
    RECOMMENDED_ADVANCED_FEATURES,
)

COMPARISON_OP_TO_FEATURE = {
    "<": "lt_count",
    "<=": "le_count",
    ">": "gt_count",
    ">=": "ge_count",
    "==": "eq_count",
    "!=": "ne_count",
}

LOGICAL_OP_TO_FEATURE = {
    "&&": "and_count",
    "||": "or_count",
    "!": "not_count",
}

# Bộ 22 đặc trưng chuẩn: ưu tiên literal số và ký tự theo đặc tả.
# Không suy diễn giá trị từ biến/macro, không đếm chuỗi, true/false/NULL.
CONSTANT_NODE_TYPES = {"number_literal", "char_literal"}


def _numeric_literal_key(text: str) -> tuple:
    """Khóa so sánh giá trị số; không thay đổi literal gốc dùng trong JSONL."""
    raw = text.strip()
    clean = raw.replace("'", "")
    sign = -1 if clean.startswith("-") else 1
    body = clean[1:] if clean.startswith(("-", "+")) else clean
    try:
        integer = re.fullmatch(
            r"(0[xX][0-9a-fA-F]+|0[bB][01]+|[0-9]+)([uUlLwWbB]*)", body
        )
        if integer:
            digits = integer.group(1)
            if digits.lower().startswith("0x"):
                value = int(digits[2:], 16)
            elif digits.lower().startswith("0b"):
                value = int(digits[2:], 2)
            elif len(digits) > 1 and digits.startswith("0"):
                value = int(digits, 8)
            else:
                value = int(digits, 10)
            return ("number", Fraction(sign * value))

        # Số thực hệ 16, ví dụ 0x1.4p3 = 10.
        hexf = re.fullmatch(
            r"0[xX]([0-9a-fA-F]*)(?:\.([0-9a-fA-F]*))?[pP]([+-]?\d+)[fFlL]?", body
        )
        if hexf:
            whole, frac, exponent = hexf.groups()
            frac = frac or ""
            if not (whole or frac):
                raise ValueError("empty hexadecimal mantissa")
            exponent = int(exponent) - 4 * len(frac)
            if abs(exponent) > 10000:
                raise ValueError("exponent too large")
            val = Fraction(int(whole + frac, 16), 1)
            return ("number", sign * val * Fraction(2) ** exponent)

        dec = re.fullmatch(
            r"((?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)[fFlL]?", body
        )
        if dec:
            val = Decimal(dec.group(1))
            if abs(val.as_tuple().exponent) > 10000:
                raise ValueError("exponent too large")
            return ("number", sign * Fraction(val))
    except (ValueError, OverflowError, InvalidOperation):
        pass
    # Literal ngoài cú pháp chuẩn hóa: vẫn đếm và so sánh theo văn bản.
    return ("number_text", raw)


_CHAR_ESCAPES = {
    "a": 7, "b": 8, "f": 12, "n": 10, "r": 13, "t": 9, "v": 11,
    "'": 39, '"': 34, "?": 63, "\\": 92,
}


def _char_literal_key(text: str) -> tuple:
    """Chuẩn hóa ký tự đơn và escape thông dụng theo mã điểm ký tự."""
    raw = text.strip()
    match = re.fullmatch(r"(u8|[LuU])?'(.*)'", raw, flags=re.S)
    if not match:
        return ("char_text", raw)
    prefix, body = match.groups()
    code = None
    if len(body) == 1 and body != "\\":
        code = ord(body)
    elif body.startswith("\\"):
        esc = body[1:]
        try:
            if esc in _CHAR_ESCAPES:
                code = _CHAR_ESCAPES[esc]
            elif re.fullmatch(r"[0-7]{1,3}", esc):
                code = int(esc, 8)
            elif re.fullmatch(r"x[0-9a-fA-F]+", esc):
                code = int(esc[1:], 16)
            elif re.fullmatch(r"u[0-9a-fA-F]{4}|U[0-9a-fA-F]{8}", esc):
                code = int(esc[1:], 16)
        except ValueError:
            pass
    if code is not None:
        return ("char", prefix or "", code)
    # Hằng đa ký tự phụ thuộc triển khai C; không suy diễn.
    return ("char_text", raw)


def _signed_numeric_literal(node: Any, source_bytes: bytes):
    """Nhận literal số có dấu một ngôi trực tiếp, kể cả có ngoặc bao."""
    op = get_node_text(get_field(node, "operator"), source_bytes).strip()
    if op not in ("+", "-"):
        return None
    argument = _unwrap_parentheses(get_field(node, "argument"))
    if argument is None or argument.type != "number_literal":
        return None
    key = _numeric_literal_key(get_node_text(argument, source_bytes))
    if key[0] == "number":
        key = ("number", -key[1] if op == "-" else key[1])
    else:
        key = ("number_text", get_node_text(node, source_bytes).strip())
    return key



# ================= CÁC HÀM TIỆN ÍCH AST (DÙNG CHUNG VỚI src/utils.py) =================
def get_field(node: Any, field_name: str) -> Any:
    """Lấy nút con theo tên trường (field) của Tree-sitter một cách an toàn."""
    if node is None or not hasattr(node, "child_by_field_name"):
        return None
    return node.child_by_field_name(field_name)


def get_node_text(node: Any, source_bytes: bytes) -> str:
    """Lấy chuỗi mã nguồn tương ứng với một nút AST."""
    if node is None:
        return ""
    return source_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")


def _unwrap_parentheses(node: Any) -> Any:
    """Bóc các lớp ngoặc tròn ngoài cùng (parenthesized_expression)."""
    cur = node
    while cur is not None and cur.type == "parenthesized_expression":
        named = [c for c in cur.named_children if not c.is_extra and c.type != "comment"]
        if len(named) == 1:
            cur = named[0]
        else:
            break
    return cur


def unwrap_parentheses_text(node: Any, source_bytes: bytes) -> str:
    """Bóc ngoặc tròn ngoài cùng của biểu thức điều kiện và chuẩn hóa khoảng trắng trên một dòng."""
    if node is None:
        return ""
    inner = _unwrap_parentheses(node)
    text = " ".join(get_node_text(inner, source_bytes).split())
    while text.startswith("(") and text.endswith(")"):
        # Chỉ bóc cặp ngoặc bao trọn toàn bộ chuỗi
        depth = 0
        wraps_all = True
        for i, ch in enumerate(text):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0 and i < len(text) - 1:
                    wraps_all = False
                    break
        if wraps_all and depth == 0:
            text = text[1:-1].strip()
        else:
            break
    return text


def _alternative_body(alternative_node: Any) -> Any:
    """Bóc else_clause, bỏ comment/extra, không đi xuyên khối lệnh."""
    if alternative_node is None:
        return None
    if alternative_node.type != "else_clause":
        return alternative_node
    return next(
        (c for c in alternative_node.named_children
         if not c.is_extra and c.type != "comment"), None
    )


def find_else_if_node(alternative_node: Any) -> Any:
    """R01/R02: chỉ if trực tiếp trong alternative là else-if."""
    body = _alternative_body(alternative_node)
    return body if body is not None and body.type == "if_statement" else None


def is_default_label(case_node: Any, source_bytes: bytes) -> bool:
    """Phân biệt nhãn default: với case <value>: trong cấu trúc switch-case."""
    if case_node is None:
        return False
    if get_field(case_node, "value") is not None:
        return False
    for child in case_node.children:
        if not child.is_named:
            tok = get_node_text(child, source_bytes).strip()
            if tok == "default":
                return True
            if tok == "case":
                return False
    return False


# Alias nội bộ để giữ code gọn rõ
_node_text = get_node_text
_is_default_case = is_default_label


def _get_else_body(if_node: Any) -> Any:
    """Lấy đúng thân nhánh else kể cả có chú thích trước thân."""
    return _alternative_body(get_field(if_node, "alternative"))


def _count_atomic_terms(expr_node: Any, source_bytes: bytes) -> int:
    """
    Đếm số mệnh đề nguyên tử (atomic predicates) trong một biểu thức điều kiện
    bằng cách tách đệ quy theo các toán tử logic ghép && và ||.
    """
    if expr_node is None:
        return 0
    node = _unwrap_parentheses(expr_node)
    if node is None:
        return 0

    if node.type == "binary_expression":
        op_node = get_field(node, "operator")
        op_txt = get_node_text(op_node, source_bytes).strip() if op_node is not None else ""
        if op_txt in ("&&", "||"):
            left_node = get_field(node, "left")
            right_node = get_field(node, "right")
            return _count_atomic_terms(left_node, source_bytes) + _count_atomic_terms(right_node, source_bytes)

    return 1


def _analyze_condition_expression(
    cond_node: Any,
    source_bytes: bytes,
) -> dict[str, Any]:
    """
    Phân tích một biểu thức điều kiện boolean đơn lẻ:
    - Chuỗi biểu thức sạch (đã bỏ ngoặc ngoài cùng của if).
    - Danh sách toán tử so sánh, toán tử logic, hằng số.
    - Xác định điều kiện đơn / ghép, số mệnh đề nguyên tử, có phủ định hay không.
    """
    inner = _unwrap_parentheses(cond_node)
    expr_str = unwrap_parentheses_text(cond_node, source_bytes)

    comp_ops: list[str] = []
    log_ops: list[str] = []
    constants: list[str] = []
    constant_keys: list[tuple] = []

    def _record_literal(n: Any, key: tuple) -> None:
        constants.append(get_node_text(n, source_bytes).strip())
        constant_keys.append(key)

    def _walk_expr(n: Any) -> None:
        if n is None or n.type == "comment":
            return
        # Nếu ?: nằm trong condition bao ngoài, phần condition của ?: thuộc
        # bản ghi riêng. Hai nhánh giá trị vẫn thuộc condition bao ngoài.
        # Nhờ vậy mỗi nút toán tử/literal chỉ được đếm một lần.
        if n.type == "conditional_expression":
            _walk_expr(get_field(n, "consequence"))
            _walk_expr(get_field(n, "alternative"))
            return

        # Tránh nhập toán tử của câu lệnh điều kiện bên trong biểu thức
        # statement-expression (GNU extension) vào bản ghi cha.
        if n.type in ("if_statement", "switch_statement"):
            return

        if n.type == "binary_expression":
            op_node = get_field(n, "operator")
            op_txt = get_node_text(op_node, source_bytes).strip()
            _walk_expr(get_field(n, "left"))
            if op_txt in COMPARISON_OP_TO_FEATURE:
                comp_ops.append(op_txt)
            elif op_txt in ("&&", "||"):
                log_ops.append(op_txt)
            _walk_expr(get_field(n, "right"))
            return

        if n.type == "unary_expression":
            op_txt = get_node_text(get_field(n, "operator"), source_bytes).strip()
            arg_node = get_field(n, "argument")
            if op_txt == "!":
                log_ops.append("!")
            key = _signed_numeric_literal(n, source_bytes)
            if key is not None:
                _record_literal(n, key)
                return
            _walk_expr(arg_node)
            return

        if n.type == "number_literal":
            _record_literal(n, _numeric_literal_key(get_node_text(n, source_bytes)))
            return
        if n.type == "char_literal":
            _record_literal(n, _char_literal_key(get_node_text(n, source_bytes)))
            return
        if n.type in ("string_literal", "concatenated_string", "true", "false", "null"):
            return

        for child in n.named_children:
            _walk_expr(child)

    _walk_expr(inner)
    # R06: Phân loại đơn/ghép và phủ định nhất quán với các toán tử logic thuộc
    # chính điều kiện này (không gộp toán tử từ phần condition của ?: lồng bên trong).
    is_compound = any(op in ("&&", "||") for op in log_ops)
    has_negation = "!" in log_ops
    term_count = _count_atomic_terms(inner, source_bytes)

    return {
        "expression": expr_str,
        "comparison_operators": comp_ops,
        "logical_operators": log_ops,
        "constants": constants,
        "constant_keys": constant_keys,
        "is_compound": is_compound,
        "has_negation": has_negation,
        "term_count": term_count,
    }


def _measure_else_chain_length(head_if_node: Any) -> int:
    """
    Tính độ dài chuỗi if - else if bắt đầu từ một nút if đầu chuỗi.
    Quy ước: tính cả nút if đầu tiên và tất cả các nhánh else-if nối tiếp.
    """
    length = 1
    cur = head_if_node
    while cur is not None:
        else_if = find_else_if_node(get_field(cur, "alternative"))
        if else_if is not None:
            length += 1
            cur = else_if
        else:
            break
    return length


def extract_all_features_and_conditions(
    root_node: Any,
    source_bytes: bytes,
) -> tuple[dict[str, int], dict[str, int | float], list[dict[str, Any]]]:
    """
    Duyệt cây cú pháp AST một lượt để trích xuất đồng thời:
    - features_22: 22 đặc trưng cấu trúc điều kiện bắt buộc.
    - advanced_5: 5 đặc trưng nâng cao được đề xuất theo Feature_Specification.xlsx.
    - conditions: danh sách chi tiết từng biểu thức điều kiện.
    """
    features: dict[str, int] = {k: 0 for k in FEATURE_NAMES}
    conditions: list[dict[str, Any]] = []
    unique_constants: set[tuple] = set()

    # Biến tích lũy cho 5 đặc trưng nâng cao
    independent_if_count = 0
    max_else_chain_length = 0
    term_counts: list[int] = []
    negated_condition_count = 0

    def _record_condition(cond_node: Any, cond_type: str, depth: int, line_num: int) -> None:
        nonlocal negated_condition_count
        info = _analyze_condition_expression(cond_node, source_bytes)

        features["condition_count"] += 1
        if info["is_compound"]:
            features["compound_condition_count"] += 1
        else:
            features["simple_condition_count"] += 1

        for op in info["comparison_operators"]:
            feat_k = COMPARISON_OP_TO_FEATURE.get(op)
            if feat_k:
                features[feat_k] += 1

        for op in info["logical_operators"]:
            feat_k = LOGICAL_OP_TO_FEATURE.get(op)
            if feat_k:
                features[feat_k] += 1

        features["constant_count"] += len(info["constants"])
        unique_constants.update(info["constant_keys"])

        term_counts.append(int(info["term_count"]))
        if info["has_negation"]:
            negated_condition_count += 1

        conditions.append({
            "line": line_num,
            "type": cond_type,
            "depth": depth,
            "expression": info["expression"],
            "is_compound": info["is_compound"],
            "comparison_operators": info["comparison_operators"],
            "logical_operators": info["logical_operators"],
            "constants": info["constants"],
            "term_count": info["term_count"],
            "has_negation": info["has_negation"],
        })

    def _walk(node: Any, cond_depth: int, is_else_if: bool = False) -> None:
        nonlocal independent_if_count, max_else_chain_length
        if node is None:
            return

        ntype = node.type

        if ntype == "if_statement":
            # Chuỗi else-if ngang cấp giữ nguyên độ sâu với nút if đầu chuỗi
            my_depth = cond_depth if is_else_if else (cond_depth + 1)
            if my_depth > features["max_nesting_depth"]:
                features["max_nesting_depth"] = my_depth

            features["if_count"] += 1
            if is_else_if:
                features["else_if_count"] += 1
            else:
                if cond_depth == 0:
                    independent_if_count += 1
                chain_len = _measure_else_chain_length(node)
                if chain_len > max_else_chain_length:
                    max_else_chain_length = chain_len

            cond_node = get_field(node, "condition")
            if cond_node is not None:
                _record_condition(
                    cond_node=cond_node,
                    cond_type="else-if" if is_else_if else "if",
                    depth=my_depth,
                    line_num=node.start_point[0] + 1,
                )
                # Duyệt riêng mọi cấu trúc điều kiện nằm trong biểu thức condition
                _walk(cond_node, my_depth, is_else_if=False)

            cons_node = get_field(node, "consequence")
            if cons_node is not None:
                _walk(cons_node, my_depth, is_else_if=False)

            alt_node = get_field(node, "alternative")
            if alt_node is not None:
                else_if_child = find_else_if_node(alt_node)
                if else_if_child is not None:
                    _walk(else_if_child, my_depth, is_else_if=True)
                else:
                    features["if_else_count"] += 1
                    else_body = _get_else_body(node)
                    _walk(else_body if else_body is not None else alt_node, my_depth, is_else_if=False)
            return

        if ntype == "switch_statement":
            my_depth = cond_depth + 1
            if my_depth > features["max_nesting_depth"]:
                features["max_nesting_depth"] = my_depth

            features["switch_count"] += 1
            cond_node = get_field(node, "condition")
            if cond_node is not None:
                _walk(cond_node, my_depth, is_else_if=False)

            body_node = get_field(node, "body")
            if body_node is not None:
                _walk(body_node, my_depth, is_else_if=False)
            return

        if ntype == "case_statement":
            if is_default_label(node, source_bytes):
                features["default_count"] += 1
            else:
                features["case_count"] += 1
            for child in node.children:
                _walk(child, cond_depth, is_else_if=False)
            return

        if ntype == "conditional_expression":
            my_depth = cond_depth + 1
            if my_depth > features["max_nesting_depth"]:
                features["max_nesting_depth"] = my_depth

            features["ternary_count"] += 1
            cond_node = get_field(node, "condition")
            if cond_node is not None:
                _record_condition(
                    cond_node=cond_node,
                    cond_type="ternary",
                    depth=my_depth,
                    line_num=node.start_point[0] + 1,
                )
                _walk(cond_node, my_depth, is_else_if=False)

            cons_node = get_field(node, "consequence")
            alt_node = get_field(node, "alternative")
            if cons_node is not None:
                _walk(cons_node, my_depth, is_else_if=False)
            if alt_node is not None:
                _walk(alt_node, my_depth, is_else_if=False)
            return

        for child in node.children:
            _walk(child, cond_depth, is_else_if=False)

    _walk(root_node, 0, is_else_if=False)
    features["unique_constant_count"] = len(unique_constants)

    max_terms = max(term_counts) if term_counts else 0
    avg_terms = round(sum(term_counts) / len(term_counts), 2) if term_counts else 0.0

    advanced: dict[str, int | float] = {
        "independent_if_count": independent_if_count,
        "max_else_chain_length": max_else_chain_length,
        "max_condition_terms": max_terms,
        "avg_condition_terms": avg_terms,
        "negated_condition_count": negated_condition_count,
    }
    return features, advanced, conditions


def extract_features_and_conditions(
    root_node: Any,
    source_bytes: bytes,
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    """
    Giao diện chuẩn v1.0: trả về (22 đặc trưng bắt buộc, danh sách biểu thức điều kiện).
    Giữ tương thích ngược hoàn toàn với cli.py và các kịch bản kiểm thử hiện có.
    """
    features, _, conditions = extract_all_features_and_conditions(root_node, source_bytes)
    return features, conditions


def extract_advanced_features(
    root_node: Any,
    source_bytes: bytes,
) -> dict[str, int | float]:
    """Trả về 5 đặc trưng nâng cao theo Feature_Specification.xlsx."""
    _, advanced, _ = extract_all_features_and_conditions(root_node, source_bytes)
    return {k: advanced[k] for k in RECOMMENDED_ADVANCED_FEATURES}


def extract_generic_ast_rules(
    root_node: Any,
    source_bytes: bytes,
    node_rules: dict[str, tuple[str, str]],
) -> tuple[dict[str, int], list[dict[str, Any]]]:
    """
    Hàm trích xuất tổng quát trên Tree-sitter cho mọi miền cấu trúc khác
    (Vòng lặp, Hàm/Struct, hoặc bộ quy tắc JSON tùy chỉnh).
    """
    type_to_feats: dict[str, list[tuple[str, str]]] = {}
    for feat_name, (node_type, desc) in node_rules.items():
        type_to_feats.setdefault(node_type, []).append((feat_name, desc))

    counts: dict[str, int] = {feat_name: 0 for feat_name in node_rules}
    matched_nodes: list[dict[str, Any]] = []

    def _walk(node: Any, depth: int) -> None:
        if node.type in type_to_feats:
            snippet = get_node_text(node, source_bytes)
            first_line = snippet.splitlines()[0].strip() if snippet.splitlines() else snippet.strip()
            if len(first_line) > 90:
                first_line = first_line[:87] + "..."
            for feat_name, desc in type_to_feats[node.type]:
                counts[feat_name] += 1
                matched_nodes.append({
                    "line": node.start_point[0] + 1,
                    "feature": feat_name,
                    "node_type": node.type,
                    "depth": depth,
                    "description": desc,
                    "snippet": first_line,
                })
        for child in node.children:
            _walk(child, depth + 1)

    _walk(root_node, 0)
    return counts, matched_nodes


def extract_features(
    source: str | bytes | Path,
    include_advanced: bool = False,
) -> dict[str, int | float]:
    """
    API độc lập với CodeNet (theo Mục 7 Phiếu hướng dẫn):
    nhận trực tiếp chuỗi mã nguồn C, bytes, hoặc đường dẫn tệp .c để trích xuất vector đặc trưng.
    """
    from src.parser import parse_source_code

    if isinstance(source, Path):
        src_bytes = source.read_bytes()
    elif isinstance(source, bytes):
        src_bytes = source
    elif isinstance(source, str):
        if "\n" not in source and Path(source).is_file():
            src_bytes = Path(source).read_bytes()
        else:
            src_bytes = source.encode("utf-8")
    else:
        raise TypeError("source phải là str, bytes hoặc pathlib.Path")

    tree = parse_source_code(src_bytes)
    base_feats, adv_feats, _ = extract_all_features_and_conditions(tree.root_node, src_bytes)
    if include_advanced:
        return {**base_feats, **adv_feats}
    return base_feats
