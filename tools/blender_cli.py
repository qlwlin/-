"""Call the local Blender 5.3 CLI.

Desktop shortcut: C:\\Users\\Justin\\Desktop\\Blender 5.3.lnk
That shortcut starts the launcher; the real program is E:\\blender.exe.

  python -E tools/blender_cli.py
  python -E tools/blender_cli.py --expr "import bpy; print(bpy.app.version_string)"
  python -E tools/blender_cli.py tools/some_edit.py
  python -E tools/blender_cli.py tools/some_edit.py -- path/to/file.blend
"""

import os
import subprocess
import sys
from pathlib import Path

BLENDER = Path(r"E:\blender.exe")


def main():
    if not BLENDER.is_file():
        sys.exit(f"找不到 Blender：{BLENDER}")
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    args = sys.argv[1:]
    if not args:
        command = [str(BLENDER), "--version"]
    elif args[0] == "--expr" and len(args) >= 2:
        command = [str(BLENDER), "--background", "--python-expr", args[1]]
    elif args[0] == "--":
        command = [str(BLENDER), *args[1:]]
    else:
        script, extra = args[0], args[1:]
        if extra and extra[0] == "--":
            extra = extra[1:]
        command = [str(BLENDER), "--background", "--python", str(Path(script).resolve()), "--", *extra]
    print("BLENDER", BLENDER, flush=True)
    print("CALL", " ".join(command), flush=True)
    raise SystemExit(subprocess.call(command, env=env))


if __name__ == "__main__":
    main()
