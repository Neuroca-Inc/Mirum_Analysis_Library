"""Select a system GLFW 3, or the shared library from the glfw wheel."""
import ctypes, importlib.util, os, sys
from pathlib import Path
dest = Path(sys.argv[1])
try:
    lib = ctypes.CDLL('libglfw.so.3')
    path=next(Path(line.split()[-1]) for line in Path('/proc/self/maps').read_text().splitlines() if '/libglfw.so.3' in line)
except (OSError, StopIteration):
    spec = importlib.util.find_spec('glfw')
    if not spec:
        raise SystemExit("Install libglfw3 or use python3 -m pip install glfw in this environment")
    path = Path(spec.origin).parent / ('wayland' if os.getenv('WAYLAND_DISPLAY') and not os.getenv('DISPLAY') else 'x11') / 'libglfw.so'
    ctypes.CDLL(str(path))
if dest.is_symlink():
    dest.unlink()
dest.symlink_to(path.resolve())
