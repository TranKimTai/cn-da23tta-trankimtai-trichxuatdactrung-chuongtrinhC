// Mẫu thử miền Cấu trúc vòng lặp: có đủ for, while, do-while, break, continue
#include <stdio.h>

int main() {
    int sum = 0;

    for (int i = 1; i <= 20; i++) {
        if (i % 2 == 0) {
            continue;
        }
        if (i > 15) {
            break;
        }
        sum += i;
    }

    int k = 5;
    while (k > 0) {
        sum += k;
        k--;
    }

    int retry = 0;
    do {
        retry++;
    } while (retry < 3);

    printf("%d %d\n", sum, retry);
    return 0;
}
