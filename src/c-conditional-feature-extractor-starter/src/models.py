"""
Định nghĩa danh mục đặc trưng chuẩn (22 đặc trưng bắt buộc),
nhóm đặc trưng nâng cao (tùy chọn theo Feature_Specification.xlsx),
và lược đồ mở rộng sang các miền cấu trúc khác trên Tree-sitter.
"""

# ================= 1. 22 ĐẶC TRƯNG CẤU TRÚC ĐIỀU KIỆN BẮT BUỘC (v1.0) =================
FEATURE_NAMES = [
    # Nhóm 1: Cấu trúc rẽ nhánh và độ sâu (8)
    "if_count",
    "if_else_count",
    "else_if_count",
    "switch_count",
    "case_count",
    "default_count",
    "ternary_count",
    "max_nesting_depth",
    # Nhóm 2: Toán tử so sánh (6)
    "lt_count",
    "le_count",
    "gt_count",
    "ge_count",
    "eq_count",
    "ne_count",
    # Nhóm 3: Toán tử logic (3)
    "and_count",
    "or_count",
    "not_count",
    # Nhóm 4: Biểu thức điều kiện (3)
    "condition_count",
    "simple_condition_count",
    "compound_condition_count",
    # Nhóm 5: Hằng số và ngưỡng (2)
    "constant_count",
    "unique_constant_count",
]

FEATURE_GROUPS = {
    "Nhóm 1: Cấu trúc rẽ nhánh và độ sâu": [
        "if_count",
        "if_else_count",
        "else_if_count",
        "switch_count",
        "case_count",
        "default_count",
        "ternary_count",
        "max_nesting_depth",
    ],
    "Nhóm 2: Toán tử so sánh": [
        "lt_count",
        "le_count",
        "gt_count",
        "ge_count",
        "eq_count",
        "ne_count",
    ],
    "Nhóm 3: Toán tử logic": [
        "and_count",
        "or_count",
        "not_count",
    ],
    "Nhóm 4: Biểu thức điều kiện": [
        "condition_count",
        "simple_condition_count",
        "compound_condition_count",
    ],
    "Nhóm 5: Hằng số và ngưỡng": [
        "constant_count",
        "unique_constant_count",
    ],
}

FEATURE_DESCRIPTIONS = {
    "if_count": "Tổng số câu lệnh if (bao gồm if đơn, if-else và từng nhánh else-if)",
    "if_else_count": "Số câu lệnh if có nhánh else cuối cùng (không tính nhánh else-if)",
    "else_if_count": "Số nhánh else-if nằm trong chuỗi rẽ nhánh điều kiện",
    "switch_count": "Số cấu trúc rẽ nhánh switch",
    "case_count": "Tổng số nhãn case trong các câu lệnh switch",
    "default_count": "Tổng số nhãn default trong các câu lệnh switch",
    "ternary_count": "Số biểu thức toán tử ba ngôi (?:)",
    "max_nesting_depth": "Độ sâu lồng nhau lớn nhất của các cấu trúc điều kiện (chuỗi else-if ngang cấp không tăng độ sâu)",
    "lt_count": "Số toán tử so sánh nhỏ hơn (<) trong biểu thức điều kiện",
    "le_count": "Số toán tử so sánh nhỏ hơn hoặc bằng (<=) trong biểu thức điều kiện",
    "gt_count": "Số toán tử so sánh lớn hơn (>) trong biểu thức điều kiện",
    "ge_count": "Số toán tử so sánh lớn hơn hoặc bằng (>=) trong biểu thức điều kiện",
    "eq_count": "Số toán tử so sánh bằng (==) trong biểu thức điều kiện",
    "ne_count": "Số toán tử so sánh khác (!=) trong biểu thức điều kiện",
    "and_count": "Số toán tử logic VÀ (&&) trong biểu thức điều kiện",
    "or_count": "Số toán tử logic HOẶC (||) trong biểu thức điều kiện",
    "not_count": "Số toán tử logic PHỦ ĐỊNH (!) trong biểu thức điều kiện",
    "condition_count": "Tổng số biểu thức điều kiện boolean (if, else-if, ?:)",
    "simple_condition_count": "Số biểu thức điều kiện đơn (không chứa && và ||)",
    "compound_condition_count": "Số biểu thức điều kiện ghép (chứa ít nhất một && hoặc ||)",
    "constant_count": "Tổng số hằng số/ngưỡng xuất hiện trong các biểu thức điều kiện",
    "unique_constant_count": "Số lượng hằng số/ngưỡng phân biệt trong các biểu thức điều kiện",
}

# ================= 2. 7 ĐẶC TRƯNG NÂNG CAO (TÙY CHỌN THEO FEATURE_SPECIFICATION.XLSX) =================
# 5 đặc trưng ưu tiên triển khai trước (rõ ràng, khách quan, dễ thống nhất quy ước với giảng viên)
RECOMMENDED_ADVANCED_FEATURES = [
    "independent_if_count",
    "max_else_chain_length",
    "max_condition_terms",
    "avg_condition_terms",
    "negated_condition_count",
]

ADVANCED_FEATURE_NAMES = [
    "independent_if_count",
    "max_else_chain_length",
    "max_condition_terms",
    "avg_condition_terms",
    "negated_condition_count",
    "branch_count",
    "same_variable_condition_count",
]

ADVANCED_FEATURE_SPECS = {
    "independent_if_count": {
        "group": "Cấu trúc nâng cao",
        "dtype": "int",
        "recommended": True,
        "ast_source": "if_statement",
        "description": "Số câu lệnh if độc lập: không phải nhánh else-if và không lồng bên trong một cấu trúc if/switch/ternary khác",
    },
    "max_else_chain_length": {
        "group": "Cấu trúc nâng cao",
        "dtype": "int",
        "recommended": True,
        "ast_source": "if_statement + else_clause chain",
        "description": "Độ dài lớn nhất của một chuỗi if-else-if (quy ước: tính tổng số nút quyết định gồm cả if đầu tiên và các nhánh else-if nối tiếp)",
    },
    "max_condition_terms": {
        "group": "Độ phức tạp điều kiện",
        "dtype": "int",
        "recommended": True,
        "ast_source": "condition expression subtree",
        "description": "Số mệnh đề nguyên tử (atomic predicate) lớn nhất trong một biểu thức điều kiện khi tách theo && và ||",
    },
    "avg_condition_terms": {
        "group": "Độ phức tạp điều kiện",
        "dtype": "float",
        "recommended": True,
        "ast_source": "condition expression subtree",
        "description": "Số mệnh đề nguyên tử trung bình trên mỗi biểu thức điều kiện (quy ước trả về 0.0 nếu chương trình không có điều kiện)",
    },
    "negated_condition_count": {
        "group": "Độ phức tạp điều kiện",
        "dtype": "int",
        "recommended": True,
        "ast_source": "unary_expression (!)",
        "description": "Số biểu thức điều kiện có chứa ít nhất một toán tử phủ định logic ! (khác với not_count là tổng số dấu !)",
    },
    "branch_count": {
        "group": "Cấu trúc nâng cao",
        "dtype": "int",
        "recommended": False,
        "ast_source": "if_statement / switch_statement / conditional_expression",
        "description": "Tổng số nhánh rẽ theo quy ước cần giảng viên phê duyệt (ví dụ: mỗi if có 2 nhánh, mỗi case/default là 1 nhánh, mỗi ?: có 2 nhánh)",
    },
    "same_variable_condition_count": {
        "group": "Độ phức tạp điều kiện",
        "dtype": "int",
        "recommended": False,
        "ast_source": "identifier within condition",
        "description": "Số biểu thức điều kiện có từ 2 mệnh đề nguyên tử trở lên cùng tham chiếu đến một biến (cần chốt quy ước với mảng/struct)",
    },
}

# ================= 3. LƯỢC ĐỒ MỞ RỘNG SANG CÁC MIỀN CẤU TRÚC C KHÁC TRÊN TREE-SITTER =================
EXTENDED_DOMAIN_SCHEMAS = {
    "loops": {
        "title": "Cấu trúc vòng lặp",
        "description": "Nhận diện các cấu trúc lặp và lệnh điều khiển vòng lặp trên cây cú pháp Tree-sitter C",
        "rules": {
            "for_count": ("for_statement", "Số vòng lặp for"),
            "while_count": ("while_statement", "Số vòng lặp while"),
            "do_while_count": ("do_statement", "Số vòng lặp do-while"),
            "break_count": ("break_statement", "Số câu lệnh ngắt break"),
            "continue_count": ("continue_statement", "Số câu lệnh bỏ qua vòng continue"),
        },
    },
    "functions": {
        "title": "Cấu trúc hàm và kiểu dữ liệu",
        "description": "Nhận diện định nghĩa hàm, tham số, lời gọi hàm, lệnh return và khai báo struct trên cây cú pháp Tree-sitter C",
        "rules": {
            "function_def_count": ("function_definition", "Số hàm được định nghĩa"),
            "param_count": ("parameter_declaration", "Tổng số tham số hàm"),
            "call_expr_count": ("call_expression", "Số lời gọi hàm"),
            "return_count": ("return_statement", "Số câu lệnh return"),
            "struct_spec_count": ("struct_specifier", "Số khai báo kiểu struct"),
        },
    },
}
