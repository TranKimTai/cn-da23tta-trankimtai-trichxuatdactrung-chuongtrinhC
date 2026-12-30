// Minh họa lồng nhau 3 cấp, toán tử &&, ||, ! và nhiều if độc lập
#include <stdio.h>

int main() {
    int age = 20, gpa = 8, is_banned = 0, has_bonus = 1;

    if (age >= 18 && age <= 25) {
        if (!is_banned && (gpa >= 8 || has_bonus == 1)) {
            if (gpa != 10) {
                printf("Dat hoc bong\n");
            }
        }
    }

    if (age < 0 || gpa < 0) {
        printf("Du lieu khong hop le\n");
    }

    return 0;
}
