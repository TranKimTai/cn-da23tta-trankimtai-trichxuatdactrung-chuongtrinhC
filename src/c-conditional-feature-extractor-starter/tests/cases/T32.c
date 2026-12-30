#include <stdio.h>
int main() {
    int x = 3;
    const char *s = "if (x < 10 && x >= 0) { switch(x) ? : }";
    if (x > 1) {
        return 1;
    }
    return 0;
}
