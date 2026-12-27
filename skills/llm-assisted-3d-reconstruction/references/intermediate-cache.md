# Intermediate storage

Use the [artifact cache](../scripts/cache/artifact_cache.py) for generated files worth keeping between trials, such as geometry arrays or intermediate texture data. Run from the actual project root with its Python interpreter. Cache data lives in `work/cache/lossless` by default. Use `--store` before the subcommand to select another path inside the project. The project and cache stay together. Use a filesystem that supports hard links at both the cache and restore locations. The tool uses them to publish verified files without replacing an existing destination.

Keep active inputs at the paths their consumers already expect. For retained variants, store each generated file under a stable name. The cache stores repeated chunks once and compresses a chunk only when its reversible encoding is smaller. For `.npz`, each ZIP member payload starts a separate chunk sequence, so an unchanged member can share storage across variants even when another member changes. Restore recreates the original archive bytes, including member metadata, order and compression. The same commands work on other regular files.

```sh
cache="$SKILL_DIR/scripts/cache/artifact_cache.py"
python -B "$cache" put trial-001-geometry work/runs/trial-001/geometry.npz
python -B "$cache" put trial-002-geometry work/runs/trial-002/geometry.npz
python -B "$cache" verify trial-001-geometry
python -B "$cache" restore trial-001-geometry work/runs/review-001/geometry.npz
```

Record the entry name, original path and reported SHA-256 in the project handoff when an intermediate is kept in this form. Check `verify` before relying on an entry. It reconstructs the complete byte stream and checks every chunk and the whole-file hash. Restore at a new path, check that the actual consumer can reopen it, then follow the workspace retention policy for inactive copies after reviewing dependencies. Keep adopted deliverables and their active dependencies available. The cache never deletes sources or replaces existing files. Its entry manifests and referenced objects must travel together. Shared objects can serve several entries, so do not prune individual object files or use links to an archive as project inputs.

Measure storage and restore time on representative variants. The cache reports bytes of source data and newly written objects. Also count entry manifests when measuring total size. Active and restored files still occupy space unless managed separately under the project's retention policy.

## Reuse a completed calculation

Qualify the exact stage and recipe before skipping any calculation. List the inputs, including source files, scripts and configuration, in processing order. Record all effective parameters and relevant tool and dependency versions, backend or device, thread and seed settings, and external assets. The cache command's recipe hashes project-local input files. When the integration cannot fingerprint a dependency, calculate normally.

Define the stage and its complete output set before the test. Run the unchanged stage twice independently with caching disabled, the same input bytes, and identical execution conditions. Use separate fresh run folders and confirm that the recipe stays the same through both runs. Require the same set of output files and byte-for-byte agreement for every stage output, including auxiliary files. Record each stage-relative output path and its matching SHA-256 in the run record. Only that qualified recipe may skip the calculation, with the outputs restored as a complete set. A different output or a missing companion file leaves the stage in normal calculation mode.

An example recipe in `work/runs/geometry-qualification/recipe.json` might look like this.

```json
{
  "inputs": ["src/build_geometry.py", "work/runs/alignment-001/cameras.json"],
  "parameters": {"seed": 0, "resolution": 4096},
  "environment": {"python": "3.11.15", "numpy": "2.4.6", "backend": "CPU", "threads": 1}
}
```

```sh
recipe=work/runs/geometry-qualification/recipe.json
key=$(python -B "$cache" recipe-key "$recipe") || exit 1
# After both uncached runs pass byte comparison, record the qualified SHA-256.
python -B "$cache" put "geometry-$key" work/runs/geometry-qualify-001/geometry.npz --recipe "$recipe" --expected-key "$key"
# Check the reported SHA-256 against the qualification record.
# Restore only when this recipe has qualified and still describes this run.
key=$(python -B "$cache" recipe-key "$recipe") || exit 1
python -B "$cache" restore "geometry-$key" work/runs/geometry-review-001/geometry.npz --recipe "$recipe"
# Check the restored path and reported SHA-256 before using the result.
```

Check the output paths and SHA-256 against the qualification record when storing results and again when verifying or restoring them. The cache command reports the digest and checks the entry's own integrity. Before handing any restored result to the next stage, check the complete set against the qualification. For a new recipe, run the normal calculation and qualify it separately before future reuse. Missing files, mismatched digests or invalid entries also call for the normal calculation. Keep the original processing and quality settings, verification views and acceptance checks on every run.
