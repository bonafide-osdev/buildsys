//              ---- libtest.h ----
// this source code (making up part of the shared library test)
// is copyright 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// uselibs (a program) uses libbeside, which is in the same directory. That uses libinlib, which is on
// the user's :lib: mount point. Neither is one of those that loader gets from the boot loader

#ifndef libtest_h
#define libtest_h

// from libinlib.c
extern int inlib_number; // (its constructor makes it INLIB_NUMBER)
extern const char *const inlib_names[2]; // (these need the library's own address)
int inlib_get_number(void);
int inlib_twice(int n);

#define INLIB_NUMBER 42

// from libbeside.c
extern int beside_found; // inlib_number, when its constructor was called
int beside_call(int (*function)(int), int n);
int (*beside_twice(void))(int); // where it thinks inlib_twice is
int beside_zeros(void); // how much of what should be 0s isn't ?

#endif
