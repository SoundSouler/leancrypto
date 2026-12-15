dnl leancrypto - autotools build
dnl
dnl This build mirrors the *default* meson configuration on x86_64 Linux.
dnl See README.autotools.md for what is and is not ported.

AC_PREREQ([2.69])
AC_INIT([leancrypto], [1.9.2], [smueller@chronox.de], [leancrypto],
        [https://github.com/smuellerDD/leancrypto])
AC_CONFIG_SRCDIR([leancrypto.spec])
AC_CONFIG_AUX_DIR([build-aux])
AC_CONFIG_MACRO_DIRS([m4])

AM_INIT_AUTOMAKE([1.13 foreign subdir-objects -Wall -Wno-portability
                  -Wno-unsupported tar-pax])
AM_SILENT_RULES([yes])

m4_include([m4/lc_defs.m4])

dnl Version components (meson: soversion = MAJOR.MINOR, version = MAJOR.MINOR.PATCH)
m4_define([lc_ver_major], [1])
m4_define([lc_ver_minor], [9])
m4_define([lc_ver_patch], [2])
AC_SUBST([LC_VERSION_INFO], [lc_ver_major:lc_ver_minor:lc_ver_patch])

AC_CANONICAL_HOST

dnl meson default_options: optimization=3, debug on.  Only apply when the
dnl user did not pass CFLAGS.
AS_IF([test "x${CFLAGS+set}" != xset], [CFLAGS="-O3 -g"])

AC_PROG_CC
AM_PROG_AS
AM_PROG_AR
AC_PROG_INSTALL
AC_PROG_MKDIR_P
LT_PREREQ([2.4])
LT_INIT([pic-only])

dnl ------------------------------------------------------------------
dnl Platform check: only x86_64 Linux is ported
dnl ------------------------------------------------------------------
AS_CASE([$host_cpu-$host_os],
  [x86_64-linux*], [],
  [AC_MSG_ERROR([only x86_64 Linux is supported by the autotools build; use meson for $host])])

dnl ------------------------------------------------------------------
dnl Compiler / linker flag probes
dnl ------------------------------------------------------------------
AC_DEFUN([LC_CHECK_CFLAG], [
  AS_VAR_PUSHDEF([cache], [lc_cv_cflag_$1])
  AC_CACHE_CHECK([whether $CC supports $1], [cache], [
    lc_save_CFLAGS=$CFLAGS
    CFLAGS="$CFLAGS $1 -Werror"
    AC_COMPILE_IFELSE([AC_LANG_PROGRAM([], [])],
                      [AS_VAR_SET([cache], [yes])],
                      [AS_VAR_SET([cache], [no])])
    CFLAGS=$lc_save_CFLAGS
  ])
  AS_VAR_IF([cache], [yes], [$2], [$3])
  AS_VAR_POPDEF([cache])
])

AC_DEFUN([LC_CHECK_LDFLAG], [
  AS_VAR_PUSHDEF([cache], [lc_cv_ldflag_$1])
  AC_CACHE_CHECK([whether the linker supports $1], [cache], [
    lc_save_LDFLAGS=$LDFLAGS
    LDFLAGS="$LDFLAGS $1 -Werror"
    AC_LINK_IFELSE([AC_LANG_PROGRAM([], [])],
                   [AS_VAR_SET([cache], [yes])],
                   [AS_VAR_SET([cache], [no])])
    LDFLAGS=$lc_save_LDFLAGS
  ])
  AS_VAR_IF([cache], [yes], [$2], [$3])
  AS_VAR_POPDEF([cache])
])

dnl Flags meson applies unconditionally (warning_level=3 plus the project's
dnl add_global_arguments list)
lc_cflags="-Wall -Wextra -Wpedantic -fwrapv -Wconversion -Wcast-align \
 -Wmissing-field-initializers -Wshadow -Wswitch-enum -Wmissing-prototypes \
 -Wformat=2 -fno-delete-null-pointer-checks -fno-strict-aliasing -Wundef \
 -Wvla -Wunused-function -Wunused-parameter -Wunreachable-code \
 -Wswitch-default -Wframe-larger-than=1048576 -Wa,--noexecstack"

dnl The sources use their own bool.h (enum { false, true }; typedef _Bool bool)
dnl which clashes with C23, the default of GCC 15+ and recent clang. Pin C11
dnl (meson passes no -std, so upstream breaks on such compilers too).
lc_std_cflags=""
LC_CHECK_CFLAG([-std=gnu11], [lc_std_cflags="-std=gnu11"])
lc_cflags="$lc_std_cflags $lc_cflags"
AC_SUBST([LC_STD_CFLAGS], [$lc_std_cflags])

dnl Flags that are only added when the compiler knows them
for f in -fstack-protector-strong -ffunction-sections -fdata-sections \
         -Wdocumentation -fzero-call-used-regs=used-gpr \
         -ftrivial-auto-var-init=zero -Wshorten-64-to-32 \
         -fcf-protection=full -fstack-clash-protection \
         -mbranch-protection=standard; do
  LC_CHECK_CFLAG([$f], [lc_cflags="$lc_cflags $f"])
done
lc_cflags="$lc_cflags --param ssp-buffer-size=4"

LC_CHECK_CFLAG([-fvisibility=hidden], [lc_cflags="$lc_cflags -fvisibility=hidden"])

dnl FORTIFY_SOURCE=3 if the C library supports it, else 2 (meson does the same)
AC_CACHE_CHECK([for _FORTIFY_SOURCE=3 support], [lc_cv_fortify3], [
  lc_save_CFLAGS=$CFLAGS
  CFLAGS="$CFLAGS -O2 -D_FORTIFY_SOURCE=3 -Werror"
  AC_COMPILE_IFELSE([AC_LANG_PROGRAM([[
#include <features.h>
#if !defined(_FORTIFY_SOURCE) || _FORTIFY_SOURCE < 3
#error "FORTIFY level too low"
#endif
]], [])], [lc_cv_fortify3=yes], [lc_cv_fortify3=no])
  CFLAGS=$lc_save_CFLAGS
])
AS_IF([test "x$lc_cv_fortify3" = xyes],
  [lc_fortify="-U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=3"],
  [lc_fortify="-U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=2 -Wno-conversion"
   LC_CHECK_CFLAG([-Wno-lto-type-mismatch],
                  [lc_fortify="$lc_fortify -Wno-lto-type-mismatch"])])

dnl Strip build paths from debug info (reproducible builds)
abs_srcdir_=`cd "$srcdir" && pwd`
abs_builddir_=`pwd`
LC_CHECK_CFLAG([-ffile-prefix-map=/dev/null=/dev/null],
  [lc_cflags="$lc_cflags -ffile-prefix-map=$abs_srcdir_/= -ffile-prefix-map=$abs_builddir_/="])

dnl LTO (meson: on unless EFI/Windows)
AC_ARG_ENABLE([lto], [AS_HELP_STRING([--disable-lto], [do not use link time optimization])],
              [], [enable_lto=yes])
lc_ldflags_common=""
AS_IF([test "x$enable_lto" = xyes], [
  LC_CHECK_CFLAG([-flto=auto], [lc_cflags="$lc_cflags -flto=auto"
                                lc_ldflags_common="$lc_ldflags_common -flto=auto"])
  LC_CHECK_CFLAG([-ffat-lto-objects], [lc_cflags="$lc_cflags -ffat-lto-objects"])
])

dnl PIE for executables
LC_CHECK_CFLAG([-fPIE], [lc_pie_cflags="-fPIE"], [lc_pie_cflags=""])
lc_pie_ldflags="-pie"

dnl Linker hardening (meson: b_asneeded, b_pie, and the project link args)
lc_ldflags="$lc_ldflags_common"
for f in -Wl,--as-needed -Wl,--no-undefined -Wl,-O1 -Wl,--gc-sections \
         -Wl,-z,relro -Wl,-z,now -Wl,-z,noexecstack; do
  LC_CHECK_LDFLAG([$f], [lc_ldflags="$lc_ldflags $f"])
done

dnl Symbol versioning for libleancrypto (see version.lds)
lc_lib_ldflags=""
LC_CHECK_LDFLAG([-Wl,--version-script,$abs_srcdir_/version.lds],
  [lc_lib_ldflags="-Wl,--version-script,\$(top_srcdir)/version.lds"])
LC_CHECK_LDFLAG([-Wl,--undefined-version],
  [lc_lib_ldflags="$lc_lib_ldflags -Wl,--undefined-version"])

dnl FIPS 140 integrity checker linker script (meson: fips_integrity_test_enabled)
lc_fips_ld="-Wl,-T,\$(top_srcdir)/internal/src/fips_integrity_check.ld"

dnl ------------------------------------------------------------------
dnl Substitutions
dnl ------------------------------------------------------------------
lc_defs="LC_DEFAULT_DEFS -D_FILE_OFFSET_BITS=64 -D_TIME_BITS=64"
lc_defs="$lc_defs -DMAJVERSION=lc_ver_major -DMINVERSION=lc_ver_minor"
lc_defs="$lc_defs -DPATCHLEVEL=lc_ver_patch"
lc_defs="$lc_defs -DVERSION=\\\"$PACKAGE_VERSION\\\""
AC_SUBST([LC_DEFS], [$lc_defs])
AC_SUBST([LC_FORTIFY], [$lc_fortify])
AC_SUBST([LC_CFLAGS_BASE], [$lc_cflags])
AC_SUBST([LC_PIE_CFLAGS], [$lc_pie_cflags])
AC_SUBST([LC_PIE_LDFLAGS], [$lc_pie_ldflags])
AC_SUBST([LC_LDFLAGS_BASE], [$lc_ldflags])
AC_SUBST([LC_LIB_LDFLAGS], [$lc_lib_ldflags])
AC_SUBST([LC_FIPS_LD], [$lc_fips_ld])

dnl Tools used by the FIPS integrity stamp
AC_CHECK_TOOL([OBJCOPY], [objcopy], [:])

AC_CONFIG_FILES([Makefile leancrypto.pc leancrypto-fips.pc])
AC_OUTPUT

AC_MSG_NOTICE([
  leancrypto $PACKAGE_VERSION configured (autotools, x86_64 default feature set)
  prefix:   $prefix
  LTO:      $enable_lto
  CC:       $CC
  CFLAGS:   $CFLAGS
])
