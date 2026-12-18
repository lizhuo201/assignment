#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>

#define MAXN 1000

int majority(int a[], int n, int *found)
{
    int i, j, count;
    *found = 0;
    for (i = 0; i < n; i++)
    {
        count = 0;
        for (j = 0; j < n; j++)
        {
            if (a[j] == a[i])
                count++;
        }
        if (count > n / 2)
        {
            *found = 1;
            return a[i];
        }
    }
    return 0;
}

int main(void)
{
    int a[MAXN], n = 0, found, result, c;
    printf("请输入数组元素,用空格分隔,输完按回车:\n");
    while (n < MAXN && scanf("%d", &a[n]) == 1)
    {
        n++;
        c = getchar();
        while (c == ' ' || c == '\t')
            c = getchar();
        if (c == '\n' || c == EOF)
            break;
        ungetc(c, stdin);
    }
    if (n == 0)
    {
        printf("NULL\n");
        return 0;
    }
    result = majority(a, n, &found);
    if (found)
        printf("%d\n", result);
    else
        printf("NULL\n");
    return 0;
}
