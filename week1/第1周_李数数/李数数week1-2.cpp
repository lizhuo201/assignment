#include<stdio.h>
#include<math.h>
int main()
{
	int x,y,z;
	int num;
	printf("please input the number x,y,z:\n");
	scanf("%d %d %d",&x,&y,&z);
	bool i=x+y>z&&x+z>y&&y+z>x;
	if(i)
	{
		if(pow(x,2)>pow(y,2)+pow(z,2)||pow(y,2)>pow(x,2)+pow(z,2)||pow(z,2)>pow(x,2)+pow(y,2))
			num=2;
		else if(pow(x,2)==pow(y,2)+pow(z,2)||pow(y,2)==pow(x,2)+pow(z,2)||pow(z,2)==pow(x,2)+pow(y,2))
			num=1;
		else
			num=0;	
		printf("%d",num);
	
	}
	else
	{
		printf("the number are false\n");
	}
	return 0;
}
