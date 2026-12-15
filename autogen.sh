#!/bin/sh
# generate configure and Makefile.in
set -e
cd "$(dirname "$0")"
exec autoreconf --install --verbose "$@"
