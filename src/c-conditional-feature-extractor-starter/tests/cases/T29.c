int main() {
    int mode = 1, val = 15;
    switch (mode) {
        case 1:
            if (val >= 10) { return 1; }
            break;
        default:
            return 0;
    }
    return -1;
}
