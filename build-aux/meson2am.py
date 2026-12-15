#!/usr/bin/env python3
"""One-time migration helper: meson introspection data -> automake fragments.

This is NOT part of the build. It was used once to port the (very large) meson
target list (65 helper libraries, ~330 programs, ~600 tests) into automake
syntax without transcription errors.  The generated files
(build-aux/lc-libs.am, lc-progs.am, lc-headers.am, testlist.tsv) are now
ordinary, hand-maintainable source files.  Re-run only to diff against a fresh
meson tree:

    meson setup /tmp/b && ninja -C /tmp/b
    build-aux/meson2am.py /tmp/b .

Usage: meson2am.py <meson-build-dir> <source-dir>
"""
import collections
import json
import os
import re
import shlex
import subprocess
import sys

BUILD = os.path.abspath(sys.argv[1])
SRC = os.path.abspath(sys.argv[2])
OUT = os.path.join(SRC, 'build-aux')


def introspect(what):
    return json.loads(subprocess.check_output(
        ['meson', 'introspect', '--' + what, BUILD]))


targets = introspect('targets')
tests = introspect('tests')
installed = introspect('installed')


def rel(p):
    """Absolute meson path -> (relative path, is_generated)"""
    if p.startswith(SRC + '/'):
        return p[len(SRC) + 1:], False
    if p.startswith(BUILD + '/'):
        return p[len(BUILD) + 1:], True
    return p, False


def canon(name):
    return re.sub(r'[^A-Za-z0-9@_]', '_', name)


# ---------------------------------------------------------------------------
# Flag classification
# ---------------------------------------------------------------------------
IGNORE = {'-fdiagnostics-color=always', '-Winvalid-pch', '-fPIC', '-fPIE'}


def csrc(t):
    return [s for s in t['target_sources'] if s.get('language') == 'c']


def lsrc(t):
    return [s for s in t['target_sources'] if s.get('language') is None]


def flags_of(t):
    out = []
    for s in csrc(t):
        out += s['parameters']
    return out


c_targets = [t for t in targets if csrc(t)]
flag_count = collections.Counter()
for t in c_targets:
    for p in set(x for x in flags_of(t) if not x.startswith('-I')):
        flag_count[p] += 1
COMMON = {p for p, n in flag_count.items() if n >= 0.95 * len(c_targets)}

raw = next(t for t in targets if t['name'] == 'leancrypto-raw')
GLOBAL_INC = []
for p in csrc(raw)[0]['parameters']:
    if p.startswith('-I') and not p.endswith('.p'):
        GLOBAL_INC.append(p[2:])
# Only keep the directories every target sees; the rest is per-target.
_all = [set(p[2:] for p in csrc(t)[0]['parameters']
            if p.startswith('-I') and not p.endswith('.p'))
        for t in c_targets]
_all = [x for x in _all if len(x) >= 30]   # skip the few minimal targets
GLOBAL_INC_SET = set.intersection(*_all)
GLOBAL_INC = [d for d in GLOBAL_INC if d in GLOBAL_INC_SET]


def split_flags(t):
    """-> (extra cppflags, extra cflags, extra include dirs)"""
    cpp, cf, inc = [], [], []
    seen = set()
    for p in csrc(t)[0]['parameters']:
        if p in IGNORE or p in COMMON:
            continue
        if p.startswith('-I'):
            d = p[2:]
            if d.endswith('.p'):
                continue
            inc.append(d)
        elif p in seen:
            continue
        elif p.startswith(('-D', '-U')):
            cpp.append(p)
        else:
            cf.append(p)
        seen.add(p)
    return cpp, cf, inc


def cppflags_head(inc):
    """Start of a target's CPPFLAGS: shared flags plus its own extra dirs.

    The few targets that see fewer directories than the shared set (the
    curve25519 AVX objects, asn1_compiler) get exactly what meson gave them.
    """
    if not GLOBAL_INC_SET <= set(inc):
        return '$(LC_DEFS) $(LC_FORTIFY)' + ''.join(
            ' ' + x for x in inc_flags(inc))
    extra = [d for d in inc if d not in GLOBAL_INC_SET]
    return '$(LC_CPPFLAGS)' + ''.join(' ' + x for x in inc_flags(extra))


def inc_flags(dirs):
    """Meson passes build dir and source dir pairs; keep build dir first."""
    out = []
    for d in dirs:
        if d == BUILD:
            out.append('-I$(top_builddir)')
            continue
        if d == SRC:
            out.append('-I$(top_srcdir)')
            continue
        r, gen = rel(d)
        if r == d and not d.startswith('/'):
            out.append('-I' + d)
        elif gen:
            out.append('-I$(top_builddir)/' + r if r else '-I$(top_builddir)')
        else:
            out.append('-I$(top_srcdir)/' + r if r else '-I$(top_srcdir)')
    return out


def srcs(t):
    files = []
    for s in csrc(t):
        for f in s['sources']:
            r, gen = rel(f)
            files.append(r)
    # preserve order, drop duplicates
    return list(dict.fromkeys(files))


# ---------------------------------------------------------------------------
# Library / program emission
# ---------------------------------------------------------------------------
HELPER_RE = re.compile(r'^leancrypto_.*_lib$')
helpers = [t for t in targets if t['type'] == 'static library'
           and HELPER_RE.match(t['name']) and csrc(t)]
execs = [t for t in targets if t['type'] == 'executable']

header = ('# GENERATED ONCE by build-aux/meson2am.py from the meson build; '
          'from now on this\n# file is maintained by hand.\n\n')

with open(os.path.join(OUT, 'lc-libs.am'), 'w') as f:
    f.write(header)
    f.write('noinst_LTLIBRARIES += libleancrypto_raw.la\n')
    names = []
    for t in helpers:
        n = 'lib' + t['name'] + '.la'
        names.append((t, n))
        v = canon('lib' + t['name'] + '_la')
        cpp, cf, inc = split_flags(t)
        f.write('\nnoinst_LTLIBRARIES += %s\n' % n)
        f.write('%s_SOURCES = %s\n' % (v, ' \\\n\t'.join(srcs(t))))
        f.write('%s_CPPFLAGS = %s%s\n' % (
            v, cppflags_head(inc), ''.join(' ' + x for x in cpp)))
        f.write('%s_CFLAGS = $(LC_CFLAGS)%s\n' % (
            v, ''.join(' ' + x for x in cf)))
        if any(x.endswith('.S') for x in srcs(t)):
            f.write('%s_CCASFLAGS = $(LC_CFLAGS)%s\n' % (
                v, ''.join(' ' + x for x in cf)))
    f.write('\nlibleancrypto_raw_la_LIBADD =')
    for t, n in names:
        f.write(' \\\n\t%s' % n)
    f.write('\n')
    rcpp, rcf, rinc = split_flags(raw)
    f.write('libleancrypto_raw_la_CPPFLAGS = $(LC_CPPFLAGS)\n')
    f.write('libleancrypto_raw_la_CFLAGS = $(LC_CFLAGS)\n')
    f.write('# assembler files need the same flags (e.g. -Wa,--noexecstack)\n')
    f.write('libleancrypto_raw_la_CCASFLAGS = $(LC_CFLAGS)\n')
    f.write('libleancrypto_raw_la_SOURCES = %s\n' % ' \\\n\t'.join(srcs(raw)))

# Include directory list used by every target
with open(os.path.join(OUT, 'lc-includes.am'), 'w') as f:
    f.write(header)
    f.write('LC_INCLUDES =')
    for d in inc_flags(GLOBAL_INC):
        f.write(' \\\n\t' + d)
    f.write('\n')

# Programs ------------------------------------------------------------------
APP_DIR = os.path.join(SRC, 'apps/src') + '/'
prog_rows = []
unusual = []
with open(os.path.join(OUT, 'lc-progs.am'), 'w') as f:
    f.write(header)
    bin_progs, libexec_progs, check_progs = [], [], []
    body = []
    for t in sorted(execs, key=lambda x: x['filename'][0]):
        path, _ = rel(t['filename'][0])
        if not csrc(t):
            continue
        missing = [c for c in COMMON if c not in flags_of(t)]
        if len(missing) > 5:
            unusual.append((t['name'], len(missing)))
            continue
        v = canon(path)
        cpp, cf, inc = split_flags(t)
        link = []
        for s in lsrc(t):
            link += s['parameters']
        if any(p.endswith('libleancrypto-fips.so.1.9.2') for p in link):
            lib, static = 'libleancrypto-fips.la', False
        elif any(p.endswith('libleancrypto.a') for p in link):
            lib, static = 'libleancrypto.la', True
        else:
            lib, static = 'libleancrypto.la', False
        if t['installed']:
            dest = installed[t['filename'][0]]
            (libexec_progs if '/libexec/' in dest else bin_progs).append(path)
        else:
            check_progs.append(path)
        lines = []
        lines.append('%s_SOURCES = %s' % (v, ' \\\n\t'.join(srcs(t))))
        lines.append('%s_CPPFLAGS = %s%s' % (
            v, cppflags_head(inc), ''.join(' ' + x for x in cpp)))
        lines.append('%s_CFLAGS = $(LC_CFLAGS) $(LC_PIE_CFLAGS)%s' % (
            v, ''.join(' ' + x for x in cf)))
        lines.append('%s_LDFLAGS = $(LC_PIE_LDFLAGS)%s%s' % (
            v, '' if t['installed'] else ' -no-install',
            ' -static $(LC_FIPS_LD)' if static else ''))
        lines.append('%s_LDADD = %s' % (v, lib))
        body.append('\n'.join(lines))
    f.write('bin_PROGRAMS += %s\n' % ' \\\n\t'.join(bin_progs))
    f.write('leancryptolibexec_PROGRAMS += %s\n' % ' \\\n\t'.join(libexec_progs))
    f.write('check_PROGRAMS += %s\n\n' % ' \\\n\t'.join(check_progs))
    f.write('\n\n'.join(body) + '\n')
if unusual:
    sys.stderr.write('NOTE: targets needing manual handling: %s\n' % unusual)

# Tests ---------------------------------------------------------------------
def subst(a):
    a = a.replace(BUILD, '@B@').replace(SRC, '@S@')
    return a


# Tests declared should_fail: true in meson are not visible via introspection;
# take them from a previous `meson test` run if its log is available.
xfail = set()
log = os.path.join(BUILD, 'meson-logs', 'testlog.json')
if os.path.exists(log):
    for line in open(log):
        if line.strip():
            r = json.loads(line)
            if r['result'] == 'EXPECTEDFAIL':
                # several tests share a name; the command tells them apart
                xfail.add((r['name'].split(':', 1)[-1], tuple(r['command'])))

with open(os.path.join(OUT, 'testlist.tsv'), 'w') as f:
    f.write('# index\tsuite\ttimeout\txfail\tname\t'
            'command (@B@=builddir @S@=srcdir)\n')
    for i, t in enumerate(tests):
        suite = t['suite'][0].split(':')[-1]
        cmd = shlex.join([subst(a) for a in t['cmd']])
        f.write('%d\t%s\t%d\t%d\t%s\t%s\n' % (
            i, suite, t['timeout'], int((t['name'], tuple(t['cmd'])) in xfail), t['name'], cmd))

# Installed headers -----------------------------------------------------------
hdrs = [(k, v) for k, v in installed.items() if '/include/leancrypto/' in v]
with open(os.path.join(OUT, 'lc-headers.list'), 'w') as f:
    for k, v in hdrs:
        r, gen = rel(k)
        f.write('%s%s\n' % ('B:' if gen else 'S:', r))

print('helpers=%d programs=%d tests=%d headers=%d' % (
    len(helpers), len(execs), len(tests), len(hdrs)))

# ---------------------------------------------------------------------------
# Header generation rules (configure_file in */api/meson.build)
# ---------------------------------------------------------------------------
CF_RE = re.compile(
    r"configure_file\(\s*input:\s*'([^']+)',\s*output:\s*'([^']+)',"
    r"\s*configuration:\s*(\w+)\s*\)", re.S)
rules = []   # (dir, template, output, defines, kv)
for root, _, files in os.walk(SRC):
    if 'linux_kernel' in root or not root.endswith('/api'):
        if not root.endswith('/api'):
            continue
    if 'meson.build' not in files or 'linux_kernel' in root:
        continue
    text = open(os.path.join(root, 'meson.build')).read()
    d = os.path.relpath(root, SRC)
    for m in CF_RE.finditer(text):
        tmpl, out, var = m.groups()
        built = os.path.join(BUILD, d, out)
        if not os.path.exists(built):
            continue  # not generated in the default configuration
        kv = []
        for k, s, n in re.findall(
                var + r"\.set\('(\w+)',\s*(?:'([^']*)'|(\d+))\s*\)", text):
            kv.append('%s=%s' % (k, s or n))
        tpl_text = open(os.path.join(root, tmpl)).read()
        out_text = open(built).read()
        defs = [n for n in re.findall(r'^#mesondefine (\w+)', tpl_text, re.M)
                if re.search(r'^#define %s\b' % n, out_text, re.M)]
        # if/elif branches in meson.build can set a key several times; keep
        # the value that reproduces meson's output.
        byk = collections.OrderedDict()
        for kvp in kv:
            byk.setdefault(kvp.split('=', 1)[0], []).append(kvp)
        chosen = []
        for k, cands in byk.items():
            for c in cands:
                if len(cands) == 1 or (c.split('=', 1)[1] and
                        ('%s' % c.split('=', 1)[1]) in out_text):
                    chosen.append(c)
                    break
            else:
                chosen.append(cands[-1])
        kv = chosen
        rules.append((d, tmpl, out, defs, kv))

with open(os.path.join(OUT, 'lc-headers.am'), 'w') as f:
    f.write(header)
    f.write('# Headers generated from *.h.in templates by lc-confgen.sh\n')
    gen = []
    for d, tmpl, out, defs, kv in rules:
        tgt = '%s/%s' % (d, out)
        gen.append(tgt)
        f.write('\n%s: $(top_srcdir)/%s/%s $(top_srcdir)/build-aux/lc-confgen.sh\n'
                % (tgt, d, tmpl))
        f.write('\t@$(MKDIR_P) %s\n' % d)
        f.write('\t$(AM_V_GEN)$(SHELL) $(top_srcdir)/build-aux/lc-confgen.sh '
                '$< $@%s\n' % ''.join(
                    ' ' + x for x in ['-D' + n for n in defs] + kv))
    f.write('\nlc_generated_headers =')
    for g in gen:
        f.write(' \\\n\t' + g)
    f.write('\n\n')
    dist, nodist = [], []
    for k, v in hdrs:
        r, isgen = rel(k)
        if r == 'leancrypto.h':
            continue
        (nodist if isgen else dist).append(r)
    f.write('dist_leancryptoinclude_HEADERS =')
    for r in dist:
        f.write(' \\\n\t' + r)
    f.write('\n\nnodist_leancryptoinclude_HEADERS =')
    for r in nodist:
        f.write(' \\\n\t' + r)
    f.write('\n\n# Order matters: it defines the include order in leancrypto.h\n')
    f.write('lc_header_order =')
    for k, v in hdrs:
        r, isgen = rel(k)
        if r != 'leancrypto.h':
            f.write(' \\\n\t' + r)
    f.write('\n')

# Default -D set for configure.ac
defs = sorted(p for p in COMMON if p.startswith('-D') and
              not p.startswith(('-D_', '-DVERSION', '-DMAJVERSION',
                                '-DMINVERSION', '-DPATCHLEVEL')))
with open(os.path.join(SRC, 'm4', 'lc_defs.m4'), 'w') as f:
    f.write('dnl GENERATED ONCE by build-aux/meson2am.py: -D flags that meson '
            'applies\ndnl globally in its default configuration.\n')
    f.write('m4_define([LC_DEFAULT_DEFS], [%s])\n' % ' '.join(defs))
print('generated header rules=%d' % len(rules))
