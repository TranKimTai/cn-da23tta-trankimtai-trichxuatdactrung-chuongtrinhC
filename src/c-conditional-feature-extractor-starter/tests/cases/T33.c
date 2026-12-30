int main() {
    int i = 0, sum = 0;
    for (i = 0; i < 10 && i != 5; i++) {
        sum += i;
    }
    while (sum > 100 || sum <= 0) {
        break;
    }
    if (sum >= 20) {
        return 1;
    }
    return 0;
}
