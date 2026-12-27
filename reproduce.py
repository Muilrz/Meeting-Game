"""Offline entry point for the faculty review copy. Python 3.12. No model requests."""
from pathlib import Path
import argparse
import csv
import hashlib
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def integrity():
    manifest = ROOT / 'SHA256SUMS.txt'
    lines = manifest.read_text(encoding='utf-8').splitlines()
    for line in lines:
        digest, filename = line.split('  ', 1)
        path = ROOT / filename
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise SystemExit('Missing or changed: ' + filename)
    with (ROOT/'results/formal_synthesis/cells.csv').open(encoding='utf8') as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 18
    assert sum(int(r['rounds']) for r in rows) == 30942
    assert sum(int(r['valid_votes']) for r in rows) == 106436
    raw = ROOT / 'data/raw'
    assert {f.name for f in raw.iterdir() if f.is_dir()} == {
        'or4ai_formal_public_v1', 'or4ai_formal_private_v1', 'or4ai_formal_private_k2_v1'}
    assert len(list(raw.rglob('*.jsonl'))) == len(list(raw.glob('or4ai_formal*/*/*/ep*.jsonl'))) == 540
    print(f'Integrity PASS: {len(lines)} files, 18 cells, 540 games, 30942 rounds, 106436 votes.',flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('check','quick','standard','full'),nargs='?',default='standard')
    args=parser.parse_args()
    if not __debug__:
        raise SystemExit('Assertions required. Run Python without -O.')
    integrity()
    if args.mode=='check':
        return
    if sys.version_info[:2] != (3,12):
        raise SystemExit('Install CPython 3.12 and dependencies as described in README.md.')
    env = os.environ.copy()
    for key in ('OPENAI_API_KEY','OPENAI_BASE_URL','PYTHONOPTIMIZE','PYTEST_ADDOPTS'):
        env.pop(key,None)
    env.update(PYTHONPATH=str(ROOT/'src'),PYTHONNOUSERSITE='1',PYTHONDONTWRITEBYTECODE='1',
               PYTHONUTF8='1',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',OPENBLAS_NUM_THREADS='1',
               OMP_NUM_THREADS='1',MKL_NUM_THREADS='1')

    def run(*cmd):
        print('>>> python',' '.join(cmd),flush=True)
        subprocess.run([sys.executable,*cmd],env=env,cwd=ROOT,check=True)

    run('-c','import meeting_game, pathlib; assert pathlib.Path(meeting_game.__file__).resolve().is_relative_to(pathlib.Path("src").resolve())')
    run('scripts/supplement.py','--verify',*(['--theory'] if args.mode=='full' else []))
    if args.mode!='quick':
        run('scripts/formal_synthesis.py','--verify',*(['--bootstrap'] if args.mode=='full' else []))
        run('scripts/review_checks.py','--verify')
        run('-m','pytest','-q','tests','-p','no:cacheprovider')
    print('PASS:',args.mode,'(offline, no new model calls)')


if __name__=='__main__':
    main()
