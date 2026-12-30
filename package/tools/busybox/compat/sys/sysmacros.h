// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

#ifndef _SYS_SYSMACROS_H
#define _SYS_SYSMACROS_H
#define major(d) (((d) >> 8) & 0xff)
#define minor(d) ((d) & 0xff)
#define makedev(a, b) (((a) << 8) | (b))
#endif
