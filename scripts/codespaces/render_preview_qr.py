"""Render a verified managed Expo URL locally; never send it to a QR service."""
import argparse
import json
from pathlib import Path
import sys
from urllib.parse import urlparse


def preview_url(receipt):
    value = receipt.get('previewUrl')
    if not isinstance(value, str) or len(value) > 2048:
        raise ValueError('Verified preview URL required')
    url = urlparse(value)
    if (receipt.get('status') != 'RUNNING' or url.scheme != 'exp'
            or not (url.hostname or '').endswith('.exp.direct') or url.username or url.password
            or url.port is not None or url.query or url.fragment or url.path not in ('', '/')):
        raise ValueError('Managed session URL required')
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--receipt', type=Path, required=True)
    parser.add_argument('--package-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.receipt.stat().st_size > 65536 or args.output.exists():
        raise ValueError('Bounded new QR artifact required')
    value = preview_url(json.loads(args.receipt.read_text()))
    # The workflow installs this pure-Python dependency using the pinned wheel
    # hash with --no-deps; no repository or Expo credentials enter this step.
    sys.path.insert(0, str(args.package_dir.resolve(strict=True)))
    import qrcode
    from qrcode.image.svg import SvgPathImage
    qrcode.make(value, image_factory=SvgPathImage).save(args.output)


if __name__ == '__main__':
    main()
