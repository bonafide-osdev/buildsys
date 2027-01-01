// SPDX-FileCopyrightText: 2026-2027 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

/* What mbedTLS needs from BFOS: the time, and random numbers. Those are the kernel's, which doesn't have any until enough
 * has happened that nobody could guess (or the processor has its own). There's no TLS until then */

#include <time.h>

#include <sys/os.h>

#include <psa/crypto.h>
#include <mbedtls/platform.h>
#include <mbedtls/platform_time.h>
#include <mbedtls/private/entropy.h>

int mbedtls_platform_get_entropy(psa_driver_get_entropy_flags_t flags, size_t *bits, unsigned char *to, size_t size)
{
	if (flags != 0)
		return PSA_ERROR_NOT_SUPPORTED;
	if (!random_bytes(to, size))
		return MBEDTLS_ERR_ENTROPY_SOURCE_FAILED;
	*bits = 8 * size;
	return 0;
}

mbedtls_ms_time_t mbedtls_ms_time(void)
{
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	return (mbedtls_ms_time_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}
