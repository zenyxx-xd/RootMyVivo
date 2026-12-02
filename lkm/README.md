# `lkm/` - out-of-tree LKM for the W1c fix

Source for the kernel module that ships prebuilt at
`app/src/main/jni/ko/dfroot-android15-6.6.ko`.

## License

This directory is a port of
[`DONGDERS/DirtyFalg-vr`](https://github.com/DONGDERS/DirtyFalg-vr)
(GPL-2.0). The full license text is in [`LICENSE`](LICENSE). Provenance, in
`dfroot.c`'s file header:

```
diabl0w/DFRoot             GPL-2.0
  mitschud/DirtyFrag       GPL-2.0
    DONGDERS/DirtyFalg-vr  GPL-2.0
      lkm/dfroot.c         (this directory)
```

The GPL-2.0 text applies to this directory. It is kept here rather than at the
repository root because the root also holds upstream work that this branch has
no standing to license.

`libdfroot.so` is built as a separate PIE executable invoked via `ProcessBuilder`
(`readelf -d` shows only `libc`/`libdl`/`liblog`; `nm -D --defined-only` is
empty). That is worth knowing when reasoning about how this code relates to the
Kotlin layer, but this branch does not use it to draw a licensing conclusion
about files it did not write.
## Build

`make` with an Android NDK toolchain, or let
`.github/workflows/build-native.yml` do it and diff the artifact against the
committed `.ko`.
