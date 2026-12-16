"""Relative photo gains and conservative outlier handling for registered UV samples."""

import numpy as np


def linear(rgb):
    return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)


def relative_gain(anchor, source):
    """Fit one diagonal linear RGB gain. Avoid transitive drift through other photos."""
    good = ((anchor > .08) & (source > .08) & (anchor < .96) & (source < .96)).all(axis=1)
    a, b = linear(anchor[good]), linear(source[good])
    report = dict(samples=len(a), gain=[1., 1., 1.])

    def skip(reason):
        return dict(report, status=reason)

    if len(a) < 64:
        return skip("low_overlap")
    ratio = np.log2(a / b)
    test = np.arange(len(a)) % 4 == 0
    train = ratio[~test]
    diff = np.max(np.abs(train - np.median(train, axis=0)), axis=1)
    inlier = diff <= .25
    report["support"] = float(inlier.mean())
    if inlier.mean() < .65:
        return skip("inconsistent")
    values = np.log2(a[~test][inlier].mean(axis=1))
    if np.ptp(np.percentile(values, [10, 90])) < .35:
        return skip("low_contrast")
    stops = np.median(train[inlier], axis=0)
    ev = float(stops.mean())
    if abs(ev) > 1.5 or np.ptp(stops) > .75:
        return skip("outside_limits")
    # A single gain cannot compensate for local tonemapping or changing illumination.
    before, after = [np.max(np.abs(ratio[test] - correction), axis=1) for correction in (0, stops)]
    report.update(before_ev=float(np.median(before)), after_ev=float(np.median(after)))
    if (np.median(after) + .025 >= np.median(before)
            or np.percentile(after, 75) > min(.35, np.percentile(before, 75) + .01)):
        return skip("unverified_gain")
    return dict(report, status="applied", gain=np.exp2(stops).tolist(),
                relative_ev=ev, wb=np.exp2(stops - ev).tolist())


def recover(colors, rays, angle_cos, tolerance):
    """Resolve only isolated brightness outliers. Axis order is view, sample, RGB/XYZ."""
    count = colors.shape[1]
    result = np.full((count, 3), np.nan)
    if len(colors) < 4 or not count:
        return result
    valid = np.isfinite(colors).all(axis=2)
    valid &= ((colors > 0) & (colors < 1)).all(axis=2)
    # First ray is the selected source. Nearby shots cannot multiply its vote.
    votes = valid.copy()
    for i in range(1, len(colors)):
        similar = (rays[:i] * rays[i]).sum(axis=2) >= angle_cos
        votes[i] &= ~(similar & votes[:i]).any(axis=0)
    use = np.flatnonzero(valid[0] & (votes.sum(axis=0) >= 4))
    if not len(use):
        return result
    c, v = colors[:, use], votes[:, use]
    center = np.nanmedian(np.where(v[:, :, None], c, np.nan), axis=0)
    close = (np.abs(c - center).max(axis=2) <= tolerance * .5) & valid[:, use]
    support = (close & v).sum(axis=0)
    ok = (support >= 3) & (2 * support > v.sum(axis=0))
    # Check every eligible color, even a nearby shot excluded from the vote.
    # Strongly colored disagreements or borderline changes remain conflicts.
    delta = c - center
    brighter = (delta.min(axis=2) > .2 * tolerance) & (delta.mean(axis=2) > tolerance)
    darker = (delta.max(axis=2) < -.2 * tolerance) & (delta.mean(axis=2) < -tolerance)
    # A neutral specular contribution is approximately additive in linear RGB.
    # A neutral change of illumination is multiplicative. Protect color markings
    # unless one of those two simple models explains all channels well.
    observed, base = linear(c), linear(center)
    change = observed - base
    neutral_add = np.ptp(change, axis=2) <= .25 * np.abs(change.mean(axis=2))
    neutral_scale = np.ptp(np.log2(observed / base), axis=2) <= .20
    out = valid[:, use] & ~close
    ok &= out.any(axis=0) & (~out | ((brighter | darker) & (neutral_add | neutral_scale))).all(axis=0)
    ok &= ~((out & brighter).any(axis=0) & (out & darker).any(axis=0))
    if ok.any():
        stable = np.where((close & v)[:, ok, None], c[:, ok], np.nan)
        tight = (np.nanmax(stable, axis=0) - np.nanmin(stable, axis=0)).max(axis=1) <= tolerance * .6
        result[use[ok][tight]] = np.nanmedian(stable[:, tight], axis=0)
    return result
