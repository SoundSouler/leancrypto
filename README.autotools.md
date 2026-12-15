# Building leancrypto with GNU autotools

This branch adds an autotools build next to the meson one. It targets the default feature set on x86_64 Linux and runs the same test suite.

## Build

```sh
./autogen.sh                      # autoreconf --install (needs autoconf, automake, libtool)
mkdir build && cd build
../configure --prefix=/usr/local  # out-of-tree builds work; so do in-tree ones
make -j"$(nproc)"
make check                        # regression suite (448 tests)
make check-performance            # benchmark suite (163 tests)
make install
```


## What is ported, and what is not

Ported: the shared and static `libleancrypto`, the FIPS flavour with its
integrity stamp, all AVX2/AVX-512/PCLMUL helper objects, the generated
headers and `leancrypto.h`, pkg-config files, the installed programs, all
test programs, and the regression and performance suites.

Not ported (use meson for these):

* the ~99 something meson feature options (`-Dkyber_512=disabled` and so on).
* targets other than x86_64 Linux.



NB: `meson2am.py` is kept only so the result can be audited against a fresh
meson tree.
