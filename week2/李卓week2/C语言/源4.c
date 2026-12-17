//编写一个函数，将一个n* n的二维矩阵顺时针旋转90°。如果觉得困难，可以不输入n，指定n为3。
//
//eg : 输入：3
//1 2 3
//4 5 6
//7 8 9
//输出：
//7 4 1
//8 5 2
//9 6 3
#include<stdio.h>
void xuanzhuan(int initial[100][100], int n)
{
	int midal[100][100];
	for (int i = 0;i < n;i++)
	{
		for (int j = 0;j < n;j++)
		{
			midal[j][n-1-i]=initial[i][j];
		}
	}
	for (int i = 0;i < n;i++)
	{
		for (int j = 0;j < n;j++)
		{
			initial[i][j]=midal[i][j];
		}
		
	}
}
int main()
{
	int n=0;
	int inital[100][100] = { 0 };
	scanf_s("%d", &n);
	for (int i = 0;i < n;i++)
	{
		for (int j = 0;j < n;j++)
		{
			scanf_s("%d", &inital[i][j]);
		}
	}

	xuanzhuan(inital, n);
	for (int i = 0;i < n;i++)
	{
		for (int j = 0;j < n;j++)
		{
			printf("%d", inital[i][j]);
		}
		printf("\n");
	}
	return 0;
}
