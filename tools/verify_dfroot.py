#!/usr/bin/env python3
"""
Verify that libdfroot.so really embeds a dfroot.ko carrying W1c.

Usage:
    python3 tools/verify_dfroot.py <path-to-libdfroot.so>

Why this exists:
    libdfroot.so is built from app/src/main/jni/dfexp.c, which embeds each KMI's
    dfroot.ko into .rodata via `.incbin "ko/dfroot-androidXX-X.X.ko"`. If the ko
    is changed but never re-embedded, libdfroot.so silently keeps shipping the
    old module. This script checks for marker strings so that failure mode cannot
    go unnoticed.

What is checked:
    DF_VR_MAGIC              magic of df_vr_cfg; exp.c locates the config slot by it
    --vr-auto                the new command-line switch
    __tracepoint_sys_exit    the symbol W1c writes to
    /sys/kernel/btf/vmlinux  path needed to resolve the funcs offset from BTF
    disarmed                 W1c's success log marker
    bootstrap path           RootMyVivo's bootstrap path (wrong path = cannot exec)
    init:s0 transition       SELinux domain switch in UMH (missing = bootstrap won't start)

Exit code 0 = all present; 1 = something missing.
"""
import sys

MAGIC = bytes([0x16, 0xFF, 0xC0, 0xDF, 0x16, 0xFF, 0xC0, 0xDF])

CHECKS = [
    ('DF_VR_MAGIC', MAGIC),
    ('--vr-auto', b'--vr-auto'),
    ('__tracepoint_sys_exit', b'__tracepoint_sys_exit'),
    ('BTF path', b'/sys/kernel/btf/vmlinux'),
    ('W1c disarm log', b'disarmed'),
    ('bootstrap path', b'/data/user_de/0/com.rootmyvivo/bootstrap'),
    ('init:s0 transition', b'u:r:init:s0'),
    ('dfm0 marker', b'/dev/dfm0'),
]


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'libdfroot.so'
    data = open(path, 'rb').read()
    print('file:', path)
    print('size:', len(data))
    print()

    ok = True
    for name, needle in CHECKS:
        if name == 'DF_VR_MAGIC':
            good = data.count(needle) >= 1
            detail = 'x%d' % data.count(needle)
        else:
            good = needle in data
            detail = ''
        print('%-24s %-8s %s' % (name + ':', 'OK' if good else 'MISSING', detail))
        ok = ok and good

    print()
    if ok:
        print('RESULT: PASS - W1c embedded, paths and domain switch match RootMyVivo')
        return 0
    print('RESULT: FAIL - build output lacks W1c (ko was probably not re-embedded)')
    return 1


if __name__ == '__main__':
    sys.exit(main())