# Local Presenter View verification

On December 16, 2026, Chromium verified the opt-in Presenter View. The default server returns 404 for the presenter route. After enabling it, 3-, 10-, and 30-minute selections exposed one, three, and seven ordered demo links. The timer supported start, pause, resume, and reset using the browser clock. Challenge Mode opened SQL and Python exercise links with challenge mode enabled. The SQL exercise test verified that its challenge response omitted expected output and the UI kept that output hidden. Practice mode still showed the expected result.

The 59 Python tests and ten local studio Chromium tests passed. Run `python -m web.server --presenter` and open `http://127.0.0.1:18765/presenter`. Controls apply locally in the current tab. Challenge Mode is a demonstration setting; the repository exercises and fixtures are public. Remote guest requests, access roles, private tests, and protected remote execution remain pending.
