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


EXPO_ONLY = {'apps/mobile/eas.json', '.github/workflows/eas-preview.yml',
             'scripts/mobile/preview-source.mjs', 'scripts/mobile/eas.mjs',
             'scripts/mobile/draft-preview.mjs', 'scripts/mobile/main-card.mjs',
             'scripts/mobile/expo-identity.mjs', 'scripts/mobile/publication-coordination.mjs'}


def native_jobs(text):
    prefix, divider, _ = text.partition('\n  check:\n')
    if not divider or not prefix.startswith('name: ') or '\njobs:\n' not in prefix:
        return None
    return prefix.split('\n', 1)[1]


def needs_compile(paths, unchanged_native_jobs=False):
    return not paths or any(p not in SIGNING_ONLY and p not in EXPO_ONLY
        and not (unchanged_native_jobs and p == '.github/workflows/mobile.yml')
        and not p.startswith(('docs/', '.ai/', 'scripts/codespaces/', 'scripts/mobile/tests/')) and p != '.github/workflows/expo-pr-preview.yml'
        for p in paths)


def main():
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    before, head = event.get('before', ''), event['pull_request']['head']['sha']
    compile_required = True
    if all(re.fullmatch('[a-f0-9]{40}', x) for x in (before, head)):
        actual = subprocess.check_output(['git','rev-parse','HEAD']).decode().strip()
        if actual == head:
            changed = subprocess.check_output(['git','diff','--no-renames','--name-only',before,head]).decode().splitlines()
            workflow = '.github/workflows/mobile.yml'
            same = False
            if workflow in changed:
                sections = [native_jobs(subprocess.check_output(
                    ['git', 'show', rev + ':' + workflow]).decode()) for rev in (before, head)]
                same = sections[0] is not None and sections[0] == sections[1]
            compile_required = needs_compile(changed, same)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        output.write('compile=' + str(compile_required).lower() + '\n')


if __name__ == '__main__':main()
