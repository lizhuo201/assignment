---
AIGC:
    Label: "1"
    ContentProducer: 001191440300708461136T1XGW3
    ProduceID: 974bbde638e016cf2b991ee1356f247f_9aa632edf6f911f181d1525400cd780f
    ReservedCode1: KmI2AMxDj6XwscJFCTGrE4FWLNwe9Gmje4m4yTCsHOONyb3SLlAxUOBcJfDEUBElhbNBXmO/jMiQWsReVxPc+xwQCT/O3fGr4PyZnACLyd845TqZsR93xpizZVFoVTJEazkJisAjR09mKaujKFoSh2oQ96uq62lxtxcrpLNEmf113U6XTDDUFVYpELc=
    ContentPropagator: 001191440300708461136T1XGW3
    PropagateID: 974bbde638e016cf2b991ee1356f247f_9aa632edf6f911f181d1525400cd780f
    ReservedCode2: KmI2AMxDj6XwscJFCTGrE4FWLNwe9Gmje4m4yTCsHOONyb3SLlAxUOBcJfDEUBElhbNBXmO/jMiQWsReVxPc+xwQCT/O3fGr4PyZnACLyd845TqZsR93xpizZVFoVTJEazkJisAjR09mKaujKFoSh2oQ96uq62lxtxcrpLNEmf113U6XTDDUFVYpELc=
---

```c
#include <stdio.h>

#define MAXN 1000

int findMajority(int a[], int n, int *out)
{
    int i, cand, votes, cnt;

    if (n <= 0)
        return 0;

    cand = a[0];
    votes = 0;
    for (i = 0; i < n; i++) {
        if (votes == 0) {
            cand = a[i];
            votes = 1;
        } else if (a[i] == cand) {
            votes++;
        } else {
            votes--;
        }
    }

    cnt = 0;
    for (i = 0; i < n; i++) {
        if (a[i] == cand)
            cnt++;
    }
    if (cnt * 2 > n) {
        *out = cand;
        return 1;
    }
    return 0;
}

int main(void)
{
    int a[MAXN];
    int n = 0, x, res;

    while (scanf("%d", &x) == 1) {
        if (n < MAXN)
            a[n++] = x;
        if (getchar() == '\n')
            break;
    }

    if (findMajority(a, n, &res))
        printf("%d\n", res);
    else
        printf("NULL\n");

    return 0;
}
```
```c
#include <stdio.h>

#define MAXN 20

void rotate90(int a[][MAXN], int n)
{
    int i, j, t;

    for (i = 0; i < n; i++) {
        for (j = i + 1; j < n; j++) {
            t = a[i][j];
            a[i][j] = a[j][i];
            a[j][i] = t;
        }
    }

    for (i = 0; i < n; i++) {
        for (j = 0; j < n / 2; j++) {
            t = a[i][j];
            a[i][j] = a[i][n - 1 - j];
            a[i][n - 1 - j] = t;
        }
    }
}

void printMatrix(int a[][MAXN], int n)
{
    int i, j;

    for (i = 0; i < n; i++) {
        for (j = 0; j < n; j++) {
            if (j > 0)
                printf(" ");
            printf("%d", a[i][j]);
        }
        printf("\n");
    }
}

int main(void)
{
    int a[MAXN][MAXN];
    int n, i, j;

    printf("请输入 n：");
    if (scanf("%d", &n) != 1 || n <= 0 || n > MAXN) {
        printf("n 不合法，应该在 1 到 %d 之间\n", MAXN);
        return 1;
    }

    printf("请输入 %d 行，每行 %d 个数：\n", n, n);
    for (i = 0; i < n; i++) {
        for (j = 0; j < n; j++) {
            if (scanf("%d", &a[i][j]) != 1) {
                printf("第 %d 行第 %d 个数没读进来\n", i + 1, j + 1);
                return 1;
            }
        }
    }

    rotate90(a, n);
    printf("输出：\n");
    printMatrix(a, n);

    return 0;
}
```
```c
#include <stdio.h>

#define MAXN 100

int findMax(int a[], int n)
{
    int i, m = a[0];
    for (i = 1; i < n; i++) {
        if (a[i] > m)
            m = a[i];
    }
    return m;
}

int findMin(int a[], int n)
{
    int i, m = a[0];
    for (i = 1; i < n; i++) {
        if (a[i] < m)
            m = a[i];
    }
    return m;
}

double average(int a[], int n)
{
    int i;
    double sum = 0.0;
    for (i = 0; i < n; i++)
        sum += a[i];
    return sum / n;
}

void reverseArray(int a[], int n)
{
    int i, j, t;
    for (i = 0, j = n - 1; i < j; i++, j--) {
        t = a[i];
        a[i] = a[j];
        a[j] = t;
    }
}

int isPrime(int x)
{
    int i;
    if (x < 2)
        return 0;
    for (i = 2; i * i <= x; i++) {
        if (x % i == 0)
            return 0;
    }
    return 1;
}

int countPrimes(int a[], int n)
{
    int i, cnt = 0;
    for (i = 0; i < n; i++) {
        if (isPrime(a[i]))
            cnt++;
    }
    return cnt;
}

int replaceElement(int a[], int n, int oldv, int newv)
{
    int i, cnt = 0;
    for (i = 0; i < n; i++) {
        if (a[i] == oldv) {
            a[i] = newv;
            cnt++;
        }
    }
    return cnt;
}

int mostFrequent(int a[], int n, int res[], int *k)
{
    int i, j, cnt, best = 0, seen;

    *k = 0;
    if (n <= 0)
        return 0;

    for (i = 0; i < n; i++) {
        seen = 0;
        for (j = 0; j < i; j++) {
            if (a[j] == a[i]) {
                seen = 1;
                break;
            }
        }
        if (seen)
            continue;

        cnt = 0;
        for (j = 0; j < n; j++) {
            if (a[j] == a[i])
                cnt++;
        }

        if (cnt > best) {
            best = cnt;
            res[0] = a[i];
            *k = 1;
        } else if (cnt == best) {
            res[*k] = a[i];
            (*k)++;
        }
    }
    return best;
}

void printArray(int a[], int n)
{
    int i;
    for (i = 0; i < n; i++) {
        if (i > 0)
            printf(" ");
        printf("%d", a[i]);
    }
}

void showMenu(void)
{
    printf("\n======== 菜单 ========\n");
    printf("1 找最大值\n");
    printf("2 找最小值\n");
    printf("3 算平均值\n");
    printf("4 反转数组\n");
    printf("5 统计质数个数\n");
    printf("6 把指定元素改成指定值\n");
    printf("7 找出现最频繁的元素\n");
    printf("8 一次把上面全跑一遍（对题目示例）\n");
    printf("0 退出\n");
    printf("请选择：");
}

int main(void)
{
    int a[MAXN], b[MAXN], res[MAXN];
    int n, i, choice, k, oldv, newv, cnt, best;

    printf("请输入数组长度：");
    if (scanf("%d", &n) != 1) {
        printf("长度得是整数\n");
        return 1;
    }
    if (n < 0) {
        printf("长度不能是负数，按空数组处理\n");
        n = 0;
    }
    if (n > MAXN) {
        printf("最长只支持 %d 个，后面的不要了\n", MAXN);
        n = MAXN;
    }

    if (n == 0) {
        printf("数组是空的，后面除了菜单啥也算不出来\n");
    } else {
        printf("请输入 %d 个整数：", n);
        for (i = 0; i < n; i++) {
            if (scanf("%d", &a[i]) != 1) {
                printf("第 %d 个数没读进来，按空数组处理\n", i + 1);
                n = 0;
                break;
            }
        }
    }

    while (1) {
        showMenu();
        if (scanf("%d", &choice) != 1) {
            printf("输入不是数字，退出\n");
            break;
        }

        if (choice == 0) {
            printf("结束\n");
            break;
        }

        if (n == 0 && choice != 8) {
            printf("数组是空的，没法算\n");
            continue;
        }

        switch (choice) {
        case 1:
            printf("最大值：%d\n", findMax(a, n));
            break;

        case 2:
            printf("最小值：%d\n", findMin(a, n));
            break;

        case 3:
            printf("平均值：%g\n", average(a, n));
            break;

        case 4:

            reverseArray(a, n);
            printf("反转后：");
            printArray(a, n);
            printf("\n");
            break;

        case 5:
            cnt = countPrimes(a, n);
            if (cnt == 0)
                printf("一个质数都没有\n");
            else
                printf("质数个数：%d\n", cnt);
            break;

        case 6:
            printf("要把哪个数改成几（两个整数）：");
            if (scanf("%d %d", &oldv, &newv) != 2) {
                printf("输入不对\n");
                break;
            }
            cnt = replaceElement(a, n, oldv, newv);
            if (cnt == 0) {
                printf("数组里没有 %d，什么都没改\n", oldv);
            } else {
                printf("改了 %d 个，现在是：", cnt);
                printArray(a, n);
                printf("\n");
            }
            break;

        case 7:
            best = mostFrequent(a, n, res, &k);
            if (best <= 1) {
                printf("每个数最多只出现 %d 次，没有谁更频繁\n", best);
            } else if (k == 1) {
                printf("最频繁元素：%d（出现 %d 次）\n", res[0], best);
            } else {
                printf("最频繁元素：");
                printArray(res, k);
                printf("（并列，都出现 %d 次）\n", best);
            }
            break;

        case 8:

            if (n == 0) {
                printf("数组是空的，没法演示\n");
                break;
            }
            for (i = 0; i < n; i++)
                b[i] = a[i];
            reverseArray(b, n);

            printf("要把数组里的哪个数改成几（两个整数）：");
            if (scanf("%d %d", &oldv, &newv) != 2) {
                printf("输入不对\n");
                break;
            }

            best = mostFrequent(a, n, res, &k);

            printf("最大值%d，最小值%d，平均值%g，反转后", findMax(a, n), findMin(a, n), average(a, n));
            printArray(b, n);
            printf("，质数个数%d，修改后", countPrimes(a, n));
            replaceElement(a, n, oldv, newv);
            printArray(a, n);
            printf("，最频繁元素");
            if (best <= 1)
                printf("没有（每个数都只出现一次）");
            else
                printArray(res, k);
            printf("\n");
            break;

        default:
            printf("没有这个选项，重新选\n");
            break;
        }
    }

    return 0;
}
```
*（内容由AI生成，仅供参考）*
