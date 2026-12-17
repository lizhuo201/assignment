#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif
#include <stdio.h>
#include <stdlib.h>
#define MAXN 1000
/* 读取一行整数到 a[]，返回读到的个数 */
int readArray(int a[], int maxn)
{
    char line[8192];
    int n = 0;
    char* p;
    char* end;
    long v;
    if (fgets(line, sizeof(line), stdin) == NULL)
        return 0;
    p = line;
    while (*p != '\0' && n < maxn)
    {
        v = strtol(p, &end, 10);
        if (end == p)          /* 不是数字（空格、换行……）*/
        {
            p++;
            continue;
        }
        a[n++] = (int)v;
        p = end;
    }
    return n;
}
/* 找主元素：找到返回 1，结果放入 *result；找不到返回 0 */
int findMajority(const int a[], int n, int* result)
{
    int i, j, times;
    for (i = 0; i < n; i++)
    {
        times = 0;
        for (j = 0; j < n; j++)
        {
            if (a[j] == a[i])
                times++;
        }
        if (times > n / 2)      /* 超过一半 */
        {
            *result = a[i];
            return 1;
        }
    }
    return 0;
}
int main()
{
    int a[MAXN];
    int n;
    int majority;
    n = readArray(a, MAXN);
    if (findMajority(a, n, &majority))
        printf("%d\n", majority);
    else
        printf("NULL\n");
    return 0;
}