from src.extractor import (
    get_field,
    get_node_text,
    unwrap_parentheses_text,
    find_else_if_node,
    is_default_label,
)


def collect_ast_branches(root_node, source_bytes):
    branches = [
        {
            "label": "🌐 0. Xem tất cả (Toàn bộ cây AST — translation_unit)",
            "node": root_node,
        }
    ]
    counter = 1

    def walk_branches(node, is_else_if=False):
        nonlocal counter
        if node is None:
            return

        line_start = node.start_point[0] + 1
        line_end = node.end_point[0] + 1

        if node.type == "function_definition":
            decl = get_field(node, "declarator")
            fn_name = get_node_text(decl, source_bytes) if decl else "function"
            branches.append({"label": f"📦 {counter}. Hàm `{fn_name}` (Dòng {line_start}–{line_end})", "node": node})
            counter += 1

        elif node.type == "if_statement":
            cond_node = get_field(node, "condition")
            cond_txt = unwrap_parentheses_text(cond_node, source_bytes)
            tag = "Nhánh else-if" if is_else_if else "Cấu trúc if"
            branches.append({"label": f"🔀 {counter}. {tag}: `if ({cond_txt})` (Dòng {line_start}–{line_end})", "node": node})
            counter += 1

            if cond_node is not None:
                branches.append({"label": f"   🎯 {counter}. Chỉ riêng Biểu thức điều kiện: `{cond_txt}` (Dòng {line_start})", "node": cond_node})
                counter += 1

            consequence = get_field(node, "consequence")
            alternative = get_field(node, "alternative")
            if cond_node is not None:
                walk_branches(cond_node, False)
            if consequence is not None:
                walk_branches(consequence, False)
            if alternative is not None:
                else_if_child = find_else_if_node(alternative)
                if else_if_child is not None:
                    walk_branches(else_if_child, True)
                else:
                    branches.append({"label": f"↪️ {counter}. Nhánh `else` (Dòng {alternative.start_point[0] + 1}–{alternative.end_point[0] + 1})", "node": alternative})
                    counter += 1
                    walk_branches(alternative, False)
            return

        elif node.type == "switch_statement":
            cond_node = get_field(node, "condition")
            cond_txt = unwrap_parentheses_text(cond_node, source_bytes)
            branches.append({"label": f"🎛️ {counter}. Cấu trúc `switch ({cond_txt})` (Dòng {line_start}–{line_end})", "node": node})
            counter += 1

        elif node.type == "case_statement":
            if is_default_label(node, source_bytes):
                branches.append({"label": f"   📍 {counter}. Nhãn `default:` (Dòng {line_start}–{line_end})", "node": node})
            else:
                val_node = get_field(node, "value")
                val_txt = get_node_text(val_node, source_bytes)
                branches.append({"label": f"   📍 {counter}. Nhãn `case {val_txt}:` (Dòng {line_start}–{line_end})", "node": node})
            counter += 1

        elif node.type == "conditional_expression":
            expr_txt = " ".join(get_node_text(node, source_bytes).split())
            branches.append({"label": f"❓ {counter}. Toán tử 3 ngôi `?:`: `{expr_txt}` (Dòng {line_start})", "node": node})
            counter += 1

        for child in node.named_children:
            walk_branches(child, False)

    walk_branches(root_node, False)
    return branches
