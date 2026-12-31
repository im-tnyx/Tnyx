"""CI cost selection only. No admission or signing authority comes from this helper."""
import json
import os
from pathlib import Path
import re
import subprocess

SIGNING_ONLY = {'scripts/native/hosted-qa.py', 'scripts/native/isolated-qa.py',
    'scripts/native/isolated_qa_test.py', 'scripts/native/native_contract_test.py','scripts/native/android-ci.py', 'scripts/native/android_ci_test.py',
    'scripts/native/sign-ios.py', 'scripts/native/ios_signing.py', 'scripts/native/ios_signing_test.py',
    'scripts/native/ios-source.mjs', 'scripts/native/tests/ios-admission.test.mjs',
    'scripts/native/ios-ci-scope.py', 'scripts/native/ios_scope_test.py'}


def needs_compile(paths):
    return not paths or any(p not in SIGNING_ONLY and not p.startswith(
        ('docs/', '.ai/', 'scripts/codespaces/')) and p != '.github/workflows/expo-pr-preview.yml'
        for p in paths)


def main():
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    before, head = event.get('before', ''), event['pull_request']['head']['sha']
    compile_required = True
    if all(re.fullmatch('[a-f0-9]{40}', x) for x in (before, head)):
        actual = subprocess.check_output(['git','rev-parse','HEAD']).decode().strip()
        if actual == head:
            changed = subprocess.check_output(['git','diff','--no-renames','--name-only',before,head]).decode().splitlines()
            compile_required = needs_compile(changed)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        output.write('compile=' + str(compile_required).lower() + '\n')


if __name__ == '__main__':main()
