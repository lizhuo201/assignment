/* 第二周考核 第 2 题：把 n×n 的矩阵顺时针旋转 90°
 * 思路：先转置（行列互换），再把每一行左右翻转
 */
#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif
#include <stdio.h>

#define MAXN 20

/* 原地旋转：先转置，再把每一行左右翻转 */
void rotate90(int a[][MAXN], int n)
{
    int i, j, t;

    /* 1. 转置：a[i][j] 与 a[j][i] 交换（只处理上三角） */
    for (i = 0; i < n; i++)
    {
        for (j = i + 1; j < n; j++)
        {
            t = a[i][j];
            a[i][j] = a[j][i];
            a[j][i] = t;
        }
    }

    /* 2. 每一行左右翻转 */
    for (i = 0; i < n; i++)
    {
        for (j = 0; j < n / 2; j++)
        {
            t = a[i][j];
            a[i][j] = a[i][n - 1 - j];
            a[i][n - 1 - j] = t;
        }
    }
}

int main()
{
    int n;
    int a[MAXN][MAXN];
    int i, j;

    printf("请输入 n：");
    if (scanf("%d", &n) != 1 || n <= 0 || n > MAXN)
    {
        printf("输入不合法\n");
        return 0;
    }

    printf("请输入 %d 行，每行 %d 个整数：\n", n, n);
    for (i = 0; i < n; i++)
        for (j = 0; j < n; j++)
            scanf("%d", &a[i][j]);

    rotate90(a, n);

    printf("输出：\n");
    for (i = 0; i < n; i++)
    {
        for (j = 0; j < n; j++)
            printf("%d%c", a[i][j], (j == n - 1) ? '\n' : ' ');
    }

    return 0;
}
