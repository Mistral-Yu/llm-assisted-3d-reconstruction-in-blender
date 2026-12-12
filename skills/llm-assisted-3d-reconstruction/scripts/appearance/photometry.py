"""Small bounded fits in linear RGB. The optional display response never changes scene data."""
from dataclasses import dataclass, fields

import numpy as np
from scipy.optimize import least_squares


Y = np.array([0.2126, 0.7152, 0.0722])
IDENTITY = {"model": "identity", "gain": 1., "white_balance": [1., 1., 1.]}


def decode(rgb):
    x = np.asarray(rgb, dtype=np.float32) / 255
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def encode(rgb):
    x = np.clip(rgb, 0, 1)
    return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)


def _curve(x, knots, values):
    # Extend the outer slopes to keep black at zero without a flat toe.
    i = np.clip(np.searchsorted(knots, x) - 1, 0, len(knots) - 2)
    t = (x - knots[i]) / (knots[i + 1] - knots[i])
    return values[i] + t * (values[i + 1] - values[i])


def forward(linear, response):
    """Linear scene RGB to display-linear RGB; gain is separate from any known per-view EV."""
    rgb = np.maximum(linear, 0) * response["white_balance"]
    if "knots" not in response:
        return rgb * response["gain"]
    y = np.maximum(rgb @ Y, 1e-12)
    mapped = _curve(np.log2(y), np.asarray(response["knots"]), np.asarray(response["values"]))
    return rgb * (np.exp2(mapped) / y)[..., None]


@dataclass
class Samples:
    rgb: np.ndarray
    photo: np.ndarray
    view: np.ndarray
    frame: np.ndarray
    fit: np.ndarray
    material: np.ndarray
    diffuse: np.ndarray
    basis: np.ndarray

    def select(self, keep):
        return Samples(*(getattr(self, f.name)[keep] for f in fields(self)))

    def supported(self):
        return len(np.unique(self.view[self.fit])) >= 2 and self.fit.sum() >= 24 and (~self.fit).sum() >= 8

    def weights(self):
        _, indices, counts = np.unique(self.view, return_inverse=True, return_counts=True)
        return np.sqrt(len(indices) / (len(counts) * counts[indices]))


def _solve(func, start, bounds, data, prior):
    weight = data.weights()
    # Mean per view. Robust scale in log2 units limits the effect of photo/geometry mismatches.
    def residual(params):
        delta = func(params).reshape(len(weight), -1)
        # Soft-L1 only on measurements; do not downweight the stabilizing prior as the data grows.
        delta *= np.sqrt(2 / (1 + np.hypot(1, delta / .30)))
        return np.r_[(delta * weight[:, None]).ravel() / np.sqrt(delta.size), prior(params)]
    result = least_squares(residual, start, bounds=bounds, max_nfev=120)
    if not result.success or not np.isfinite(result.x).all():
        raise ValueError("Fit did not converge")
    return result.x


def _error(rgb, target):
    return np.log2(np.maximum(rgb, 0) + .002) - np.log2(target + .002)


def scores(data, rgb, response, linear=False):
    """Compare exactly the same patch support before and after each proposal."""
    out = forward(rgb, response)
    delta = np.abs(_error(out @ Y, data.photo @ Y))
    distance = (np.abs(_error(out, data.photo)) if linear else
                np.abs(encode(out) - encode(data.photo)) * 255)
    result = {}
    for key in np.unique(data.view):
        keep = data.view == key
        result[str(key)] = dict(rgb=float(distance[keep].mean()), log_y=float(delta[keep].mean()),
                                count=int(keep.sum()))
    return result


def mean(report, metric):
    return float(np.mean([row[metric] for row in report.values()]))


def improves(before, after, metric="rgb", gain=.015):
    """Require a useful average gain, with no large regression in a check view."""
    if not before or before.keys() != after.keys():
        return False
    base = mean(before, metric)
    return (base > 1e-5 and mean(after, metric) < base * (1 - gain)
            and all(after[k][metric] <= max(before[k][metric] * 1.08, before[k][metric] + base * .02)
                    for k in before))


def stable_luminance(before, after, average=1.03):
    """An improved RGB average cannot hide a severe luminance regression in one check view."""
    return (bool(before) and before.keys() == after.keys()
            and mean(after, "log_y") <= average * mean(before, "log_y") + .001
            and all(after[k]["log_y"] <= before[k]["log_y"] * 1.08 + .005 for k in before))


def _tone(data, count):
    x = np.log2(np.maximum(data.rgb @ Y, 1e-10))
    y = np.log2(data.photo @ Y)
    shift = float(np.clip(np.median(y - x), -12, 12))
    if count == 1:
        d = _solve(lambda p: x + p[0] - y, [shift], (-16, 16), data, lambda p: [])
        return dict(IDENTITY, model="gain", gain=float(2 ** d[0]))
    left, right = np.quantile(x, [.01, .99])
    if right - left < (1 if count == 2 else 3):
        return None
    knots = np.linspace(left, right, count)
    # Preserve the robust within-view brightness range when imperfect correspondence
    # would otherwise reward a flat tone curve.
    ranges = [np.quantile(np.stack([x[data.view == k], y[data.view == k]]),
                          [.05, .95], axis=1).T for k in np.unique(data.view)]
    anchors, targets = np.median(ranges, axis=0)
    pivot = float(np.median(x))
    widths = np.diff(knots)
    def values(params):
        v = np.r_[0., (widths * params[1:]).cumsum()]
        return v - np.interp(pivot, knots, v) + pivot + params[0]
    params = _solve(lambda p: _curve(x, knots, values(p)) - y, [shift] + [1.] * (count - 1),
                    ([-16, .65] + [.25] * (count - 2), [16] + [1.5] * (count - 1)), data,
                    lambda p: np.r_[.11 * (p[1:] - 1), .16 * np.diff(p[1:]),
                                    .40 * (_curve(anchors, knots, values(p)) - targets)])
    return dict(model="contrast" if count == 2 else "curve", white_balance=[1., 1., 1.],
                knots=knots.tolist(), values=values(params).tolist())


def response_fit(samples, tone=False, white_balance=False, linear=False):
    if linear and tone:
        raise ValueError("Scene-linear comparisons must not estimate a display curve")
    train, check = samples.select(samples.fit), samples.select(~samples.fit)
    best = IDENTITY
    reports = {"identity": scores(check, check.rgb, best, linear)}
    if not samples.supported():
        return best, reports
    for count in ([1, 2, 5] if tone else [1]):
        proposed = _tone(train, count)
        if proposed is None:
            continue
        report = scores(check, check.rgb, proposed, linear)
        reports[proposed["model"]] = report
        old = reports[best["model"]]
        if improves(old, report, "log_y", .02) and improves(old, report, "rgb", -.01):
            best = proposed
    if white_balance:
        def balance(p):
            return dict(best, model=best["model"] + "+wb", white_balance=[2.**float(p[0]), 1., 2.**float(p[1])])
        params = _solve(lambda p: _error(forward(train.rgb, balance(p)), train.photo),
                        [0., 0.], (-.5, .5), train, lambda p: .12 * p)
        candidate = balance(params)
        report = scores(check, check.rgb, candidate, linear)
        reports[candidate["model"]] = report
        old = reports[best["model"]]
        if improves(old, report) and stable_luminance(old, report, 1.02):
            best = candidate
    return best, reports


def fit_component(samples, response, kind, linear=False):
    """Fit positive powers or diffuse color ratios, holding display and all other terms fixed."""
    if not samples.supported():
        return None, {"reason": "insufficient independent patches"}
    train, check = samples.select(samples.fit), samples.select(~samples.fit)
    is_light = kind == "lights"
    if is_light:
        basis = train.basis.reshape(len(train.rgb) * 3, -1)
        norms = np.linalg.norm(basis, axis=0)
        if (len(norms) == 0 or len(norms) >= len(train.rgb) or np.min(norms) < 1e-4 * np.linalg.norm(train.rgb)
                or np.linalg.cond(basis / norms) > 300):
            return None, {"reason": "weak or inseparable light groups"}
        if np.linalg.norm(train.rgb - train.basis.sum(-1)) < .01 * np.linalg.norm(train.rgb):
            return None, {"reason": "keep a visible reference light fixed"}
    count = train.basis.shape[-1] if is_light else 3
    def predict(data, ratios):
        offset = data.basis @ (ratios - 1) if is_light else data.diffuse * (ratios - 1)
        return np.maximum(data.rgb + offset, 0)
    def residual(p):
        rgb = forward(predict(train, np.exp2(p)), response)
        # Calibrated RGB preserves chromatic evidence that luminance alone discards.
        return _error(rgb, train.photo)
    limit = 1.6 if is_light else .72
    damping = .022 if is_light else .075
    ratios = np.exp2(_solve(residual, np.zeros(count), (-limit, limit), train, lambda p: damping * p))
    before = scores(check, check.rgb, response, linear)
    after = scores(check, predict(check, ratios), response, linear)
    record = dict(before=before, predicted=after, ratios=ratios.tolist())
    accept = improves(before, after) and stable_luminance(before, after)
    return ratios.tolist() if accept else None, record
