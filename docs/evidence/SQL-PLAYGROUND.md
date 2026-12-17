# Local SQL Playground verification

On December 16, 2026, the Purchase Replay SQL exercise passed 56 Python tests and eight local Chromium browser tests. The query without deduplication failed, a hard-coded answer for the first fixture failed the second, and grouping and window-function solutions passed both fixtures. The browser checked disabled execution by default, output rendering, an edited SQL statement, a rejected destructive statement, and layout at 320 and 1366 CSS pixels.

Start with `python -m web.server --sql-lab` and open `http://127.0.0.1:18765/sql-lab`.

Each statement uses a fresh in-memory SQLite database containing only the synthetic fixture. Write operations, metadata reads, attaching databases and multiple statements are disallowed. The evaluator configures SQL size and row limits and a SQLite execution progress deadline. Results must have text transaction IDs and integer cents. The exercise is a local, English-language SQL assessment, without a hosted runner, Python execution, or private interview test fixtures.

## Python predicate exercise

On December 16, 2026, the local Python exercise verified inclusive boundaries and rejected booleans and other non-integers. The starter and range-only expressions failed; the type check plus inclusive range passed. A function call was rejected in the browser. Evaluation permits only two supplied names, integer and Boolean literals, comparisons and Boolean operators. Full scripts, imports, file operations and arbitrary Python execution are outside this exercise.

Start with `python -m web.server --sql-lab` and open `http://127.0.0.1:18765/python-lab`. The 59 Python tests and nine local browser tests passed.

## Repeated delivery exercise

The local SQL Playground can switch between returning every sale once and finding only transaction IDs delivered more than once. Each query runs against both synthetic fixtures within the existing read-only SQLite limits. Chromium verified that the first exercise's solution fails the replay exercise, while grouping by transaction ID and filtering groups with repeated rows returns the expected result. All 74 Python tests and both targeted Playground browser tests passed on December 17, 2026.

## Python validation function

The loopback Python Playground offers a Boolean expression and a multi-line validation function. The function exercise accepts one `validate(level, is_integer)` definition with conditional branches and Boolean returns. It checks visible examples and additional boundary cases with the same fixtures as the expression exercise. The bounded syntax excludes imports, calls, loops and arbitrary script execution. All 76 Python tests and both targeted Playground Chromium tests passed locally on December 17, 2026.

## Isolated Python scripts

On December 17, 2026, the opt-in Python script runner executed a script containing imports, a function, a loop and temporary file operations. A second container could not see the first run's file. Docker tests verified the non-root UID, absent external route and Docker socket, read-only root filesystem, error exit status, timeout, output cap and container removal. The network check used a reserved documentation address and observed `ENETUNREACH`. All 80 tests passed with `STUDIO_TEST_DOCKER=1`. Chromium at 320 px executed the starter script and verified its output, displayed a Python exception with exit code 1, and checked that disabled and cross-origin requests returned HTTP 404 and 403 respectively.

Use `STUDIO_TEST_DOCKER=1 python -m unittest discover -s tests -p test_script_runner.py -v` after pulling the pinned image. The runner uses Docker's container isolation for local exercises.

## Private Python assessment

On December 17, 2026, tests verified an opt-in presenter endpoint that loads a local JSON file and grades the bounded validation function. An answer that passed the standard cases failed on a private interior case. A correct answer passed, and an out-of-scope script failed. Each response returned only the Boolean result. Chromium verified guest-token rejection, the disabled endpoint and a 320 px layout. A separate check started the real service with an owner-only fixture outside the checkout and exercised it through the browser.

The committed tests use illustrative synthetic inputs. Private interview cases are supplied on the presenter machine. Private grading runs the bounded validator, where candidate code has access to the individual input and type indicator. Raw script execution remains a separate exercise.
