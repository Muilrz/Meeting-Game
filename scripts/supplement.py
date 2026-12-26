"""Supplement to formal_synthesis.py. Reads only released data. No network."""
import argparse
from pathlib import Path
import numpy as np
import pandas as pd

import formal_synthesis as fs
import analyze_direct_v1 as da

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results' / 'supplement'
sa = fs.sa


def paired_paths(cells):
    frames, checks, states, margins = [], [], [], []
    for (batch, info, k, g), d in sorted(cells.items()):
        x = d.copy()
        x['early'] = x.met & ~x.needed
        x['miss'] = ~x.met & x.needed
        x['valid'] = 4*(~x.forced).astype(int)
        grouped = x.groupby('path')
        t = grouped[['output','met','n_yes','valid','early','miss','needed','loss','early_loss','miss_loss']].sum()
        t['rounds'] = grouped.size()
        frames.append(t.assign(info=info,k=k,goal=g).reset_index())
        if k != 2:
            continue
        eligible = x.loc[~x.forced].copy()
        eligible['state'] = eligible.issues.map(lambda s: '-'.join(map(str,sorted(s,reverse=True))))
        a = eligible.groupby('state').agg(rounds=('path','size'), meetings=('met','sum'),
                early=('early','sum'), missed=('miss','sum'), loss=('loss','sum'))
        a['share'] = a.loss/a.loss.sum()
        states.append(a.assign(info=info,goal=g).reset_index())
        for j in range(5):
            a = eligible[eligible.n_yes==j]
            margins.append(dict(info=info,goal=g,yes=j,rounds=len(a),needed=int(a.needed.sum()),
                                met=int(a.met.sum()),loss=a.loss.sum()))
    df = pd.concat(frames,ignore_index=True)
    assert len(df)==540 and df.valid.sum()==106436
    def pick(info,k,g):
        return df.loc[(df['info']==info)&(df.k==k)&(df.goal==g)].set_index('path').sort_index()
    def compare(name,a,b,metric):
        delta = a[metric].astype(float)-b[metric]
        assert a.rounds.equals(b.rounds)
        den = a.rounds
        leave = (delta.sum()-delta)/(den.sum()-den)
        draw = (sa.W @ delta.to_numpy())/(sa.W @ den.to_numpy())
        checks.append(sa.ci(draw,contrast=name,metric=metric,positive=int((delta>1e-9).sum()),
                 negative=int((delta< -1e-9).sum()),equal=int((delta.abs()<=1e-9).sum()),
                 leave_one_min=leave.min(),leave_one_max=leave.max(),equal_path=(delta/den).mean()))
    for i in ['private','public']:
        for g in 'SNT':
            for k in (1,4):
                compare(f'{i} {g} K2-K{k}',pick(i,2,g),pick(i,k,g),'output')
        for metric in ['output','early_loss','miss_loss','loss']:
            compare(i+' K2 T-S',pick(i,2,'T'),pick(i,2,'S'),metric)
        compare(i+' K2 N - K1 T',pick(i,2,'N'),pick(i,1,'T'),'output')
    for g in 'SNT':
        for k in (1,2,4):
            compare(f'public-private {g} K{k}',pick('public',k,g),pick('private',k,g),'output')
    return dict(paths=df, path_diagnostics=pd.DataFrame(checks), k2_states=pd.concat(states,ignore_index=True),
                votes_by_count=pd.DataFrame(margins))


def choices():
    x,_ = da.audit(da.RUN,da.questions(),661900)
    b,_ = da.audit(da.RUN2,da.boundary(),da.SEED)
    p,_ = da.audit(da.RUN3,da.reordered(),da.SEED3)
    assert len(x)+len(b)+len(p)==1128
    assert pd.concat([x,b,p]).response_digest.is_unique
    rows=[]
    for name,d,mask in [('original',x,x.kind=='trade'),('boundary',b,(b.cost==0)&(b.gain>0)),('position',p,p.kind=='trade')]:
        rows.append(dict(task=name,total=len(d),eligible=int(mask.sum()),pro_peer=int(d.loc[mask,'peer'].sum())))
    return pd.DataFrame(rows)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify',action='store_true')
    parser.add_argument('--theory',action='store_true',help='Recompute all 39 equilibrium rows, two workers')
    args=parser.parse_args()
    tables={'choice_counts':choices()}
    cells={}
    for name in [*fs.ei.CURRENT,fs.SUPPLEMENT]:
        for folder in sorted((ROOT/'data/raw'/(name+'_v1')).glob('*/*')):
            if not folder.is_dir():
                continue
            d=pd.DataFrame(sa.read_cell(('new',folder.parent.name.split('-')[1],folder)))
            d['n_yes']=d.votes.map(sum)
            d['loss']=d.early_loss+d.miss_loss
            cells.update(sa.by_cell(d))
    assert len(cells)==18
    tables.update(paired_paths(cells))
    if not args.verify:
        OUT.mkdir(exist_ok=True)
    for name,t in tables.items():
        path=OUT/(name+'.csv')
        if args.verify:
            pd.testing.assert_frame_equal(t,pd.read_csv(path),check_dtype=False,atol=2e-6,rtol=2e-6)
        else:
            t.to_csv(path,index=False,float_format='%.9f',lineterminator='\n')
        print(name,len(t),flush=True)
    if args.theory:
        from concurrent.futures import ProcessPoolExecutor
        theory=pd.read_csv(ROOT/'results/or4ai_story/rational.csv')
        jobs=list(theory[['k','info','p','decay']].itertuples(index=False,name=None))
        with ProcessPoolExecutor(max_workers=2) as pool:
            actual=pd.DataFrame(pool.map(sa.equilibrium_row,jobs))
        for col in ['value_ratio','output','efficiency','meet_rate','fb_meet_share_ge2_affected',
                    'fb_meet_share_ge3_affected','fb_meet_share_ge4_affected']:
            np.testing.assert_allclose(actual[col],theory[col],atol=2e-6)
        print('theoretical values checked:',len(actual))


if __name__=='__main__':
    main()
