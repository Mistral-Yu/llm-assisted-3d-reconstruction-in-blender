# Check research before modeling a subject

Use this for a scene with several objects, repeated variants or a requested item checklist. For a simple subject a short note covering the same decisions is enough. Keep project records in `research/`, separate from the installed skill. The [evidence guide](evidence-and-cameras.md#track-each-subject-before-construction) describes what to observe.

For scene lighting, [record physical sources and fixture specifications](lighting.md#maintain-the-lighting-records). Include the individual `light_ids` in the subject inventory before sealing. The same checks then flag missing sources at blockout and detail. Use `--stage rig` after setting up lights.

[Initialize the project and use this register during each edit](research-context.md). Skip the separate register initialization below if the project helper already created it.

## Survey the photos

Aim to record every distinguishable physical item in scope, including objects of unknown use. Inventory broadly first. Prioritize modeling separately. Use the working photographs only.

1. Map the whole scene by area and support. Work across connected views and check the perimeter. List the major objects before inspecting the model.
2. Inspect native crops in each area, including surfaces of large objects, shelves, gaps, edges, floor and hidden corners. Describe each separate thing by location and visible features, even if unnamed. For example a table, two glasses and a pair of shoes have five IDs. Use a separate row for each identifiable book or other repeat. For dense or indistinguishable repeats, record a group with extent, count or range and uncertainty. Separate out recognizable exceptions.
3. Follow each area into complementary angles. Match by support, position, markings and verified reprojection where available. With few photos use relative landmarks. Keep ambiguous matches as leads. Never merge by category alone. Expand toward newly visible areas until further views reveal few additions or the budget ends. Record unexamined regions and doubtful identities.

Use optional columns `kind` (item, part, group) and `exclude_reason` (intentional omission only). Choose item for a separate object, even on another object. Use part for meaningful components. A deferred item stays in scope. Share product sources across instances while retaining individual photo locations and outcomes.

For an overlapping native sweep, populate the camera table first. Each view needs its true source path relative to the photo folder, group, role and native dimensions. For L, RGB or RGBA input the helper writes crops with their original pixel boxes. Review the images yourself.

```sh
python "$SKILL_DIR/scripts/research/inventory_review.py" --out research/tiles/v1 tiles v1 photos
```

## Organize objects and parts

For a scene or complex assembly, start with the largest structures and objects, then visit each object's parts before the next object. Order siblings roughly by physical extent or assembly order where size is uncertain. Preserve uncertain or missing items. Keep one stable `object_id` per record across languages and revisions. Use separate display numbers so reordering leaves photos, landmarks, sources and links intact.

| outline | object_id | parent_id | relation | name |
| --- | --- | --- | --- | --- |
| 1 | desk | | | Work desk |
| 1-1 | desk-leg | desk | part_of | Support leg |
| 1-2 | lamp | desk | on | Task lamp |
| 1-2-1 | shade | lamp | part_of | Shade |

Use `part_of` for components. Use `mounted_on`, `on`, `inside`, `under` or `near` for documented spatial associations. Keep an independent item at the top level if the association is unclear. Distinguish location from ownership and record other links separately. Keep roots free of parent and relation values. Display numbers can change when a new item is found. Preserve old sealed inventories.

For a hierarchical register, fill `outline`, `parent_id` and `relation` in `inventory.csv` before sealing. Each child names the stable ID at its immediate numeric prefix. Use positive integers separated by hyphens. Treat this column as text when importing spreadsheets. The checker sorts display paths numerically and rejects duplicate or orphan paths. `--next` retains research priority. Old registers and simple lists may leave all three columns absent or empty.

Use the same rows for a UTF-8 CSV and a readable Markdown outline where useful. Include stable IDs, parent links, relationship, name, evidence status, photo or landmark references and limitations. Link the corresponding records. Avoid merged cells and indentation-only relationships. Check that both exports preserve every ID exactly once, parents precede children and links survive localization. Share only the approved subset.

## Work through one item at a time

1. Separate working photographs from reserved views. Sweep each area in the working images, including borders, narrow gaps and supports. Use the individual IDs from the photo survey. Keep exclusions, later discoveries and any merges in the research history.
2. Locate each item in a source image. Try to identify designed products and the relevant variant before deciding the detailed geometry. Include small props. Search from visible marks, date, fittings and rough scale. Seek drawings, manuals and plausible alternatives. Save links or permitted copies and page-level notes. Recheck counts, handedness, empty spaces, material breaks, attachment and front-to-back offsets. Record what the evidence changes in the proposed build. An inconclusive search can still support measured geometry.
3. Use `--next` to find outstanding work. Check the specific item with `--item` before committing its blockout and again with `--stage detail` before copying or detailing it. Only use the supporting evidence for the decisions it covers. Leave an uncertain element provisional and continue other items. A deliberate single-image reconstruction can document a different evidence basis such as an approved dimension drawing. Report this exception separately from the two-group check.
4. At each saved milestone and after reopening, check both directions. Find photo evidence missing from the model, then find geometry missing from the register. Reopen affected records when evidence, versions, materials or placement change. Record the first method that exposed each discrepancy and what it missed. Include supported matches and uncertain cases. Report open rows and exceptions.

## Run the optional offline check

Use the [platform setup](platform-tools.md). Run from the project, using `python` for the project interpreter and `$SKILL_DIR` for the installed skill path.

```sh
python "$SKILL_DIR/scripts/research/check_research.py" --init research/register
# Populate inventory.csv from the working photos, then seal it.
python "$SKILL_DIR/scripts/research/check_research.py" --root research/register --seal
python "$SKILL_DIR/scripts/research/check_research.py" --next
python "$SKILL_DIR/scripts/research/check_research.py" --item shelf-speaker-R --stage blockout
python "$SKILL_DIR/scripts/research/check_research.py" --item shelf-speaker-R --stage detail --json
python "$SKILL_DIR/scripts/research/check_research.py" --all --stage detail
```

The default root is `research/register`. Initialization creates a new folder and six UTF-8 CSV headers. A seal records the inventory SHA-256 once. To revise the inventory, preserve the sealed version, review the ID and field changes, and seal a new copy in a new directory with its own `--root`. Never silently drop unresolved rows. Only initialization and sealing write files. Link the register, observations, measurements, decisions and model versions from `research/README.md`.

Exit status 0 means the selected records contain the requested evidence fields, 1 means open work, and 2 means a structural or file error. `--next` shows the first open item, ordered by priority and then by revisit status and ID. With `--json` the totals cover the selected scope even if `--next` limits the detail. For an automated build, check the return code for that ID and stage before running its dependent modeling step. No Blender process is started. The script does not detect objects, search, validate assertions or diagrams, verify chronology or certify a model.

## Record schema

Keep one row per ID in each table. IDs contain no whitespace. Separate multiple IDs in a field with spaces. Add project-specific columns or links as required. Use English controlled values as below. Descriptions and evidence may use the user's language.

| File | Required content |
| --- | --- |
| `inventory.csv` | `object_id`, name, area, priority (1 first to 3 last), `research_required` (`product` or `observed`), variant or exception to check. Use `observed` for scene-specific evidence such as a naturally occurring feature. Retain the product route for unidentified manufactured props. |
| `decisions.csv` | One row per item. `pending`, `researching` and `revisit` stay open. Use `identified` only with distinguishing `identity_proof`. `candidate` and `identified` require a supporting source. `unresolved` requires a documented search and its outcome. `observed` uses field observations. Record hypothesis, search notes, source IDs, support, limitation, dimension basis, dimensions, action for the model and next check. Set conflict to `none` only after resolving contradictions or explicitly rejecting unusable evidence. |
| `sources.csv` | `source_id`, covered `object_ids`, title, URL or file under the register directory, page or section locator, evidence, use. Allowed uses are `supports`, `comparison`, `rejected`, `unchecked` and `no_match`. Unchecked sources alone cannot close a search. A failed search uses `no_match` with the search location, terms and outcome, may omit URL, and can support only `unresolved`. If external research is unavailable, record the limitation without claiming a search took place. |
| `data/cameras.csv` | A unique view, source name, role, physical camera group, width and height in the recorded raster. Count near-duplicate angles in one group. Only `fit` counts for production. `--retrospective` also counts `review`. Neither mode counts `test` or `heldout`. Keep independent test data out of the working register. |
| `data/photo-points.csv` | One `observation_id` per feature and view, object and landmark IDs, matching view, source, role and group. Record actual `px,py` and half-open crop `[x0,x1) × [y0,y1)` from the upper left. Store the pixel-centre convention, image transformations and calibration in the project notes. |
| `data/landmarks.csv` | One `landmark_id`, object ID, precise feature description, method, basis, status, note and any supported metrics. Never silently substitute a CG box centre for a physical observation. |

Use `checked` for documented dimensions checked against the photographed instance, `measured` for image or field measurements, `unmeasured` for a gap and `assumed` for an explicit assumption. Separate nominal and observed values, endpoints, scale, units and uncertainty. The detail check needs a measured or checked value and two working groups for the item. Blockout needs one. Use a nonzero measured value with a unit (e.g. `12 mm`, `0.2 m`, `15°`, `24 px`) or an explicit ratio (e.g. `2:3`). A zero datum such as floor level can accompany a measured span. The checker detects basic placeholders. Verify the values, units, sources and applicability against the evidence.

## Name the physical feature before recording XYZ

- `P` means image only. Leave XYZ and triangulation statistics empty and state why. Different parts of the same object can be marked under different IDs.
- `T` means the same fixed point in at least two working groups. Store XYZ in metres, maximum reprojection residual in native pixels, the largest acute angle between viewing rays in degrees and the RMS positional sensitivity in millimetres to independent two-pixel errors per axis. Use status `caution` and give a reason for poor parallax, large sensitivity, uncertain correspondence or a point estimated from a silhouette. For registered cameras see [triangulate_landmark.py](../scripts/alignment/triangulate_landmark.py). Verify the frame and units of `rms_sensitivity_2px` before recording it. Compute any additional uncertainty terms independently. One way to estimate sensitivity is to perturb each observed coordinate by ±0.2 px, measure the change in estimated XYZ per pixel, and multiply the root sum of the squared derivatives by 2,000 for metres to millimetres at 2 px. This is a local sensitivity estimate.
- `S` means a checked surface sample and `H` an assumed depth. Record XYZ and the reason or sample reference. Leave the triangulation fields blank. A nearby point through a hole, on a reflection or behind an object may be unrelated.

Keep a separate per-view table for calculated projections, frames actually checked, visible feature, object only, occluded, uncertain and uninspected. Store a model version, object path, part bounds and any sampled render surface separately. On a knob, the centre of the front face and the centre of the whole outline can differ. State which one was marked. Where three or more distinct working groups exist, omit one group at a time, predict it and inspect the differences. With two groups, explicitly note the missing predictive test. A small residual alone cannot establish depth, identity or visibility.

## Reconcile the scene

At blockout, after major changes and after reopening, [repeat discovery and record additions](item-discovery.md). Look for unexplained silhouettes and [local residuals](part-audit.md#locate-discrepancies-in-3d), including low-error regions, small props and surfaces hidden by larger objects. Record visible candidates before looking up their IDs. Check for shadows, reflections and misregistration. Add later discoveries to a new register revision. Preserve the previous sealed folder, edit a copy without its seal, review the changes, seal it and use it as the active register. Update affected observations, decisions, links and index. Retain original IDs in historical logs. Log only changes actually checked per item.

For a numerical cross-check use a JSON array of leads, one per sighting. Give native pixel boxes [left, top, right, bottom] with exclusive right and bottom, and omit the ID for unexplained regions. This supplements the existing photo points. It does not grant research clearance.

```json
[{"view":"v1","box":[55,30,85,90],"label":"cup","id":"cup-a"},
 {"view":"v1","box":[90,70,115,89],"label":"small dark object"}]
```

Set the custom string property `inventory_id` on each associated Blender object or supply an ID-to-name-list JSON mapping (also accepts the existing audit manifest's `parts`). A single ID may own many names. Inspect combined meshes and procedural instances separately. The export counts a collection instance as one placement and includes hidden geometry, lights and assembly parents with scene content. Tag components explicitly. Parent links do not cover untagged children. Review helpers and intentional exclusions.

```sh
blender --background --disable-autoexec scene.blend --python-exit-code 2 --python "$SKILL_DIR/scripts/research/blender_inventory.py" -- research/reopened
python "$SKILL_DIR/scripts/research/inventory_review.py" --out research/coverage/v1 audit sweep.json --scene research/reopened/scene.json --parts research/reopened/mapping.json
```

For explicit coverage, wrap the array as `{"checked_views":["v1","v2"],"leads":[...]}`. List only inspected views, including those with no discoveries. Unchecked eligible views then flag gaps. With an array alone, checked coverage is unknown and `fit_views_without_leads` only counts absent sightings. Group counts rely on distinct registered source paths and the supplied angle groups. Check duplicate files with different names separately.

Use a fresh output folder. Omit both scene arguments before modeling. For revisions pass `--previous path/to/old/register`. Explain every retired ID with `--merges merges.json`, for example `{"cup-b":{"into":"cup-a","reason":"same chip and support in both views"}}`. Keep exclusions in the inventory. Review exact-box duplicate hints and possible cross-view duplicates manually.

Link the generated report.md from the research index. It links inventory.md, unmatched.csv and report.json. Distinguish counts of items, parts and groups, working angle support, unmatched photo leads, missing model links and unassigned scene objects. Report product identification, actual modeling and visual verification separately. Scene links only check object names. Even full linkage cannot establish photo recall. Measure recall only against a separately annotated sample, counting each physical item once. Exit 1 flags review gaps, 2 invalid input, 0 no detected gaps in the supplied scope. An unswept view can still reveal new items.
