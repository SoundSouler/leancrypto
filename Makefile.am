# leancrypto - non-recursive automake build (x86_64 default feature set)

ACLOCAL_AMFLAGS = -I m4

include $(top_srcdir)/build-aux/lc-includes.am

# every define comes from LC_CPPFLAGS, as with meson. This drops
# automake's default -DPACKAGE_*/-DHAVE_* noise
DEFS =

# Compile flags shared by all targets. the long -D list comes from
# m4/lc_defs.m4, the hardening flags from the configure probes.
LC_CPPFLAGS = $(LC_DEFS) $(LC_FORTIFY) $(LC_INCLUDES)
LC_CFLAGS   = $(LC_CFLAGS_BASE)
AM_LDFLAGS  = $(LC_LDFLAGS_BASE)

noinst_LTLIBRARIES =
lib_LTLIBRARIES = libleancrypto.la libleancrypto-fips.la
bin_PROGRAMS =
leancryptolibexecdir = $(libexecdir)/leancrypto
leancryptolibexec_PROGRAMS =
check_PROGRAMS =
noinst_PROGRAMS = leancrypto-fips-hasher
CLEANFILES =
BUILT_SOURCES =
EXTRA_DIST =

# ---------------------------------------------------------------------------
# Shared / static library
#
# libleancrypto-raw (all common sources) plus the per-ISA helper libraries
# (AVX2, AVX-512, PCLMUL ... each needs its own -m flags) are convenience
# libraries; libtool folds them whole into both libraries below.
# ---------------------------------------------------------------------------
libleancrypto_la_SOURCES = internal/src/fips_integrity_checker_none.c
libleancrypto_la_CPPFLAGS = $(LC_CPPFLAGS)
libleancrypto_la_CFLAGS = $(LC_CFLAGS)
libleancrypto_la_LIBADD = libleancrypto_raw.la
libleancrypto_la_LDFLAGS = -version-number $(LC_VERSION_INFO) \
	$(LC_LIB_LDFLAGS) $(LC_FIPS_LD) $(LC_LDFLAGS_BASE)
EXTRA_libleancrypto_la_DEPENDENCIES = version.lds

# FIPS flavour differs only in the integrity checker implementation. It is
# built for the test suite and installed like the plain library (meson: fips_lib_install = enable_selftests).
libleancrypto_fips_la_SOURCES = internal/src/fips_integrity_checker_elf.c
libleancrypto_fips_la_CPPFLAGS = $(LC_CPPFLAGS)
libleancrypto_fips_la_CFLAGS = $(LC_CFLAGS)
libleancrypto_fips_la_LIBADD = libleancrypto_raw.la
libleancrypto_fips_la_LDFLAGS = -version-number $(LC_VERSION_INFO) \
	$(LC_LIB_LDFLAGS) $(LC_FIPS_LD) $(LC_LDFLAGS_BASE)
EXTRA_libleancrypto_fips_la_DEPENDENCIES = version.lds

include $(top_srcdir)/build-aux/lc-libs.am
include $(top_srcdir)/build-aux/lc-progs.am
include $(top_srcdir)/build-aux/lc-headers.am

# ---------------------------------------------------------------------------
# FIPS 140 integrity stamp: hash the .text/.init/.rodata sections of the FIPS
# library with a stand-alone hasher and write the digest back into it.
# ---------------------------------------------------------------------------
leancrypto_fips_hasher_SOURCES = \
	apps/src/hasher_app.c \
	apps/src/sha3-256sum.c \
	hash/src/hash.c \
	hash/src/sha256.c \
	hash/src/sha512.c \
	hash/src/sha3_c.c \
	hash/src/sha3_selftest.c \
	internal/src/binhexbin.c \
	internal/src/binhexbin_raw.c \
	internal/src/compare.c \
	internal/src/fips_mode.c \
	internal/src/fips_integrity_checker_none.c \
	internal/src/memcmp_secure_c.c \
	internal/src/memory_support.c \
	internal/src/null_buffer.c \
	internal/src/status_algorithms.c \
	internal/src/status_api.c
leancrypto_fips_hasher_CPPFLAGS = -D_FILE_OFFSET_BITS=64 -DLC_HASHER_SMALL \
	$(LC_INCLUDES)
leancrypto_fips_hasher_CFLAGS = $(LC_STD_CFLAGS) -Wall -Wextra -Wpedantic $(LC_PIE_CFLAGS)
leancrypto_fips_hasher_LDFLAGS = $(LC_PIE_LDFLAGS)

libleancrypto-fips.integrity_stamp.h: libleancrypto-fips.la leancrypto-fips-hasher$(EXEEXT)
	$(AM_V_GEN)OBJCOPY="$(OBJCOPY)" $(SHELL) \
		$(top_srcdir)/addon/fips_integrity_checker_elf_generator.sh \
		$$(ls .libs/libleancrypto-fips.so.*.*.* | head -n1) \
		./leancrypto-fips-hasher$(EXEEXT) $@
CLEANFILES += libleancrypto-fips.integrity_stamp.h extracted_sections.digest \
	.text .init .lc_fips_rodata

all-local: libleancrypto-fips.integrity_stamp.h

# ---------------------------------------------------------------------------
# Public headers
# ---------------------------------------------------------------------------
leancryptoincludedir = $(includedir)/leancrypto
include_HEADERS = leancrypto.h
nodist_include_HEADERS = leancrypto.h
BUILT_SOURCES += leancrypto.h $(lc_generated_headers)
CLEANFILES += leancrypto.h $(lc_generated_headers)

# Aggregate header: includes every public header in a fixed order
leancrypto.h: $(top_srcdir)/addon/generate_header.sh Makefile
	$(AM_V_GEN)$(SHELL) $(top_srcdir)/addon/generate_header.sh $@ leancrypto \
		$(lc_header_order)

pkgconfigdir = $(libdir)/pkgconfig
pkgconfig_DATA = leancrypto.pc leancrypto-fips.pc

# ---------------------------------------------------------------------------
# Test suite
#
#   make check              regression suite (meson: --suite regression)
#   make check-performance  benchmark suite
#   make check-all
#
# build-aux/testlist.tsv is the single list of tests (name, timeout, command);
# build-aux/lc-runtests.sh runs it (written as test-results-<suite>.tsv)
# ---------------------------------------------------------------------------
LC_TEST_JOBS ?= $$(nproc 2>/dev/null || echo 2)

check-regression check-performance: check-%: all $(check_PROGRAMS)
	@top_srcdir="$(abs_top_srcdir)" top_builddir="$(abs_top_builddir)" \
	 $(SHELL) $(top_srcdir)/build-aux/lc-runtests.sh $* $(LC_TEST_JOBS)

check-local: check-regression
check-all: check-regression check-performance
.PHONY: check-regression check-performance check-all

CLEANFILES += test-results-*.tsv
clean-local:
	-rm -rf check-logs check-tmp

EXTRA_DIST += \
	build-aux/meson2am.py build-aux/compare-builds.py build-aux/lc-runtests.sh \
	build-aux/lc-confgen.sh build-aux/testlist.tsv build-aux/lc-headers.list \
	build-aux/lc-includes.am build-aux/lc-libs.am build-aux/lc-progs.am \
	build-aux/lc-headers.am m4/lc_defs.m4 \
	version.lds leancrypto.pc.in leancrypto-fips.pc.in autogen.sh \
	README.autotools.md README.md CHANGES.md README.debugging.md \
	README.fips.md SECURITY.md TODO AGENTS.md code-review.md \
	coding-guidelines.md LICENSE LICENSE.bsd LICENSE.gplv2 dkms.conf \
	leancrypto.spec leancrypto_armv8.def leancrypto_x86_64.def \
	meson.build meson_options.txt

LC_DIST_DIRS = addon aead apps asn1 bike build-scripts cross-compile \
	curve25519 curve448 doc drng efi freestanding hash hmac hqc internal \
	kdf kmac linux_kernel ml-dsa ml-kem otp python rust rustls slh-dsa \
	sntrup sym

dist-hook:
	@dist=$$(cd "$(distdir)" && pwd) && cd "$(srcdir)" && \
	find $(LC_DIST_DIRS) -type f \
		! -name '*.o' ! -name '*.lo' ! -name '*.la' ! -name '*.a' \
		! -path '*/.libs/*' ! -path '*/.deps/*' -print | \
	while read f; do \
		$(MKDIR_P) "$$dist/$$(dirname "$$f")" && \
		cp -p "$$f" "$$dist/$$f" || exit 1; \
	done
