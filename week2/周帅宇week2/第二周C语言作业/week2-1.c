#include <stdio.h>
int a[100
], n, j, i, count;
int main() {


    printf("请输入数组长度：");
    scanf_s("%d", &n);
    printf("请输入 %d 个整数：", n);
    for (i = 0; i < n; i++) {
        scanf_s("%d", &a[i]);
    }
    for (i = 0; i < n; i++) {
        count = 0;
        for (j = 0; j < n; j++) {
            if (a[j] == a[i]) {
                count++;
            }
        }
        if (count > n / 2) {
            printf("%d\n", a[i]);
            return 0;
        }
    }
    printf("NULL\n");
    return 0;
}
