"""Update the team's default checkpoint and prepare all Checkpoint 4 features."""
import argparse,re,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
FEATURE_FLAGS=['--hardware','--vision','--slam','--deblur']

def git(*args):return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()
def default_branch(remote_head):
    for line in remote_head.splitlines():
        match=re.fullmatch(r'ref: refs/heads/(.+)\s+HEAD',line)
        if match:return match[1]
    raise RuntimeError('Could not read the default branch from origin; no branch was changed.')
def update_checkout():
    if git('status','--porcelain'):raise RuntimeError('Local edits found. Commit/stash them before updating; no edits were overwritten.')
    current=git('branch','--show-current')
    if not current:raise RuntimeError('Detached checkout; select a branch before updating.')
    branch=default_branch(git('ls-remote','--symref','origin','HEAD'))
    subprocess.run(['git','fetch','origin'],cwd=ROOT,check=True)
    if current!=branch:
        if not re.fullmatch(r'checkpoint[- ]?\d+(?:[- ].*)?',current):
            raise RuntimeError(f'You are on {current}. Switch to {branch} when ready; your branch was kept.')
        if git('rev-list','HEAD','--not','--remotes=origin'):
            raise RuntimeError('This checkpoint has local-only commits. Share them before switching checkpoints.')
        exists=subprocess.run(['git','show-ref','--verify','--quiet',f'refs/heads/{branch}'],cwd=ROOT).returncode==0
        subprocess.run(['git','switch',branch] if exists else ['git','switch','--track','-c',branch,f'origin/{branch}'],cwd=ROOT,check=True)
    subprocess.run(['git','merge','--ff-only',f'origin/{branch}'],cwd=ROOT,check=True)
    print('Updated branch:',branch)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--no-pull',action='store_true',help='Only refresh dependencies/models in the current checkout')
    args=parser.parse_args()
    if not args.no_pull:update_checkout()
    check=subprocess.run([sys.executable,str(ROOT/'bootstrap.py'),'--check',*FEATURE_FLAGS],cwd=ROOT)
    if check.returncode:subprocess.run([sys.executable,str(ROOT/'bootstrap.py'),*FEATURE_FLAGS],cwd=ROOT,check=True)
    print('Update complete: hardware, vision, SLAM, mapping and local deblurring prepared. Start python3 app.py.')
    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (RuntimeError,subprocess.CalledProcessError, OSError) as error:
        print(f'Update stopped: {error}', file=sys.stderr)
        raise SystemExit(1)
