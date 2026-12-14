"""Opt-in check of bridge.rb and the plugin inside SketchUp's own Ruby, without starting SketchUp.

Windows only. Loads SketchUp's bundled Ruby DLL, replaces the SketchUp API with a small fake
(offline_ruby_check.rb) and exercises a copy of the code in a temporary folder: syntax, start with
no model open (macOS case), NFC/NFD path comparison, model binding, stop. No model is touched.

    python tests/offline_ruby_check.py ["C:\\Program Files\\SketchUp\\SketchUp 2025\\SketchUp"]
"""
import ctypes
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    sketchup = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\Program Files\SketchUp\SketchUp 2025\SketchUp")
    dlls = sorted(sketchup.glob("x64-*-ruby*.dll"))
    if os.name != "nt" or not dlls:
        raise SystemExit(f"SketchUp Ruby DLL not found in {sketchup} (Windows only).")
    stdlib = sketchup / "Tools" / "RubyStdLib"
    work = Path(tempfile.mkdtemp(prefix="bridge-rubycheck-"))
    try:
        for name in ("bridge.rb", "camera.rb"):
            shutil.copy(ROOT / name, work / name)
        shutil.copytree(ROOT / "extension", work / "extension")
        (work / "stubs").mkdir()
        (work / "stubs" / "sketchup.rb").write_text("")
        os.add_dll_directory(str(sketchup))
        os.add_dll_directory(str(stdlib / "platform_specific"))
        ruby = ctypes.CDLL(str(dlls[0]))
        argc, argv = ctypes.c_int(0), ctypes.POINTER(ctypes.c_char_p)()
        ruby.ruby_sysinit(ctypes.byref(argc), ctypes.byref(argv))
        ruby.ruby_init()
        args = [b"ruby", b"--disable-gems", b"-EUTF-8:UTF-8", b"-I", str(stdlib).encode(),
                b"-I", str(stdlib / "platform_specific").encode(),
                str(Path(__file__).with_suffix(".rb")).encode(), work.as_posix().encode()]
        array = (ctypes.c_char_p * (len(args) + 1))(*args, None)
        ruby.ruby_options.restype = ctypes.c_void_p
        ruby.ruby_options.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_char_p)]
        ruby.ruby_run_node.argtypes = [ctypes.c_void_p]
        return ruby.ruby_run_node(ruby.ruby_options(len(args), array))
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
