# Install the COLMAP command-line tool

Use this guide when recovering camera poses from overlapping photographs or converting a binary COLMAP model. The bundled Python requirements cover the skill's helpers. Install the COLMAP executable separately when needed.

First run `colmap -h` in the same environment that will run the alignment. If it lists commands, continue to [sparse alignment](sparse-alignment.md).

| Platform | Install | Verify |
| --- | --- | --- |
| macOS | With [Homebrew](https://brew.sh/) available, run `brew install colmap`. | `colmap -h` |
| Debian / Ubuntu | On releases offering the package, run `sudo apt update` and `sudo apt install colmap`. | `colmap -h` |
| Windows | Download the Windows binary distribution from the [official releases](https://github.com/colmap/colmap/releases), extract it, and open PowerShell in the directory containing `COLMAP.bat`. | `.\COLMAP.bat -h` |

Record the version shown in the help banner. Verify `colmap feature_extractor -h`, `colmap exhaustive_matcher -h` and `colmap mapper -h` before the first sparse run. On Windows, use `& $Colmap` with the full path to the extracted `COLMAP.bat` wherever the guide invokes `colmap`. See the [PowerShell examples](platform-tools.md#windows-powershell). If GPU feature extraction or matching is unavailable, inspect the installed subcommand's help for its CPU mode. Package availability and option names depend on the release.

[Official installation and source builds](https://colmap.github.io/install.html) · [Homebrew formula](https://formulae.brew.sh/formula/colmap)
