#include <stdio.h>
void find(int arr[], int n)
{
	for (int a = 0;a < n;a++)
	{
		int times = 0;
		for (int b = 0;b < n;b++)
		{
			if (arr[a] == arr[b])
			{
				times++;
			}
		}
		if (times > n / 2)
		{
			printf("%d", arr[a]);
			return;
		}


	}
	printf("NULL\n");
}
	

int main() 
{
	int arr[ ] = { 0 };
	int i = 0;
	while (scanf_s("%d", &arr[i]) == 1)
	{
		i++;
		if (getchar() == '\n')
		{
			break;
		}
	}
	find(arr, i);
	return 0;
}