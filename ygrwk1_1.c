#include <stdio.h>

int main()
{
   int a, b, c, type;

   scanf("%d %d %d", &a, &b, &c);

    type = (a + b > c && a + c > b && b + c > a) ? (a == b && b == c ? 3 : (a == b || b == c || a == c ? 2 : 1)): 0;

    printf("%d\n", type);

    return 0;
}
