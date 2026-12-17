//#define _CRT_SECURE_NO_WARNINGS
//#include <stdio.h>
//#include <stdlib.h>
//#include <string.h>
//
//int findMajorityElement(int arr[], int n, int* result) {
//    if (n <= 0) {
//        return 0; 
//    }
//
//    int candidate = arr[0];
//    int count = 0;
//
//    for (int i = 0; i < n; i++) {
//        if (count == 0) {
//            candidate = arr[i]; 
//            count = 1;
//        }
//        else if (arr[i] == candidate) {
//            count++;            
//        }
//        else {
//            count--;            
//        }
//    }
//
//    
//    int verifyCount = 0;
//    for (int i = 0; i < n; i++) {
//        if (arr[i] == candidate) {
//            verifyCount++;
//        }
//    }
//
//    if (verifyCount > n / 2) {
//        *result = candidate;
//        return 1;
//    }
//    else {
//        return 0; 
//    }
//}
//
//int main() {
//    char line[1024];
//    int arr[1000];
//    int n = 0;
//
//    
//    if (fgets(line, sizeof(line), stdin) == NULL) {
//        return 0;
//    }
//
//    
//    char* token = strtok(line, " \t\n\r");
//    while (token != NULL) {
//        arr[n++] = atoi(token); 
//        token = strtok(NULL, " \t\n\r");
//    }
//
//    
//    int majority;
//    if (findMajorityElement(arr, n, &majority)) {
//        printf("%d\n", majority);
//    }
//    else {
//        printf("NULL\n");
//    }
//
//    return 0;
//}