"""Checks for the private two-vote supplement. No network or model responses needed."""
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import formal_synthesis as fs
from meeting_game.episode import draw_episode
from meeting_game.runner import specs_from_config


def test_private_k2_design():
    def config(name):
        return yaml.safe_load((ROOT / 'configs' / (name + '.yaml')).read_text(encoding='utf8'))

    extra = config(fs.SUPPLEMENT)
    assert extra['conditions'] == [['K2', 'private']]
    assert extra['episodes'] == 30 and extra['interleave'] and extra['require_cost_pause']
    for name in fs.ei.CURRENT:
        original = config(name)
        assert original['run_id'] != extra['run_id']
        for key in ('base_seed', 'model', 'effort', 'memory', 'env', 'prompt_versions', 'episodes', 'quiz_repeats'):
            assert extra[key] == original[key]
    specs = specs_from_config(extra)
    assert len(specs) == 3
    assert len({s.episode_path(e) for s in specs for e in range(30)}) == 90
    lengths = [draw_episode(extra['base_seed'], e, 4, .98).length for e in range(30)]
    assert lengths[4] == 1 and sum(lengths) == 1719


def test_private_contrasts_pair_full_paths():
    # Path zero is longer. All conditions share a path effect that should cancel.
    cells = {}
    path = np.array([0, *range(30)])
    for info in ('public', 'private'):
        for k in (1, 2, 4):
            for g in 'SNT':
                x = path / 100 + (info == 'public') * .25
                if k == 2:
                    x = x + (path == 0) + (g == 'T') * .5
                cells['new', info, k, g] = pd.DataFrame(dict(path=path, output=x, loss=2-x))
    df = fs.private_k2_contrasts(cells).set_index(['contrast', 'metric', 'weight'])
    assert len(df) == 56 and df.index.is_unique
    for metric in ('output', 'loss_reduction'):
        r = df.loc['K2-K1|private|N', metric, 'rounds']
        assert r.estimate == pytest.approx(2/31)
        assert df.loc[('K2-K1|private|N', metric, 'episodes'), 'estimate'] == pytest.approx(1/30)
        for name, delta in [('public-private|K2|N', .25), ('span K4 - span K2 |private', -.5)]:
            np.testing.assert_allclose(df.loc[name, metric, 'rounds'], delta)
