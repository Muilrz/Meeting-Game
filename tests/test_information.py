"""Offline regression tests for the PC/PP factorial analysis."""
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import estimate_information as analysis
import check_information as checks


@pytest.fixture(scope="module")
def grid():
    return analysis.ReducedSpace()


def test_design():
    current = list(analysis.sources(analysis.CURRENT))
    assert len(current) == len(set(s.episode_path(e) for s,e in current)) == 360
    assert {s.info for s,_ in current} == {"private","public"}
    assert {s.rule for s,_ in current} == {"PC","PP"}
    assert {s.base_seed for s,_ in current} == {30000}
    assert len({s.env for s,_ in current}) == 1


@pytest.mark.parametrize("private",[True,False])
def test_symmetric_dp_matches_full(grid,private):
    dp=analysis.dp
    q=np.random.default_rng(32).uniform(.05,.95,len(grid.keep))
    q[grid.tau==0]=0
    pr=grid.full
    full=q[grid.inverse]
    dpi,dw=dp.gains(pr,dp.evaluate(pr,full))
    if private:
        occ=dp.occupancy(pr,full)
        dpi=dp.private_average(pr,dpi,occ)
        dw=dp.private_average(pr,np.broadcast_to(dw,dpi.shape),occ)[0]
    np.testing.assert_allclose(grid.values(q,private)[grid.inverse],
                               np.column_stack((dpi[0],dw-dpi[0])),atol=1e-9)


def test_formal_reproduction_and_private_mask(grid):
    d=analysis.get_votes(analysis.CURRENT)
    model=analysis.Analysis(d, grid)
    p=model.estimate(np.ones(30))
    # Faculty replication package: the 360 current PC/PP games, no historical logs.
    expected = {"private": 0.370044232, "public": 0.869782420, "both": 0.577911500}
    for scope, value in expected.items():
        assert p[scope,"N"]["alpha"] == pytest.approx(value,abs=2e-6)
    d.loc[d["info"]=="private",["x1","x2","x3"]]=5
    after=analysis.Analysis(d,grid).estimate(np.ones(30))
    for key in p:
        assert p[key]["alpha"] == pytest.approx(after[key]["alpha"],abs=1e-10)


def test_contrasts():
    x={(i,k,g): np.array([float(k) + (3 if i=="public" and g=="N" else 0)])
       for i in ("public","private") for k in (1,4) for g in analysis.GOALS}
    result=checks.contrasts(x)
    assert result["public-private","1","N-S"][0] == 3
    assert result["public-private","4","T-N"][0] == -3
    assert result["public-private","PC-PP","S"][0] == 0
    assert result["public-private","1","publicN-privateT"][0] == 3
