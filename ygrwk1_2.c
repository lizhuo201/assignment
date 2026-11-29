#include <stdio.h>

int main()
{
    int a, b, c;

    scanf("%d %d %d", &a, &b, &c);

    if (a + b <= c || a + c <= b || b + c <= a)
    {
        printf("-1\n");
        return 0;
    }

    if (a * a == b * b + c * c || b * b == a * a + c * c || c * c == a * a + b * b)
        printf("1\n");
    else if (a * a > b * b + c * c || b * b > a * a + c * c || c * c > a * a + b * b)
        printf("2\n");
    else
        printf("0\n");

    return 0;
}