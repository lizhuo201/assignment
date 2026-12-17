/* 第二周考核 第 3 题：整数数组的常用操作（菜单调用）
 * 输入：先输入数组长度 n，再输入 n 个整数
 * 菜单：1~7 对应题目要求的七个功能，8 显示当前数组，0 退出
 */
#ifndef _CRT_SECURE_NO_WARNINGS
#define _CRT_SECURE_NO_WARNINGS
#endif
#include <stdio.h>

#define MAXN 1000

/* ---------------- 工具函数 ---------------- */

/* 判断一个数是不是质数（质数：大于 1 且只能被 1 和自己整除） */
int isPrime(int x)
{
    int d;

    if (x < 2)
        return 0;

    for (d = 2; d * d <= x; d++)
    {
        if (x % d == 0)
            return 0;
    }
    return 1;
}

/* 打印数组，元素间用空格分隔 */
void printArray(const int a[], int n)
{
    int i;

    if (n == 0)
    {
        printf("(空数组)\n");
        return;
    }
    for (i = 0; i < n; i++)
        printf("%d%c", a[i], (i == n - 1) ? '\n' : ' ');
}

/* ---------------- 题目要求的七个功能 ---------------- */

/* 1. 最大值 */
int findMax(const int a[], int n)
{
    int i, max = a[0];

    for (i = 1; i < n; i++)
    {
        if (a[i] > max)
            max = a[i];
    }
    return max;
}

/* 2. 最小值 */
int findMin(const int a[], int n)
{
    int i, min = a[0];

    for (i = 1; i < n; i++)
    {
        if (a[i] < min)
            min = a[i];
    }
    return min;
}

/* 3. 平均值 */
double average(const int a[], int n)
{
    int i;
    double sum = 0;

    for (i = 0; i < n; i++)
        sum += a[i];

    return sum / n;
}

/* 4. 反转数组（原地交换首尾） */
void reverseArray(int a[], int n)
{
    int i, j, t;

    for (i = 0, j = n - 1; i < j; i++, j--)
    {
        t = a[i];
        a[i] = a[j];
        a[j] = t;
    }
}

/* 5. 统计质数个数 */
int countPrimes(const int a[], int n)
{
    int i, count = 0;

    for (i = 0; i < n; i++)
    {
        if (isPrime(a[i]))
            count++;
    }
    return count;
}

/* 6. 把 0 个或多个 oldVal 改成 newVal，返回修改个数 */
int replaceValue(int a[], int n, int oldVal, int newVal)
{
    int i, count = 0;

    for (i = 0; i < n; i++)
    {
        if (a[i] == oldVal)
        {
            a[i] = newVal;
            count++;
        }
    }
    return count;
}

/* 7. 出现次数最多的元素；*times 带回它的出现次数。
 *    并列最多时，取数值较小的那个。
 */
int findMostFrequent(const int a[], int n, int *times)
{
    int i, j;
    int best = a[0];
    int bestCount = 0;

    for (i = 0; i < n; i++)
    {
        int count = 0;

        for (j = 0; j < n; j++)
        {
            if (a[j] == a[i])
                count++;
        }

        if (count > bestCount || (count == bestCount && a[i] < best))
        {
            bestCount = count;
            best = a[i];
        }
    }

    *times = bestCount;
    return best;
}

/* ---------------- 主函数：菜单 ---------------- */

int main()
{
    int a[MAXN];
    int n = 0;
    int choice;

    printf("请输入数组长度：");
    if (scanf("%d", &n) != 1 || n < 0 || n > MAXN)
    {
        printf("输入不合法\n");
        return 0;
    }

    if (n > 0)
    {
        int i;
        printf("请输入 %d 个整数：", n);
        for (i = 0; i < n; i++)
            scanf("%d", &a[i]);
    }

    do
    {
        printf("\n========== 菜单 ==========\n");
        printf("1. 找出最大值\n");
        printf("2. 找出最小值\n");
        printf("3. 计算平均值\n");
        printf("4. 反转数组\n");
        printf("5. 统计质数个数\n");
        printf("6. 将指定元素改为指定值\n");
        printf("7. 找出出现最频繁的元素\n");
        printf("8. 显示当前数组\n");
        printf("0. 退出\n");
        printf("请选择：");

        if (scanf("%d", &choice) != 1)
            break;

        switch (choice)
        {
        case 1:
            if (n == 0)
                printf("数组为空，无法求最大值\n");
            else
                printf("最大值%d\n", findMax(a, n));
            break;

        case 2:
            if (n == 0)
                printf("数组为空，无法求最小值\n");
            else
                printf("最小值%d\n", findMin(a, n));
            break;

        case 3:
            if (n == 0)
                printf("数组为空，无法求平均值\n");
            else
                printf("平均值%g\n", average(a, n));
            break;

        case 4:
            reverseArray(a, n);
            printf("反转后");
            printArray(a, n);
            break;

        case 5:
            printf("质数个数%d\n", countPrimes(a, n));
            break;

        case 6:
        {
            int oldVal, newVal, changed;
            printf("请输入要修改的元素和新的值（空格分隔）：");
            if (scanf("%d %d", &oldVal, &newVal) == 2)
            {
                changed = replaceValue(a, n, oldVal, newVal);
                if (changed == 0)
                    printf("数组中没有元素 %d\n", oldVal);
                else
                {
                    printf("修改后");
                    printArray(a, n);
                }
            }
            break;
        }

        case 7:
            if (n == 0)
                printf("数组为空，没有最频繁元素\n");
            else
            {
                int times;
                int v = findMostFrequent(a, n, &times);
                printf("最频繁元素%d\n", v);
            }
            break;

        case 8:
            printArray(a, n);
            break;

        case 0:
            printf("已退出\n");
            break;

        default:
            printf("没有这个选项，请重新选择\n");
            break;
        }
    } while (choice != 0);

    return 0;
}
