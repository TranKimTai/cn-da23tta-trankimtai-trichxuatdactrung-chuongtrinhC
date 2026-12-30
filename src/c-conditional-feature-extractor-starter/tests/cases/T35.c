int main() {
    int a = 3, b = 4, c = 5;
    if (a + b <= c || a + c <= b || b + c <= a) {
        return 0;
    } else if (a == b && b == c) {
        return 3;
    } else if (a == b || b == c || a == c) {
        return 2;
    } else {
        return 1;
    }
}
