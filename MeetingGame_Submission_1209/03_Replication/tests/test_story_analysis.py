"""Checks for scripts/story_analysis.py."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

from meeting_game.counterfactual import first_best_reference
from meeting_game.runner import specs_from_config

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("story_analysis", ROOT / "scripts/story_analysis.py")
story = importlib.util.module_from_spec(spec)
spec.loader.exec_module(story)


def test_first_best_matches_project_solver():
    cfg = yaml.safe_load((ROOT / "configs/or4ai_formal_public.yaml").read_text(encoding="utf8"))
    fb = first_best_reference(specs_from_config(cfg)[0].env.config("PC"), 6)
    for x in ([0, 0, 0, 0], [2, 0, 0, 0], [1, 1, 0, 0], [2, 1, 0, 0], [1, 1, 1, 0], [3, 1, 0, 0], [2, 2, 1, 1]):
        assert (story.gain(x) > 1e-9) == fb.prescribes_coordination(x, 1)
        assert story.gain(x) == pytest.approx(fb.gains(x, 1).dw, abs=.01)


def test_losses_recover_expected_output():
    """Mean output = first-best value - mean summed loss, for a noisy non-optimal policy."""
    rng = np.random.default_rng(7)
    out, loss = [], []
    for _ in range(4000):
        x, tau, y, c = np.zeros(4, int), 0, 0., 0.
        for _ in range(rng.geometric(1 - story.DELTA)):
            g = story.gain(x)
            meet = tau > 0 and rng.random() < .05 + .15 * (x > 0).sum()
            if meet:
                c += max(-g, 0)
                x, tau = np.zeros(4, int), 0
            else:
                c += max(g, 0) if tau else 0
                y += (.5 ** x).sum()
                x, tau = x + (rng.random(4) < story.P), tau + 1
        out.append(y)
        loss.append(c)
    gap = np.mean(out) + np.mean(loss) - story.V0
    assert abs(gap) < 3.5 * np.std(np.add(out, loss)) / np.sqrt(len(out))


def test_ratio_uses_paths():
    import pandas as pd
    d = pd.DataFrame(dict(path=[0, 0, 1], a=[1, 0, 1]))
    assert story.ratio(d, "a")[0] == pytest.approx(2 / 3)
