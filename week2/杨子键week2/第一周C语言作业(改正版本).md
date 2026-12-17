```c
#include <stdio.h>
#include <stdlib.h>

int main()
{
	system("chcp 65001>nul");
	int a, b, c;

	printf("请输入三条边长看看能不能形成三角形(想退出的话 随便输入一个字母后回车即可)\n");

	while (scanf("%d %d %d", &a, &b, &c) == 3)
	{
		int type = (a <= 0 || b <= 0 || c <= 0) ? -1
				 : (a + b <= c || a + c <= b || b + c <= a) ? 0
				 : (a == b && b == c) ? 3
				 : (a == b || a == c || b == c) ? 2
				 : 1;

		long long aa = (long long)a * a;
		long long bb = (long long)b * b;
		long long cc = (long long)c * c;
		int angle = (aa + bb == cc || aa + cc == bb || bb + cc == aa) ? 1
				  : (aa + bb < cc || aa + cc < bb || bb + cc < aa) ? 2
				  : 0;

		if (type == -1)
		{
			printf("%d 边长需要大于零\n", -1);
		}
		else if (type == 0)
		{
			printf("%d 达咩呦\n", 0);
		}
		else
		{
			printf("%d %s\n", type,
				   type == 3 ? "蛙趣 事等边!" : type == 2 ? "是等腰捏" : "可以捏");
			printf("%d %s\n", angle,
				   angle == 1 ? "还是直角大人!" : angle == 2 ? "还是钝角大人!" : "还是锐角大人!");
		}

		printf("可以下一组了捏\n");
	}

	printf("%d!", 886);
	return 0;
}
```
