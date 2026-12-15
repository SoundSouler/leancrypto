#!/usr/bin/env python3
"""Compares a meson build tree with an autotools build tree of leancrypto.

    build-aux/compare-builds.py --meson BUILD_MESON --autotools BUILD_AT \\
        [--at-log make-V1.log] [--srcdir .] [--install-meson DIR \\
        --install-autotools DIR] [--run flags,abi,headers,install,tests]

Checks (each prints PASS/DIFF and details; exit status 1 if any DIFF):

  flags    per-source compiler flags, from meson's compile_commands.json and
           an autotools `make V=1` log
  abi      SONAME / NEEDED / hardening bits and the exported symbol set of the
           shared libraries, hardening bits of a sample of programs
  headers  generated *.h files and leancrypto.h are byte-identical
  install  list of installed files (and installed header contents)
  tests    per-test result of `meson test --suite regression` versus
           `make check` (test-results-regression.tsv)

"""
import argparse
import collections
import json
import os
import re
import shlex
import subprocess
import sys

KNOWN = {
    'soname': 'libtool derives SONAME from -version-number as libX.so.MAJOR '
              '(meson: libX.so.MAJOR.MINOR)',
}

failures = 0


def report(name, ok, details=()):
    global failures
    print('%-8s %s' % ('PASS' if ok else 'DIFF', name))
    if not ok:
        failures += 1
    for d in details[:40]:
        print('         ' + d)
    if len(details) > 40:
        print('         ... %d more' % (len(details) - 40))


def note(msg):
    print('known    ' + msg)


# --------------------------------------------------------------------------
# flags
# --------------------------------------------------------------------------
DROP_EXACT = {'>/dev/null', '2>&1', '-c', '-fPIC', '-fPIE', '-DPIC', '-MD', '-MP', '-fdiagnostics-color=always',
              '-Winvalid-pch', 'gcc', 'cc', '/usr/bin/cc', '/usr/bin/gcc'}
DROP_WITH_ARG = {'-o', '-MF', '-MT', '-MQ', '-MFD'}


def normalize_command(args, cwd, srcdir, builddir_roots):
    """-> (source file relative to srcdir, frozenset of flags, frozenset(-I dirs))"""
    flags, incs, src = set(), set(), None
    i = 0
    args = list(args)
    while i < len(args):
        a = args[i]
        i += 1
        if a in DROP_WITH_ARG:
            i += 1
            continue
        if a in DROP_EXACT or a.startswith('-MF') or a.startswith('-MT'):
            continue
        if a == '-I':
            a = '-I' + args[i]
            i += 1
        if a.startswith('-I'):
            d = os.path.normpath(os.path.join(cwd, a[2:]))
            incs.add(d)
            continue
        if re.search(r'\.(c|S)$', a) and not a.startswith('-'):
            src = os.path.normpath(os.path.join(cwd, a))
            continue
        if a.startswith('-ffile-prefix-map='):
            continue            # contains build specific absolute paths
        if a in ('-isystem', '-include'):
            flags.add(a + ' ' + args[i])
            i += 1
            continue
        flags.add(a)
    return src, frozenset(flags), incs


def rel_inc(d, srcdir, roots):
    for r, tag in roots:
        if d == r:
            return tag
        if d.startswith(r + '/'):
            return tag + d[len(r):]
    return d


def meson_compiles(mesondir, srcdir):
    cc = json.load(open(os.path.join(mesondir, 'compile_commands.json')))
    out = collections.defaultdict(list)
    roots = [(mesondir, '$B'), (srcdir, '$S')]
    for e in cc:
        args = shlex.split(e['command'])
        src, flags, incs = normalize_command(args, e['directory'], srcdir, roots)
        if src is None or not src.startswith(srcdir + '/'):
            continue
        incs = frozenset(rel_inc(d, srcdir, roots) for d in incs
                         if not d.endswith('.p') and d not in (mesondir, srcdir))
        out[os.path.relpath(src, srcdir)].append((flags, incs))
    return out


def autotools_compiles(logfile, atdir, srcdir):
    out = collections.defaultdict(list)
    latest = {}
    roots = [(atdir, '$B'), (srcdir, '$S')]
    cwd = atdir
    for line in open(logfile, errors='replace'):
        line = line.strip()
        if line.startswith('libtool: compile:'):
            line = line[len('libtool: compile:'):].strip()
        elif not re.match(r'^(gcc|cc) .* -c ', line):
            continue
        # automake: `test -f 'x.c' || echo '<srcdir>/'`x.c
        line = re.sub(r"`test -f '[^']*' \|\| echo '([^']*)'`", r'\1', line)
        try:
            args = shlex.split(line)
        except ValueError:
            continue
        src, flags, incs = normalize_command(args, cwd, srcdir, roots)
        if src is None or not src.startswith(srcdir + '/'):
            continue
        # A log may span several make runs: the last compile of an object wins
        objkey = (src, args[args.index('-o') + 1] if '-o' in args else None)
        # automake always adds "-I. -I<srcdir>" (DEFAULT_INCLUDES)
        incs = frozenset(rel_inc(d, srcdir, roots) for d in incs
                         if d not in (atdir, srcdir))
        latest[objkey] = (flags, incs)
    for (src, _), entry in latest.items():
        out[os.path.relpath(src, srcdir)].append(entry)
    return out


def check_flags(args):
    srcdir = os.path.abspath(args.srcdir)
    m = meson_compiles(os.path.abspath(args.meson), srcdir)
    a = autotools_compiles(args.at_log, os.path.abspath(args.autotools), srcdir)
    # meson also compiles the same file in several targets; compare as multisets
    details = []
    only_m = sorted(set(m) - set(a))
    only_a = sorted(set(a) - set(m))
    if only_m:
        details.append('compiled only by meson: %d files, e.g. %s' % (len(only_m), only_m[:3]))
    if only_a:
        details.append('compiled only by autotools: %d files, e.g. %s' % (len(only_a), only_a[:3]))
    nflag = ninc = 0
    shown = 0
    for f in sorted(set(m) & set(a)):
        mf = collections.Counter(x[0] for x in m[f])
        af = collections.Counter(x[0] for x in a[f])
        # test programs: meson counts one compile per target as well
        if set(mf) != set(af):
            nflag += 1
            if shown < 12:
                shown += 1
                for fl in set(mf) - set(af):
                    other = [x for x in af if x not in mf]
                    if other:
                        o = other[0]
                        details.append('%s: -%s +%s' % (
                            f, sorted(fl - o), sorted(o - fl)))
                        break
                else:
                    details.append('%s: flag sets differ' % f)
        mi = collections.Counter(x[1] for x in m[f])
        ai = collections.Counter(x[1] for x in a[f])
        if set(mi) != set(ai):
            ninc += 1
            if shown < 12:
                shown += 1
                details.append('%s: include dirs differ: -%s +%s' % (
                    f, sorted(set().union(*mi) - set().union(*ai))[:3],
                    sorted(set().union(*ai) - set().union(*mi))[:3]))
    print('         compared %d source files (meson %d, autotools %d)' % (
        len(set(m) & set(a)), len(m), len(a)))
    if nflag or ninc:
        details.insert(0, '%d files differ in flags, %d in include dirs' % (nflag, ninc))
    report('compile flags', not (only_m or only_a or nflag or ninc), details)


# --------------------------------------------------------------------------
# abi
# --------------------------------------------------------------------------
def sh(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True).stdout


def elf_props(path):
    dyn = sh('readelf', '-d', path)
    hdr = sh('readelf', '-lW', path)
    props = {
        'soname': (re.findall(r'SONAME.*\[(.*)\]', dyn) or [None])[0],
        'needed': sorted(re.findall(r'NEEDED.*\[(.*)\]', dyn)),
        'bind_now': 'BIND_NOW' in dyn or 'NOW' in dyn,
        'relro': 'GNU_RELRO' in hdr,
        'noexec_stack': bool(re.search(r'GNU_STACK.*RW ', hdr)),
        'type': (re.findall(r'Type:\s+(\w+)', sh('readelf', '-h', path)) or [None])[0],
    }
    return props


def exported(path):
    out = sh('nm', '-D', '--defined-only', path)
    return {l.split()[-1].split('@')[0] for l in out.splitlines() if l.strip()}


def find_lib(d, name):
    best = None
    for root, _, files in os.walk(d):
        for f in files:
            if re.match(r'^%s\.so\.\d+\.\d+\.\d+$' % re.escape(name), f) and \
               '/.libs' in root + '/' or root == d and re.match(r'^%s\.so\.\d+\.\d+\.\d+$' % re.escape(name), f):
                best = os.path.join(root, f)
    return best


def check_abi(args):
    for lib in ('libleancrypto', 'libleancrypto-fips'):
        m = find_lib(args.meson, lib)
        a = find_lib(args.autotools, lib)
        if not m or not a:
            report('abi %s' % lib, False, ['library missing: meson=%s autotools=%s' % (m, a)])
            continue
        sm, sa = exported(m), exported(a)
        details = []
        if sm != sa:
            details.append('symbols only in meson: %s' % sorted(sm - sa)[:15])
            details.append('symbols only in autotools: %s' % sorted(sa - sm)[:15])
        pm, pa = elf_props(m), elf_props(a)
        for k in pm:
            if pm[k] != pa[k]:
                if k == 'soname':
                    note('%s soname: meson %s, autotools %s (%s)' % (
                        lib, pm[k], pa[k], KNOWN['soname']))
                    continue
                details.append('%s: meson=%s autotools=%s' % (k, pm[k], pa[k]))
        report('abi %s (%d exported symbols)' % (lib, len(sm)), not details, details)

    # Hardening bits of the programs (sample: every app)
    details = []
    n = 0
    for rel in ('apps/src/lc_x509_generator', 'apps/src/sha256sum',
                'apps/src/sha3-256sum', 'ml-kem/tests/kyber_512_modulus_tester'):
        m = os.path.join(args.meson, rel)
        a = os.path.join(args.autotools, rel)
        a_real = os.path.join(os.path.dirname(a), '.libs', os.path.basename(a))
        if os.path.exists(a_real):
            a = a_real
        if not os.path.exists(m) or not os.path.exists(a):
            details.append('%s missing (meson=%s autotools=%s)' % (
                rel, os.path.exists(m), os.path.exists(a)))
            continue
        n += 1
        pm, pa = elf_props(m), elf_props(a)
        for k in ('bind_now', 'relro', 'noexec_stack', 'type'):
            if pm[k] != pa[k]:
                details.append('%s %s: meson=%s autotools=%s' % (rel, k, pm[k], pa[k]))
    report('hardening of %d sample programs' % n, not details, details)


# --------------------------------------------------------------------------
# headers
# --------------------------------------------------------------------------
def check_headers(args):
    am = open(os.path.join(args.srcdir, 'build-aux', 'lc-headers.am')).read()
    files = re.findall(r'^(\S+\.h): ', am, re.M) + ['leancrypto.h']
    details = []
    for f in files:
        pm = os.path.join(args.meson, f)
        pa = os.path.join(args.autotools, f)
        if not os.path.exists(pa):
            details.append('%s: not generated by autotools' % f)
        elif open(pm, 'rb').read() != open(pa, 'rb').read():
            details.append('%s: content differs' % f)
    report('generated headers (%d files)' % len(files), not details, details)


# --------------------------------------------------------------------------
# install
# --------------------------------------------------------------------------
def tree(d, prefix):
    base = os.path.join(d, prefix.lstrip('/')) if prefix else d
    out = {}
    for root, _, files in os.walk(base):
        for f in files:
            p = os.path.join(root, f)
            r = os.path.relpath(p, base)
            r = re.sub(r'^lib/x86_64-linux-gnu/', 'lib/', r)
            out[r] = p
    return out


def check_install(args):
    if not (args.install_meson and args.install_autotools):
        print('skipped  install (pass --install-meson/--install-autotools)')
        return
    m = tree(args.install_meson, '')
    a = tree(args.install_autotools, '')
    # libtool also installs .la files and libX.so.1 symlink naming differs
    a = {k: v for k, v in a.items() if not k.endswith('.la')}
    # the SONAME symlink name follows the (known) soname difference
    sm = {re.sub(r'\.so\.\d+\.\d+$', '.so.<SONAME>', k) for k in m
          if re.search(r'\.so\.\d+\.\d+$', k) and not re.search(r'\.so\.\d+\.\d+\.\d+$', k)} | \
         {k for k in m if not (re.search(r'\.so\.\d+\.\d+$', k))}
    sa_soname = {k for k in a if re.search(r'\.so\.\d+$', k)}
    sa = {re.sub(r'\.so\.\d+$', '.so.<SONAME>', k) if k in sa_soname else k for k in a}
    if sm != set(m) or sa != set(a):
        note('SONAME symlinks differ in name only (see abi)')
    m = {re.sub(r'\.so\.\d+\.\d+$', '.so.<SONAME>', k)
         if re.search(r'\.so\.\d+\.\d+$', k) and not re.search(r'\.so\.\d+\.\d+\.\d+$', k) else k: v
         for k, v in m.items()}
    a = {re.sub(r'\.so\.\d+$', '.so.<SONAME>', k) if k in sa_soname else k: v
         for k, v in a.items()}
    sm, sa = set(m), set(a)
    details = []
    for k in sorted(sm - sa):
        details.append('only in meson:     %s' % k)
    for k in sorted(sa - sm):
        details.append('only in autotools: %s' % k)
    for k in sorted(sm & sa):
        if k.endswith('.h') and open(m[k], 'rb').read() != open(a[k], 'rb').read():
            details.append('header content differs: %s' % k)
    report('installed files (%d meson, %d autotools)' % (len(m), len(a)), not details, details)


# --------------------------------------------------------------------------
# tests
# --------------------------------------------------------------------------
def check_tests(args):
    mlog = os.path.join(args.meson, 'meson-logs', 'testlog.json')
    alog = os.path.join(args.autotools, 'test-results-regression.tsv')
    if not (os.path.exists(mlog) and os.path.exists(alog)):
        print('skipped  tests (missing %s or %s)' % (mlog, alog))
        return
    mm = collections.defaultdict(collections.Counter)
    mapping = {'OK': 'OK', 'EXPECTEDFAIL': 'XFAIL', 'SKIP': 'SKIP',
               'FAIL': 'FAIL', 'TIMEOUT': 'TIMEOUT', 'UNEXPECTEDPASS': 'XPASS'}
    for line in open(mlog):
        if line.strip():
            r = json.loads(line)
            name = r['name'].split(':', 1)[-1]
            mm[name][mapping.get(r['result'], r['result'])] += 1
    am = collections.defaultdict(collections.Counter)
    for line in open(alog):
        st, _, name, _ = line.rstrip('\n').split('\t')
        am[name][st] += 1
    details = []
    for n in sorted(set(mm) | set(am)):
        if mm[n] != am[n]:
            details.append('%s: meson=%s autotools=%s' % (n, dict(mm[n]), dict(am[n])))
    tm = collections.Counter(s for c in mm.values() for s in c.elements())
    ta = collections.Counter(s for c in am.values() for s in c.elements())
    print('         meson:     %s' % dict(tm))
    print('         autotools: %s' % dict(ta))
    report('test results (%d tests)' % sum(tm.values()), not details, details)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--meson', required=True)
    ap.add_argument('--autotools', required=True)
    ap.add_argument('--at-log')
    ap.add_argument('--srcdir', default='.')
    ap.add_argument('--install-meson')
    ap.add_argument('--install-autotools')
    ap.add_argument('--run', default='flags,abi,headers,install,tests')
    args = ap.parse_args()
    args.meson = os.path.abspath(args.meson)
    args.autotools = os.path.abspath(args.autotools)
    args.srcdir = os.path.abspath(args.srcdir)
    run = args.run.split(',')
    if 'flags' in run:
        if args.at_log:
            check_flags(args)
        else:
            print('skipped  flags (pass --at-log with a `make V=1` log)')
    if 'abi' in run:
        check_abi(args)
    if 'headers' in run:
        check_headers(args)
    if 'install' in run:
        check_install(args)
    if 'tests' in run:
        check_tests(args)
    print('\n%s' % ('ALL CHECKS PASSED' if not failures else
                    '%d check(s) differ' % failures))
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
