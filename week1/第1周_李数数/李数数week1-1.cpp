#include<stdio.h>
int main()
{
	int a,b,c;
	int num1;
	printf("please input the number x ,y ,z:\n");
	scanf("%d %d %d",&a,&b,&c);
	bool i=a+b>c&&a+c>b&&b+c>a;
	num1=i?((a==b&&b==c)?3:(a==b||a==c||b==c)?2:1):0;
	printf("%d",num1);
	return 0;
}
