# Fit relief on one working quad

Use this optional trial after checking placement and scale. Choose a static surface with shallow relief, e.g. a carved panel or a repeated moulding. Start from the existing **pre-UV rectangular blockout face**. Keep hinges, holes, occlusions and undercuts separate. A single height per surface location cannot model overhangs. For complex returns use multiple reviewed charts or [rebuild](build-model.md#choose-between-repair-and-rebuilding). Skip when the detail is smaller than registration uncertainty.

## Set up a working trial

Use [blender_mesh.py](../scripts/contours/blender_mesh.py)'s exported NPZ camera bundle or a JSON map from camera names to the same records (size, world_to_camera, projection). Use full rectified photos in that exact frame. Inspect the region before marking visibility. Use the original quad's first world-space corner as origin and vectors to its two neighbours as u and v. Their cross product points outwards. Limit is the maximum displacement on either side, in the same units. Keep the perimeter fixed and leave space around the detail.

Example manifest, with one camera per capture group. Assign nearby duplicates the same group. Supply more eligible views when available. Keep final test views sealed. Paths are relative to the manifest.

```json
{
  "cameras": "part.npz", "origin": [0,0,0], "u": [1,0,0], "v": [0,0.5,0],
  "limit": 0.04, "resolution": 192, "planes": 49,
  "views": [
    {"camera":"A","group":"a","role":"fit","registration":"verified","visible":true,"photo":"a.png"},
    {"camera":"B","group":"b","role":"fit","registration":"verified","visible":true,"photo":"b.png"},
    {"camera":"C","group":"c","role":"fit","registration":"verified","visible":true,"photo":"c.png"},
    {"camera":"D","group":"d","role":"review","registration":"verified","visible":true,"photo":"d.png"}
  ]
}
```

- Use 8-bit sRGB, with optional per-view `exclude` mask (same size, white excludes). The helper selects 3–5 fit and 1–3 separate working review views by projected pixel density, angle and coverage. It crops at source resolution. Ensure a few pixels of parallax across the search interval. Sample the long side with 32–512 vertices, with an odd 13–129 depth planes. Subdivide the task if the remaining displacement between steps is too large.
- Plane sweep compares local log-luminance patterns. Two other fit views must support the reference. Ambiguous matches, masked windows and unsupported stereo regions stay unmodified. Inspect the support and check for false matches, especially on repeated texture.
- Only for a verified constant profile, set `"repeat":"u"` or `"v"` along the extrusion. This pools repeated stereo sections. Optional `profile_points` adds a straight sweep from an isolated, verified scan strip. It extends the section across the full width where both halves agree. Do not include hardware or missing ends. Supply separate `check_points` to veto depth regressions. Each cloud is an NPZ with finite working-frame `xyz` rows. Split samples in advance and record their origin. Points from one capture are correlated.
- **Shading is off by default.** Only on a confirmed matte region with known light, uniform albedo and reliable linear response, optionally supply `"shading":{"matte_confirmed":true,"light":[0.6,0,0.8],"gain":0.4,"ambient":0.1,"max_delta":0.001}`. Light points toward the source in local u,v,outward coordinates. Gain and ambient are fixed linear luminance terms in the reference photo. Bound the change to at most one grid pitch. Skip unknown lighting, baked tones, shadows, patina and reflections. This experimental candidate must also beat stereo.

## Inspect a copy

```sh
python "$SKILL_DIR/scripts/scans/local_relief.py" panel.json trial
blender -b blockout.blend --python-exit-code 1 -P "$SKILL_DIR/scripts/scans/blender_relief.py" -- trial preview.blend Panel 0
```

Run the second command only for a preview. Use a new directory and output file. The last arguments name the mesh object and zero-based quad index. Use a plain positive-transform control mesh without modifiers, shape keys, UVs, groups, custom normals or color attributes. The tool subdivides the quad and shared boundary edges in the copy. Toggle **Local relief** from 0 to 1 to see the displacement. Even at 0 the topology has changed. Retain the original. Inspect adjacent n-gons, contacts, silhouette, other camera angles and grazing light before accepting or retopologizing.

A hold writes a report only. A geometric check rejects sub-grid changes, fragmented islands and large grid-scale second differences. Inspect a neutral render for spurious ridges or pits even when the photos agree. The report records source crops, stereo support and review ZNCC (higher is better) over common supported windows, plus chart-depth errors when provided. The working views select candidates and cannot serve as final tests. Scores are local screening heuristics, not physical accuracy. Inspect the patch archive's original and proposed world grids, support, measured offsets and optional section samples (NaN indicates missing data). Keep material and lighting trials separate.
