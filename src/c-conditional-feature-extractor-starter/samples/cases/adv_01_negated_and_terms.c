// Mẫu thử 5 đặc trưng nâng cao:
// - independent_if_count = 3 (if đầu chuỗi 1, if độc lập 2, if độc lập 3)
// - max_else_chain_length = 3 (if - else if - else if)
// - max_condition_terms = 4 (a > 0 && b > 0 && c > 0 && !flag)
// - avg_condition_terms = (1 + 2 + 1 + 4 + 2) / 5 = 2.0
// - negated_condition_count = 3 (có 3 điều kiện chứa dấu !, trong khi not_count = 4)
#include <stdio.h>

int main() {
    int a = 5, b = 3, c = 2, flag = 0, err = 0;

    if (a < 0) {
        printf("Am\n");
    } else if (a == 0 || b == 0) {
        printf("Bang 0\n");
    } else if (!err) {
        printf("Hop le\n");
    }

    if (a > 0 && b > 0 && c > 0 && !flag) {
        printf("Tat ca duong\n");
    }

    if (!flag && !err) {
        printf("Khong co co loi\n");
    }

    return 0;
}
