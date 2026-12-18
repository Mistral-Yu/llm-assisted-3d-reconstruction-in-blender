# Run the tools on macOS and Windows

Run Blender helpers in background mode with Blender's Python. For standalone helpers, use Python 3.10+ in an isolated project environment. Pinhole camera preparation and track checks need NumPy and Pillow. Rectification, image metrics and spatial view selection also need SciPy. Check the [requirements](../requirements.txt) and any Blender helper's OpenImageIO needs before running it.

Run commands from the project folder. Set `SKILL_DIR` to the absolute path of the installed folder containing this `SKILL.md`. Resolve that path on the current computer. The examples use `"$SKILL_DIR/scripts/cameras/prepare_camera.py"` in both shells. Paths in a manifest are relative to that manifest. Quote paths with spaces and save JSON as UTF-8. Use `python -B` to keep bytecode caches out of the skill. If temporary writes are blocked, set `TMPDIR` (macOS) or `TEMP` (Windows) to a writable project scratch directory.

Run scene scripts with the Blender CLI by default. For example, use `blender -b --factory-startup --disable-autoexec scene.blend --python-exit-code 2 -P task.py`. Save changes to a new version and reopen it for verification. A separate background process cannot see unsaved GUI edits. Use a live connection such as Blender MCP only when the task needs the open session or viewport.

## macOS

Use the Blender app binary directly when it is outside the shell's PATH. Use the appropriate app path if it is installed elsewhere.

```sh
SKILL_DIR="/path/to/llm-assisted-3d-reconstruction"
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 --python-expr "import bpy; print(bpy.app.version_string)"
```

## Windows PowerShell

Use the paths to the installed `blender.exe` and extracted `COLMAP.bat`. Substitute the actual locations. Invoke a path stored in a variable with `&`. Run long shell examples as single commands. For JSON redirection use PowerShell 7 or newer, or explicitly write UTF-8. Replace `mkdir -p checks` with `New-Item -ItemType Directory -Force 'checks' | Out-Null`, adjusted to the desired output directory.

```powershell
$SKILL_DIR = 'C:\path\to\llm-assisted-3d-reconstruction'
$Blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
& $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python-expr "import bpy; print(bpy.app.version_string)"

$Colmap = 'C:\Tools\COLMAP\COLMAP.bat'
& $Colmap feature_extractor -h
```

Use the Python executable inside the project environment directly when activation is unnecessary. A new Windows virtual environment stores it in `.venv\Scripts\python.exe`. On macOS it is in `.venv/bin/python`.

## Optional tools and fallbacks

- [Optional appearance fitting](appearance-fitting.md) uses Cycles and Blender's Python bindings for NumPy and OpenImageIO. Check with `blender -b --factory-startup --python-exit-code 1 --python-expr "import numpy, OpenImageIO"`. If unavailable, keep the authored setup and compare images directly.
- [COLMAP](colmap-install.md) is useful when recovering camera poses. With the camera data already supplied, continue to [camera preparation](camera-preparation.md).
- Use separately installed builds of [OpenMVS](mvs-reference.md) or [texrecon](texrecon.md) on either platform when available. Use existing registered depth or continue with photographs and aligned cameras when OpenMVS is unavailable. Continue with authored materials when texrecon is unavailable.
- For [part comparisons](part-placement.md#carry-the-photo-inventory-into-blender) on Windows or macOS, supply reviewed PNG masks at the photo resolution used for scoring. Hand-drawn masks work without a segmentation package.

For contributor tests, set `BLENDER_BIN` to the full Blender executable path and run `python -m unittest discover -s tests` at the repository root. In PowerShell use `$env:BLENDER_BIN = $Blender`. A run without `BLENDER_BIN` skips the Blender tests.
