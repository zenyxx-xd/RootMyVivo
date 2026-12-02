#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
verify_w1c.py — check whether W1c actually took effect on a device

Analyses evidence exported from a device. This script runs on a PC: Android
ships no python3, so the "online" mode below only helps if you happen to have
one installed (e.g. Termux).

Two modes:
  A. Offline (the normal path)
     Export the evidence on the device with a root shell, copy the directory
     anywhere with python3, then run this script. See "Exporting evidence".
  B. Online mode (only if python3 exists on the device)
     Just run it; the script gathers evidence itself via `su -c`.

Exporting evidence (run in a root shell on the device):

    OUT=/sdcard/Download/_w1c            # any writable directory
    mkdir -p "$OUT"
    P=$(pm path com.rootmyvivo | head -1 | cut -d: -f2)
    unzip -p "$P" lib/arm64-v8a/libbootstrap.so > "$OUT/libbootstrap.so"
    unzip -p "$P" lib/arm64-v8a/libdfroot.so    > "$OUT/libdfroot.so"
    cp /data/adb/ksu/log/dmesg.log "$OUT/dmesg.log"
    strings /sys/fs/pstore/console-ramoops-0 > "$OUT/pstore.txt"
    cat /proc/cmdline > "$OUT/cmdline.txt"
    cat /proc/sys/kernel/random/boot_id > "$OUT/bootid.txt"
    cut -d" " -f1 /proc/uptime > "$OUT/uptime.txt"

Usage:
    python3 verify_w1c.py --dir <dir>             # offline mode
    python3 verify_w1c.py                         # online (needs device python3)
    python3 verify_w1c.py --apk-only --dir <dir>  # binaries only
    python3 verify_w1c.py --quiet --dir <dir>     # PASS/FAIL only

What is checked:
    1. that libbootstrap.so / libdfroot.so are present
    2. leftover dangerous strings in bootstrap (pkill / force-stop / ksud install / sync_ksud)
    3. W1c markers in dfroot (--vr-auto / __tracepoint_sys_exit / disarmed)
    4. bootreason is not Watchdog
    5. the three W1c states in dmesg.log: disarmed / already NULL / real abort
    6. crash markers in pstore + the invariant module offset + do_exit offsets
"""

import argparse
import os
import re
import subprocess
import sys

# This change only touches dfroot (W1c), not bootstrap; the bootstrap checks
# belong to a separate manager-cleanup change, so they are off by default.
# Enable them with --check-bootstrap.
BS_FORBIDDEN = ['pkill', 'force-stop', 'ksud install', 'sync_ksud']

# W1c markers that must be present in dfroot
DF_REQUIRED = ['--vr-auto', '__tracepoint_sys_exit',
               '/sys/kernel/btf/vmlinux', 'disarmed']

# crash markers in pstore (should be 0)
CRASH_MARKERS = ['scheduling while atomic', 'self-detected stall',
                 'wdtk-0 on CPU', 'avtab_search', 'Kernel panic']


def sh(cmd, root=True):
    """Run a shell command, via su -c by default. Returns (stdout, rc)."""
    if root:
        cmd = ['su', '-c', cmd]
    p = subprocess.run(cmd, capture_output=True)
    return p.stdout.decode('utf-8', 'replace'), p.returncode


def check(cond, label, detail=''):
    """Print one check result."""
    print('  [%s] %s%s' % ('PASS' if cond else 'FAIL', label,
                           ('  ' + detail) if detail else ''))
    return cond


def count_in(path, pattern, extended=False):
    """Count matching lines in a file. Returns -1 if the file is missing."""
    if not os.path.exists(path):
        return -1
    flag = '-E' if extended else '-F'
    p = subprocess.run(['grep', '-c', flag, '--', pattern, path],
                       capture_output=True)
    try:
        return int(p.stdout.decode().strip() or 0)
    except ValueError:
        return 0


class Evidence(object):
    """Evidence source: an offline directory, or live collection via su."""

    def __init__(self, directory=None):
        self.dir = directory

    def read(self, name):
        """Read text evidence (cmdline/bootid/uptime/dmesg/pstore)."""
        if self.dir:
            p = os.path.join(self.dir, name)
            return open(p, encoding='utf-8', errors='replace').read() \
                if os.path.exists(p) else ''
        # online mode: run the corresponding command
        cmds = {
            'cmdline.txt': 'cat /proc/cmdline',
            'bootid.txt': 'cat /proc/sys/kernel/random/boot_id',
            'uptime.txt': 'cut -d" " -f1 /proc/uptime',
            'dmesg.log': 'cat /data/adb/ksu/log/dmesg.log',
            'pstore.txt': 'strings /sys/fs/pstore/console-ramoops-0 2>/dev/null',
        }
        out, _ = sh(cmds.get(name, 'true'))
        return out

    def blob(self, name):
        """Return a local path to a binary (offline: as-is; online: export first)."""
        if self.dir:
            p = os.path.join(self.dir, name)
            return p if os.path.exists(p) else None
        dst = '/data/local/tmp/_ev_%s' % name
        apk, _ = sh('pm path com.rootmyvivo | head -1 | cut -d: -f2')
        apk = apk.strip()
        if not apk:
            return None
        sh('unzip -p "%s" lib/arm64-v8a/%s > %s' % (apk, name, dst))
        return dst

    def has_dmesg(self):
        if self.dir:
            return os.path.exists(os.path.join(self.dir, 'dmesg.log'))
        out, _ = sh('test -f /data/adb/ksu/log/dmesg.log && echo yes')
        return 'yes' in out


def apk_checks(ev, check_bootstrap=False):
    """Check the two native libraries and their marker strings."""
    print('\n== 1. binaries present ==')
    ok = True
    for name in ('libbootstrap.so', 'libdfroot.so'):
        p = ev.blob(name)
        if p:
            print('  [INFO] %-18s %d bytes' % (name, os.path.getsize(p)))
        else:
            ok &= check(False, name, 'not found')

    def strings_count(path, needle):
        p = subprocess.run(['strings', '-n', '4', path], capture_output=True)
        return p.stdout.decode('utf-8', 'replace').count(needle)

    print('\n== 2. bootstrap dangerous strings ==')
    bs = ev.blob('libbootstrap.so')
    if not bs:
        ok &= check(False, 'libbootstrap.so available')
    elif check_bootstrap:
        for s in BS_FORBIDDEN:
            n = strings_count(bs, s)
            ok &= check(n == 0, s, 'count=%d' % n)
    else:
        print('  [SKIP] this change does not touch bootstrap; use --check-bootstrap to enable')

    print('\n== 3. dfroot W1c markers (should be > 0) ==')
    df = ev.blob('libdfroot.so')
    if df:
        for s in DF_REQUIRED:
            n = strings_count(df, s)
            ok &= check(n > 0, s, 'count=%d' % n)
    else:
        ok &= check(False, 'libdfroot.so available')
    return ok


def runtime_checks(ev):
    """Check the kernel-side state."""
    print('\n== 4. boot reason ==')
    cmdline = ev.read('cmdline.txt')
    m = re.search(r'vivoboot\.bootreason=(\w+)', cmdline)
    reason = m.group(1) if m else 'unknown'
    ok = check(reason.lower() != 'watchdog', 'bootreason not Watchdog', reason)

    boot_id = ev.read('bootid.txt').strip()
    uptime = ev.read('uptime.txt').strip()
    if boot_id or uptime:
        print('  boot_id: %s   uptime: %ss' % (boot_id, uptime))

    print('\n== 5. W1c execution state (KSU persistent log) ==')
    if not ev.has_dmesg():
        ok &= check(False, 'dmesg.log exists')
        return ok

    log_path = os.path.join(ev.dir, 'dmesg.log') if ev.dir else None
    if log_path:
        disarmed = count_in(log_path, 'W1c vr sys_exit probe disarmed')
        already = count_in(log_path, 'already NULL')
        abort = count_in(log_path, r'dfroot:.*abort', extended=True)
    else:
        d = ev.read('dmesg.log')
        disarmed = d.count('W1c vr sys_exit probe disarmed')
        already = d.count('already NULL')
        abort = len(re.findall(r'dfroot:.*abort', d))

    print('  [INFO] disarmed=%d  already NULL=%d  real abort=%d'
          % (disarmed, already, abort))
    ok &= check(abort == 0, 'W1c no BTF resolution failure')
    ok &= check(disarmed + already > 0, 'W1c ran at least once')

    # show the last few dfroot log lines so the ordering can be eyeballed
    if log_path:
        p = subprocess.run(['grep', '-E',
                            'dfroot: (W1c|usermodehelper|selinux_state)', log_path],
                           capture_output=True)
        # last three entries (approximate)
        pat = re.compile(r'.*dfroot: (W1c|usermodehelper|selinux_state).*')
        for line in p.stdout.decode('utf-8', 'replace').split('\n'):
            if pat.match(line):
                print('  |', line.strip())
    return ok


def pstore_checks(ev):
    """Check the latest pstore for leftover crash markers."""
    print('\n== 6. pstore crash markers ==')
    text = ev.read('pstore.txt')
    if not text.strip():
        print('  [INFO] no pstore content (clean reboot; this is normal)')
        return True
    ok = True
    for marker in CRASH_MARKERS:
        n = text.count(marker)
        ok &= check(n == 0, marker, 'count=%d' % n)

    # invariant module offset: its reappearance means the bug is back
    hits = re.findall(r'0x[0-9a-f]{8,16}(?:244|230)\b', text)
    ok &= check(not hits, 'module offsets +0x244/+0x230 absent',
                ' '.join(sorted(set(hits))[:4]))

    # do_exit offsets: +0x7d8 is the crash path, +0x2b4 is a normal exit
    offsets = re.findall(r'do_exit\+0x([0-9a-f]+)', text)
    if offsets:
        from collections import Counter
        print('  [INFO] do_exit offset distribution:',
              dict(Counter(offsets)))
        ok &= check('7d8' not in offsets, 'do_exit no +0x7d8 crash path')
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', help='offline evidence directory')
    ap.add_argument('--apk-only', action='store_true', help='check binaries only')
    ap.add_argument('--check-bootstrap', action='store_true',
                    help='also check bootstrap for dangerous strings (not touched here; off by default)')
    ap.add_argument('--quiet', action='store_true', help='print summary only')
    args = ap.parse_args()

    ev = Evidence(args.dir)
    cb = args.check_bootstrap

    if args.quiet:
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ok = apk_checks(ev, cb)
            if not args.apk_only:
                ok = runtime_checks(ev) and ok
                ok = pstore_checks(ev) and ok
        print('RESULT:', 'PASS' if ok else 'FAIL')
        return 0 if ok else 1

    ok = apk_checks(ev, cb)
    if not args.apk_only:
        ok = runtime_checks(ev) and ok
        ok = pstore_checks(ev) and ok

    print('\n' + '=' * 44)
    print('RESULT: ' + ('PASS' if ok else 'FAIL'))
    print('=' * 44)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
