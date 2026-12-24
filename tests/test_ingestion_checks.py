"""Break the ingestion program in many ways, and require the acceptance check that is meant to notice."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from ingestion import acceptance as checks
from ingestion.lab import project_files
from tests.ingestion_support import LocalCase

WORKER, SERVICE, MAIN, INCREMENT = "worker.py", "service.py", "main.py", "increment.sql"
CRASH = {**checks.CALM, "crash": True, "save_cursor": "after_data", "dedupe_key": "event_id"}
REPEAT = {**CRASH, "crash": False, "repeated_page": True}
ALL = {**CRASH, "rate_limit": True, "repeated_page": True}
CHOICE = checks.every_choice_ends_as_predicted
PATIENT, KILLS = {"storms": checks.PLAN["storms"][:1]}, {"storms": checks.PLAN["storms"][2:3]}
STORM = {"storms": [{**checks.PLAN["storms"][0], "retry_after": 0}]}  # The same trouble without the long wait.
SLOWER, LATER, OUTAGE = ({name: checks.PLAN[name]} for name in ("slower", "later", "outage"))


def story(*requests):
    return {"matrix": [*requests]}


def crash_map(order, repeated_page=False):
    return {"maps": [request for request in checks.PLAN["maps"] if (order, repeated_page, "event_id") == tuple(
        request[name] for name in ("save_cursor", "repeated_page", "dedupe_key"))]}


def withdrawal(order):
    return {"withdrawals": [request for request in checks.PLAN["withdrawals"] if request["save_cursor"] == order]}


# Each entry: what the program does wrong, the edits, the part of the plan that shows it and the check that must notice.
BROKEN = {
    "sleeps one second whatever the service asks": (
        [(WORKER, "wait = (asked or 0) +", "wait = min(asked or 0, 1) +")],
        SLOWER, checks.rate_limit_is_waited_out),
    "ignores the refusal": (
        [(WORKER, "wait = (asked or 0) +", "wait = 0.3 +")], story({**CRASH, "crash": False, "rate_limit": True}),
        checks.rate_limit_is_waited_out),
    "goes back one page after a refusal": (
        [(WORKER, "            time.sleep(wait)\n", "            time.sleep(wait)\n"
          "            cursor = f'after-{max(0, int(cursor[6:]) - 20)}'\n")],
        STORM, checks.larger_feed_survives_random_kills),
    "drops a page that it already knows": (
        [(WORKER, "            if news:\n", "            if news and not (page['deliveries'] and all(db.execute("
                  "'SELECT 1 FROM delivery WHERE event_id = ?', (row['event_id'],)).fetchone() "
                  "for row in page['deliveries'])):\n")],
        story(REPEAT), checks.repeated_page_is_counted_once),
    "never reads the saved cursor": (
        [(WORKER, "        cursor = saved_cursor(db)\n", "        cursor = ''\n")],
        story(CRASH), checks.crash_before_cursor_update_is_recovered),
    "takes a kept last page for a finished sync": (
        [(WORKER, '        report("start", cursor=cursor)\n', '        report("start", cursor=cursor)\n'
          "        if db.execute(\"SELECT 1 FROM raw_page WHERE body LIKE '%has_more\\\":false%'\").fetchone():\n"
          "            return\n")],
        story(CRASH), checks.crash_before_cursor_update_is_recovered),
    "does not save the cursor behind the last page": (
        [(WORKER, '        report("saved", **changed)\n        with transaction(db):\n            move_cursor(db, following)\n',
          '        report("saved", **changed)\n        with transaction(db):\n'
          '            move_cursor(db, following if page["has_more"] else cursor)\n')],
        story(CRASH), checks.crash_before_cursor_update_is_recovered),
    "never asks again after it once reached the end": (
        [(WORKER, '        report("start", cursor=cursor)\n', '        report("start", cursor=cursor)\n'
          '        kept = db.execute("SELECT body FROM raw_page ORDER BY load DESC LIMIT 1").fetchone()\n'
          '        if kept and not json.loads(kept[0])["has_more"] and json.loads(kept[0])["next_cursor"] == cursor:\n'
          "            return\n")],
        LATER, checks.next_sync_reads_only_what_is_new),
    "commits every statement by itself": (
        [(WORKER, '        db.execute("BEGIN IMMEDIATE")\n', "")],
        crash_map("with_data"), checks.every_statement_can_be_the_last),
    "updates the totals in a transaction of their own": (
        [(WORKER, "    for statement in INCREMENT:\n", "    for number, statement in enumerate(INCREMENT):\n"
          "        if number == 3:\n            db.execute('COMMIT')\n            db.execute('BEGIN IMMEDIATE')\n")],
        crash_map("after_data"), checks.every_statement_can_be_the_last),
    "calls two transactions one": (
        [(WORKER, "            changed = merge(db, cursor, body, page, dedupe_key)\n            move_cursor(db, following)\n",
          "            move_cursor(db, following)\n        with transaction(db):\n"
          "            changed = merge(db, cursor, body, page, dedupe_key)\n")],
        crash_map("with_data"), checks.every_statement_can_be_the_last),
    "keeps only new deliveries of a page": (
        [(WORKER, '(load, cursor, body.decode("utf-8"))', '(load, cursor, json.dumps({**page, "deliveries": [row for row '
          'in page["deliveries"] if not db.execute("SELECT 1 FROM delivery WHERE payload_digest = ?", '
          "(payload_digest(row),)).fetchone()]}))")],
        story(CRASH), checks.kept_pages_rebuild_the_result),
    "keeps pages with another arrival time": (
        [(WORKER, 'cursor, body.decode("utf-8")', 'cursor, body.decode("utf-8").replace("10:03:00Z", "10:03:01Z")')],
        story(CRASH), checks.kept_pages_rebuild_the_result),
    "rebuilds everything on every page": (
        [(INCREMENT, "WHERE event_id IN (SELECT event_id FROM delivery WHERE load = $load)\nGROUP", "WHERE $load > 0\nGROUP"),
         (INCREMENT, "WHERE event_id IN (SELECT event_id FROM delivery WHERE load = $load)\n  AND event_id IN "
                     "(SELECT event_id FROM conflict)\nRETURNING 'withdrawn', event_id", "WHERE $load > 0"),
         (INCREMENT, "WHERE load = $load AND event_id NOT IN", "WHERE $load > 0 AND event_id NOT IN")],
        STORM, checks.larger_feed_survives_random_kills),
    "swaps two columns": (
        [(INCREMENT, "  event_id, player, points, event_time, schema_version, source_partition\nFROM delivery",
          "  event_id, points, player, event_time, schema_version, source_partition\nFROM delivery")],
        story(ALL), checks.all_faults_together_lose_nothing),
    "sees contradictions only in the points": (
        [(WORKER, 'if name != "ingested_at"}', 'if name == "points"}')],
        STORM, checks.larger_feed_survives_random_kills),
    "keeps an award whose event is contradicted": (
        [(INCREMENT, "DELETE FROM award\nWHERE", "DELETE FROM award\nWHERE $load < 0 AND")],
        STORM, checks.larger_feed_survives_random_kills),
    "takes a source that stays down for the end of the feed": (
        [(WORKER, '                raise RuntimeError(f"No complete answer after {MAX_TRIES} tries. The last one: {reason}.")\n',
          '                return json.dumps({"deliveries": [], "next_cursor": cursor, "has_more": False}).encode()\n')],
        OUTAGE, checks.failed_sync_publishes_nothing),
    "stops after the first page": (
        [(WORKER, '            if not page["has_more"] and not (known and news):\n', "            if news:\n")],
        story(CRASH), CHOICE),
    "takes every page for the last one": (
        [(WORKER, '            if not page["has_more"] and not (known and news):\n', "            if True:\n")],
        STORM, checks.larger_feed_survives_random_kills),
    "saves the cursor last although it claims to save it first": (
        [(WORKER, '    if save_cursor == "after_data":\n', '    if save_cursor != "with_data":\n')],
        story({**CRASH, "save_cursor": "before_data"}), CHOICE),
    "counts by event although no key was chosen": (
        [(INCREMENT, "ELSE load || ':' || position", "ELSE event_id")],
        story({**CRASH, "dedupe_key": "none"}), CHOICE),
    "supervisor deletes the database of a dead worker": (
        [(MAIN, '            self.report("found", **self.look())\n',
          '            self.report("found", **self.look())\n            self.path.unlink()\n')],
        story(CRASH), checks.crash_before_cursor_update_is_recovered),
    "dies on its second page without a plan": (
        [(WORKER, "    add_deliveries(db, load, page", "    if load == 2:\n        import os\n"
          "        os.kill(os.getpid(), 9)\n    add_deliveries(db, load, page")],
        story({**CRASH, "crash": False}), CHOICE),
    "supervisor lets the worker live": (
        [(MAIN, "os.kill(os.getpid(), signal.SIGKILL)", "pass")],
        story(CRASH), checks.crash_before_cursor_update_is_recovered),
    "supervisor kills one statement too late": (
        [(MAIN, "{\"after_data\": \"INSERT INTO saved_cursor\"", "{\"after_data\": \"SELECT cursor FROM saved_cursor\"")],
        story(CRASH), CHOICE),
    "commits without a journal": (
        [(WORKER, "isolation_level=None)", "isolation_level=None)\n    db.execute('PRAGMA journal_mode = OFF')")],
        crash_map("after_data"), checks.every_statement_can_be_the_last),
    "keeps the journal in its own memory": (
        [(WORKER, "isolation_level=None)", "isolation_level=None)\n    db.execute('PRAGMA journal_mode = MEMORY')")],
        crash_map("with_data"), checks.every_statement_can_be_the_last),
    "rounds the time of an event": (
        [(INCREMENT, "  event_id, player, points, event_time, schema_version", "  event_id, player, points, "
          "substr(event_time, 1, 17) || '00Z', schema_version")], STORM, checks.larger_feed_survives_random_kills),
    "moves the cursor behind a page that it could not read": (
        [(WORKER, "            body = client.fetch(cursor)\n", "            try:\n"
          "                body = client.fetch(cursor)\n            except RuntimeError:\n"
          "                move_cursor(db, f'after-{int(cursor[6:] or 0) + limit}')\n                raise\n")],
        STORM, checks.larger_feed_survives_random_kills),
    "keeps a page in its own words": (
        [(WORKER, 'cursor, body.decode("utf-8")', 'cursor, json.dumps(page, separators=(",", ":"))')],
        story(CRASH), checks.kept_pages_rebuild_the_result),
    "keeps the total of a player without awards": (
        [(INCREMENT, "DELETE FROM player_total\nWHERE", "DELETE FROM player_total\nWHERE $load < 0 AND")],
        STORM, checks.larger_feed_survives_random_kills),
    "forgets an event after six pages": (
        [(INCREMENT, "    WHEN 'event_id' THEN event_id\n", "    WHEN 'event_id' THEN event_id || coalesce(("
          "SELECT '' FROM delivery AS near WHERE near.event_id = delivery.event_id AND near.load BETWEEN $load - 6 AND "
          "$load - 1), CASE WHEN EXISTS (SELECT 1 FROM delivery AS far WHERE far.event_id = delivery.event_id AND "
          "far.load < $load) THEN ' again' ELSE '' END)\n")], STORM, checks.larger_feed_survives_random_kills),
    "recomputes every total on every page": (
        [(INCREMENT, "FROM award\nWHERE player IN (\n  SELECT player FROM delivery\n"
          "  WHERE event_id IN (SELECT event_id FROM delivery WHERE load = $load)\n)\n", "FROM award\nWHERE $load > 0\n")],
        STORM, checks.larger_feed_survives_random_kills),
    "waits only in its log": (
        [(WORKER, "            time.sleep(wait)\n", "            time.sleep(asked or 0)\n")],
        STORM, checks.larger_feed_survives_random_kills),
    "fails in an outage before it asks": (
        [(MAIN, "        play(run, parameters[\"crash\"])\n", "        if parameters['outage']:\n"
          "            raise RuntimeError('Worker 1 ended with status 1.')\n        play(run, parameters[\"crash\"])\n")],
        OUTAGE, checks.failed_sync_publishes_nothing),
    "gives up long before it says so": (
        [(WORKER, "            if attempt == MAX_TRIES:\n", "            if attempt == 2:\n")],
        OUTAGE, checks.failed_sync_publishes_nothing),
    "never waits after an error of the service": (
        [(WORKER, "            self.close()  # The service", "            self.close()\n            if reason == 503:\n"
          "                continue\n            # The service")], STORM, checks.larger_feed_survives_random_kills),
    "leaves the cursor in front of the new delivery": (
        [(WORKER, "            move_cursor(db, following)\n        report(\"saved\", cursor=following)\n    elif",
          "            move_cursor(db, cursor if b'\"C\"' in body else following)\n        report(\"saved\", cursor=following)\n"
          "    elif")], LATER, checks.next_sync_reads_only_what_is_new),
    "keeps a page under the cursor of its first copy": (
        [(WORKER, '(load, cursor, body.decode("utf-8"))', '(load, (db.execute("SELECT cursor FROM raw_page WHERE body = ?", '
          '(body.decode("utf-8"),)).fetchone() or [cursor])[0], body.decode("utf-8"))')],
        story(REPEAT), checks.kept_pages_rebuild_the_result),
    "doubles the points of a page that it saves again": (
        [(WORKER, '    return {"received"', "    if not cursor and load > 1:\n        db.execute('UPDATE award SET points = 2 * points')\n"
          "        db.execute('UPDATE player_total SET points = 2 * points')\n    return {\"received\"")],
        crash_map("after_data"), checks.every_statement_can_be_the_last),
    "ignores the case of an event ID": (
        [(INCREMENT, "    WHEN 'event_id' THEN event_id\n", "    WHEN 'event_id' THEN lower(event_id)\n")],
        STORM, checks.larger_feed_survives_random_kills),
    "changes awards only in a design that is wrong anyway": (
        [(WORKER, '    return {"received"', "    db.execute(\"UPDATE award SET points = points + 1 WHERE instr(award_key, ':')\")\n"
          '    return {"received"')],
        story({**CRASH, "dedupe_key": "none"}), CHOICE),
    "stops early and asks for other pages in the meantime": (
        [(WORKER, "            if attempt == MAX_TRIES:\n", "            if attempt == 2 and cursor:\n                for _ in range(4):\n"
          "                    self.close()\n                    self._get('')\n"
          "            if attempt == 2 and cursor or attempt == MAX_TRIES:\n")], OUTAGE, checks.failed_sync_publishes_nothing),
    "marks a contradiction before it withdraws the award": (
        [(WORKER, "    for statement in INCREMENT:\n", "    for statement in INCREMENT:\n        if statement == INCREMENT[1]:\n"
          "            db.execute('COMMIT')\n            db.execute('BEGIN IMMEDIATE')\n")],
        withdrawal("with_data"), checks.every_statement_can_be_the_last),
    "does not keep a page that contradicts another one": (
        [(WORKER, 'cursor, body.decode("utf-8")', "cursor, body.decode('utf-8') if len(page['deliveries']) > 1 else "
          "json.dumps({**page, 'deliveries': []})")], withdrawal("with_data"), checks.every_statement_can_be_the_last),
    "publishes a repeated page only once": (
        [(WORKER, '"SELECT load, cursor, body FROM raw_page ORDER BY load"', '"SELECT min(load) AS load, cursor, body FROM raw_page '
          'GROUP BY body ORDER BY 1"')], STORM, checks.larger_feed_survives_random_kills),
    "throws the journal of a dead worker away": (
        [(WORKER, "    db = sqlite3.connect(path,", "    Path(f'{path}-journal').unlink(missing_ok=True)\n    db = sqlite3.connect(path,")],
        crash_map("with_data"), checks.every_statement_can_be_the_last),
    "withdraws an award in a transaction behind the cursor": (
        [(WORKER, "    for statement in INCREMENT:\n", "    for statement in INCREMENT[:1] + INCREMENT[2:]:\n"),
         (WORKER, '        report("saved", **changed, cursor=following)\n', '        report("saved", **changed, cursor=following)\n'
          "        with transaction(db):\n            load, = db.execute('SELECT max(load) FROM raw_page').fetchone()\n"
          "            for statement in INCREMENT[1:2] + INCREMENT[3:]:\n"
          "                db.execute(statement, {'load': load, 'dedupe_key': dedupe_key}).fetchall()\n")],
        withdrawal("with_data"), checks.every_statement_can_be_the_last),
    "ignores the wish to wait behind the first page": (
        [(WORKER, "wait = (asked or 0) +", "wait = (asked if asked and not cursor else 0) +")],
        PATIENT, checks.larger_feed_survives_random_kills),
    "never waits longer than two seconds": (
        [(WORKER, "wait = (asked or 0) +", "wait = min(asked or 0, 2) +")], PATIENT, checks.larger_feed_survives_random_kills),
    "sees a contradiction only inside one page": (
        [(INCREMENT, "WHERE event_id IN (SELECT event_id FROM delivery WHERE load = $load)\nGROUP", "WHERE load = $load\nGROUP")],
        STORM, checks.larger_feed_survives_random_kills),
    "service calls the right page an older one": (
        [(SERVICE, '"older_page": 3', '"older_page": 0')], STORM, checks.larger_feed_survives_random_kills),
    "supervisor kills only workers that have done nothing": (
        [(MAIN, "lifetime=chance.uniform(0, 0.006 * number) if crash else None", "lifetime=0 if number < 9 else None")],
        KILLS, checks.larger_feed_survives_random_kills),
    "crash map ends before the last commit": (
        [(MAIN, "for number in range(1, count + 1):", "for number in range(1, count):")],
        crash_map("with_data", repeated_page=True), checks.every_statement_can_be_the_last),
    "crash map does not see any commit": (
        [(MAIN, "                if stop(next(numbers), statement):\n", "                if statement != 'COMMIT' and "
          "stop(next(numbers), statement):\n")], crash_map("after_data"), checks.every_statement_can_be_the_last),
    "crash map does not see how the cursor moves": (
        [(MAIN, "                if stop(next(numbers), statement):\n", "                if not statement.startswith("
          "'INSERT INTO saved_cursor') and stop(next(numbers), statement):\n")],
        crash_map("with_data"), checks.every_statement_can_be_the_last),
    "crash map does not see how a page is merged": (
        [(MAIN, "                if stop(next(numbers), statement):\n", "                if not statement.startswith("
          "'INSERT INTO award') and stop(next(numbers), statement):\n")],
        crash_map("with_data"), checks.every_statement_can_be_the_last),
    "service asks for no wait at all": (
        [(SERVICE, "self.report, self.retry_after = feed, faults, report, retry_after",
          "self.report, self.retry_after = feed, faults, report, 0")], SLOWER, checks.rate_limit_is_waited_out),
    "service calls a refusal a cut-off answer": (
        [(SERVICE, 'if fault == "unavailable":', 'if fault in ("unavailable", "cut_off"):')],
        STORM, checks.larger_feed_survives_random_kills),
    "service sends all of an answer that it claims to cut off": (
        [(SERVICE, 'return 200, {}, body, fault == "cut_off"', "return 200, {}, body, False")],
        STORM, checks.larger_feed_survives_random_kills),
    "service says 503 where it logs a 429": (
        [(SERVICE, "        self.send_response(status)\n", "        self.send_response(503 if status == 429 else status)\n")],
        SLOWER, checks.rate_limit_is_waited_out),
    "service never refuses": (
        [(SERVICE, "        if self.rate_limit:\n", "        if False:\n")], story(ALL), CHOICE),
    "service sends no page twice": (
        [(SERVICE, "        if self.repeated_page and start:\n", "        if False:\n")], story(ALL), CHOICE),
}


class BrokenProgramTest(LocalCase):
    def test_the_real_program_passes_the_same_checks(self):
        plan = {name: [] for name in checks.PLAN}
        for _, part, _ in BROKEN.values():
            for name, requests in part.items():
                plan[name].extend(request for request in requests if request not in plan[name])
        self.assertEqual({name: found for name, found in checks.assess(self.record(plan)).items() if found}, {})

    def test_the_checks_ignore_the_log_of_the_worker(self):
        logs = {"silent": "    report = lambda *_, **__: None\n",
                "invented": "    say = report\n    def report(*_, **__):\n        for event in ('started', 'found', 'ended', 'answer', 'wait'):\n"
                            "            say(event, worker=9, status=-9, cursor='after-9', pages=0, seconds=60, awards=[])\n"}
        head = "    if save_cursor not in CURSOR_ORDERS"
        for name, log in logs.items():
            files = project_files()
            self.assertEqual(files[WORKER].count(head.encode()), 1)
            files[WORKER] = files[WORKER].replace(head.encode(), (log + head).encode())
            files[WORKER] = files[WORKER].replace(b'f"No complete answer', b'f"Something is wrong')
            with self.subTest(log=name):
                found = self.record({**STORM, **OUTAGE, **LATER, **withdrawal("with_data"), **story(ALL)}, files)
                self.assertEqual({name: problems for name, problems in checks.assess(found).items() if problems}, {})

    def test_another_correct_program_passes_as_well(self):
        changes = {
            "write-ahead log": (WORKER, "isolation_level=None)", "isolation_level=None)\n    db.execute('PRAGMA journal_mode = WAL')"),
            "shorter pauses": (WORKER, "BACKOFF * 2**attempt", "BACKOFF * 2**(attempt - 1)"),
            "a slow disk": (WORKER, '        db.execute("BEGIN IMMEDIATE")\n',
                            '        db.execute("BEGIN IMMEDIATE")\n        time.sleep(0.005)\n'),
            "a connection that breaks once": (WORKER, '        self.connection.request("GET"', "        self.asked = getattr(self, "
                                              "'asked', 0) + 1\n        if self.asked == 2:\n            raise ConnectionResetError\n"
                                              '        self.connection.request("GET"'),
            "a comment at the end": (INCREMENT, "award.player = player_total.player);", "award.player = player_total.player); -- none left"),
        }
        files = project_files()
        for name, (file, old, new) in changes.items():
            self.assertEqual(files[file].count(old.encode()), 1, name)
            files[file] = files[file].replace(old.encode(), new.encode())
        found = self.record({**PATIENT, **SLOWER, **crash_map("after_data"), **withdrawal("with_data"), **story(ALL)}, files)
        self.assertEqual({name: problems for name, problems in checks.assess(found).items() if problems}, {})

    def test_other_defaults_do_not_change_the_plan(self):
        files = project_files()
        files["parameters.json"] = files["parameters.json"].replace(b'"page_size": 2', b'"page_size": 10, "added": 1')
        with patch.object(checks, "project_files", lambda: files):
            settings = checks.settings_of(ALL)
        self.assertEqual((settings["page_size"], settings["added"], settings["save_cursor"]), (2, 1, "after_data"))

    def notice(self, part):
        """Require a problem for every broken program whose fault shows in this part of the plan."""
        def judge(name):
            edits, plan, check = BROKEN[name]
            files = project_files()
            for file, old, new in edits:
                self.assertEqual(files[file].count(old.encode()), 1, f"{name}: {old!r}")
                files[file] = files[file].replace(old.encode(), new.encode())
            try:
                return list(check(self.record(plan, files)))
            except RuntimeError as error:
                return [f"The check could not finish. {error}"]  # It ends with an error, too.

        names = [name for name, (_, plan, _) in BROKEN.items() if part in plan]
        with ThreadPoolExecutor(3) as pool:
            for name, problems in zip(names, pool.map(judge, names)):
                with self.subTest(program=name):
                    self.assertTrue(problems, "The check did not notice.")

    def test_stories_show_their_faults(self):
        self.notice("matrix")

    def test_crash_maps_show_their_faults(self):
        self.notice("maps")
        self.notice("withdrawals")

    def test_storms_show_their_faults(self):
        self.notice("storms")

    def test_other_runs_show_their_faults(self):
        for part in ("slower", "later", "outage"):
            self.notice(part)


if __name__ == "__main__":
    unittest.main()
