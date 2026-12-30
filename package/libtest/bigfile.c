// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* Write a big file, or check one: bigfile write|check MIB PATH. scripts/sata.py makes the same ones, and checks
 * what this wrote. Each has numbers that say where they are, so anything in the wrong place is noticed */

#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "sys/os.h"
#include "auth/auth.h"
#include "vfs/file.h"

#define AT_ONCE 65536

static u32 number(u32 i)
{
	return i * 2654435761u ^ 0x5A7A0000;
}

static int failed(const char *what, unsigned kib)
{
	printf("bigfile: couldn't %s it (at %u KiB)\n", what, kib);
	return 1;
}

int main(int argc, char *argv[])
{
	static u32 data[AT_ONCE / sizeof(u32)], got[AT_ONCE / sizeof(u32)];
	set_description("bigfile");
	if (argc != 4 || !auth_init_connect())
		return 1;
	vfs_files_for_libc();
	const bool writing = strcmp(argv[1], "write") == 0;
	const unsigned kib = atoi(argv[2]) * 1024;
	const int fd = writing ? open(argv[3], O_WRONLY | O_CREAT | O_TRUNC, 0644) : open(argv[3], O_RDONLY);
	if (fd < 0)
		return failed("open", 0);
	u64 start, end;
	get_time(&start);
	u32 next = 0;
	for (unsigned at = 0; at < kib; at += AT_ONCE / 1024) {
		for (size_t i = 0; i < AT_ONCE / sizeof(u32); i++)
			data[i] = number(next++);
		if (writing) {
			if (write(fd, data, AT_ONCE) != AT_ONCE)
				return failed("write", at);
		} else {
			if (read(fd, got, AT_ONCE) != AT_ONCE)
				return failed("read", at);
			if (memcmp(got, data, AT_ONCE) != 0) {
				printf("bigfile: it's WRONG (at %u KiB)\n", at);
				return 1;
			}
		}
	}
	if (writing && fsync(fd) != 0)
		return failed("sync", kib);
	get_time(&end);
	close(fd);
	const unsigned time = end - start > 0 ? end - start : 1;
	printf("bigfile: %s %s (%u KiB/s)\n", writing ? "wrote" : "it's right:", argv[3], (unsigned)((u64)kib * 100 / time));
	return 0;
}
