"""Bộ vẽ SVG cục bộ cho các nút có tên của cây cú pháp Tree-sitter.

Chỉ nhận cây đã phân tích và mã nguồn để trình bày, không thay đổi cấu trúc
cây, vị trí dòng, nhãn trường hay kết quả trích xuất trong src/.
"""
from html import escape
import math
import unicodedata
import re
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
# Mã phiên bản giao diện bộ vẽ; Python và JavaScript phải cùng phiên bản.
AST_VIEWER_API_VERSION = 3
BRANCH = {'if_statement', 'else_clause', 'switch_statement', 'case_statement', 'conditional_expression'}
CONTAINERS = {'compound_statement', 'translation_unit', 'argument_list',
              'parameter_list', 'initializer_list', 'field_declaration_list'}
EXPR = {'binary_expression', 'unary_expression', 'parenthesized_expression'}


def _xml(value):
    """Loại ký tự điều khiển không hợp lệ và escape nội dung trước khi chèn SVG."""
    value = ''.join(c for c in str(value) if c in '\t\n\r' or 32 <= ord(c) < 0xD800 or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF)
    return escape(value, quote=True)


def _short(value, limit):
    """Rút ngắn nhãn, giữ thêm mã nguồn trong chú thích khi rê chuột."""
    return value if len(value) <= limit else value[:limit-1] + '…'


def _text_width(text, bold=False):
    """Ước lượng độ rộng chữ Arial 16 px khi xuất SVG ngoại tuyến."""
    width = 0
    for c in unicodedata.normalize('NFD', text):
        if unicodedata.combining(c):
            continue
        if c in "ilI.,:;'!| ":
            width += 5
        elif c in "fjrt()[]{}":
            width += 6
        elif c in 'mwMW@%&…':
            width += 16 if c in 'MW@…' else 14
        elif c.isupper() or c in '+<>=#~':
            width += 12
        elif ord(c) > 255 and c not in 'đ':
            width += 18
        elif c in 'csvxyz':
            width += 8.5
        else:
            width += 9.3
    return math.ceil(width * (1.06 if bold else 1))


def _place(nodes, roots, horizontal, compact):
    """Ghép đường bao từng tầng. Hai cây con chỉ cách nhau ở tầng cùng tồn tại."""
    pad = 20
    for n in nodes:
        n['fw'] = _text_width(n.get('field', ''))
    if compact:
        top = pad
        for n in nodes:
            n['x'] = pad + n['w']/2 + n['depth']*42
            n['y'] = top + n['h']/2
            top += n['h'] + 14
    else:
        # Mỗi mức dùng chung một chiều cao (hoặc chiều rộng khi vẽ ngang).
        levels = [[0, 0] for _ in range(1 + max(n['depth'] for n in nodes))]
        for n in nodes:
            level = levels[n['depth']]
            level[0] = max(level[0], n['w'] if horizontal else n['h'])
            level[1] = max(level[1], n['fw'])
        starts = []
        offset = pad
        for depth, (extent, field_w) in enumerate(levels):
            if depth:
                offset += (field_w + 76) if horizontal else (62 if field_w else 40)
            starts.append(offset)
            offset += extent
        outlines = {}

        def join(group, gap, balance=0.5):
            # Dùng tọa độ tương đối và giải phóng đường bao sau khi ghép.
            merged = []
            for child in group:
                outline = outlines.pop(child)
                shift = max((right + gap - left for (_, right), (left, _) in zip(merged, outline)), default=0)
                nodes[child]['offset'] = shift
                for depth, (lo, hi) in enumerate(outline):
                    if depth < len(merged):
                        merged[depth] = (merged[depth][0], hi + shift)
                    else:
                        merged.append((lo + shift, hi + shift))
            center = nodes[group[-1]]['offset'] * balance
            for child in group:
                nodes[child]['offset'] -= center
            return [(lo-center, hi-center) for lo, hi in merged]

        for i in reversed(range(len(nodes))):
            n = nodes[i]
            half = (n['h'] if horizontal else max(n['w'], n['fw'] + 12))/2
            kids = n['children']
            # Với else-if, lùi nhánh điều kiện vào khoảng trống bên trái.
            balance = .5
            if not horizontal and n['type'] == 'if_statement' and len(kids) == 3:
                balance = .77 if n['else_if'] else .37
            below = join(kids, 22 if horizontal else 28, balance) if kids else []
            outlines[i] = [(-half, half)] + below
        forest = join(roots, 54)
        origin = pad - min(lo for lo, _ in forest)
        for root in roots:
            nodes[root]['axis'] = origin + nodes[root]['offset']
        for n in nodes:
            start = starts[n['depth']]
            if horizontal:
                n['x'], n['y'] = start + n['w']/2, n['axis']
            else:
                n['x'], n['y'] = n['axis'], start + n['h']/2
            for child in n['children']:
                nodes[child]['axis'] = n['axis'] + nodes[child]['offset']
    right = max(n['x'] + n['w']/2 + (n['fw']+16 if compact and n['fw'] else 0) for n in nodes)
    bottom = max(n['y'] + n['h']/2 for n in nodes)
    return math.ceil(right + pad), math.ceil(bottom + pad)


def _focus_branches(nodes, roots):
    """Chỉ giữ nhánh điều khiển, điều kiện và các nút trực tiếp của chúng.

    Mỗi nhánh ngoài cùng là một cây riêng. Không nối tắt qua các nút
    trung gian, không đổi vị trí dòng hay nhãn trường trong cây gốc.
    """
    has_branch = set()
    for i in reversed(range(len(nodes))):
        n = nodes[i]
        if n['type'] in BRANCH or any(c in has_branch for c in n['children']):
            has_branch.add(i)
    if not has_branch:
        return None

    small, small_roots, links = [], [], []
    stack = [(i, None, False) for i in reversed(roots)]
    while stack:
        i, parent, in_condition = stack.pop()
        n = nodes[i]
        kind = n['type']
        if parent is None and kind not in BRANCH:
            stack.extend((c, None, False) for c in reversed(n['children']) if c in has_branch)
            continue
        j = len(small)
        item = dict(n, children=[], depth=0 if parent is None else small[parent]['depth']+1)
        small.append(item)
        if parent is None:
            small_roots.append(j)
        else:
            small[parent]['children'].append(j)
            links.append((parent, j, n['role']))
        if kind == 'case_statement' and n['text'].startswith('default'):
            item['detail'] = 'default'
        # Các phép tính bên trong điều kiện được ghi nguyên biểu thức vào ô.
        if i not in has_branch and kind != 'parenthesized_expression':
            if in_condition or (parent is not None and small[parent]['type'] == 'conditional_expression'):
                item['detail'] = n['text']
            continue
        for c in reversed(n['children']):
            role = nodes[c]['role']
            if c in has_branch or role in ('condition', 'consequence', 'alternative', 'body', 'value') or (
                kind in ('else_clause', 'parenthesized_expression') and nodes[c]['type'] != 'comment'
            ):
                stack.append((c, j, in_condition or role in ('condition', 'value')))
    return small, small_roots, links


def build_ast_svg(targets, source, show_fields=True, highlight=True, hide_comments=True, max_nodes=2200, orientation="vertical", *, _variants=False):
    """Dựng SVG theo hướng dọc/ngang hoặc phân cấp gọn; trả SVG, số nút, chiều rộng, chiều cao."""
    if orientation not in ("vertical", "horizontal", "compact"):
        raise ValueError("Hướng bố trí cây không hợp lệ.")
    # Duyệt từng nút, giữ liên kết cha-con và nhãn trường của Tree-sitter.
    nodes, edges = [], []
    roots = []
    for target in targets:
        if target is None or (hide_comments and target.type == 'comment'):
            continue
        stack = [(target, None, '', 0)]
        while stack:
            node, parent, field, depth = stack.pop()
            if len(nodes) >= max_nodes:
                raise ValueError(f'Cây có hơn {max_nodes:,} nút hiển thị. Hãy chọn một hoặc vài nhánh nhỏ hơn để xem rõ sơ đồ.')
            i = len(nodes)
            op = node.child_by_field_name('operator')
            # Chỉ lấy một đoạn mã cho tooltip để tránh sao chép quá nhiều dữ liệu.
            text = ' '.join(source[node.start_byte:min(node.end_byte,node.start_byte+500)].decode('utf-8', errors='replace').split())
            if op is not None:
                detail = source[op.start_byte:op.end_byte].decode('utf-8', errors='replace')
            elif node.named_child_count == 0 and node.type not in CONTAINERS:
                detail = text
            else:
                detail = ''
            group = 'normal'
            if highlight:
                if node.type in BRANCH:
                    group = 'branch'
                elif node.type in EXPR:
                    group = 'expression'
                elif detail:
                    group = 'leaf'
            info = dict(
                type=node.type, detail=detail, text=text, group=group,
                start=node.start_point[0]+1, end=node.end_point[0]+1,
                depth=depth, children=[], role=field,
                else_if=parent is not None and nodes[parent]['type'] == 'else_clause',
            )
            nodes.append(info)
            if parent is None:
                roots.append(i)
            else:
                nodes[parent]['children'].append(i)
                edges.append((parent, i, field))
            children = []
            for k, ch in enumerate(node.children):
                if ch.is_named and not (hide_comments and ch.type == 'comment'):
                    children.append((ch, i, node.field_name_for_child(k) or '', depth+1))
            stack.extend(reversed(children))
    if not nodes:
        raise ValueError('Không có nút cú pháp nào để hiển thị.')
    full = _draw(nodes, roots, edges, orientation, show_fields)
    if not _variants:
        return full
    focus = _focus_branches(nodes, roots)
    if not focus or len(focus[0]) >= len(nodes)-1:
        return full, None
    return full, _draw(*focus, orientation, show_fields)


def _draw(nodes, roots, edges, orientation, show_fields):
    if not show_fields:
        edges = [(a, b, '') for a, b, _ in edges]
    # Ô theo nội dung, không mở rộng mọi nút chỉ vì một định danh dài.
    for n in nodes:
        n['field'] = ''
        n['label'] = n['type']
        n['value'] = '(' + _short(n['detail'], 26) + ')' if n['detail'] else ''
        n['w'] = max(72, _text_width(n['label']) + 20, _text_width(n['value'], bold=True) + 22)
        n['h'] = 54 if n['value'] else 36
    for a, b, field in edges:
        nodes[b]['field'] = field
    horizontal = orientation == 'horizontal'
    compact = orientation == 'compact'
    width, height = _place(nodes, roots, horizontal, compact)
    out = [f'<svg id="tree-svg" xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Cây cú pháp Tree-sitter">', """<defs>
<marker id="arrow" markerWidth="10" markerHeight="10" refX="9" refY="5" orient="auto" markerUnits="userSpaceOnUse"><path d="M0 0 L10 5 L0 10 Z" fill="#303941"/></marker>
</defs>
<style>
.edge{fill:none;stroke:#303941;stroke-width:1.8;stroke-linejoin:round;marker-end:url(#arrow)}
.field,.label,.detail{font:16px Arial,'Liberation Sans',sans-serif;text-anchor:middle;fill:#1e293b;pointer-events:none}
.field{font-size:15px;fill:#263440;paint-order:stroke;stroke:white;stroke-width:6px;stroke-linejoin:round}
.node rect{fill:#fafbfc;stroke:#93a1ae;stroke-width:1.5}
.node.branch rect{fill:#fef3c7;stroke:#d97706;stroke-width:1.9}
.node.expression rect{fill:#dbeafe;stroke:#2563eb;stroke-width:1.7}
.node.leaf rect{fill:#dcfce7;stroke:#16a34a;stroke-width:1.7}
.branch text{fill:#733a05}.expression text{fill:#153e83}.leaf text{fill:#105334}
.detail{font-weight:bold}
.node:hover rect{stroke:#007da8;stroke-width:2.7}
</style>"""]
    # Vẽ nhãn sau tất cả các cạnh để không có đường nối đè lên chữ.
    labels = []
    for a, b, field in edges:
        parent, child = nodes[a], nodes[b]
        x1, y1, x2, y2 = parent['x'], parent['y'], child['x'], child['y']
        anchor = ''
        if compact:
            x1 -= parent['w']/2 - 15
            y1 += parent['h']/2
            x2 -= child['w']/2 + 1
            path = f'M{x1:.1f},{y1:.1f} V{y2:.1f} H{x2:.1f}'
            lx, ly = x2 + child['w'] + 14, y2 + 5
            anchor = ' style="text-anchor:start"'
        elif horizontal:
            x1 += parent['w']/2
            x2 -= child['w']/2 + 2
            end = x2 - child['fw'] - 20
            path = f'M{x1:.1f},{y1:.1f} C{x1+24:.1f},{y1:.1f} {end-22:.1f},{y2:.1f} {end:.1f},{y2:.1f} H{x2:.1f}'
            lx, ly = x2 - child['fw']/2 - 14, y2 + 5
        else:
            # Nối từ đáy nút cha đến chính giữa cạnh trên của nút con.
            dx = x2 - x1
            x1 += max(-parent['w']*.32, min(parent['w']*.32, dx*.32))
            y1 += parent['h']/2
            y2 -= child['h']/2 + 2
            # Chừa đoạn thẳng cuối cho nhãn trường và đầu mũi tên.
            end = y2 - (29 if field else 12)
            path = f'M{x1:.1f},{y1:.1f} Q{x2:.1f},{end-7:.1f} {x2:.1f},{end:.1f} V{y2:.1f}'
            lx, ly = x2, y2 - 16
        out.append(f'<path class="edge" d="{path}"/>')
        if field:
            labels.append(f'<text class="field" x="{lx:.1f}" y="{ly:.1f}"{anchor}>{_xml(field)}</text>')
    out.extend(labels)
    for n in nodes:
        x, y, w, h = n['x'], n['y'], n['w'], n['h']
        line = str(n['start']) if n['start'] == n['end'] else f"{n['start']}–{n['end']}"
        title = f"{n['type']} · Dòng {line}\n{n['text']}"
        out.append(f'<g class="node {n["group"]}" transform="translate({x:.1f} {y:.1f})"><title>{_xml(title)}</title>'
                   f'<rect x="{-w/2}" y="{-h/2}" width="{w}" height="{h}" rx="1.5"/>'
                   f'<text class="label" y="{-4 if n["value"] else 5}">{_xml(n["label"])}</text>')
        if n['value']:
            out.append(f'<text class="detail" y="16">{_xml(n["value"])}</text>')
        out.append('</g>')
    out.append('</svg>')
    return '\n'.join(out), len(nodes), width, height


def render_ast_html(targets, source, *, show_fields=True, highlight=True, hide_comments=True, filename='ast', orientation="vertical"):
    """Ghép SVG với thanh điều khiển và JS offline để nhúng trong Streamlit."""
    full, focus = build_ast_svg(targets, source, show_fields, highlight, hide_comments,
                                orientation=orientation, _variants=True)
    svg, count, width, height = full
    toggle = template = ''
    if focus is not None:
        toggle = ('<button id="focus-branches" title="Xem riêng các cấu trúc rẽ nhánh và điều kiện">'
                  'Gọn nhánh</button>')
        template = f'<template id="alt-tree">{focus[0]}</template>'
    safe_name=re.sub(r'[^a-zA-Z0-9_-]+','_',filename).strip('_') or 'ast'
    # Kiểm tra cặp Python/JS để tránh màn hình AST lỗi do chỉ ghi đè một file.
    js=(APP_DIR/'ast_viewer.js').read_text(encoding='utf-8')
    if f'AST_VIEWER_API_VERSION: {AST_VIEWER_API_VERSION}' not in js or 'focus-branches' not in js:
        raise ValueError('Tệp app/ast_viewer.js chưa cùng phiên bản. Hãy giải nén toàn bộ bản cập nhật giao diện vào thư mục gốc đồ án.')
    return f'''<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><style>
    *{{box-sizing:border-box}}html,body{{margin:0;height:100%;font:13px "Segoe UI",Arial,sans-serif;color:#344650;background:#fff}}
    #viewer{{border:1px solid #DCE5E9;border-radius:10px;display:flex;flex-direction:column;height:100%;overflow:hidden;background:#fff}}
    #toolbar{{display:flex;gap:6px;align-items:center;padding:9px 12px;flex-wrap:wrap;border-bottom:1px solid #E2E7EA;background:#F8FAFB;min-height:44px}}
    #info{{margin-right:auto;font-weight:600;color:#516774}}#zoom-level{{min-width:48px;text-align:center;font-size:12px;font-variant-numeric:tabular-nums;color:#516774}}button{{font:600 12px "Segoe UI",Arial,sans-serif;color:#344650;background:#fff;border:1px solid #CBD8DE;border-radius:6px;padding:7px 11px;cursor:pointer}}
    button:hover{{background:#EAF8FD;border-color:#00B2EE;color:#006587}}button:focus-visible{{outline:2px solid #00B2EE;outline-offset:2px}}button.primary{{color:#fff;background:#007DA8;border-color:#007DA8}}
    #canvas{{flex:1;min-height:0;position:relative;overflow:hidden;background:white;touch-action:none}}
    #tree-svg{{display:block;width:100%;height:calc(100% - 32px);cursor:grab;user-select:none;touch-action:none}}#tree-svg.dragging{{cursor:grabbing}}
    #focus-branches{{color:#085d77;border-color:#8cc6d5;background:#eff9fc}}
    @media(max-width:560px){{#status{{font-size:11px!important;line-height:14px;padding:3px 5px!important}}#tree-svg{{height:calc(100% - 48px)}}}}
    #status{{position:absolute;bottom:0;left:0;background:#fff;padding:6px 10px;color:#60717C;pointer-events:none;font-size:12px;max-width:calc(100% - 24px)}}
    </style></head><body><main id="viewer" data-file="{_xml(safe_name)}" data-width="{width}" data-height="{height}" data-orientation="{orientation}">
    <div id="toolbar"><span id="info">{count:,} nút cú pháp</span>{toggle}<button id="zoom-out" aria-label="Thu nhỏ">−</button><button id="zoom-in" aria-label="Phóng to">+</button><span id="zoom-level" aria-live="polite">100%</span><button id="readable">Đọc rõ</button><button id="fit">Vừa khung</button><button id="svg-download">Tải SVG</button><button id="png-download" class="primary">Tải PNG</button></div>
    <div id="canvas">{svg}<span id="status">Đọc rõ: bắt đầu từ nút gốc · Vừa khung: xem toàn cây · Kéo để di chuyển</span></div></main>{template}<script>{js}</script></body></html>'''
