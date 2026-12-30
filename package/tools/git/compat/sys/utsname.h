// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

#ifndef _SYS_UTSNAME_H
#define _SYS_UTSNAME_H
#include <string.h>
struct utsname { char sysname[65], nodename[65], release[65], version[65], machine[65]; };
static inline int uname(struct utsname *u)
{
	*u = (struct utsname){ "BFOS", "bfos", "0", "0", "i686" };
	return 0;
}
#endif
