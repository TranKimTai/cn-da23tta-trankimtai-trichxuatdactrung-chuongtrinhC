// Minh họa switch-case, default và toán tử ba ngôi ?:
#include <stdio.h>

int main() {
    int op = 2, a = 10, b = 5, res = 0;

    switch (op) {
        case 1:
            res = a + b;
            break;
        case 2:
            res = (a > b) ? (a - b) : (b - a);
            break;
        case 3:
            res = a * b;
            break;
        default:
            res = 0;
            break;
    }

    int sign = (res >= 0) ? 1 : -1;
    printf("%d %d\n", res, sign);
    return 0;
}
