#include <stdio.h>

int main()
{
    int a, b, c;
    scanf_s("%d%d%d", &a, &b, &c);

    if (a + b > c && a + c > b && b + c > a)
    {
        if (a == b && b == c)
        {
            printf("3\n");  
        }
        else if (a == b || a == c || b == c)
        {
            printf("2\n");  
        }
        else
        {
            printf("1\n");  
        }
    }
    else
    {
        printf("0\n");      
    }

    return 0;
}