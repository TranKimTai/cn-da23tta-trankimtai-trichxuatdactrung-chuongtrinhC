// Minh họa chuỗi if - else if - else ngang cấp
#include <stdio.h>

int main() {
    int score = 75;
    char grade;

    if (score >= 90) {
        grade = 'A';
    } else if (score >= 80) {
        grade = 'B';
    } else if (score >= 65) {
        grade = 'C';
    } else if (score >= 50) {
        grade = 'D';
    } else {
        grade = 'F';
    }

    printf("%c\n", grade);
    return 0;
}
