"""Offline tests of the matched choices and independent estimator fits."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from preference_choices import generate, score
from preference_compare import np, pd, fit, expit
from types import SimpleNamespace


def test_balanced_design():
    x=pd.DataFrame(generate())
    assert len(x)==x.id.nunique()==408
    assert x.groupby("block").size().eq(6).all()
    assert x.groupby(["frame","block"])[["self_diff","peer_diff"]].sum().eq(0).all().all()
    t=x[x.kind=="trade"]
    assert np.allclose(-t.self_diff/t.peer_diff,t.ratio)
    assert t.groupby(["frame","ratio"]).size().eq(16).all()
    assert t.groupby(["block","higher_peer"]).self_diff.nunique().eq(1).all()
    for _,f in x.groupby("frame"):
        result=score(f.assign(choice=np.where(f.self_diff>0,"B","A")))
        assert result["status"].startswith("separation")


def test_scale_fit_with_known_coefficients():
    rng=np.random.default_rng(51)
    cell=np.repeat(np.arange(4),120)
    g=rng.normal(size=(len(cell),2))
    first=rng.integers(0,2,len(cell))
    d=SimpleNamespace(cells=[(None,None,cell==j) for j in range(4)],first=first)
    l=np.array([1.1,2.1,1.6,.8])
    y=expit(-.65+.15*cell-.5*first+l[cell]*(g[:,0]+.65*g[:,1]))
    for method in ("public_scale","both_scale"):
        t=fit(d,np.ones(len(cell)),y,g,method)
        np.testing.assert_allclose([t["alpha"],t["public1"],t["public4"]],[.65,1.6,.8],atol=1e-4)
