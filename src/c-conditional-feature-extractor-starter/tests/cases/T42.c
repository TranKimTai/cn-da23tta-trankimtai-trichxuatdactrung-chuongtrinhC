// Mẫu thử miền Hàm và kiểu dữ liệu: hàm đệ quy và nhiều lời gọi hàm
#include <stdio.h>

int gcd(int a, int b) {
    if (b == 0) {
        return a;
    }
    return gcd(b, a % b);
}

int factorial(int n) {
    if (n <= 1) {
        return 1;
    }
    return n * factorial(n - 1);
}

int main() {
    int g = gcd(24, 18);
    int f = factorial(5);
    printf("%d %d\n", g, f);
    return 0;
}
