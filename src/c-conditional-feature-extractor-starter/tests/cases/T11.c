int main() {
    int a = 5, b = 8;
    if (a < 0) {
        return 0;
    } else if (a < 10) {
        if (b >= 8) {
            return 2;
        }
        return 1;
    }
    return -1;
}
