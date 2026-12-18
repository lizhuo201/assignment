#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>

#define MAXN 100

void rotate(int a[][MAXN], int b[][MAXN], int n)
{
    int i, j;
    for (i = 0; i < n; i++)
        for (j = 0; j < n; j++)
            b[i][j] = a[n - 1 - j][i];
}

int main(void)
{
    int a[MAXN][MAXN], b[MAXN][MAXN], n, i, j;
    printf("请输入 n:\n");
    scanf("%d", &n);
    printf("请输入 %d 行,每行 %d 个数:\n", n, n);
    for (i = 0; i < n; i++)
        for (j = 0; j < n; j++)
            scanf("%d", &a[i][j]);
    rotate(a, b, n);
    printf("输出:\n");
    for (i = 0; i < n; i++)
    {
        for (j = 0; j < n; j++)
        {
            printf("%d", b[i][j]);
            if (j < n - 1)
                printf(" ");
        }
        printf("\n");
    }
    return 0;
}
