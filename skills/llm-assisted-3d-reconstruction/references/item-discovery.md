# Find missed objects during production

Keep the first sealed [register](subject-register.md) for comparison. Start building once the main layout is supported. Revisit the photographs as geometry reveals occlusions, materials reveal transparent objects and lighting exposes dark corners. Record a discovery immediately, even if there is no time to model it.

## Inspect without the list

1. Draw a small batch from [unseen regions and complementary views](view-coverage.md#prepare-a-working-inventory). Favor a clear, closer or less occluded angle on an unresolved surface. Use native details and relative landmarks without reliable poses. For large sites rotate among areas. Do not use reserved frames.
2. Inspect the numbered crops alone, without names, the inventory or renders. Use a fresh observer when available. Describe each separate item, position and uncertain boundaries. Save this first pass before comparing with existing IDs. Include quiet areas as well as unexplained edges. A low error can hide a small object.
3. Reopen the surrounding photograph and a different angle. Match by position, support and distinguishing features. Check against reflections, text, shadows and camera mistakes. A residual suggests where to look. It cannot identify an object. Update known sightings, add confirmed new items and keep ambiguous leads without an ID. Record merges with their evidence.

### Optional crop selection

Use only fit camera IDs from the register and orientation-baked L or RGB photos on the native grid. Use the project interpreter with NumPy, SciPy and Pillow. Select a manageable pool with the existing coverage tools. In request.json include full-frame registered working renders at the same framing, optionally with a white exclusion mask on the render grid. Omit render fields for photo-only or uncertain alignment. Paths to renders and masks are relative to the request. Verify their working-only provenance and camera match beforehand. Aspect ratio cannot establish either. List only boxes already inspected, never the whole plan by default.

```json
{"views":[{"view":"v1","registration":"verified","render":"v1.png"},{"view":"v2"}],
 "reviewed":[{"view":"v1","box":[0,0,768,768]}]}
```

```sh
python "$SKILL_DIR/scripts/research/discover_items.py" request.json photos --out progress/pass2 --limit 8
```

Inspect photos/ first. Then use plan.json to add the crop's top-left offset to local coordinates. The helper favors less reviewed angle groups and views, alternates edges absent from CG, local SSIM and Oklab discrepancies and quiet controls, and skips overlapping prior selections. Photo-only rankings use edge strength. These are search cues, not detection scores. Exit 1 means no remaining eligible crop in this pool. Change angle, scale or source if gaps remain. An exclusion mask only removes ranking evidence. It does not erase the underlying photo.

## Update and check

Append sightings to the [photo sweep](subject-register.md#reconcile-the-scene) as you work. To add confirmed items, supply additions.json as below. Keep existing outline conventions. For a flat register omit outline and parent fields.

```json
[{"view":"v1","box":[80,52,130,104],"item":{"object_id":"cup-b","name":"Blue cup","area":"desk","priority":"2","research_required":"product","variant":"chipped handle","kind":"item","outline":"1-2","parent_id":"desk","relation":"on"}}]
```

```sh
python "$SKILL_DIR/scripts/research/inventory_review.py" --out research/draft2 draft additions.json
```

The draft copies the six tables and records the new sightings in additions.json. Retain original folders and any extra files. Review the draft, carry over project-specific assets and links, fill evidence and decisions, seal it with check_research.py and switch the active register as described in the [register guide](subject-register.md#reconcile-the-scene). Refresh the index. Do not grant modeling clearance solely from a detection.

For cumulative checks replace the sweep array with rounds. Use the first sealed register as `--previous` on the audit command. Keep the same baseline. Use current IDs in the cumulative file, preserving original history separately. Each sighting must fall inside a checked region in that round. Only include a view in checked_views after inspecting its full scope, possibly across several crops. Omit checked_views when that scope is unknown.

```json
{"checked_views":["v1"],"open_areas":["shelf behind chair"],
 "rounds":[{"stage":"layout","checked":[{"view":"v1","box":[0,0,800,600]}],
 "leads":[{"view":"v1","box":[80,52,130,104],"label":"blue cup","id":"cup-b","origin":"discovery"}]}]}
```

On the first sighting of each added ID, set origin to discovery, split or rename. Only explicit discoveries count toward the discovery rate. Unclassified additions count as new IDs only. Compare confirmed discoveries per inspected region at comparable effort. A fresh crop covers at least 16 centers on a 32×32 grid, at least half previously unseen. This approximates image coverage only. Two fresh rounds with no additions may suggest spacing reviews when all registered working views are checked and no reported gaps remain. Counts include parts and groups. A split or relabel is not a discovery. Mark it separately in the log. Space checks out only after repeated low yield with adequate coverage, no unexplained candidates and no priority gaps. Reopen on new evidence. Never stop modeling on this signal or call it recall. Use independent annotations to measure recall and false positives.
