// 第三周 C 语言作业：重读 week2 作业第二题（n×n 矩阵顺时针旋转 90°），给关键代码补注释。
// 代码逻辑与 week2_c_training_all.c 中的第二题保持一致，这里只补充解释性注释。
#include <stdio.h>
#include <stdlib.h>

#define MAX_N 100  // 矩阵最大阶数，用来限定数组大小，避免开太大浪费内存或越界

/* 清空标准输入缓冲区：把这一行剩下的字符（比如回车、输错的字母）都丢掉，
   否则下一次 scanf / getchar 可能直接读到上次残留的 '\n'，导致读输入出错。 */
void clearInputBuffer(void) {
    int ch;
    while ((ch = getchar()) != '\n' && ch != EOF) {
        // 什么都不做，只负责把字符一个个读走并丢弃
    }
}

/* ==================== 题目二：n*n 矩阵顺时针旋转 90° ==================== */

/**
 * 把 n×n 的方阵原地顺时针旋转 90 度。
 * 分两步完成：
 *   第一步：沿主对角线转置（行、列互换）；
 *   第二步：把每一行左右翻转。
 * 为什么这两步合起来正好是顺时针转 90°？拿 3×3 举例子：
 *   原矩阵        转置后        每行翻转后
 *   1 2 3         1 4 7         7 4 1
 *   4 5 6    ->   2 5 8    ->   8 5 2
 *   7 8 9         3 6 9         9 6 3
 * 可以看到，原来的第一列 1 4 7 变成了最后一行倒过来的 7 4 1，
 * 正好对应顺时针旋转 90° 的结果。这样做的好处是不用额外开一个新数组，
 * 直接在原矩阵上交换元素即可。
 */
void rotateMatrixClockwise(int matrix[][MAX_N], int n) {
    // 第一步：按主对角线（左上角到右下角）转置
    for (int i = 0; i < n; i++) {
        // j 从 i + 1 开始，而不是从 0 开始：
        // 因为 (i, j) 和 (j, i) 是一对，只交换其中一次就够了；
        // 若从 0 开始，之前换过的元素会被再换回去，等于没换。
        // 同时主对角线上的元素 matrix[i][i] 位置不变，不需要交换。
        for (int j = i + 1; j < n; j++) {
            int temp = matrix[i][j];      // temp 暂存其中一个数，防止直接赋值把原值覆盖掉
            matrix[i][j] = matrix[j][i];  // 把对称位置的值放到 (i, j)
            matrix[j][i] = temp;          // 再把暂存的原值放到对称位置，完成一次交换
        }
    }

    // 第二步：把每一行左右反转（相当于沿竖直中线做镜像）
    for (int i = 0; i < n; i++) {
        int left = 0;       // left 指向当前行最左边还没换过的位置
        int right = n - 1;  // right 指向当前行最右边还没换过的位置（下标从 0 开始，所以是 n-1）

        // 两个下标从两端往中间走，left >= right 时说明已经碰头或交叉，
        // 剩下的元素都处理完了；当 n 是奇数时，最中间的元素自己跟自己不用换。
        while (left < right) {
            int temp = matrix[i][left];       // 同样用 temp 暂存左端元素
            matrix[i][left] = matrix[i][right];
            matrix[i][right] = temp;          // 左右两端互换
            left++;   // 左指针右移一格
            right--;  // 右指针左移一格
        }
    }
}

/* 按行打印 n×n 矩阵：外层循环控制行号 i，内层循环控制列号 j。 */
void printMatrix(const int matrix[][MAX_N], int n) {
    for (int i = 0; i < n; i++) {
        for (int j = 0; j < n; j++) {
            // 只有不是本行第一个数时才先打空格，这样数字之间用空格隔开，
            // 行首又不会多出一个空格。
            if (j > 0) {
                printf(" ");
            }
            printf("%d", matrix[i][j]);
        }
        printf("\n");  // 一行的 n 个数全打完再换行，所以放在内层循环外面
    }
}

void runTask2(void) {
    int n;
    int matrix[MAX_N][MAX_N];  // 二维数组，第二维长度必须写死成 MAX_N，才能传给 rotateMatrixClockwise

    printf("\n--- 题目二：矩阵顺时针旋转 90° ---\n");
    printf("请输入矩阵阶数 n（1 ~ %d）：\n", MAX_N);

    // scanf 返回成功读入的数据个数：不是 1 说明没读到整数；
    // n <= 0 或 n > MAX_N 会破坏后面的循环边界甚至数组越界，所以都要挡住。
    if (scanf("%d", &n) != 1 || n <= 0 || n > MAX_N) {
        printf("输入的矩阵阶数无效！\n");
        clearInputBuffer();  // 丢掉这一行剩下的非法输入，避免影响下一次运行
        return;
    }

    printf("请输入 %d x %d 的矩阵元素：\n", n, n);
    // 按行优先依次读入 n*n 个整数：i 是行号，j 是列号
    for (int i = 0; i < n; i++) {
        for (int j = 0; j < n; j++) {
            // 如果输入不够或输进了非整数，直接提示并结束，不拿未初始化的值去旋转
            if (scanf("%d", &matrix[i][j]) != 1) {
                printf("矩阵元素输入不完整！\n");
                clearInputBuffer();
                return;
            }
        }
    }
    clearInputBuffer();  // 清掉最后一个数字后面的回车，保持缓冲区干净

    rotateMatrixClockwise(matrix, n);  // 原地旋转，matrix 的内容会被直接改掉

    printf("顺时针旋转 90° 后的矩阵为：\n");
    printMatrix(matrix, n);
}

int main(void) {
    runTask2();
    return 0;
}
