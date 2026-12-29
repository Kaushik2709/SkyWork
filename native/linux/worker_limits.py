"""Install worker-only resource and syscall limits before reading pixels."""
import ctypes as c
import errno
import resource
import socket


class Comparison(c.Structure):
    _fields_ = [("arg", c.c_uint), ("op", c.c_int), ("a", c.c_uint64), ("b", c.c_uint64)]


def restrict(offline, cloud=False, *, voice_data=None, cpu_limit=60):
    for kind, limit in ((resource.RLIMIT_CORE, 0), (resource.RLIMIT_NOFILE, 128),
                        (resource.RLIMIT_CPU, cpu_limit), (resource.RLIMIT_AS, 2 * 1024**3)):
        soft, hard = resource.getrlimit(kind)
        bound = min(value for value in (limit, soft, hard) if value != resource.RLIM_INFINITY)
        resource.setrlimit(kind, (bound, bound))

    confine_files(cloud, voice_data=voice_data)
    lib = c.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [c.c_uint32]
    lib.seccomp_init.restype = c.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [c.c_char_p]
    lib.seccomp_rule_add_array.argtypes = [c.c_void_p, c.c_uint32, c.c_int,
                                           c.c_uint, c.POINTER(Comparison)]
    lib.seccomp_load.argtypes = [c.c_void_p]
    lib.seccomp_release.argtypes = [c.c_void_p]
    lib.seccomp_release.restype = None
    ctx = lib.seccomp_init(0x7fff0000)  # SCMP_ACT_ALLOW
    if not ctx:
        raise OSError("Worker filter unavailable")

    def deny(name, condition=None):
        number = lib.seccomp_syscall_resolve_name(name.encode("ascii"))
        rule = c.byref(condition) if condition is not None else None
        if number == -1 or lib.seccomp_rule_add_array(
                ctx, 0x50000 | errno.EPERM, number, int(rule is not None), rule):
            raise OSError("Worker filter rule failed")

    try:
        for name in ("ptrace", "process_vm_writev", "process_vm_readv", "mount", "setns",
                     "unshare", "bpf", "keyctl", "io_uring_setup"):
            deny(name)
        if voice_data is not None:
            deny("socket")
        elif offline:
            # SCMP_CMP_NE. Local AT-SPI requires Unix-domain sockets.
            deny("socket", Comparison(0, 1, socket.AF_UNIX, 0))
        if lib.seccomp_load(ctx):
            raise OSError("Worker filter failed")
    finally:
        lib.seccomp_release(ctx)


class PathRule(c.Structure):
    _pack_ = 1
    _fields_ = [("allowed_access", c.c_uint64), ("parent_fd", c.c_int32)]


def confine_files(cloud=False, *, voice_data=None):
    """Landlock ABI 3 handles filesystem rights through TRUNCATE."""
    import os
    from pathlib import Path
    import platform
    import shutil

    if platform.machine() not in ("x86_64", "aarch64"):
        raise OSError("Unsupported Landlock architecture")
    libc = c.CDLL(None, use_errno=True)
    create, add, enforce = 444, 445, 446
    if libc.syscall(create, 0, 0, 1) < 3:
        raise OSError("Landlock ABI 3 required")
    execute, write, read, listing = 1, 2, 4, 8
    remove_file, make_file, truncate = 1 << 5, 1 << 8, 1 << 14
    handled = c.c_uint64((1 << 15) - 1)
    rules = libc.syscall(create, c.byref(handled), c.sizeof(handled), 0)
    if rules < 0:
        raise OSError("Landlock ruleset unavailable")

    def allow(path, rights):
        fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        try:
            rule = PathRule(rights, fd)
            if libc.syscall(add, rules, 1, c.byref(rule), 0):
                raise OSError("Landlock rule failed")
        finally:
            os.close(fd)

    try:
        if voice_data is not None:
            allow(voice_data, read | listing)
        root = Path(__file__).resolve().parents[2]
        for path in (Path("/usr"), root / "apps/companion", root / "native/linux",
                     root / "local-data/ocr/usr", Path("/etc/ssl"), Path("/etc/fonts")):
            if path.is_dir():
                allow(path, read | listing)
        for name in ("ld.so.cache", "hosts", "nsswitch.conf", "resolv.conf", "gai.conf",
                     "localtime", "machine-id", "host.conf", "services"):
            path = Path("/etc") / name
            if path.is_file():
                allow(path, read)
        allow("/dev/null", read | write)
        allow("/dev/urandom", read)
        binary = shutil.which("tesseract") or root / "local-data/ocr/usr/bin/tesseract"
        if voice_data is None and Path(binary).is_file():
            allow(binary, read | execute)
            loader = "/lib64/ld-linux-x86-64.so.2" if platform.machine() == "x86_64" else "/lib/ld-linux-aarch64.so.1"
            allow(loader, read | execute)
        if cloud:
            from quota import Usage
            state = Usage().path.parent
            state.mkdir(mode=0o700, parents=True, exist_ok=True)
            if state.is_symlink() or state.stat().st_uid != os.getuid():
                raise OSError("Unsafe usage directory")
            allow(state, read | listing | write | remove_file | make_file | truncate)
        if libc.prctl(38, 1, 0, 0, 0) or libc.syscall(enforce, rules, 0):
            raise OSError("Cannot apply Landlock")
    finally:
        os.close(rules)
