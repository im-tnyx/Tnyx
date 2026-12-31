"""Unsigned app ZIP structure inspection; never reports Apple signature acceptance."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ios_contract import inspect_app_archive

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('archive', type=Path)
    parser.add_argument('--target', choices=('device', 'simulator'), required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(inspect_app_archive(args.archive, args.target), indent=2))
    except Exception:
        print('iOS artifact structure rejected', file=sys.stderr)
        sys.exit(1)
