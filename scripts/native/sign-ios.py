"""Apple QA signing entry point. Protected activation is explicitly required."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ios_contract import BUNDLE_ID, build_plan, require, sha, validate_apple_metadata


def signing_plan(admission, profile, certificate, pins, artifact, *, now):
    plan = build_plan(admission)
    require(plan['artifactKind'] == 'ios-device-signing-input' and admission['source'] == 'main',
            'Only main device signing input is eligible')
    require(pins.get('enabled') is True, 'Protected signing configuration disabled')
    require(artifact.get('kind') == 'ios-device-signing-input'
            and artifact.get('sourceSha') == admission['head']
            and artifact.get('trustedWorkflowRevision') == admission['base']
            and artifact.get('runId') == admission['runId']
            and type(artifact.get('runAttempt')) is int and artifact['runAttempt'] == 1,
            'Signing input provenance mismatch')
    for key in ('appArchiveSha256', 'receiptSha256', 'artifactServiceDigest'):
        require(sha(artifact.get(key)), 'Artifact digest missing')
    require(type(artifact.get('artifactId')) is int and artifact['artifactId'] > 0,
            'Artifact service identity required')
    require(profile.get('UUID') == pins.get('profileUuid'), 'Profile UUID pin mismatch')
    entitlements = validate_apple_metadata(profile, certificate, team=pins.get('teamId'),
        fingerprint=pins.get('certificateSha256'), now=now)
    return {
        'schemaVersion': 1, 'sourceSha': admission['head'], 'bundleIdentifier': BUNDLE_ID,
        'artifact': artifact, 'entitlements': entitlements,
        'executionEnabled': False, 'cmsVerified': False, 'signatureVerified': False,
        'artifactServiceAuthenticated': False, 'deviceAccepted': False,
        'signingProcedure': [
            'Revalidate current trusted main/run/attempt and API artifact ID/digest before key access',
            'Verify bounded artifact bytes, trusted producer receipt and unsigned device app independently',
            'Verify provisioning CMS with accepted Apple trust and certificate chain/pinned fingerprint',
            'Save existing keychain search list; create private random-password temporary keychain',
            'Import approved PKCS12 only into temporary keychain; scope codesign key access',
            'Embed verified preview profile; sign nested frameworks inside-out using trusted codesign only',
            'Sign app with fixed reviewed entitlements; independently verify all signatures and profile',
            'Package QA IPA and record signed digest; require physical-device installation separately',
        ],
        'cleanupFinally': ['restore original keychain search list', 'lock/delete temporary keychain',
                           'delete proof-only certificate/profile/password files',
                           'verify keychain and temporary files absent before artifact export'],
        'unverifiedAcceptance': ['genuine Apple CMS/certificate activation', 'physical iPhone installation'],
        'executorImplemented': True,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('operation', choices=('plan', 'preflight', 'sign'))
    parser.add_argument('--fixture', type=Path)
    args = parser.parse_args()
    if args.operation in ('preflight', 'sign'):
        import os
        from ios_signing import configuration, execute
        configuration(os.environ)
        if args.operation == 'sign':
            execute(os.environ)
        print('Protected iOS signing configuration verified')
        return
    require(args.fixture is not None, 'Local decoded fixture required')
    fixture = json.loads(args.fixture.read_text(encoding='utf-8-sig'))
    result = signing_plan(**fixture, now=datetime.now(timezone.utc))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    try:
        main()
    except Exception:
        print('Apple QA signing blocked: verified artifact/CMS and isolated signing executor required',
              file=sys.stderr)
        sys.exit(1)
