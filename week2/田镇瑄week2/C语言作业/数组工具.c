#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>

#define MAXN 1000

int findMax(int a[], int n)
{
    int i, max = a[0];
    for (i = 1; i < n; i++)
        if (a[i] > max)
            max = a[i];
    return max;
}

int findMin(int a[], int n)
{
    int i, min = a[0];
    for (i = 1; i < n; i++)
        if (a[i] < min)
            min = a[i];
    return min;
}

double average(int a[], int n)
{
    int i, sum = 0;
    for (i = 0; i < n; i++)
        sum += a[i];
    return (double)sum / n;
}

void printReversed(int a[], int n)
{
    int i;
    for (i = n - 1; i >= 0; i--)
    {
        printf("%d", a[i]);
        if (i > 0)
            printf(" ");
    }
    printf("\n");
}

int isPrime(int x)
{
    int i;
    if (x < 2)
        return 0;
    for (i = 2; i * i <= x; i++)
        if (x % i == 0)
            return 0;
    return 1;
}

int countPrimes(int a[], int n)
{
    int i, count = 0;
    for (i = 0; i < n; i++)
        if (isPrime(a[i]))
            count++;
    return count;
}

void printReplaced(int a[], int n, int oldVal, int newVal)
{
    int i;
    for (i = 0; i < n; i++)
    {
        printf("%d", a[i] == oldVal ? newVal : a[i]);
        if (i < n - 1)
            printf(" ");
    }
    printf("\n");
}

int mostFrequent(int a[], int n)
{
    int i, j, count, maxCount = 0, result = a[0];
    for (i = 0; i < n; i++)
    {
        count = 0;
        for (j = 0; j < n; j++)
            if (a[j] == a[i])
                count++;
        if (count > maxCount)
        {
            maxCount = count;
            result = a[i];
        }
    }
    return result;
}

int main(void)
{
    int a[MAXN], n, i, choice;
    printf("请输入数组长度 n:\n");
    scanf("%d", &n);
    if (n <= 0)
    {
        printf("数组为空\n");
        return 0;
    }
    printf("请输入 %d 个整数:\n", n);
    for (i = 0; i < n; i++)
        scanf("%d", &a[i]);
    while (1)
    {
        printf("\n------ 菜单 ------\n");
        printf("1. 最大值\n");
        printf("2. 最小值\n");
        printf("3. 平均值\n");
        printf("4. 反转数组\n");
        printf("5. 质数个数\n");
        printf("6. 替换元素\n");
        printf("7. 最频繁元素\n");
        printf("0. 退出\n");
        printf("请选择: ");
        scanf("%d", &choice);
        if (choice == 0)
            break;
        switch (choice)
        {
        case 1:
            printf("最大值%d\n", findMax(a, n));
            break;
        case 2:
            printf("最小值%d\n", findMin(a, n));
            break;
        case 3:
            printf("平均值%g\n", average(a, n));
            break;
        case 4:
            printf("反转后");
            printReversed(a, n);
            break;
        case 5:
            printf("质数个数%d\n", countPrimes(a, n));
            break;
        case 6:
        {
            int oldVal, newVal;
            printf("请输入要替换的值和新值(空格分隔): ");
            scanf("%d %d", &oldVal, &newVal);
            printf("修改后");
            printReplaced(a, n, oldVal, newVal);
            break;
        }
        case 7:
            printf("最频繁元素:%d\n", mostFrequent(a, n));
            break;
        default:
            printf("输入错误,请重新选择\n");
        }
    }
    return 0;
}
