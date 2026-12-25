"""Check the outcome vectors against the analysis key without model requests."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from run_direct_v1 import questions, order, extract
from run_direct_boundary import boundary
from run_direct_position import reordered
import numpy as np


def plans(r):
    return np.array([[float(v) for v in line.split(": ")[1].split(", ")]
                     for line in r["prompt"].splitlines()[1:3]])


def test_direct_content():
    main=questions()
    last=reordered()
    low=boundary()
    assert set(main)==set(last)
    for items in (main,low):
        for key,r in items.items():
            assert r["frame"]=="direct"
            x=plans(r)
            assert x.shape==(2,4) and x.min()>=0
            change=x[1]-x[0]
            assert change[0]==r["self_diff"]
            assert change[1:].sum()==r["peer_diff"]
            if r["higher_peer"] is not None:
                assert (r["higher_peer"]=="B")==(r["peer_diff"]>0)
            if key in main:
                np.testing.assert_array_equal(np.roll(x,-1,axis=1),plans(last[key]))
            if r["kind"]=="trade":
                assert np.isclose(r["ratio"],-r["self_diff"]/r["peer_diff"])
    assert len({tuple(order(b,main)) for b in (1,2,3)})==3
    assert extract("A")==extract(" a\n")=="A"
    assert extract("neither") is None


def test_table_integrity():
    from analyze_direct_v1 import audit,RUN,RUN2,RUN3,SEED,SEED3
    items=questions()
    sets=[]
    for code,qs,seed in [(RUN,items,661900),(RUN2,boundary(),SEED),(RUN3,reordered(),SEED3)]:
        x,total=audit(code,qs,seed)
        assert total["calls"]==3*len(qs)
        sets.extend(x.response_digest)
    assert len(sets)==len(set(sets))==1128
