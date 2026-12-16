#include <stdio.h>

int main() {
    int a[100][100];   
    int b[100][100];  
    int n, i, j;

    printf("请输入矩阵大小 n：");
    scanf_s("%d", &n);
    printf("请输入 %d 行，每行 %d 个整数：\n", n, n);
    for (i = 0; i < n; i++) {
        printf("这一行：");
            for (j = 0; j < n; j++) {
                scanf_s("%d", &a[i][j]);
            }
    }
    printf("旋转前：\n");
    for (i = 0; i < n; i++) {
        for (j = 0; j < n; j++) {
            printf("%d ", a[i][j]);
        }
        printf("\n");
    }
    for (i = 0; i < n; i++) {
        for (j = 0; j < n; j++) {
            b[j][n - 1 - i] = a[i][j];
        }
    }
    
    printf("旋转后：\n");
    for (i = 0; i < n; i++) {
        for (j = 0; j < n; j++) {
            printf("%d ", b[i][j]);
        }
        printf("\n");
    }
    return 0;
}
