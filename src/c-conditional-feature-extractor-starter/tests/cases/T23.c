int main() {
    int a = 5, b = 6;
    if (a > 0) { a++; }
    if (b > 0) { b++; }
    if (a > 1 && b > 1) { a += b; }
    if (a == 10 || b == 10) { return 1; }
    if (a != b) { return 2; }
    return 0;
}
