// Mẫu thử miền Cấu trúc vòng lặp: 2 vòng for lồng nhau và 1 vòng while kiểm tra
#include <stdio.h>

int main() {
    int n = 4;
    int count = 0;

    for (int i = 0; i < n; i++) {
        for (int j = 0; j < n; j++) {
            if (i == j) {
                continue;
            }
            if (i + j > 5) {
                break;
            }
            count++;
        }
    }

    while (count > 0) {
        if (count == 2) {
            break;
        }
        count--;
    }

    printf("%d\n", count);
    return 0;
}
