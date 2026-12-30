int main() {
    int type = 1, x = 25, out = 0;
    switch (type) {
        case 1:
            if (x > 20 && x <= 50) {
                out = (x % 5 == 0) ? 1 : 2;
            } else if (x > 0) {
                out = 3;
            } else {
                out = -1;
            }
            break;
        default:
            out = 0;
            break;
    }
    return out;
}
