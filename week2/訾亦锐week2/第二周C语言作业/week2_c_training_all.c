#include <stdio.h>
#include <stdlib.h>

#define MAX_SIZE 1000
#define MAX_N 100

/* ==================== 公共辅助函数 ==================== */

// 清空标准输入缓冲区，防止换行符或非法输入影响后续读取
void clearInputBuffer(void) {
    int ch;
    while ((ch = getchar()) != '\n' && ch != EOF) {
    }
}

/* ==================== 题目一：查找数组主元素 ==================== */

/**
 * 查找数组中的主元素（出现次数严格大于 n / 2 的元素）
 * 使用 Boyer-Moore 投票算法，时间复杂度 O(n)，空间复杂度 O(1)
 */
int findMajorityElement(const int arr[], int n, int *result) {
    if (n <= 0) {
        return 0;
    }

    int candidate = arr[0];
    int count = 1;

    for (int i = 1; i < n; i++) {
        if (count == 0) {
            candidate = arr[i];
            count = 1;
        } else if (arr[i] == candidate) {
            count++;
        } else {
            count--;
        }
    }

    int freq = 0;
    for (int i = 0; i < n; i++) {
        if (arr[i] == candidate) {
            freq++;
        }
    }

    if (freq > n / 2) {
        *result = candidate;
        return 1;
    }

    return 0;
}

void runTask1(void) {
    int arr[MAX_SIZE];
    int n = 0;
    char line[8192];

    printf("\n--- 题目一：查找数组主元素 ---\n");
    printf("请输入数组元素（以空格分隔，回车结束）：\n");
    if (fgets(line, sizeof(line), stdin) != NULL) {
        char *ptr = line;
        char *endptr;
        while (*ptr != '\0' && n < MAX_SIZE) {
            long val = strtol(ptr, &endptr, 10);
            if (ptr == endptr) {
                ptr++;
            } else {
                arr[n++] = (int)val;
                ptr = endptr;
            }
        }
    }

    int majority = 0;
    if (findMajorityElement(arr, n, &majority)) {
        printf("主元素：%d\n", majority);
    } else {
        printf("NULL\n");
    }
}

/* ==================== 题目二：n*n 矩阵顺时针旋转 90° ==================== */

/**
 * 将 n x n 二维矩阵原地顺时针旋转 90 度
 * 步骤：1. 按主对角线转置；2. 每一行左右反转
 */
void rotateMatrixClockwise(int matrix[][MAX_N], int n) {
    for (int i = 0; i < n; i++) {
        for (int j = i + 1; j < n; j++) {
            int temp = matrix[i][j];
            matrix[i][j] = matrix[j][i];
            matrix[j][i] = temp;
        }
    }

    for (int i = 0; i < n; i++) {
        int left = 0;
        int right = n - 1;
        while (left < right) {
            int temp = matrix[i][left];
            matrix[i][left] = matrix[i][right];
            matrix[i][right] = temp;
            left++;
            right--;
        }
    }
}

void printMatrix(const int matrix[][MAX_N], int n) {
    for (int i = 0; i < n; i++) {
        for (int j = 0; j < n; j++) {
            if (j > 0) {
                printf(" ");
            }
            printf("%d", matrix[i][j]);
        }
        printf("\n");
    }
}

void runTask2(void) {
    int n;
    int matrix[MAX_N][MAX_N];

    printf("\n--- 题目二：矩阵顺时针旋转 90° ---\n");
    printf("请输入矩阵阶数 n（1 ~ %d）：\n", MAX_N);
    if (scanf("%d", &n) != 1 || n <= 0 || n > MAX_N) {
        printf("输入的矩阵阶数无效！\n");
        clearInputBuffer();
        return;
    }

    printf("请输入 %d x %d 的矩阵元素：\n", n, n);
    for (int i = 0; i < n; i++) {
        for (int j = 0; j < n; j++) {
            if (scanf("%d", &matrix[i][j]) != 1) {
                printf("矩阵元素输入不完整！\n");
                clearInputBuffer();
                return;
            }
        }
    }
    clearInputBuffer();

    rotateMatrixClockwise(matrix, n);

    printf("顺时针旋转 90° 后的矩阵为：\n");
    printMatrix(matrix, n);
}

/* ==================== 题目三：数组综合操作菜单 ==================== */

int isPrime(int num) {
    if (num <= 1) {
        return 0;
    }
    if (num == 2) {
        return 1;
    }
    if (num % 2 == 0) {
        return 0;
    }
    for (int i = 3; i <= num / i; i += 2) {
        if (num % i == 0) {
            return 0;
        }
    }
    return 1;
}

void printArray(const int arr[], int n) {
    if (n <= 0) {
        printf("当前数组为空。\n");
        return;
    }
    for (int i = 0; i < n; i++) {
        if (i > 0) {
            printf(" ");
        }
        printf("%d", arr[i]);
    }
    printf("\n");
}

int findMax(const int arr[], int n, int *maxVal) {
    if (n <= 0) {
        return 0;
    }
    int m = arr[0];
    for (int i = 1; i < n; i++) {
        if (arr[i] > m) {
            m = arr[i];
        }
    }
    *maxVal = m;
    return 1;
}

int findMin(const int arr[], int n, int *minVal) {
    if (n <= 0) {
        return 0;
    }
    int m = arr[0];
    for (int i = 1; i < n; i++) {
        if (arr[i] < m) {
            m = arr[i];
        }
    }
    *minVal = m;
    return 1;
}

int calcAverage(const int arr[], int n, double *avg) {
    if (n <= 0) {
        return 0;
    }
    long long sum = 0;
    for (int i = 0; i < n; i++) {
        sum += arr[i];
    }
    *avg = (double)sum / n;
    return 1;
}

void reverseArray(int arr[], int n) {
    if (n <= 0) {
        printf("数组为空，无法反转！\n");
        return;
    }
    int left = 0;
    int right = n - 1;
    while (left < right) {
        int temp = arr[left];
        arr[left] = arr[right];
        arr[right] = temp;
        left++;
        right--;
    }
    printf("反转后的数组为：");
    printArray(arr, n);
}

int countPrimes(const int arr[], int n) {
    int count = 0;
    for (int i = 0; i < n; i++) {
        if (isPrime(arr[i])) {
            count++;
        }
    }
    return count;
}

int replaceElement(int arr[], int n, int oldVal, int newVal) {
    int replaced = 0;
    for (int i = 0; i < n; i++) {
        if (arr[i] == oldVal) {
            arr[i] = newVal;
            replaced++;
        }
    }
    return replaced;
}

void findMostFrequent(const int arr[], int n) {
    if (n <= 0) {
        printf("数组为空，无法统计出现最频繁的元素！\n");
        return;
    }

    int freqs[MAX_SIZE] = {0};
    int maxFreq = 0;

    for (int i = 0; i < n; i++) {
        int seenBefore = 0;
        for (int k = 0; k < i; k++) {
            if (arr[k] == arr[i]) {
                seenBefore = 1;
                break;
            }
        }
        if (seenBefore) {
            continue;
        }

        int count = 0;
        for (int j = i; j < n; j++) {
            if (arr[j] == arr[i]) {
                count++;
            }
        }
        freqs[i] = count;
        if (count > maxFreq) {
            maxFreq = count;
        }
    }

    printf("出现最频繁的元素（出现 %d 次）：", maxFreq);
    int first = 1;
    for (int i = 0; i < n; i++) {
        if (freqs[i] == maxFreq) {
            if (!first) {
                printf(" ");
            }
            printf("%d", arr[i]);
            first = 0;
        }
    }
    printf("\n");
}

int inputArray(int arr[], int maxSize) {
    int n = 0;
    printf("请输入数组长度 n（0 ~ %d）：", maxSize);
    while (scanf("%d", &n) != 1 || n < 0 || n > maxSize) {
        printf("输入无效，请输入 0 ~ %d 之间的整数：", maxSize);
        clearInputBuffer();
    }
    if (n == 0) {
        clearInputBuffer();
        printf("已设置为空数组。\n");
        return 0;
    }
    printf("请输入 %d 个整数：", n);
    for (int i = 0; i < n; i++) {
        while (scanf("%d", &arr[i]) != 1) {
            printf("第 %d 个元素输入无效，请重新输入整数：", i + 1);
            clearInputBuffer();
        }
    }
    clearInputBuffer();
    return n;
}

void printTask3Menu(void) {
    printf("\n---------- 题目三：数组操作菜单 ----------\n");
    printf("1. 找出最大值\n");
    printf("2. 找出最小值\n");
    printf("3. 计算平均值\n");
    printf("4. 反转数组\n");
    printf("5. 统计质数个数\n");
    printf("6. 将指定元素改为指定值\n");
    printf("7. 找出出现最频繁的元素\n");
    printf("8. 查看当前数组\n");
    printf("9. 重新输入数组\n");
    printf("0. 返回总菜单\n");
    printf("------------------------------------------\n");
    printf("请选择操作（0-9）：");
}

void runTask3(void) {
    printf("\n--- 题目三：数组综合操作 ---\n");
    int arr[MAX_SIZE];
    int n = inputArray(arr, MAX_SIZE);
    int choice;

    do {
        printTask3Menu();
        if (scanf("%d", &choice) != 1) {
            printf("输入无效，请输入菜单编号（0-9）！\n");
            clearInputBuffer();
            choice = -1;
            continue;
        }
        clearInputBuffer();

        switch (choice) {
            case 1: {
                int maxVal = 0;
                if (findMax(arr, n, &maxVal)) {
                    printf("最大值：%d\n", maxVal);
                } else {
                    printf("数组为空，无法找出最大值！\n");
                }
                break;
            }
            case 2: {
                int minVal = 0;
                if (findMin(arr, n, &minVal)) {
                    printf("最小值：%d\n", minVal);
                } else {
                    printf("数组为空，无法找出最小值！\n");
                }
                break;
            }
            case 3: {
                double avg = 0.0;
                if (calcAverage(arr, n, &avg)) {
                    printf("平均值：%.2f\n", avg);
                } else {
                    printf("数组为空，无法计算平均值！\n");
                }
                break;
            }
            case 4:
                reverseArray(arr, n);
                break;
            case 5: {
                if (n <= 0) {
                    printf("数组为空，无法统计质数！\n");
                } else {
                    int primeCount = countPrimes(arr, n);
                    if (primeCount == 0) {
                        printf("数组中没有质数（质数个数：0）。\n");
                    } else {
                        printf("质数个数：%d\n", primeCount);
                    }
                }
                break;
            }
            case 6: {
                if (n <= 0) {
                    printf("数组为空，无法修改元素！\n");
                } else {
                    int oldVal, newVal;
                    printf("请输入要修改的指定元素值和目标新值（空格分隔）：");
                    if (scanf("%d %d", &oldVal, &newVal) != 2) {
                        printf("输入无效，修改取消！\n");
                        clearInputBuffer();
                    } else {
                        clearInputBuffer();
                        int cnt = replaceElement(arr, n, oldVal, newVal);
                        if (cnt == 0) {
                            printf("数组中未找到元素 %d，未作修改。\n", oldVal);
                        } else {
                            printf("已将 %d 处 %d 修改为 %d，修改后数组为：", cnt, oldVal, newVal);
                            printArray(arr, n);
                        }
                    }
                }
                break;
            }
            case 7:
                findMostFrequent(arr, n);
                break;
            case 8:
                printf("当前数组：");
                printArray(arr, n);
                break;
            case 9:
                n = inputArray(arr, MAX_SIZE);
                break;
            case 0:
                printf("已返回总菜单。\n");
                break;
            default:
                printf("无效选项，请输入 0 到 9 之间的数字！\n");
                break;
        }
    } while (choice != 0);
}

/* ==================== 主函数：总菜单入口 ==================== */

int main(void) {
    int choice;

    do {
        printf("\n========== 第二周 C 语言实训任务 ==========\n");
        printf("1. 题目一：查找数组主元素\n");
        printf("2. 题目二：n×n 二维矩阵顺时针旋转 90°\n");
        printf("3. 题目三：数组综合操作（带子菜单）\n");
        printf("0. 退出程序\n");
        printf("===========================================\n");
        printf("请选择要运行的题目（0-3）：");

        if (scanf("%d", &choice) != 1) {
            printf("输入无效，请输入 0 到 3 之间的整数！\n");
            clearInputBuffer();
            choice = -1;
            continue;
        }
        clearInputBuffer();

        switch (choice) {
            case 1:
                runTask1();
                break;
            case 2:
                runTask2();
                break;
            case 3:
                runTask3();
                break;
            case 0:
                printf("程序已退出。\n");
                break;
            default:
                printf("无效选项，请输入 0 到 3 之间的数字！\n");
                break;
        }
    } while (choice != 0);

    return 0;
}