#include <count.h>
#include <stdio.h>

int main(void)
{
	printf("%s, there are %d words\n", GREETING, count_words("built  by   buildsyspp here"));
	return 0;
}
