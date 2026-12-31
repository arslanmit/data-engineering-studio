# Working in this repository

This file is for people and for coding agents.

## The design rule

The studio has to stay visual, consistent, friendly, fun and instructive. **[docs/DESIGN.md](docs/DESIGN.md) is binding for each change to `site/` and `web/`.** Read it before you touch a page. In short:

- Every page is a stop on the map in `site/stops.js`, and every stop has a picture that starts with a question. Before the guess it shows the situation and never the answer.
- Pictures draw the numbers of the project and name their source. No decoration, no typed results.
- Bar, strip, picture frame, next stop, colours and type come from the shared files. No page gets its own.
- Everything new works in each language that the bar offers, now English, German and Turkish, at 1280, 390 and 320 pixels, with the keyboard and with reduced motion.
- A state never depends on colour alone, and the scale of a chart never changes with a control.

Run these checks after a change to a page. CI runs them too, and a failure blocks the release:

```bash
node --test tests/test_design_rules.mjs
python -m unittest discover -s tests -p design_smoke.py
python -m unittest discover -s tests -p languages_smoke.py
```

Then look at the page yourself. The checks know whether a picture is there, but not whether it is clear.

## Evidence

- Do not change recorded files in `docs/evidence/` or `lakehouse/*/evidence.json` by hand. The documents beside them say how to record them again.
- The evidence of `workspace_runner/`, `ingestion/`, `warehouse/`, `release/`, `metrics/` and `cluster/` names the digest of the code. A change to that code makes the record stale until its acceptance check runs again.

## Before you hand over

- Run the tests of what you changed. The commands are in [README.md](README.md#browser-tests-and-ci) and `.github/workflows/ci.yml`.
- Say what you checked and what you could not check.
- A merge to `main` publishes the site.
