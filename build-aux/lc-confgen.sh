#!/bin/sh
# helper that substitutes a *.h.in template the way meson's configure_file() does:
#   @key@               -> value
#   #mesondefine NAME   -> "#define NAME" if -DNAME is given, else
#                          "#undef NAME"
#
# Usage: lc-confgen.sh TEMPLATE OUTPUT [-DNAME]... [key=value]...
set -e
in=$1
out=$2
shift 2

awk_prog='
BEGIN {
	n = split(ENVIRON["LC_CONFGEN_DEFS"], d, " ")
	for (i = 1; i <= n; i++) defs[d[i]] = 1
	n = split(ENVIRON["LC_CONFGEN_KV"], kv, " ")
	for (i = 1; i <= n; i++) {
		p = index(kv[i], "=")
		keys[substr(kv[i], 1, p - 1)] = substr(kv[i], p + 1)
	}
}
/^#mesondefine / {
	if ($2 in defs) print "#define " $2
	else print "#undef " $2
	next
}
{
	line = $0
	for (k in keys) {
		pat = "@" k "@"
		while ((i = index(line, pat)) > 0)
			line = substr(line, 1, i - 1) keys[k] substr(line, i + length(pat))
	}
	print line
}'

LC_CONFGEN_DEFS=
LC_CONFGEN_KV=
for a in "$@"; do
	case "$a" in
	-D*) LC_CONFGEN_DEFS="$LC_CONFGEN_DEFS ${a#-D}" ;;
	*=*) LC_CONFGEN_KV="$LC_CONFGEN_KV $a" ;;
	esac
done
export LC_CONFGEN_DEFS LC_CONFGEN_KV

tmp="$out.tmp$$"
awk "$awk_prog" "$in" > "$tmp"
mv "$tmp" "$out"
