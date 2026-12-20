"""Common disposable KWin command. No user display, bus, settings or network."""
import os


def command(directory, keep, files, case, disable=False):
    args = [
        "/usr/bin/bwrap",
        "--die-with-parent",
        "--unshare-all",
        "--new-session",
        "--clearenv",
        "--ro-bind",
        "/usr",
        "/usr",
        "--symlink",
        "usr/bin",
        "/bin",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib64",
        "/lib64",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--tmpfs",
        "/tmp",
        "--tmpfs",
        "/run",
        "--perms",
        "0700",
        "--dir",
        "/run/test",
        "--dir",
        "/home/lab",
        "--chdir",
        "/lab",
    ]
    for n in [
        "block",
        "bus",
        "class",
        "dev",
        "devices",
        "firmware",
        "fs",
        "kernel",
        "module",
        "power",
    ]:
        args += ["--dir", "/sys/" + n]
    for n in ("fonts", "ld.so.cache", "os-release", "ssl/certs/ca-certificates.crt"):
        args += ["--ro-bind", "/etc/" + n, "/etc/" + n]
    for n, line in [
        ("passwd", f"lab:x:{os.getuid()}:{os.getgid()}:lab:/home/lab:/bin/false"),
        ("group", f"lab:x:{os.getgid()}:"),
    ]:
        keep(n, (line + "\n").encode())
        args += ["--ro-bind", str(directory / n), "/etc/" + n]
    for path in files:
        args += ["--ro-bind", str(path), "/lab/" + path.name]
    env = {
        "HOME": "/home/lab",
        "XDG_RUNTIME_DIR": "/run/test",
        "GI_TYPELIB_PATH": "/lab",
        "LANG": "C.UTF-8",
        "TMPDIR": "/tmp",
        "PATH": "/usr/bin:/bin",
        "GDK_BACKEND": "wayland",
        "GSETTINGS_BACKEND": "memory",
        "GSK_RENDERER": "ngl",
        "LIBGL_ALWAYS_SOFTWARE": "1",
        "GALLIUM_DRIVER": "llvmpipe",
        "LP_NUM_THREADS": "2",
        "GTK_A11Y": "none",
        "NO_AT_BRIDGE": "1",
        "QT_QPA_PLATFORM": "offscreen",
        "QT_QUICK_BACKEND": "software",
        "KWIN_COMPOSE": "Q",
        "KWIN_NO_DBUS_SERVICE": "1",
        "CASE": case,
        "RUN": directory.name,
        "DISABLE": str(int(disable)),
    }
    for key, value in env.items():
        args += ["--setenv", key, value]
    args += [
        "/usr/bin/dbus-run-session",
        "--config-file=/lab/dbus.conf",
        "--",
        "/usr/bin/kwin_wayland",
        "--virtual",
        "--width",
        "1024",
        "--height",
        "768",
        "--socket",
        "koodu-test",
        "--no-global-shortcuts",
        "--no-lockscreen",
        "--no-kactivities",
        "--exit-with-session",
        "/usr/bin/python3 -IB /lab/session.py",
    ]
    return args
