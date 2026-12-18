"""Check the numerical fits with controlled ground truth and no external dataset."""
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from skill_paths import SKILL_SCRIPTS

TOOLS = SKILL_SCRIPTS / "appearance"
sys.path.insert(0, str(SKILL_SCRIPTS))
from appearance.fit_appearance import compare_checks, display, exposure_trial, main, photo, pool, roughness, views
from appearance.observations import registered
from appearance.ordinal import bracket_order, fit_order
from appearance.photometry import (IDENTITY, Samples, decode, encode, fit_component, forward,
                        improves, response_fit, stable_luminance)


def observations(light=True, gamma=1., scale=1., shift=True, seed=90):
    rand = np.random.default_rng(seed)
    frame = np.repeat(np.arange(5), 180)
    ids = rand.integers(1, 4, len(frame))
    if light:
        basis = rand.uniform(.01, .21, (len(frame), 3, 2))
        rgb = rand.uniform(.04, .18, (len(frame), 3)) + basis.sum(-1)
        ratios = np.array([.69, 1.52])
        target = rgb + basis @ (ratios - 1)
    else:
        basis = np.empty((len(frame), 3, 0))
        rgb = rand.uniform(.04, .56, (len(frame), 3))
        ratios = np.array([1.23, .82, 1.1])
        target = rgb + (ids == 1)[:, None] * .9 * rgb * (ratios - 1)
    target = (target if shift else rgb) ** gamma
    return Samples(rgb * scale, target, frame, frame, frame < 3, ids,
                   .9 * rgb * scale, basis * scale), ratios


class Recovery(unittest.TestCase):
    def test_light_support_uses_fit_groups_and_retains_remainder(self):
        from appearance.fit_appearance import light_support
        s, _ = observations()
        s.rgb[:] = 1
        s.basis[:] = [.25, .5]
        s.view[:] = 0
        s.basis[~s.fit] = 0
        rows = light_support(s, ["key", "fill"])
        self.assertEqual(rows["0"]["patches"], s.fit.sum())
        self.assertAlmostEqual(rows["0"]["by_light"]["key"], .25)
        self.assertAlmostEqual(rows["0"]["remainder"], .25)

    def test_light_iteration_cap_and_unavailable_checks(self):
        s, _ = observations()
        with patch("appearance.ordinal.np.linalg.solve", return_value=np.array([.001, -.001])):
            change, evidence = fit_order(s, light_names=["key", "fill"])
            self.assertIsNone(change)
            self.assertEqual(evidence["iterations"], 12)
            change, evidence = fit_order(s, light_names=["key", "fill"], diagnose_lights=True)
        self.assertIsNone(change)
        self.assertEqual(evidence["iterations"], 24)
        self.assertEqual(evidence["last_step_ev"], {"key": -.001, "fill": .001})
        s.photo[~s.fit] = .4
        change, evidence = fit_order(s, light_names=["key", "fill"])
        self.assertIsNone(change)
        self.assertIn("insufficient ordered pairs", evidence["reason"])
        self.assertIn("iterations", evidence)

    def test_extended_light_diagnosis_never_proposes_a_change(self):
        s, _ = observations()
        ordinary, base = fit_order(s, light_names=["key", "fill"])
        self.assertIsNotNone(ordinary)
        change, result = fit_order(s, light_names=["key", "fill"], diagnose_lights=True)
        self.assertIsNone(change)
        self.assertEqual(result, base)
        with self.assertRaises(ValueError):
            fit_order(s, material=1, diagnose_lights=True)

    def test_convergence_is_not_acceptance(self):
        s, _ = observations()
        s.photo[~s.fit] = s.rgb[~s.fit]
        change, evidence = fit_order(s, light_names=["a", "b"])
        self.assertIsNone(change)
        self.assertTrue(evidence["fit_improved"])
        self.assertFalse(evidence["checks_passed"])
        self.assertEqual(evidence["reason"], "light check failed")

    def test_hold_identifies_light_without_applying_step(self):
        s, _ = observations()
        s.photo = (s.rgb + s.basis @ np.array([0., 3.])) / 4
        change, details = fit_order(s, light_names=["fill", "rim"])
        self.assertIsNone(change)
        self.assertEqual(details["exceeded"][0]["light"], "rim")
        self.assertGreater(details["exceeded"][0]["attempted_ev"], details["limit_ev"])
        self.assertEqual(set(details["matches_by_view"]), {"0", "1", "2"})

    def test_light_retry_fingerprint_excludes_test_and_tracks_mask(self):
        from appearance.fit_appearance import light_setup
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            active = dict(id="work", registration="verified", role="fit", camera="a",
                          file="pass", photo=str(root/"photo"), exclude=str(root/"mask"))
            held = dict(id="held", registration="verified", role="test", camera="b",
                        file="unread", photo=str(root/"unread"))
            info = dict(views=[active, held], lights=["key", "fill"])
            for f in ("pass", "photo", "mask"):
                (root/f).write_bytes(b"first")
            first = light_setup(root, info, False)
            self.assertEqual(first, light_setup(root, info, False))
            self.assertNotEqual(first, light_setup(root, dict(info, lights=["key"]), False))
            (root/"mask").write_bytes(b"second")
            self.assertNotEqual(first, light_setup(root, info, False))

    def test_calibrated_change_and_fixed_reference(self):
        for light, kind in ((True, "lights"), (False, "base_colors")):
            s, truth = observations(light)
            if not light:
                s = s.select(s.material == 1)
            result, _ = fit_component(s, IDENTITY, kind, True)
            np.testing.assert_allclose(result, truth, atol=.055)
        s, _ = observations()
        s.rgb = s.basis.sum(-1)
        for result, evidence in (fit_component(s, IDENTITY, "lights", True), fit_order(s)):
            self.assertIsNone(result)
            self.assertIn("fixed", evidence["reason"])

    def test_unknown_curve_scale_noise_and_outliers(self):
        for light in (True, False):
            for gamma, scale in ((.53, .001), (1.31, 500.)):
                s, truth = observations(light, gamma, scale)
                rand = np.random.default_rng(982)
                encoded = encode(s.photo) + rand.normal(0, .006, s.photo.shape)
                encoded[::23] = rand.uniform(.1, .9, encoded[::23].shape)
                s.photo = decode(np.rint(np.clip(encoded, 0, 1) * 255))
                values, _ = fit_order(s, None if light else 1)
                np.testing.assert_allclose(values, truth, atol=.12)

    def test_no_shift_or_insufficient_evidence(self):
        for light in (True, False):
            s, _ = observations(light, .7, shift=False)
            self.assertIsNone(fit_order(s, None if light else 1)[0])
        s, _ = observations()
        s.basis[..., 1] = s.basis[..., 0]
        self.assertIsNone(fit_order(s)[0])
        self.assertIsNone(fit_component(s, IDENTITY, "lights", True)[0])
        s.view[s.fit] = 0
        self.assertIsNone(fit_order(s)[0])
        self.assertEqual(response_fit(s, tone=True)[0], IDENTITY)

    def test_roughness_from_highlight_trials(self):
        s, _ = observations()
        s.basis = np.stack([np.roll(s.rgb, 5, axis=0), s.photo], axis=-1)
        self.assertEqual(roughness(s, [.21, .45], IDENTITY, True)[0], .45)
        self.assertEqual(bracket_order(s, [.21, .45])[0], .45)
        s.photo[~s.fit] = s.rgb[~s.fit]
        self.assertIsNone(bracket_order(s, [.21, .45])[0])

    def test_tone_last_monotonic_and_neutral(self):
        s, _ = observations(shift=False)
        s.rgb = np.geomspace(.0008, 2, len(s.rgb))[:, None] * np.ones(3)
        np.random.default_rng(8).shuffle(s.rgb)
        s.photo = .28 * s.rgb ** .76
        original = s.rgb.copy()
        response, _ = response_fit(s, tone=True)
        self.assertIn(response["model"], ("contrast", "curve"))
        x = np.geomspace(.0001, 8., 240)[:, None] * np.ones(3)
        out = forward(x, response)
        self.assertTrue((np.diff(out, axis=0) > 0).all())
        np.testing.assert_array_equal(out[:, 1], out[:, 2])
        np.testing.assert_array_equal(forward(np.zeros((1, 3)), response), np.zeros((1, 3)))
        np.testing.assert_array_equal(s.rgb, original)
        with self.assertRaises(ValueError):
            response_fit(s, tone=True, linear=True)

    def test_gain_once_and_locked_white_balance(self):
        s, _ = observations(shift=False)
        s.photo = s.rgb * .5
        response, _ = response_fit(s, tone=True)
        self.assertEqual(response["model"], "gain")
        self.assertAlmostEqual(response["gain"], .5, places=5)
        np.testing.assert_array_equal(display({"linear": s.rgb}, 2, response), np.rint(255 * encode(s.rgb)))
        s.photo = s.rgb * [.8, 1., 1.16]
        response, _ = response_fit(s, white_balance=True)
        self.assertTrue(response["model"].endswith("+wb"))
        self.assertEqual(response["white_balance"][1], 1.)

    def test_bad_check_cannot_hide_in_average(self):
        before = {"a": dict(rgb=.13, log_y=.165), "b": dict(rgb=.4, log_y=.66)}
        after = {"a": dict(rgb=.125, log_y=.319), "b": dict(rgb=.1, log_y=.17)}
        self.assertTrue(improves(before, after))
        self.assertFalse(stable_luminance(before, after))
        s, _ = observations()
        s.photo[s.frame == 4] = s.rgb[s.frame == 4]
        self.assertIsNone(fit_component(s, IDENTITY, "lights", True)[0])


def row(key, role):
    return dict(id=key, camera="camera " + key, registration="verified", photo=key + ".png", role=role)


class Evidence(unittest.TestCase):
    def test_bracket_is_chosen_on_fit_and_can_only_be_vetoed_on_check(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rows = []
            info = dict(scene_sha256="fixed", display=["AgX", "None", 0.],
                        views=rows, bracket_ev=[-.2, .2])
            for i, role in enumerate(["fit", "fit", "check", "check", "test"]):
                photo = d/f"ref{i}.png"
                rows.append(dict(id=str(i), file=f"{i}.npz", camera=str(i), photo=str(photo),
                                 role=role, registration="verified"))
                if role == "test":
                    continue
                target = np.tile(np.arange(80, dtype=np.uint8), (60, 1)) + 30 + i
                target[:, 30:48] += 60
                Image.fromarray(target).save(photo)
                for suffix, shift in [("", 25), ("-ev0", 0), ("-ev1", 50)]:
                    Image.fromarray(target+shift).save(d/f"{i}{suffix}.png")
            result = exposure_trial(d, info)
            self.assertEqual(result["offset_ev"], -.2)
            self.assertNotIn("4", result["views"])
            for i in [2, 3]:
                # A different offset would win on check. Never re-select from it.
                (d/f"{i}-ev0.png").write_bytes((d/f"{i}-ev1.png").read_bytes())
                (d/f"{i}-ev1.png").write_bytes((d/f"ref{i}.png").read_bytes())
            self.assertIsNone(exposure_trial(d, info)["offset_ev"])
            self.assertEqual(exposure_trial(d, info)["status"], "hold")

    def test_identical_paths_and_group_leakage_even_into_test(self):
        a, b = row("1", "fit"), row("2", "test")
        for other in (dict(b, photo="other/../1.png"), dict(b, camera=a["camera"]), dict(b, group="1")):
            with self.assertRaises(ValueError):
                list(views(dict(views=[a, other])))
        self.assertEqual(len(registered(dict(views=[a, dict(b, registration="visual_only")]))), 1)
        self.assertEqual([v["id"] for v in views(dict(views=[a, b]))], ["1"])

    def test_cache_matches_original_and_invalidates(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            src, mask = d / "photo.png", d / "moving.png"
            item = dict(photo=src, exclude=mask)
            Image.new("L", (50, 50), 0).save(mask)
            Image.new("RGB", (50, 50), (51, 82, 110)).save(src)
            expected, _ = photo(item, (25, 25), False)
            for i in range(2):
                actual, keep = photo(item, (25, 25), False, cache=d / "private")
                np.testing.assert_array_equal(actual, expected)
                self.assertTrue(keep.all())
            Image.new("RGB", (50, 50), (95, 86, 110)).save(src)
            Image.new("L", (50, 50), 255).save(mask)
            current, keep = photo(item, (25, 25), False, cache=d / "private")
            self.assertFalse(keep.any())
            self.assertFalse(np.array_equal(current, expected))
            self.assertEqual(len(list((d / "private").glob("*.npy"))), 2)

    def test_untouched_test_and_native_display_guard(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            v = dict(row("a", "check"), photo=str(d / "src.png"), file="0000.npz")
            info = dict(views=[v, row("b", "test")], step=0)
            Image.new("RGB", (32, 24), (61, 77, 104)).save(v["photo"])
            Image.new("RGB", (32, 24), (61, 77, 104)).save(d / "0000.png")
            rgb = np.full((24, 32, 3), .45)
            np.savez(d / v["file"], linear=rgb, index=np.ones((24, 32), dtype=int), diffuse=rgb)
            s = pool(d, info, "response", False, [])
            self.assertFalse(s.fit.any())
            self.assertFalse(compare_checks(d, info, IDENTITY)["passed"])

    def test_region_cannot_trade_luminance_for_rgb_error(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            other = d / "after"
            other.mkdir()
            data = np.full((80, 80, 3), .25)
            target = d / "ref.npy"
            np.save(target, data)
            old, edited = data.copy(), data.copy()
            old[20:32, 20:32] += [.10, -.03, 0.]
            edited[20:32, 20:32] += [.00, .017, 0.]
            ids = np.zeros(data.shape[:2], int)
            ids[20:32, 20:32] = 1
            np.savez(d / "frame.npz", linear=old, index=ids)
            np.savez(other / "frame.npz", linear=edited)
            entry = dict(row("a", "check"), file="frame.npz", photo=str(target))
            info = dict(views=[entry], materials={"part": 1})
            outcome = compare_checks(d, info, IDENTITY, other, True, ["part"])
            part = outcome["regions"]["part"]
            self.assertTrue(improves(part["before"], part["after"]))
            self.assertFalse(outcome["supported_parts"])
            self.assertFalse(outcome["passed"])

    def test_cli_rejects_bad_order_and_stale_response(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / "passes.json").write_text(json.dumps(dict(scene_sha256="new")))
            proposal = d / "response.json"
            proposal.write_text(json.dumps(dict(scene_sha256="original", stage="response",
                                                 linear=False, status="candidate", response=IDENTITY)))
            for stage, extra in [("base_colors", ["--tone"]), ("lights", ["--response", proposal]),
                                 ("lights", ["--linear", "--diagnose-lights"]),
                                 ("base_colors", ["--diagnose-lights"]),
                                 ("response", ["--linear", "--tone"]), ("preview", ["--response", proposal])]:
                out = d / "out"
                with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()), patch.object(
                        sys, "argv", list(map(str, ["solve", stage, d, out] + extra))):
                    main()
                self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
