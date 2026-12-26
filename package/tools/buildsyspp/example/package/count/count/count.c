#include "count.h"

int count_words(const char *text)
{
	int words = 1;
	for (; *text != '\0'; text++)
		words += (*text == ' ');
	return words;
}
