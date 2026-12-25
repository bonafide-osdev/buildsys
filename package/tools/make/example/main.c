#include <stdio.h>

#include "sum.h"

int main(void)
{
	static const int numbers[] = { 1, 20, 300 };
	printf("made by make: %d\n", sum(numbers, 3));
	return 0;
}
