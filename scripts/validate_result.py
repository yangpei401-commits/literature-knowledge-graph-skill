#!/usr/bin/env python3
"""Validate an existing result.json against the indexed material."""

import argparse
import sys

import lkg_validate as lkg


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--result", required=True)
    ap.add_argument("--index", required=True)
    ap.add_argument("--contract", default=None, help="optional output_contract JSON")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        result = lkg.load_json(args.result)
        index = lkg.load_json(args.index)
    except (OSError, ValueError) as exc:
        print(f"ERROR: cannot read inputs: {exc}")
        return 2
    required = lkg.required_fields(lkg.load_json(args.contract)) if args.contract else []
    errors, warnings = lkg.validate_document(result, index, required)

    if args.json:
        import json
        print(json.dumps({"errors": errors, "warnings": warnings}, ensure_ascii=False, indent=2))
    else:
        for warning in warnings:
            print(f"WARN: {warning}")
        for error in errors:
            print(f"ERROR: {error}")
        print(f"{'PASS' if not errors else 'FAIL'}: {len(errors)} error(s), {len(warnings)} warning(s)")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
