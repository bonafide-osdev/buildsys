// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/*
 * libd's crt/dso.c for a program that i686-pc-bfos-gcc links: ld's own script has other names for where things
 * are. gcc's crt0.o has already told libgcc about the exceptions, so there's none here
 */
extern const void *const __start_minfo[], *const __stop_minfo[];
extern char __init_array_end[], _edata[], __bss_start[], _end[];

struct dso_info {
	const void *const *start_of_modules, *const *end_of_modules;
	char *start_of_data, *end_of_data;
	char *start_of_bss, *end_of_bss;
	const char *start_of_eh_frame;
	void *frame_info[8];
};

void _d_bfos_add_dso(struct dso_info *info);

static void __attribute__((constructor)) add_dso(void)
{
	static const int none[1] __attribute__((used));
	static struct dso_info info = {
		.start_of_modules = __start_minfo, .end_of_modules = __stop_minfo,
		.start_of_data = __init_array_end, .end_of_data = _edata,
		.start_of_bss = __bss_start, .end_of_bss = _end,
		.start_of_eh_frame = (const char *)none,
	};
	_d_bfos_add_dso(&info);
}
