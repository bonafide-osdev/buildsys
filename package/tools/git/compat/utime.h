// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

#ifndef _UTIME_H
#define _UTIME_H
#include <stddef.h>
#include <sys/time.h>
struct utimbuf { time_t actime, modtime; };
static inline int utime(const char *path, const struct utimbuf *t)
{
	const struct timeval both[2] = { { t ? t->actime : 0, 0 }, { t ? t->modtime : 0, 0 } };
	return utimes(path, t ? both : NULL);
}
#endif
