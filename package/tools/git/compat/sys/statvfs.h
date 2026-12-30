// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Nothing says how much room there is on a disk. (It's for git diagnose) */
#ifndef _SYS_STATVFS_H
#define _SYS_STATVFS_H
#include <errno.h>
struct statvfs { unsigned long f_bsize, f_bavail, f_flag; };
static inline int statvfs(const char *path, struct statvfs *s)
{
	*s = (struct statvfs){ 0 };
	(void)path;
	errno = ENOSYS;
	return -1;
}
#endif
