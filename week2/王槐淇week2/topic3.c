#define _CRT_SECURE_NO_WARNINGS
#include <stdio.h>

#define MAXN 100

int findMax(int a[], int n)
{
    int m = a[0];
    for (int i = 1; i < n; i++) {
        if (a[i] > m) {
            m = a[i];
        }
    }
    return m;
}

int findMin(int a[], int n)
{
    int m = a[0];
    for (int i = 1; i < n; i++) {
        if (a[i] < m) {
            m = a[i];
        }
    }
    return m;
}

double average(int a[], int n)
{
    int sum = 0;
    for (int i = 0; i < n; i++) {
        sum += a[i];
    }
    return (double)sum / n;
}

void reverse(int a[], int n)
{
    for (int i = 0; i < n / 2; i++) {
        int t = a[i];
        a[i] = a[n - 1 - i];
        a[n - 1 - i] = t;
    }
}

int isPrime(int x)
{
    if (x < 2) {
        return 0;
    }
    for (int d = 2; d * d <= x; d++) {
        if (x % d == 0) {
            return 0;
        }
    }
    return 1;
}

int countPrimes(int a[], int n)
{
    int cnt = 0;
    for (int i = 0; i < n; i++) {
        if (isPrime(a[i])) {
            cnt++;
        }
    }
    return cnt;
}

int replaceValue(int a[], int n, int oldVal, int newVal)
{
    int cnt = 0;
    for (int i = 0; i < n; i++) {
        if (a[i] == oldVal) {
            a[i] = newVal;
            cnt++;
        }
    }
    return cnt;
}

void showMostFrequent(int a[], int n)
{
    int bestVal = a[0];
    int bestCnt = 0;
    int tie = 0;

    for (int i = 0; i < n; i++) {
        int cnt = 0;
        for (int j = 0; j < n; j++) {
            if (a[j] == a[i]) {
                cnt++;
            }
        }
        if (cnt > bestCnt) {
            bestCnt = cnt;
            bestVal = a[i];
            tie = 0;
        }
        else if (cnt == bestCnt && a[i] != bestVal) {
            tie = 1;
        }
    }

    if (tie) {
        printf("最频繁元素 %d（出现 %d 次，有并列，按最先出现取它）\n", bestVal, bestCnt);
    }
    else {
        printf("最频繁元素 %d（出现 %d 次）\n", bestVal, bestCnt);
    }
}

int main(void)
{
    int a[MAXN];
    int n;

    if (scanf("%d", &n) != 1 || n < 0 || n > MAXN) {
        return 0;
    }

    for (int i = 0; i < n; i++) {
        scanf("%d", &a[i]);
    }

    if (n == 0) {
        printf("数组为空\n");
    }
    else {
        for (int i = 0; i < n; i++) {
            printf("%d ", a[i]);
        }
        printf("\n");
    }

    int choice;
    do {
        printf("1. 找最大值\n2. 找最小值\n3. 计算平均值\n4. 反转数组\n5. 统计质数个数\n"
            "6. 修改指定元素\n7. 找出现最频繁的元素\n0. 退出\n请选择: ");
        if (scanf("%d", &choice) != 1) {
            break;
        }
        if (choice == 1) {
            if (n == 0) {
                printf("数组为空，没有最大值\n");
            }
            else {
                printf("最大值 %d\n", findMax(a, n));
            }
        }
        else if (choice == 2) {
            if (n == 0) {
                printf("数组为空，没有最小值\n");
            }
            else {
                printf("最小值 %d\n", findMin(a, n));
            }
        }
        else if (choice == 3) {
            if (n == 0) {
                printf("数组为空，没有平均值\n");
            }
            else {
                printf("平均值 %g\n", average(a, n));
            }
        }
        else if (choice == 4) {
            if (n == 0) {
                printf("数组为空，无法反转\n");
            }
            else {
                reverse(a, n);
                for (int i = 0; i < n; i++) {
                    printf("%d ", a[i]);
                }
                printf("\n");
            }
        }
        else if (choice == 5) {
            if (n == 0) {
                printf("数组为空，没有质数\n");
            }
            else {
                int pc = countPrimes(a, n);
                if (pc == 0) {
                    printf("没有质数\n");
                }
                else {
                    printf("质数个数 %d\n", pc);
                }
            }
        }
        else if (choice == 6) {
            if (n == 0) {
                printf("数组为空，无法修改\n");
            }
            else {
                int oldVal, newVal;
                printf("输入要改的旧值和新值: ");
                if (scanf("%d %d", &oldVal, &newVal) != 2) {
                    break;
                }
                int changed = replaceValue(a, n, oldVal, newVal);
                printf("已修改 %d 个元素: ", changed);
                for (int i = 0; i < n; i++) {
                    printf("%d ", a[i]);
                }
                printf("\n");
            }
        }
        else if (choice == 7) {
            if (n == 0) {
                printf("数组为空，没有最频繁元素\n");
            }
            else {
                showMostFrequent(a, n);
            }
        }
        else if (choice == 0) {
            printf("程序结束\n");
        }
        else {
            printf("没有这个选项\n");
        }
    } while (choice != 0);

    return 0;
}
