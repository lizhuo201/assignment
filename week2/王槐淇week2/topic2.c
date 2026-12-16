#include <stdio.h>

/* 把 a 顺时针旋转 90°，结果写进 b（本层先固定 3×3） */
void rotate(int a[3][3], int b[3][3])
{
    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) {
            b[j][2 - i] = a[i][j];
        }
    }
}

int main(void)
{
    int a[3][3] = {
        { 1, 2, 3 },
        { 4, 5, 6 },
        { 7, 8, 9 }
    };
    int b[3][3];

    rotate(a, b);

    for (int i = 0; i < 3; i++) {
        for (int j = 0; j < 3; j++) {
            printf("%d ", b[i][j]);
        }
        printf("\n");
    }
    return 0;
}