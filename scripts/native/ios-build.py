"""Exact-source unsigned QA compiler CLI using Owner-approved disposable macOS."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ios_contract import build_plan, compiler_preflight, require
from ios_compiler import Commands, ROOT, compile_app, environment, digest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=('plan', 'preflight', 'build'))
    parser.add_argument('--admission', type=Path, required=True)
    args = parser.parse_args()
    admitted = json.loads(args.admission.read_text(encoding='utf-8-sig'))
    plan = build_plan(admitted)
    if args.operation == 'plan':
        print(json.dumps(plan, indent=2))
        return
    compiler_preflight(platform.system(), accepted_route=True)
    if admitted.get('executionMode') == 'reviewed-pr-ci':
        require(os.environ.get('GITHUB_EVENT_NAME') == 'pull_request', 'Ordinary PR CI required')
    else:
        require(os.environ.get('GITHUB_SHA') == admitted['base'], 'Trusted workflow mismatch')
    require(subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip()
            == admitted['trustedWorkflowRevision'], 'Trusted helper checkout mismatch')
    if args.operation == 'preflight':
        return
    temporary = Path(os.environ['RUNNER_TEMP']).resolve()
    work = Path(tempfile.mkdtemp(prefix='tnyx-ios-', dir=temporary))
    home, scratch = work / 'home', work / 'tmp'
    home.mkdir(mode=0o700)
    scratch.mkdir(mode=0o700)
    commands = Commands(environment(home, scratch, os.environ['PATH']), work / 'logs')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
            output.write(f'logs_dir={work / "logs"}\n')
    helpers = {name: digest(ROOT / 'scripts/native' / name)
               for name in ('ios-build.py', 'ios_compiler.py', 'ios_contract.py')}

    def revalidate():
        require(all(digest(ROOT / 'scripts/native' / name) == expected
                    for name, expected in helpers.items()), 'Compiler helper bytes changed')
        require(commands(['git', '-c', 'core.fsmonitor=false', 'rev-parse', 'HEAD'],
                         cwd=work / 'source', capture=True) == admitted['head'],
                'Admitted source HEAD changed')

    try:
        artifact, receipt = compile_app(admitted, work, run=commands, revalidate=revalidate,
                                        simulator_smoke=admitted.get('executionMode') == 'reviewed-pr-ci')
        output = os.environ.get('GITHUB_OUTPUT')
        if output:
            with open(output, 'a') as stream:
                stream.write(f'artifact_dir={artifact}\narchive_sha256={receipt["appArchiveSha256"]}\n')
        print('Unsigned iOS app captured; native runtime/device acceptance pending')
    finally:
        for name in ('source', 'derived', 'products', 'home', 'tmp', 'tools'):
            item = work / name
            if item.is_symlink():
                item.unlink()
            elif item.exists():
                shutil.rmtree(item)


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print('iOS compilation failed; no successful artifact emitted.', file=sys.stderr)
        sys.exit(1)
