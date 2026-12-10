# Run the tools on macOS and Windows

Use Blender and Python builds for the host OS and CPU architecture. Use Blender's Python for scripts named `blender_*.py`. Use Python 3.10 or newer with the [standalone requirements](../requirements.txt) for the other Python helpers. Blender render and texture tools that import OpenImageIO need a Blender build that provides that module. Before relying on a renderer or external command, run its help or a small test in the same environment.

Run the examples from the project directory. Resolve paths such as `scripts/blender_camera.py` against the installed skill folder when it is elsewhere. Quote paths containing spaces. Save project JSON as UTF-8. The helpers also accept Unicode JSON with a byte order mark from Windows editors. COLMAP text models use UTF-8.

## macOS

Use the Blender app binary directly when it is outside the shell's PATH. Use the appropriate app path if it is installed elsewhere.

```sh
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender"
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 --python-expr "import bpy; print(bpy.app.version_string)"
```

## Windows PowerShell

Use the paths to the installed `blender.exe` and extracted `COLMAP.bat`. Substitute the actual locations. Invoke a path stored in a variable with `&`. Run long shell examples as single commands. Replace `mkdir -p checks` with `New-Item -ItemType Directory -Force 'checks' | Out-Null`, adjusted to the desired output directory.

```powershell
$Blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
& $Blender -b --factory-startup --disable-autoexec --python-exit-code 1 --python-expr "import bpy; print(bpy.app.version_string)"

$Colmap = 'C:\Tools\COLMAP\COLMAP.bat'
& $Colmap feature_extractor -h
```

Use the Python executable inside the project environment directly when activation is unnecessary. A new Windows virtual environment stores it in `.venv\Scripts\python.exe`. On macOS it is in `.venv/bin/python`.

## Optional tools and fallbacks

- [COLMAP](colmap-install.md) is useful when recovering camera poses. With the camera data already supplied, continue to [camera preparation](camera-registration.md).
- Use separately installed builds of [OpenMVS](mvs-reference.md) or [texrecon](texrecon.md) on either platform when available. Use existing registered depth or continue with photographs and aligned cameras when OpenMVS is unavailable. Continue with authored materials when texrecon is unavailable.
- The bundled [Apple Vision helper](multiview-parts.md#optional-source-photo-proposals-on-macos) is optional on macOS. A segmentation model or manually drawn masks on either OS can supply the same reviewed PNG masks.

For contributor tests, set `BLENDER_BIN` to the full Blender executable path and run `python -m unittest discover -s tests` at the repository root. In PowerShell use `$env:BLENDER_BIN = $Blender`. A run without `BLENDER_BIN` skips the Blender tests.
