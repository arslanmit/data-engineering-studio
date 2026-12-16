"""Run the Traffic Storm simulation using a Terraform output piped as JSON."""

import json
import sys

from pipeline.traffic import simulate


def main():
    try:
        configuration = json.load(sys.stdin)
        report = simulate(configuration["workers"], configuration["routing"])
    except (KeyError, TypeError, ValueError) as error:
        raise SystemExit(f"Invalid Terraform traffic configuration: {error}") from error
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
