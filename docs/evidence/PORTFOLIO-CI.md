# Portfolio CI verification

| Field | Verified value |
| --- | --- |
| Workflow | [Portfolio CI](https://github.com/arslanmit/data-engineering-studio/actions/workflows/ci.yml) |
| First successful run | [49652399443](https://github.com/arslanmit/data-engineering-studio/actions/runs/49652399443) |
| Tested commit | `11aa72eed4566927a28a0b350c5a4f35bd347ab0` |
| Runner | Standard GitHub-hosted Ubuntu 24.04, Python 3.12, Chromium 156.0.8078.4 |
| UTC window | December 15, 2026, 21:31:24–21:32:10 |

The remote logs reported 37 passing data and simulation tests and 7 passing browser tests. Chromium covered all six missions, both languages, four viewport widths, successful and blocked outcomes, keyboard submission, and stale state after an interrupted request. The test server bound to loopback on a runner-selected port.

Reproduce the two test steps from a clone.

```sh
python -m pip install -r requirements-ci.txt
python -m playwright install chromium
python -m unittest discover -s tests -v
python -m unittest discover -s tests -p browser_smoke.py -v
```

At the first recorded release on Linux, the workflow installed browser system dependencies with `--with-deps`. It used read-only repository permissions, fixed action revisions, and plain pull request events. The original workflow required no deployment secrets or remote test data. The current workflow also gates Pages artifact publication. See [Academy delivery](ACADEMY.md#delivery). GitHub lists standard runner compute in public repositories as free. [GitHub Actions billing](https://docs.github.com/en/actions/concepts/billing-and-usage)

This run verifies the application and its local data pipeline on GitHub Actions. Hosted website deployment, a live distributed data pipeline, and overall S12 release acceptance remain open.
