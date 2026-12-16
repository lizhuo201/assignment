//#define _CRT_SECURE_NO_WARNINGS
//#include <stdio.h>
//
//
//void rotateMatrix90(int mat[][100], int n) {
//    
//    for (int i = 0; i < n; i++) {
//        for (int j = i + 1; j < n; j++) {
//            int temp = mat[i][j];
//            mat[i][j] = mat[j][i];
//            mat[j][i] = temp;
//        }
//    }
//
//    
//    for (int i = 0; i < n; i++) {
//        for (int j = 0; j < n / 2; j++) {
//            int temp = mat[i][j];
//            mat[i][j] = mat[i][n - 1 - j];
//            mat[i][n - 1 - j] = temp;
//        }
//    }
//}
//
//void printMatrix(int mat[][100], int n) {
//    for (int i = 0; i < n; i++) {
//        for (int j = 0; j < n; j++) {
//            printf("%d", mat[i][j]);
//            if (j < n - 1) printf(" ");
//        }
//        printf("\n");
//    }
//}
//
//int main() {
//    int n;
//    int mat[100][100];
//
//   
//    if (scanf("%d", &n) != 1 || n <= 0 || n > 100) {
//        return 0;
//    }
//
//    
//    for (int i = 0; i < n; i++) {
//        for (int j = 0; j < n; j++) {
//            scanf("%d", &mat[i][j]);
//        }
//    }
//
//    
//    rotateMatrix90(mat, n);
//
//    printMatrix(mat, n);
//
//    return 0;
//}