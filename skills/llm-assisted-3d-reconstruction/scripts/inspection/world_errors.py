"""Localize residuals on visible Blender surfaces. Missing geometry has no XYZ."""

import hashlib
from collections import defaultdict

import numpy as np
from scipy import ndimage as ndi

from inspection.compare_views import visible_outline


def load_positions(path, ids, view_key):
    with np.load(path, allow_pickle=False) as data:
        if data["ids_sha256"].item() != hashlib.sha256(ids.astype("<u2")).hexdigest():
            raise ValueError(f"{path}: positions and ID pass differ")
        if data["view_key"].item() != view_key:
            raise ValueError(f"{path}: position view or camera differs")
        xyz = data["xyz"]
    mapped = ids > 0
    if xyz.shape != (np.count_nonzero(mapped), 3) or not np.isfinite(xyz).all():
        raise ValueError(f"{path}: expected finite XYZ for each mapped pixel")
    result = np.full((*ids.shape, 3), np.nan, dtype=np.float32)
    result[mapped] = xyz
    return result


class WorldErrors:
    def __init__(self, size):
        if not np.isfinite(size) or size <= 0:
            raise ValueError("world cell size must be finite and positive")
        self.size = size
        self.cells = defaultdict(lambda: defaultdict(dict))
        self.views = defaultdict(int)
        self.unlocated = defaultdict(list)

    def _record(self, row, labels, xyz, metrics):
        if not len(xyz):
            return
        coords = np.floor(xyz.astype(float) / self.size)
        if not np.isfinite(coords).all() or np.any(np.abs(coords) >= 2**62):
            raise ValueError("Choose a larger world cell size")
        bins = np.column_stack((labels, coords.astype(np.int64)))
        unique, inverse = np.unique(bins, axis=0, return_inverse=True)
        for kind, weights in metrics.items():
            mass = np.bincount(inverse.ravel(), weights=weights)
            cells = self.cells[row["role"]][kind]
            for i in np.flatnonzero(mass > 0):
                key = tuple(map(int, unique[i]))
                value = float(mass[i])
                item = cells.setdefault(key, [0., 0, set(), 0., None])
                item[0] += value
                item[1] += 1
                item[2].add(row["group"])
                if value > item[3]:
                    item[3:] = value, row["id"]

    def appearance(self, row, xyz, ids, photo, render, valid, similarity, support, colors):
        if not valid.any():
            return
        self.views[row["role"]] += 1
        take = valid & (ids > 0)
        # Windowed SSIM can leak onto neighbors. Keep direct RGB error separate.
        rgb = photo[take].astype(np.int16) - render[take]
        pixels = int(valid.sum())
        scores = {"rgb_mae": np.abs(rgb).mean(axis=1) / (255 * pixels)}
        scores.update(delta_e_ok=colors[4][take] / pixels,
                      abs_delta_l=np.abs(colors[0][take]) / pixels,
                      ab_distance=colors[3][take] / pixels)
        if support.any():
            scores["ssim_loss"] = np.where(support[take], np.maximum(0, 1 - similarity[take]), 0) / support.sum()
        self._record(row, ids[take], xyz[take], scores)

    def contour(self, row, xyz, index, name, ref, model, valid):
        # Normalize by the visible union so the two masses sum to 1 - IoU.
        union = int(((ref | model) & valid).sum())
        if not union:
            return
        extra = model & ~ref & valid
        n = int(extra.sum())
        if n:
            self._record(row, np.full(n, index), xyz[extra], {"excess": np.full(n, 1 / union)})
        missing = ref & ~model & valid
        n = int(missing.sum())
        if not n:
            return
        edge = visible_outline(model, valid)
        if not edge.any() or not (model & ref & valid).any():
            self.unlocated[row["role"]].append(dict(view=row["id"], part=name, missing_px=n))
            return
        # A nearby visible edge is a review hint, never a reconstructed missing surface.
        nearest = ndi.distance_transform_edt(~edge, return_distances=False, return_indices=True)
        points = xyz[tuple(nearest[:, missing])]
        self._record(row, np.full(n, index), points, {"missing_near_edge": np.full(n, 1 / union)})

    def regions(self, cells, labels, views):
        order = sorted(cells, key=lambda key: (-cells[key][0], key))
        repeated = [key for key in order if len(cells[key][2]) >= 2]
        regions = []
        for key in dict.fromkeys(order[:10] + repeated[:10]):
            name, objects = labels[key[0]]
            mass, count, groups, _, example = cells[key]
            regions.append(dict(part=name, objects=objects,
                                min_xyz=[x*self.size for x in key[1:]],
                                max_xyz=[(x+1)*self.size for x in key[1:]],
                                mean_contribution=mass/views, views=count,
                                groups=len(groups), example_view=example))
        return regions

    def report(self, parts):
        if not self.views:
            raise ValueError("No supported views with render_positions")
        labels = {spec["index"]: (name, spec.get("objects", [])) for name, spec in parts.items()}
        result = {}
        for role, views in self.views.items():
            regions = {kind: self.regions(cells, labels, views) for kind, cells in self.cells[role].items()}
            result[role] = dict(measured_views=views, regions=regions, unlocated=self.unlocated[role])
        return dict(frame="Blender world", cell_size=self.size, by_role=result)
