// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// SHA-256, as FIPS 180-4 has it, for compat/openssl/evp.h
#include <algorithm>
#include <cstring>
#include <openssl/evp.h>

static const uint32_t K[64] = {
	0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
	0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
	0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
	0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
	0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
	0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
	0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
	0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
};

static uint32_t turn(uint32_t x, int by)
{
	return (x >> by) | (x << (32 - by));
}

static void add_block(uint32_t state[8], const uint8_t *block)
{
	uint32_t w[64], s[8];
	for(int i = 0; i < 16; i++) {
		w[i] = static_cast<uint32_t>(block[i * 4]) << 24 | static_cast<uint32_t>(block[i * 4 + 1]) << 16 |
		       static_cast<uint32_t>(block[i * 4 + 2]) << 8 | block[i * 4 + 3];
	}
	for(int i = 16; i < 64; i++) {
		const uint32_t a = turn(w[i - 15], 7) ^ turn(w[i - 15], 18) ^ (w[i - 15] >> 3);
		const uint32_t b = turn(w[i - 2], 17) ^ turn(w[i - 2], 19) ^ (w[i - 2] >> 10);
		w[i] = w[i - 16] + a + w[i - 7] + b;
	}
	std::copy(state, state + 8, s);
	for(int i = 0; i < 64; i++) {
		const uint32_t a = turn(s[4], 6) ^ turn(s[4], 11) ^ turn(s[4], 25);
		const uint32_t t1 = s[7] + a + ((s[4] & s[5]) ^ (~s[4] & s[6])) + K[i] + w[i];
		const uint32_t b = turn(s[0], 2) ^ turn(s[0], 13) ^ turn(s[0], 22);
		const uint32_t t2 = b + ((s[0] & s[1]) ^ (s[0] & s[2]) ^ (s[1] & s[2]));
		std::copy_backward(s, s + 7, s + 8);
		s[4] += t1;
		s[0] = t1 + t2;
	}
	for(int i = 0; i < 8; i++) {
		state[i] += s[i];
	}
}

const EVP_MD *EVP_get_digestbyname(const char *)
{
	return nullptr; // (there's only the one)
}

EVP_MD_CTX *EVP_MD_CTX_create()
{
	return new EVP_MD_CTX;
}

void EVP_MD_CTX_destroy(EVP_MD_CTX *c)
{
	delete c;
}

int EVP_DigestInit_ex(EVP_MD_CTX *c, const EVP_MD *, void *)
{
	*c = { { 0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19 }, 0, {} };
	return 1;
}

int EVP_DigestUpdate(EVP_MD_CTX *c, const void *data, size_t size)
{
	const auto *from = static_cast<const uint8_t *>(data);
	while(size > 0) {
		const size_t at = c->length % 64, some = std::min(size, 64 - at);
		memcpy(c->block + at, from, some);
		c->length += some;
		from += some;
		size -= some;
		if(at + some == 64) {
			add_block(c->state, c->block);
		}
	}
	return 1;
}

int EVP_DigestFinal_ex(EVP_MD_CTX *c, unsigned char *hash, unsigned *size)
{
	const uint64_t bits = c->length * 8;
	const uint8_t one = 0x80, none = 0;
	uint8_t length[8];
	EVP_DigestUpdate(c, &one, 1);
	while(c->length % 64 != 56) {
		EVP_DigestUpdate(c, &none, 1);
	}
	for(int i = 0; i < 8; i++) {
		length[i] = static_cast<uint8_t>(bits >> (56 - i * 8));
	}
	EVP_DigestUpdate(c, length, 8);
	for(int i = 0; i < 32; i++) {
		hash[i] = static_cast<uint8_t>(c->state[i / 4] >> (24 - i % 4 * 8));
	}
	*size = 32;
	return 1;
}
