// Mẫu thử miền Hàm và kiểu dữ liệu: struct, định nghĩa nhiều hàm, tham số, lời gọi hàm, return
#include <stdio.h>

struct Student {
    int id;
    float mid_score;
    float final_score;
};

float calc_avg(float a, float b) {
    return (a + b) / 2.0f;
}

int is_passed(struct Student s) {
    float avg = calc_avg(s.mid_score, s.final_score);
    if (avg >= 5.0f && s.final_score >= 4.0f) {
        return 1;
    }
    return 0;
}

int main() {
    struct Student st = {101, 7.5f, 8.0f};
    int ok = is_passed(st);
    printf("Result: %d\n", ok);
    return 0;
}
