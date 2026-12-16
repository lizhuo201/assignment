#include <stdio.h>

#define MAXN 1000

int findMajor(int a[], int n)
{
    for (int i = 0; i < n; i++) {
        int cnt = 0;
        for (int j = 0; j < n; j++) {
            if (a[j] == a[i]) {
                cnt++;
            }
        }
        if (2 * cnt > n) {
            return i;
        }
    }
    return -1;
}

int main(void)
{
    int a[MAXN];
    int n = 0;

    while (n < MAXN && scanf_s("%d", &a[n]) == 1) {
        n++;
    }

    int idx = findMajor(a, n);
    if (idx < 0) {
        printf("NULL\n");
    }
    else {
        printf("%d\n", a[idx]);
    }
    return 0;
}