// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// The parts of OpenSSL that buildsyspp uses, with only SHA-256 (see sha256.cpp)
#ifndef bfos_evp_h
#define bfos_evp_h

#include <cstddef>
#include <cstdint>

#define EVP_MAX_MD_SIZE 32

struct EVP_MD;

struct EVP_MD_CTX {
	uint32_t state[8];
	uint64_t length;
	uint8_t block[64];
};

inline void OpenSSL_add_all_digests() {}
inline void EVP_cleanup() {}
const EVP_MD *EVP_get_digestbyname(const char *name);
EVP_MD_CTX *EVP_MD_CTX_create();
void EVP_MD_CTX_destroy(EVP_MD_CTX *c);
int EVP_DigestInit_ex(EVP_MD_CTX *c, const EVP_MD *type, void *engine);
int EVP_DigestUpdate(EVP_MD_CTX *c, const void *data, size_t size);
int EVP_DigestFinal_ex(EVP_MD_CTX *c, unsigned char *hash, unsigned *size);

#endif
