#!/bin/sh
# Run the leancrypto test list (build-aux/testlist.tsv).
#
# Usage: lc-runtests.sh SUITE [JOBS]
# Environment: top_srcdir, top_builddir (absolute paths)
#
# Exit codes of a test: 0 = pass, 77 = skip, anything else = fail.  A test
# Results:
# - Succ: $top_builddir/test-results-SUITE.tsv
# - Fail: $top_builddir/check-logs/INDEX.log

if [ "$1" = "-w" ]; then
	# worker: run one test
	idx=$2
	list=$top_srcdir/build-aux/testlist.tsv
	line=$(awk -F'\t' -v i="$idx" '$1 == i' "$list")
	tab=$(printf '\t')
	IFS=$tab read -r _ suite tmo xf name cmd <<EOF
$line
EOF
	cmd=$(printf '%s' "$cmd" | sed "s|@B@|$top_builddir|g; s|@S@|$top_srcdir|g")
	tmp=$top_builddir/check-tmp/$idx
	mkdir -p "$tmp" "$top_builddir/check-logs"
	start=$(date +%s)
	( cd "$tmp" && eval "set -- $cmd" && exec timeout "$tmo" "$@" ) \
		>"$top_builddir/check-logs/$idx.log" 2>&1 </dev/null
	rc=$?
	secs=$(( $(date +%s) - start ))
	if [ $rc -eq 77 ]; then st=SKIP
	elif [ $rc -eq 124 ]; then st=TIMEOUT
	elif [ "$xf" = 1 ]; then
		if [ $rc -ne 0 ]; then st=XFAIL; else st=XPASS; fi
	elif [ $rc -eq 0 ]; then st=OK
	else st=FAIL
	fi
	case $st in OK|XFAIL|SKIP) rm -f "$top_builddir/check-logs/$idx.log" ;; esac
	rm -rf "$tmp"
	printf '%s\t%s\t%s\t%s\n' "$st" "$idx" "$name" "$secs"
	exit 0
fi

suite=${1:?usage: lc-runtests.sh SUITE [JOBS]}
jobs=${2:-2}
: "${top_srcdir:?}" "${top_builddir:?}"
export top_srcdir top_builddir

out=$top_builddir/test-results-$suite.tsv
rm -rf "$top_builddir/check-logs" "$top_builddir/check-tmp"
awk -F'\t' -v s="$suite" '$2 == s { print $1 }' \
	"$top_srcdir/build-aux/testlist.tsv" |
	xargs -P "$jobs" -n 1 sh "$0" -w | sort -n -k2 > "$out"

total=$(wc -l < "$out")
for st in OK XFAIL SKIP FAIL TIMEOUT XPASS; do
	n=$(awk -F'\t' -v s=$st '$1 == s' "$out" | wc -l)
	printf '%-8s %d\n' "$st:" "$n"
done
printf 'Total:   %d  (results: %s)\n' "$total" "$out"
bad=$(awk -F'\t' '$1 == "FAIL" || $1 == "TIMEOUT" || $1 == "XPASS"' "$out")
if [ -n "$bad" ]; then
	echo "Failing tests (logs in $top_builddir/check-logs/):"
	printf '%s\n' "$bad" | cut -f1-3
	exit 1
fi
exit 0
