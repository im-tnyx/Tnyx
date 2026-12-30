"""Ordinary reviewed PR3 CI admission, never a protected signing authority."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ios_contract import require

BASE = '76942b9b5e68b423799a848771a66af0e8423ebe'
BRANCH = 'feat/mobile-preview-and-qa-builds'


def admission(env, event, pr, current_main, target="simulator"):
    require(target in ("simulator", "device"), "Invalid ordinary CI target")
    require(env.get('GITHUB_REPOSITORY') == 'im-tnyx/Tnyx'
            and env.get('GITHUB_REPOSITORY_ID') == '1496080772'
            and env.get('GITHUB_EVENT_NAME') == 'pull_request'
            and env.get('GITHUB_RUN_ATTEMPT') == '1'
            and env.get('GITHUB_ACTOR') == 'im-tnyx', 'Reviewed Owner PR CI only')
    expected = event.get('pull_request', {})
    for record in (expected, pr):
        require(record.get('number') == 3 and record.get('state') == 'open'
                and record.get('user', {}).get('id') == 271889561
                and record.get('head', {}).get('repo', {}).get('id') == 1496080772
                and record.get('base', {}).get('repo', {}).get('id') == 1496080772
                and record['head']['ref'] == BRANCH and record['base']['ref'] == 'main'
                and record['base']['sha'] == BASE, 'PR identity/base drift')
    head = expected['head']['sha']
    import re
    require(re.fullmatch('[a-f0-9]{40}', head) is not None and head == pr['head']['sha']
            and current_main == BASE and re.fullmatch('[1-9][0-9]{0,15}', env.get('GITHUB_RUN_ID', '')),
            'Exact reviewed CI revision changed')
    return dict(platform='ios', target=target, source='pr', prNumber='3', signing='none' if target == 'device' else 'ephemeral',
                head=head, base=BASE, trustedWorkflowRevision=head, executionMode='reviewed-pr-ci',
                runId=env['GITHUB_RUN_ID'], runAttempt=1)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('operation',choices=('admit','verify'))
    parser.add_argument('--admission',type=Path,required=True)
    parser.add_argument('--target',choices=('simulator','device'),default='simulator')
    args=parser.parse_args()
    def api(endpoint):
        return json.loads(subprocess.check_output(['gh','api','repos/im-tnyx/Tnyx/'+endpoint],timeout=30))
    event=json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    selected=admission(os.environ,event,api('pulls/3'),api('branches/main')['commit']['sha'], args.target)
    head=subprocess.check_output(['git','rev-parse','HEAD']).decode().strip()
    require(head == selected['head'], 'CI checked out generated merge ref or stale source')
    if args.operation == 'admit':
        args.admission.write_text(json.dumps(selected))
    else:
        require(json.loads(args.admission.read_text()) == selected, 'Admission changed before upload')
    print('Exact reviewed PR3 simulator CI admission verified')


if __name__ == '__main__':
    try: main()
    except Exception:
        print('PR simulator admission rejected',file=sys.stderr)
        sys.exit(1)
