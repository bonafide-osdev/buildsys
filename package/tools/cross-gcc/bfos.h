/* Programs for BFOS on x86.

This file is part of BFOS's version of GCC.

GCC is free software; you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation; either version 3, or (at your option)
any later version.

GCC is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with GCC; see the file COPYING3.  If not see
<http://www.gnu.org/licenses/>.  */

#define TARGET_OS_CPP_BUILTINS()		\
  do						\
    {						\
      builtin_define ("__bfos__");		\
      builtin_assert ("system=bfos");		\
    }						\
  while (0)

/* crt0.o gets a stack, connects the program to the file systems, and runs its
   constructors.  */
#undef STARTFILE_SPEC
#define STARTFILE_SPEC "%{!shared:crt0.o%s} crtbegin.o%s"

/* libc.a is newlib. What it needs from the system is in libbfos.a, which needs
   it too.  */
#undef LIB_SPEC
#define LIB_SPEC "%{!shared:--start-group -lc -lbfos --end-group}"

/* uint32_t is an unsigned int, as it is nearly everywhere else. (newlib's own
   choice is a long, which is the same size.)  */
#undef STDINT_LONG32
#define STDINT_LONG32 0
