// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Only git daemon writes there, and nothing keeps it */
#ifndef _SYSLOG_H
#define _SYSLOG_H
enum { LOG_PID = 1, LOG_DAEMON = 24, LOG_ERR = 3, LOG_INFO = 6 };
#define openlog(...) ((void)0)
#define syslog(...) ((void)0)
#endif
