"""Walk through every lab in each language and look for words that stayed English. The rules are in docs/DESIGN.md.

STUDIO_TEST_PART=2/3 walks through the second third of the labs, so that several processes can share the work.
"""

import json
import os
import re
import tempfile
import threading
import unittest
from functools import partial
from itertools import product
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from cluster.lab import ClusterLab
from cluster.lab import project_files as cluster_files
from metrics.lab import MetricsLab
from metrics.lab import project_files as metrics_files
from pipeline.operations import THRESHOLDS, alerts_for
from pipeline.operations import run as measure
from pipeline.reliability import run as recover
from scripts.build_site import build
from tests.ingestion_support import FEED
from tests.browser_smoke import QuietHandler as LocalHandler
from tests.cluster_page_support import evidence as cluster_evidence
from tests.cluster_page_support import story_of as cluster_story
from tests.design_smoke import STRETCH, stops
from tests.language_support import LANGUAGES
from tests.metrics_support import evidence as metrics_evidence
from tests.metrics_support import story_of
from tests.site_smoke import SLUG, QuietHandler, Server
from web.server import Studio

ROOT = Path(__file__).resolve().parents[1]
OTHERS = LANGUAGES[1:]  # The page of each of them is compared with the English one.
# Names of people, tools, events and consumers, commands, units and words that engineers of every language use as they are.
NAMES = """
    a addbatch airflow amazon api apply aqe arslan aws b broker bronze c cd chromium ci cloud coalesce commit cpu dag darwin databricks dataproc dau dbt delta
    dlq docker duckdb emr eur executor gb gc gcp gib gold hash hashicorp hcl http ipynb json jsonl jvm kafka kappa kpi lakehouse lambda main manifest markdown
    d e f g h i j csv mb merge mib ms null offset parquet pub push python repartition rpo rto scala sh sha shuffle sigkill silver sla slo snowflake spark sql sqlite state
    storage sub t terraform kubernetes pod pods topic ui ümit usd utc
"""
# Words that look the same in English and in another language, and English words that its engineers use. Some mean something else there:
# German "die" and "war" are "the" and "was", Turkish "an" is a moment and "on" is ten. A new language needs a list of its own.
TWINS = {
    "de": """
        adaptive administrator aggregation alternative an analytics app assertion atlas audit backfill backfills backpressure balanced batch batches benchmark
        benchmarks block broadcast browser buckets budget build builds bytes cache cast cents channel checkpoint checkpoints child client clients cluster clusters code commits
        computer consumer container credits cursor dashboard dashboards data dbus dead debugging definition deployment destroy diagnose die dimension disk driver engine
        engineering event events evolution exactly exchange execution executors exit explorer export failover feed feeds fetch filter funnel gaming gate gates hand heap
        hot id idempotent ids image images in ingestion interview istanbul jan job join key keys kill kpis lag lake launch leader left letter letters level live load loads log london maximum
        medallion median micro migration min minus module modulo moment name nearest negative normal notebook notebooks observability off offline offs offsets once
        operations parallel parser partition pause payload payloads per performance phase pipeline plan plans portfolio position positive producer
        profile pruning pseudocode publish quality query queue rank rate reader rebalance region release reliability repository resilience rest restore
        retention retries revision right root run runner s sales salt salting scan scheduler schema server session signal simulation sink skew sleep
        slots snapshot so sort spill stage stages staging standalone standby start statement states status streaming studio sync system tab tail task tasks
        team terminal test tests tier time timeout trade traffic travel trigger tuning unpersist update validator variable version volume warehouse
        was watermark watermarks whiteboard worker workers workflow workspace
    """,
    "tr": "an at disk normal on plan production program staging state test",
}
SAME = {language: {word.casefold() for word in (NAMES + words).split()} for language, words in TWINS.items()}
# How the strip of a lab says that its buttons are still in English.
ENGLISH_ONLY = {"de": "auf Englisch", "tr": "İngilizce"}
# An English term may stand in brackets behind its name, as in "gecikme (lag)". The learner will meet it again in an interview.
TERMS = {"boolean", "broadcast", "channel", "checksum", "cursor", "driver", "exchange", "failover", "heap", "idempotence", "lag", "medallion", "rebalance", "spill",
         "state", "transaction", "volume", "watermark", "namespace", "namespaces", "edit", "root"}
# Names that are ordinary words as well. They count only the way they stand here.
PHRASES = ("Data Engineering Studio", "Traffic Storm", "Pages", "Right(Event)", "Left(InvalidLevel)", "“Exchange”", "events(player, points)",
           "SELECT", "WITH", "OPTIMIZE", "WRITE", "LIMIT", "Auto Loader", "Unity Catalog", "Lakeflow", "Jobs", "Ctrl / ⌘ + Enter", "rewards-ingestion", "players, awards, gross_points", "cluster-admin", "“edit”", "„edit“", "-auto-approve", "„production“", "docker pull python")
# Names inside a sentence that are code: event_id, local[2], evt-042, InvalidLevel, java.lang.String and the path of a file.
# An ending such as in "Kafka’dan" is no word either.
CODE = re.compile(r"[’']\w+|\w+\[\d+\]|\b\w+(?:\.\w+){2,}\b|\b[a-z]+-\d+\b|\b(?:[A-Z][a-z]+){2,}\b|[\w./-]+\.(?:py|sql|jsonl?|ipynb|txt|scala|tf|sh|yml)\b")

# Everything that the lab says, also what is hidden now: the words of an element and what a screen reader says instead.
# The frame and the picture have tests of their own. Code, and what the page itself marks as English, stays as it is.
# A lab may speak between the lines of its code. Then the words stand in an element of their own.
READ = """() => [document.querySelector('title'), ...document.querySelectorAll('body *')].flatMap(element => {
  if (element.closest('script, style, noscript, .st-bar, .st-strip, .st-scene, .st-next')) return [];
  if (element.closest('code, samp') || element.closest('pre:not([role=status])') && !('words' in element.dataset)) return [];
  const voice = element.closest('[lang]');
  if (document.documentElement.lang !== 'en' && voice.lang === 'en' && !('words' in voice.dataset)) return []; // A lab marks a text of its own only when the twin is missing.
  const nodes = element.matches('textarea') ? [] : [...element.childNodes]; // Here the learner writes code.
  return [...nodes.filter(child => child.nodeType === Node.TEXT_NODE).map(child => child.data),
    ...['aria-label', 'aria-valuetext', 'title', 'placeholder', 'data-column'].map(name => element.getAttribute(name) ?? '')].map(text => text.trim()).filter(Boolean);
})"""
# What somebody has set up and where a run stands.
STATE = """() => [...document.querySelectorAll('main :is(a, button, details, input, select, textarea, [id], [class])')].filter(part => !part.closest('.st-scene'))
  .map(part => [part.tagName, part.id, part.className, part.hidden, part.open, part.disabled, part.tagName === 'OUTPUT' || part.value, part.checked, part.href,
    part.getAttribute('aria-current'), part.getAttribute('aria-pressed'), part.style.cssText, [...part.options ?? []].map(option => option.value)].join())"""
# Where the lab says something at all. A twin without words leaves its place empty. One that is missing shows the English words, see test_design_rules.mjs.
SPOKEN = """() => [...document.querySelectorAll('title, [data-words], TWINS')].map(part =>
  [part.tagName, part.id, part.className, Boolean(part.textContent.trim()),
    ...['aria-label', 'aria-valuetext', 'placeholder', 'title'].map(name => ![null, '', 'undefined'].includes(part.getAttribute(name)))].join())""".replace(
    "TWINS", ", ".join(f"[data-{language}{part}]" for language in OTHERS for part in ("", "-aria-label", "-placeholder", "-title")))
# A guess at the picture is no news for the lab below it. Even the same words again would make a screen reader read them once more.
GUESS = """() => {
  const watch = new MutationObserver(() => {});
  watch.observe(document.querySelector('main'), {childList: true, characterData: true, subtree: true});
  document.dispatchEvent(new CustomEvent('studio-progress'));
  const touched = watch.takeRecords().map(record => record.target.closest ? record.target : record.target.parentElement);
  watch.disconnect();
  return touched.filter(part => !part.closest('.st-scene')).map(part => part.id || part.tagName);
}"""
# The way that another tab changes the language: no click, and the focus stays where it is.
SPEAK = "async language => (await import(new URL('studio-state.js', document.baseURI))).setLanguage(language)"
# Gives the focus to each part of the lab that has not had it yet, and changes the language to English and back.
FOCUS = """async () => {
  const {language, setLanguage} = await import(new URL('studio-state.js', document.baseURI)), here = language();
  const parts = () => [...document.querySelectorAll('main :is(a, button, input, select, summary)')], tried = window.tried ??= new Set(), lost = [];
  const place = part => part.parentElement ? place(part.parentElement) + '/' + [...part.parentElement.children].indexOf(part) : '';
  for (const part of document.querySelectorAll('main details')) part.open = true;
  for (let index = 0; index < parts().length; index++) {
    const part = parts()[index];
    part.focus();
    if (tried.has(place(part)) || document.activeElement !== part) continue;
    tried.add(place(part));
    for (const next of ['en', here]) {
      setLanguage(next);
      if (document.activeElement !== parts()[index]) lost.push(parts()[index].outerHTML.slice(0, 90));
    }
  }
  return {tried: tried.size, lost};
}"""
# Words that a narrow place has cut in the middle, that stick out of their box or that a list hides.
ROOM = """() => {
  const found = new Set(), box = element => element.getBoundingClientRect();
  // What is one pixel wide is there for screen readers only.
  const hidden = element => element !== document.body && (box(element).width < 2 || hidden(element.parentElement));
  if (document.documentElement.scrollWidth > innerWidth) found.add('the page is wider than the window');
  for (const element of document.querySelectorAll('main *, footer *, .st-tools *, .st-strip *, .st-next *')) {
    if (hidden(element) || element.closest('.st-scene, pre, option')) continue;
    for (const child of element.childNodes) if (child.nodeType === Node.TEXT_NODE) for (const word of child.data.matchAll(/[\\p{L}\\d]+(?:[.,:]\\d+)*/gu)) {
      if (word[0].length < 4) continue;
      const range = document.createRange();
      range.setStart(child, word.index);
      range.setEnd(child, word.index + word[0].length);
      // Where a soft hyphen divides a word, the hyphen itself counts as the beginning of the second half.
      const lines = [...range.getClientRects()].slice(child.data[word.index - 1] === '\u00ad' ? 1 : 0);
      if (new Set(lines.map(line => Math.round(line.top))).size > 1) found.add(`"${word[0]}" is cut`);
      if (lines.some(line => line.right > box(element).right + 1)) found.add(`"${word[0]}" sticks out`);
    }
  }
  for (const list of document.querySelectorAll('main select')) if (box(list).width && list.selectedOptions.length && !list.closest('.st-scene')) {
    const style = getComputedStyle(list), words = document.createElement('span');
    words.style.cssText = `position: absolute; white-space: nowrap; font: ${style.font}; letter-spacing: ${style.letterSpacing} !important`;
    words.textContent = list.selectedOptions[0].text;
    document.body.append(words);
    if (box(words).width > list.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - 16) found.add(`"${words.textContent}" does not fit into its list`);
    words.remove();
  }
  return [...found];
}"""


def words_of(text):
    """The words of a text without numbers, terms in brackets and code."""
    for phrase in PHRASES:
        text = text.replace(phrase, "")
    text = re.sub(r"\((\w+)\)", lambda found: "" if found[1] in TERMS else found[0], text)
    return {word.casefold() for word in re.findall(r"\w+", CODE.sub("", text)) if word.isalpha()}


# ---------- The walks. Each step says its name, and the test looks at the page. ----------
# They work in every language, so they find every control by its ID, its value or its place.


def each(page, selector):
    """Press every button of a group. The lab may draw the group again after a press."""
    for index in range(page.locator(selector).count()):
        page.locator(selector).nth(index).click()
        yield f"{selector} {index}"


REAL, NOTHING = "the real answer", "no answer"


def reply_to(route, reply):
    route.continue_() if reply == REAL else route.abort() if reply == NOTHING else route.fulfill(**reply)


def answer(page, pattern, press, *answers):
    """Look at a lab while its data is on the way, and after each answer that it can get."""
    for name, reply in answers:
        held = []
        page.route(pattern, lambda route: held.append(route))
        press()
        for _ in range(500):
            if held:
                break
            page.wait_for_timeout(20)
        else:
            raise AssertionError(f"The lab never asked for {pattern}")
        yield name + ", on the way"
        for route in held:  # A pattern may stand for more than one file. Then the lab says something about each.
            waiting = page.evaluate(READ)
            reply_to(route, reply)
            page.wait_for_function(f"waiting => JSON.stringify(({READ})()) !== JSON.stringify(waiting)", arg=waiting)
        page.unroute(pattern)
        yield name


WITHOUT = ("without data", {"status": 503})


def architecture(page):
    expect(page.locator("#evidence")).to_contain_text("SIGKILL")
    for summary in page.locator("#inputs summary").all():
        summary.click()
    yield "start"
    for preset in ("launch", "liveops", "global"):
        page.select_option("#preset", preset)
        yield preset
    page.click("#pin")
    yield "saved"
    for pattern in ("kappa", "lambda", "batch"):
        page.select_option("#pattern", pattern)
        for cloud, compute, sink in (("AWS", "native", "Snowflake"), ("GCP", "native", "DuckDB"), ("AWS", "Databricks", "DuckDB")):
            for name, value in (("cloud", cloud), ("compute", compute), ("sink", sink)):
                page.select_option("#" + name, value)
            for step in each(page, "#flow button"):
                yield f"{pattern} {cloud} {compute} {step}"
    page.click("#clear")
    yield "comparison closed"
    for name, value in (("dau", "0"), ("dau", "1.5"), ("headroom", "0.5"), ("hotDays", "400")):
        page.fill("#" + name, value)
        expect(page.locator("#error")).not_to_be_empty()
        yield f"{name} = {value}"
        page.click("#reset")
    page.click("#present")
    yield "presenter view"
    page.click("#present")
    page.click('[data-view="learn"]')
    yield "notes"
    page.click('[data-view="quiz"]')
    page.clock.install(time="2026-12-25T10:00:00Z")
    page.clock.pause_at("2026-12-25T11:00:00Z")
    page.click("#start")
    yield "first question"
    for number, right in enumerate((1, 2, 0, 1, 2, 0, 1, 2)):
        if number == 2:
            page.clock.fast_forward(91_000)
        else:
            page.locator("#question button").nth((right + number % 2) % 3).click()
        yield f"answer {number}"
        page.click("#next")
        yield f"after answer {number}"
    page.clock.resume()
    yield from answer(page, "**/resilience.json", lambda: page.reload(wait_until="commit"), WITHOUT)


MEASURED = measure()
ALERTS = {"health": "degraded", "error_rate": .25, "alerts": [*alerts_for(9, 9, 900, THRESHOLDS), "One or more consumer commits failed"]}


def operations(page, data="**/operations.json"):
    if data.endswith(".json"):
        expect(page.locator("#simulation")).to_be_visible()
    yield "start"
    alarm = {**MEASURED, "measured": {**MEASURED["measured"], **ALERTS}}
    yield from answer(page, data, lambda: page.click("#run-measurement"), ("alarm", {"json": alarm}), WITHOUT, ("measured", {"json": MEASURED}))
    for scenario in ("slow_consumer", "stale_source"):
        page.select_option("#scenario", scenario)
        for step in each(page, "#timeline button"):
            yield f"{scenario} {step}"


STREAMS = json.loads((ROOT / "docs/evidence/streaming.json").read_text(encoding="utf-8"))
SKEWED, EVEN = STREAMS["cases"]["baseline"], STREAMS["cases"]["optimized"]


def streaming(page):
    expect(page.locator("#results")).to_be_visible()
    yield "start"
    for route in ("baseline", "optimized"):
        page.select_option("#scenario", route)
        for step in each(page, "#timeline button"):
            yield f"{route} {step}"
    turned = {**STREAMS, "cases": {"baseline": EVEN, "optimized": SKEWED}}
    alike = {**STREAMS, "cases": {"baseline": {**EVEN, "throughput_eps": 0}, "optimized": EVEN}}
    yield from answer(page, "**/streaming.json", lambda: page.reload(wait_until="commit"), ("higher", {"json": turned}), ("equal", {"json": alike}), WITHOUT)


def resilience(page):
    expect(page.locator("#case-result")).to_be_visible()
    yield "start"
    for case in ("spark", "event-time", "schema", "failover", "kafka", "benchmark"):
        page.select_option("#lab-case", case)
        for step in each(page, "#case-timeline button"):
            yield f"{case} {step}"
    for stage in ("produce_ack", "kafka_to_batch", "batch_processing", "end_to_end"):
        page.select_option("#trial-stage", stage)
        yield stage
    yield from answer(page, "**/resilience.json", lambda: page.reload(wait_until="commit"), WITHOUT)


def reliability(page, data="**/reliability.json"):
    yield "start"
    for case in ("missing", "corrupt", "late"):
        page.check(f"[name=scenario][value={case}]")
        yield "chosen: " + case
        page.click("#reliability button[type=submit]")
        expect(page.locator("#reliability-trace")).to_be_visible(timeout=30_000)  # The local Studio really repairs an archive.
        yield "result: " + case
    failed = {**recover("late"), "blocked": False, "recovered": False, "idempotent": False}
    yield from answer(page, data, lambda: page.click("#reliability button[type=submit]"),
                      ("failed", {"json": {"late": failed} if data.endswith(".json") else failed}), WITHOUT)


INGESTION = json.loads((ROOT / "docs/evidence/ingestion.json").read_text(encoding="utf-8"))["matrix"]
FAULTS = ("rate_limit", "repeated_page", "crash")


def choose(page, faults, order, key, guess):
    for name in FAULTS:
        page.locator(f"[name={name}]").set_checked(name in faults)
    for name, value in (("save_cursor", order), ("dedupe_key", key), ("prediction", guess)):
        page.select_option(f"[name={name}]", value)


def ingestion(page):
    expect(page.locator("#run")).to_be_enabled()
    yield "start"
    page.select_option("#file", "manifest")
    yield "nothing to see yet"
    # Three runs step by step, and the ends of the others that have more to say.
    for whole, *choices in (
        (True, FAULTS, "with_data", "player_points", "duplicated"), (True, FAULTS, "before_data", "none", "exact"),
        (False, ("crash",), "before_data", "none", ""), (False, ("crash",), "before_data", "event_id", "missing"),
        (False, (), "before_data", "event_id", "both"), (False, (), "before_data", "player_points", ""),
        (False, ("rate_limit",), "with_data", "none", ""), (True, FAULTS, "after_data", "event_id", "exact"),
    ):
        choose(page, *choices)
        page.click("#run")
        while whole and page.locator("#next").is_enabled():
            yield f"{choices}: {page.locator('#position').text_content()}"
            page.click("#next")
        if not whole:
            page.click("#end")
        yield f"{choices}: result"
    merged = page.locator("#merged")
    yield from answer(page, "**/duck-engine.js", lambda: page.click("#merge"), ("no engine file", NOTHING), ("merge", REAL))
    page.fill("#sql", page.input_value("#sql").replace("THEN event_id", "THEN load || ':' || position"))
    page.click("#merge")
    expect(merged).to_contain_text("✗", timeout=30_000)
    yield "wrong merge"
    page.route("**/duckdb-browser-eh.worker.js", lambda route: route.abort())
    page.click("#merge")
    expect(merged).not_to_have_text(re.compile("…$"))
    yield "no engine"
    yield from answer(page, "**/ingestion.json", lambda: page.reload(wait_until="commit"), WITHOUT)


def ingestion_runner(page):
    """The same page on the computer of the learner, where each run starts a container. The answers of the local server are recorded runs."""
    recorded = next(run for run in INGESTION if all(run["request"][name] for name in FAULTS))
    manifest, calm = recorded["attempt"]["manifest"], {"current": None, "last": None, "errors": {}}

    def project(changed=None, **summary):
        """What the server says about a run that has published its rows."""
        return {**calm, "parameters": manifest["parameters"], "current": {
            "manifest": manifest | (changed or {}), "datasets": recorded["datasets"], "summary": {**recorded["verdict"], "feed": FEED, "files": {}, **summary}}}

    def ended(status, reason=None):
        return {"json": {"project": {**calm, "last": {"attempt": {"manifest": {"status": status}, "reason": reason, "log": ""}}}}}

    def state(active=None, **changes):
        return {"json": {"projects": [{**calm, "parameters": manifest["parameters"], **changes}], "active": active}}

    expect(page.locator("#run")).to_be_enabled()  # The page has asked this server and got no answer.
    here, reload = "**/api/ingestion", lambda: page.reload(wait_until="commit")
    yield from answer(page, here, reload, ("not open", {"status": 503, "json": {"error": "The local workspace could not be opened. Check the runner's terminal output."}}),
                      ("first visit", state(parameters=manifest["parameters"] | {"dedupe_key": "my_key"})))
    page.select_option("#file", "log")
    yield "no log"
    page.select_option("[name=dedupe_key]", "event_id")
    yield from answer(page, here + "/run", lambda: page.click("#run"),
                      ("failed", ended("failed", "The program exited with status 1.")), ("too slow", ended("timed_out")), ("cancelled", ended("cancelled")),
                      ("nothing", {"json": {"project": calm}}), ("something else", {"json": {"project": {**project(), "current": {**project()["current"], "summary": None}}}}),
                      ("busy", {"status": 409, "json": {"error": "Wait for the active cell or workspace run to finish."}}),
                      ("a cleanup", {"status": 409, "json": {"error": "Project rewards-ingestion is busy. Wait for its run or cleanup to finish."}}),
                      ("no words", {"status": 500, "json": {}}), ("no answer to read", {"body": "?"}), ("no answer", NOTHING),
                      ("another program", {"json": {"project": project({"code": {"digest": "another"}}, exactly_once=False, wrong=["A"], different=["player_totals"])}}))
    page.click("#end")
    yield "the result of another program"
    # The producer sends A once more with other points. Then nobody knows which delivery is right.
    whole = next(run for run in INGESTION if run["request"] == dict.fromkeys(FAULTS, False) | {"save_cursor": "after_data", "dedupe_key": "event_id"})
    rows, odd = whole["datasets"], {**FEED[2], "points": 80}
    rows = {**rows, "awards": [row for row in rows["awards"] if row["event_id"] != "A"], "quarantine": [FEED[0], odd],
            "timeline": [{**row, "withdrawn": ["A"]} if row.get("added") == ["C"] else row for row in rows["timeline"]]}
    contradiction = project(feed=[*FEED[:2], odd, FEED[3]], exactly_once=True, wrong=[], different=[])
    contradiction["current"] |= {"manifest": whole["attempt"]["manifest"], "datasets": rows}
    yield from answer(page, here + "/run", lambda: page.click("#run"), ("two versions of one event", {"json": {"project": contradiction}}))
    page.click("#end")
    expect(page.locator("#feed .quarantined")).to_have_count(2)
    yield "an event in quarantine"
    yield from answer(page, here, reload, ("the last result is something else", state(**{**project(), "current": {**project()["current"], "summary": None}})))
    page.route(re.compile("/api/ingestion$"), lambda route: route.fulfill(**state(active={"project": "rewards-ingestion"}, **project())))
    yield from answer(page, here + "/progress", reload, ("a run from an earlier visit", {"json": {"active": None}}))


def set_metrics(page, clock, split, late, day, refunds, export, guess=""):
    for name, value in (("clock", clock), ("day", day), ("refunds", refunds), ("export", export), ("prediction", guess)):
        page.select_option(f"[name={name}]", value)
    for name, value in (("split_refund", split), ("late_refund", late)):
        page.locator(f"[name={name}]").set_checked(value)


def metrics(page):
    expect(page.locator("#run")).to_be_enabled()
    yield "start"
    page.select_option("#file", "csv")
    yield "nothing to see yet"
    # Two runs step by step, and the ends of the others that have more to say.
    for whole, *choices in (
        (True, "istanbul", True, True, "utc", "award_day", "replace", "right"), (True, "istanbul", True, True, "session", "drop_award", "append", "both"),
        (False, "istanbul", False, True, "utc", "arrival_day", "append", "apart"), (False, "utc", True, False, "session", "join_first", "replace", "file"),
        (False, "istanbul", True, True, "utc", "join_first", "append", "right"), (False, "istanbul", False, False, "session", "award_day", "append"),
        (False, "utc", False, False, "utc", "drop_award", "append"), (False, "utc", False, False, "utc", "arrival_day", "replace", "file"),
        (False, "utc", False, False, "utc", "join_first", "replace", "both"), (False, "istanbul", True, True, "utc", "drop_award", "replace"),
    ):
        set_metrics(page, *choices)
        page.click("#run")
        while whole and page.locator("#next").is_enabled():
            yield f"{choices}: {page.locator('#position').text_content()}"
            page.click("#next")
        if not whole:
            page.click("#end")
        yield f"{choices}: result"
    answered = page.locator("#answered")
    yield from answer(page, "**/duck-engine.js", lambda: page.click("#ask"), ("no engine file", NOTHING), ("own definition", REAL))
    page.fill("#sql", "SELECT 1 AS cohort_day")
    page.click("#ask")
    expect(answered).to_contain_text("✗", timeout=30_000)
    yield "missing columns"
    page.fill("#sql", "SELECT * FROM (SELECT cohort_day, 0 AS day_number, 1 AS players, 1 AS awards, 1 AS gross_points, 0 AS refunded_points, 1 AS net_points "
              "FROM (SELECT DATE '2026-01-04' AS cohort_day))")
    page.click("#ask")
    expect(answered).to_contain_text("7", timeout=30_000)
    yield "wrong days"
    page.click("#reset")
    yield "the definition again"


def metrics_runner(page):
    """The same page on the computer of the learner, where each run starts dbt. The answers of the local server are recorded runs."""
    request = {"seed": 42, "mode": "story", "clock": "istanbul", "split_refund": True, "late_refund": True, "day": "utc", "refunds": "award_day", "export": "append"}
    datasets, files = story_of(request), metrics_files()
    manifest = {**metrics_evidence()["designs"][0]["attempt"]["manifest"], "parameters": request}
    judged, calm = MetricsLab.summary(None, files | {"parameters.json": json.dumps(request).encode()}, datasets), {"current": None, "last": None, "errors": {}}

    def project(changed=None, rows=None, **summary):
        """What the server says about a run that has published its rows."""
        return {**calm, "parameters": request, "current": {"manifest": manifest | (changed or {}), "datasets": rows or datasets, "summary": {**judged, **summary}}}

    def ended(status, reason=None):
        return {"json": {"project": {**calm, "last": {"attempt": {"manifest": {"status": status}, "reason": reason, "log": ""}}}}}

    def state(active=None, **changes):
        return {"json": {"projects": [{**calm, "parameters": request, **changes}], "active": active}}

    expect(page.locator("#run")).to_be_enabled()  # The page has asked this server and got no answer.
    here, reload = "**/api/metrics", lambda: page.reload(wait_until="commit")
    yield from answer(page, here, reload, ("not open", {"status": 503, "json": {"error": "The local workspace could not be opened. Check the runner's terminal output."}}),
                      ("first visit", state(parameters=request | {"refunds": "own_1"})))
    page.select_option("#file", "log")
    yield "no log"
    page.select_option("[name=refunds]", "award_day")
    unread = [{**file, "text": "?"} for file in datasets["exports"]]
    unjudged = [{**build, "files": [{"clock": "istanbul", "export": "append", "rows": None, "problem": "Its columns are ?."}]} for build in judged["builds"]]
    yield from answer(page, here + "/run", lambda: page.click("#run"),
                      ("failed", ended("failed", "The program exited with status 1.")), ("too slow", ended("timed_out")), ("cancelled", ended("cancelled")),
                      ("nothing", {"json": {"project": calm}}), ("something else", {"json": {"project": {**project(), "current": {**project()["current"], "summary": None}}}}),
                      ("busy", {"status": 409, "json": {"error": "Wait for the active cell or workspace run to finish."}}),
                      ("no words", {"status": 500, "json": {}}), ("no answer to read", {"body": "?"}), ("no answer", NOTHING),
                      ("another program", {"json": {"project": project({"code": {"digest": "another"}})}}),
                      ("a file that nobody can read", {"json": {"project": project(rows={**datasets, "exports": unread}, builds=unjudged)}}))
    page.click("#end")
    yield "the result without a file"
    failed = ended("failed", "The program exited with status 1.")["json"]["project"]["last"]
    yield from answer(page, here, reload, ("the last result is something else", state(**{**project(), "current": {**project()["current"], "summary": None}})),
                      ("a failed run after a good one", state(**{**project(), "last": failed})))
    page.route(re.compile("/api/metrics$"), lambda route: route.fulfill(**state(active={"project": "rewards-metrics"}, **project())))
    yield from answer(page, here + "/progress", reload, ("a run from an earlier visit", {"json": {"active": None}}))


def set_cluster(page, incident, guess="", **choices):
    page.select_option("[name=incident]", incident)
    for name, value in choices.items():
        page.locator(f"[name={name}]").set_checked(value) if name == "slip" else page.select_option(f"[name={name}]", value)
    page.select_option("[name=prediction]", guess)


def cluster(page):
    expect(page.locator("#run")).to_be_enabled()
    yield "start"
    page.select_option("#file", "manifest")
    yield "nothing to see yet"
    for step in each(page, "#roles button"):
        yield step
    # One story of each incident step by step, and the ends of the others that have more to say.
    for whole, incident, guess, choices in (
        (True, "state", "both", {"state": "one_state", "slip": False}), (False, "state", "refused", {"state": "own_state", "slip": True}),
        (False, "state", "lost", {"state": "workspaces", "slip": True}), (False, "state", "", {"state": "workspaces", "slip": False}),
        (True, "theft", "staging", {"rights": "edit"}), (False, "theft", "nothing", {"rights": "cluster_admin"}), (False, "theft", "everything", {"rights": "none"}),
        (True, "restart", "kept", {"ledger": "container", "restart": "computer"}), (False, "restart", "lost", {"ledger": "empty_dir", "restart": "process"}),
        (False, "restart", "", {"ledger": "volume", "restart": "pod"}), (False, "restart", "kept", {"ledger": "empty_dir", "restart": "pod"}),
        (True, "teardown", "clean", {"teardown": "by_hand"}), (False, "teardown", "rest", {"teardown": "empty_state"}), (False, "teardown", "all", {"teardown": "destroy"}),
    ):
        set_cluster(page, incident, guess, **choices)
        page.click("#run")
        while whole and page.locator("#next").is_enabled():
            yield f"{incident} {choices}: {page.locator('#position').text_content()}"
            page.click("#next")
        if not whole:
            page.click("#end")
            page.click("#back")
            yield f"{incident} {choices}: before the end"
            page.click("#next")
        yield f"{incident} {choices}: result"
    page.select_option("#file", "rows/steps")
    yield "rows"


def cluster_runner(page):
    """The same page on the computer of the learner, where each run builds a cluster. The answers of the local server are recorded runs."""
    request = {"seed": 42, **cluster_evidence()["stories"][0]["attempt"]["manifest"]["parameters"], "incident": "restart", "ledger": "empty_dir", "restart": "pod"}
    datasets, files = cluster_story(request), cluster_files()
    manifest = {**cluster_evidence()["stories"][0]["attempt"]["manifest"], "parameters": request}
    calm = {"current": None, "last": None, "errors": {}}

    def project(changed=None, rows=None):
        """What the server says about a run that has published its rows."""
        rows = rows or datasets
        summary = ClusterLab.summary(None, files | {"parameters.json": json.dumps(request).encode()}, rows)
        return {**calm, "parameters": request, "current": {"manifest": manifest | (changed or {}), "datasets": rows, "summary": summary}}

    def ended(status, reason=None, log=""):
        return {"json": {"project": {**calm, "last": {"attempt": {"manifest": {"status": status}, "reason": reason, "log": log}}}}}

    def state(active=None, **changes):
        return {"json": {"projects": [{**calm, "parameters": request, **changes}], "active": active}}

    expect(page.locator("#run")).to_be_enabled()  # The page has asked this server and got no answer.
    here, reload = "**/api/cluster", lambda: page.reload(wait_until="commit")
    yield from answer(page, here, reload, ("not open", {"status": 503, "json": {"error": "The local workspace could not be opened. Check the runner's terminal output."}}),
                      ("first visit", state(parameters=request | {"ledger": "own_1"})))
    page.select_option("#file", "log")
    yield "no log"
    page.select_option("[name=ledger]", "empty_dir")
    failed = "The program exited with status 1."
    unlike = {**datasets, "seen": [{**row, "objects": [[kind, name, number + (row["step"] > 3)] for kind, name, number in row["objects"]], "awards": row["awards"][:1]}
                                   for row in datasets["seen"]]}
    yield from answer(page, here + "/run", lambda: page.click("#run"),
                      ("failed", ended("failed", failed, "$ terraform apply\n\nThe workers did not come to rest.\n")), ("too slow", ended("timed_out")),
                      ("cancelled", ended("cancelled")), ("no image", ended("failed", "Docker is not running, or an image is missing. Get it with: docker pull python")),
                      ("nothing", {"json": {"project": calm}}), ("something else", {"json": {"project": {**project(), "current": {**project()["current"], "summary": None}}}}),
                      ("another story", {"json": {"project": project({"parameters": request | {"incident": "day"}})}}),
                      ("busy", {"status": 409, "json": {"error": "Wait for the active cell or workspace run to finish."}}),
                      ("no words", {"status": 500, "json": {}}), ("no answer to read", {"body": "?"}), ("no answer", NOTHING),
                      ("another program", {"json": {"project": project({"code": {"digest": "another"}}, unlike)}}))
    while page.locator("#next").is_enabled():
        page.click("#next")
        yield f"another program: {page.locator('#position').text_content()}"
    broken = ended("failed", failed)["json"]["project"]["last"]
    yield from answer(page, here, reload, ("the last result is something else", state(**{**project(), "current": {**project()["current"], "summary": None}})),
                      ("a failed run after a good one", state(**{**project(), "last": broken})))
    # A run that another visit has started. The page asks for its steps until it has ended.
    going = {"active": {"project": "rewards-cluster", "progress": None}}
    page.route(re.compile("/api/cluster$"), lambda route: route.fulfill(**state(active=going["active"], **project())))
    page.route(here + "/progress", lambda route: route.fulfill(json=going))
    page.reload(wait_until="commit")
    expect(page.locator("#busy")).to_be_visible(timeout=20_000)
    said = page.locator("#running")
    for finished in (0, 1, 3, 9):
        going["active"] = {"project": "rewards-cluster", "progress": {"staged_rows": finished}}
        expect(said).to_contain_text(re.compile({0: ".", 1: "1", 3: "3", 9: "^(Every|Alle Sch|Bütün)"}[finished]), timeout=10_000)
        yield f"{finished} finished steps"
    page.route(here + "/cancel", lambda route: route.abort())
    page.click("#cancel")
    expect(page.locator("#cancel")).to_be_enabled()
    yield "nobody has heard the cancellation"


def simulator(page):
    def onward(name):
        """From here to the end, or to the question that the learner has to answer first."""
        yield name
        while page.locator("#next").is_enabled():
            page.click("#next")
            yield f"{name} {page.locator('#position').text_content()}"

    yield from onward("the way of one event")
    for topic in ("scala", "kafka", "terraform", "ci", "spark"):
        link = page.locator(f'#topics a[href="#{topic}"]')
        link.click()
        expect(link).to_have_attribute("aria-current", "page")
        for mode in ("normal", "incident"):
            page.select_option("#mode", mode)
            yield from onward(f"{topic} {mode}")
    page.select_option("#mode", "interview")
    yield from onward("question")
    page.clock.install(time="2026-12-25T10:00:00Z")
    page.clock.pause_at("2026-12-25T11:00:00Z")
    page.click("#reveal")
    yield "playing"
    page.click("#play")
    page.click("#present")
    yield "a break in the presenter view"


def execution(page):
    expect(page.locator("#experiments button")).to_have_count(6)
    expect(page.locator("#cases button")).to_have_count(5)
    yield "start"
    page.select_option("#side", "optimized")
    for step in each(page, "#experiments button"):
        yield step
    page.locator("#experiments button").nth(2).click()  # This one has several jobs.
    page.select_option("#run", "1")
    for step in each(page, "#joblist button"):
        page.locator("#stages button").last.click()
        page.locator("#tasks button").first.click()
        yield step
    for step in each(page, "#cases button"):
        yield step
    yield from answer(page, re.compile(r"/(execution|incidents)\.json$"), lambda: page.reload(wait_until="commit"), WITHOUT)


def stopped_clock(page):
    """A query takes 0 ms now, and nobody runs out of time before the walk says so."""
    page.clock.install(time="2026-12-25T10:00:00Z")
    page.clock.pause_at("2026-12-25T11:00:00Z")


def filled(page, box, text, button, answer):
    """Give a lab a text and wait until it has said something else than that it works."""
    page.locator(box).fill(text)
    page.click(button)
    expect(page.locator(answer)).not_to_have_text(re.compile("…$"), timeout=35_000)


def notebook(page):
    expect(page.locator("#versions button")).to_have_count(3)
    stopped_clock(page)
    yield "start"
    first, cell = page.locator(".execute").first, "#cells article:first-child "
    yield from answer(page, "**/duckdb-eh.wasm", first.click, ("a cell", REAL))
    filled(page, cell + "textarea", "DROP TABLE players", cell + ".execute", cell + "pre")
    yield "no query"
    page.fill(cell + "textarea", "SELECT 1 AS one")
    page.click("#all")
    expect(page.locator("#cells pre").last).not_to_be_empty(timeout=35_000)
    yield "all cells"
    page.click("#open")
    yield "nothing saved"
    page.click("#save")
    yield "saved"
    page.click("#open")
    yield "opened again"
    one = {"cell_type": "code", "source": "SELECT 1"}
    for name, content in (
        ("no JSON", "?"), ("another version", '{"nbformat": 3}'), ("no cells", json.dumps({"nbformat": 4, "cells": []})),
        ("no text", json.dumps({"nbformat": 4, "cells": [{**one, "source": 1}]})),
        ("another language", json.dumps({"nbformat": 4, "cells": [{**one, "metadata": {"language": "cobol"}}]})), ("too large", " " * 1_048_577),
    ):
        told = page.locator("#notice").text_content()
        page.set_input_files("#file", {"name": "book.ipynb", "mimeType": "application/json", "buffer": content.encode()})
        expect(page.locator("#notice")).not_to_have_text(told)
        yield "import: " + name
    page.click("#demo")
    yield "shared example"
    page.click("#start")
    yield "challenge"
    filled(page, "#answer", "SELECT 1 AS player", "#submit", "#grade")
    yield "wrong answer"
    page.select_option("#question", "count")
    yield "second question"
    page.fill("#answer", "SELECT player, count(*) AS awards FROM events WHERE points > 0 GROUP BY player ORDER BY player")
    yield from answer(page, "**/duckdb-eh.wasm", lambda: page.click("#submit"), ("right answer", REAL))
    page.click("#start")
    page.clock.fast_forward(181_000)
    yield "no time left"
    page.select_option("#language", "scala")
    yield "another program"
    page.click("#begin")
    yield "five minutes"
    page.fill("#fix", "def awards(events: DataFrame): DataFrame = events")
    yield "changed"
    page.clock.fast_forward(301_000)
    yield "five minutes later"
    for strategy in ("smj", "salt", "aqe", "broadcast", "cache"):
        page.select_option("#spark-strategy", strategy)
        yield strategy
        page.click("#spark-step")
        yield strategy + ", its tasks"
    page.click("#spark-step")
    yield "the result of the plan"
    page.click("#spark-play")
    yield "the plan plays"
    page.click("#spark-play")
    page.select_option("#trial", "1")
    yield "second run"
    for step in each(page, "#versions button"):
        yield step
    yield from answer(page, "**/performance.json", lambda: page.reload(wait_until="commit"), WITHOUT)


FAILED = "Private checks failed. Review positive-point filtering, duplicates, aliases, and player order."


def notebook_runner(page):
    """The same page on the computer of the learner, where Spark runs in a container."""
    expect(page.locator("#versions button")).to_have_count(3)
    page.route("**/api/runtime", lambda route: route.fulfill(json={"spark": True}))
    page.reload()
    expect(page.locator("#versions button")).to_have_count(3)
    stopped_clock(page)
    yield "start"
    printed = {"output": "+-----+\n|total|\n+-----+\n|   10|\n+-----+\n"}
    yield from answer(page, "**/api/cell", page.locator(".execute").nth(1).click, ("a cell", {"json": printed}),
                      ("a cell that fails", {"json": {**printed, "error": "Spark exited with status 1."}}), ("no words", {"status": 500, "json": {}}),
                      ("no answer to read", {"body": "?"}), ("no answer", NOTHING))
    page.click("#shared")
    yield "nothing chosen"
    page.click("#demo")
    yield from answer(page, "**/api/session", lambda: page.click("#shared"), ("together", {"json": printed}),
                      ("too slow", {"json": {"output": "", "error": "Cell timed out."}}), ("together, no words", {"status": 500, "json": {}}),
                      ("together, no answer to read", {"body": "?"}), ("together, no answer", NOTHING))
    page.click("#start")
    yield "challenge"
    yield from answer(page, "**/api/grade", lambda: page.click("#submit"),
                      ("wrong answer", {"json": {"passed": False, "output": "Check duplicates, non-positive values, aliases and ascending order."}}),
                      ("no query", {"status": 400, "json": {"output": "", "error": "Use one valid SELECT on events(player, points)."}}),
                      ("no grade", NOTHING), ("right answer", {"json": {"passed": True, "output": "All three private checks passed."}}))
    page.click("#begin")
    yield "five minutes"
    yield from answer(page, "**/api/grade", lambda: page.click("#check"),
                      ("both faults are left", {"json": {"passed": False, "output": FAILED}}), ("no program", {"json": {"passed": False, "output": FAILED, "error": "Spark exited with status 1."}}),
                      ("no verdict", NOTHING), ("repaired", {"json": {"passed": True, "output": "All three private checks passed."}}))


def lakehouse(page):
    expect(page.locator("#tabs button")).to_have_count(7)
    stopped_clock(page)
    yield "start"
    for step in each(page, "#layers button"):
        yield step
    for button in ("fail", "recover", "next"):
        page.click("#" + button)
        yield button
    for version in ("1", "0"):
        page.select_option("#version", version)
        yield "version " + version
    for step in each(page, "#tabs button"):
        yield step
    page.click("#reset")
    engine, feedback, totals = "**/duckdb-eh.wasm", page.locator("#feedback"), "SELECT player_id, sum(cents) AS revenue_cents FROM silver GROUP BY player_id ORDER BY player_id"
    yield from answer(page, engine, lambda: page.click("#run"), ("a query", REAL))
    filled(page, "#sql", "DROP TABLE silver", "#run", "#feedback")
    yield "no query"
    filled(page, "#sql", "SELECT * FROM range(1001)", "#run", "#feedback")
    yield "too many rows"
    page.click("#challenge")
    yield "challenge"
    filled(page, "#sql", "SELECT player_id FROM silver", "#run", "#feedback")
    yield "wrong answer"
    filled(page, "#sql", totals, "#run", "#feedback")
    yield "right answer"
    page.clock.fast_forward(121_000)
    yield "no time left"
    filled(page, "#sql", totals, "#run", "#feedback")
    yield "too late"
    page.click("#challenge")
    waiting = []
    page.route(engine, lambda route: waiting.append(route))  # The engine is on its way and never arrives.
    for name, end in (("cancelled", lambda: page.click("#cancel")), ("no engine", lambda: page.clock.fast_forward(31_000))):
        with page.expect_request(engine):
            page.click("#run")
        end()
        expect(feedback).not_to_have_text(re.compile("…$"))
        yield name
    for route in waiting:
        route.abort()
    page.unroute(engine)
    yield from answer(page, "**/notebooks.json", lambda: page.reload(wait_until="commit"), WITHOUT)


# Every lab that is not on the list ENGLISH in site/stops.js.
WALKS = {"architecture": architecture, "ingestion": ingestion, "metrics": metrics, "cluster": cluster, "simulator": simulator, "execution": execution, "notebook": notebook, "lakehouse": lakehouse,
         "operations": operations, "streaming": streaming, "resilience": resilience, "reliability": reliability}
# The local Studio runs these labs itself and has other words for that. The test gives the measured answers, so that both walks see the same numbers.
LOCAL = {"operations": partial(operations, data="**/api/operations"), "reliability": partial(reliability, data="**/api/reliability")}
# lakehouse/runner/server.py serves the public site from the root of this computer, and these labs then ask it to run something.
RUNNER = {"ingestion": ingestion_runner, "metrics": metrics_runner, "cluster": cluster_runner, "notebook": notebook_runner}
# 5.2 s and 3.1 % have an English point. 1.391 ms is a thousand, and a version such as 4.0.3 is no number.
POINT = {"de": r"(?<![\d.])\d+\.\d{1,2}\s?(?:s|ms|min|GB|MB|%|\$)(?!\w)", "tr": r"(?<![\d.])\d+\.\d{1,2} (?:sn|ms|dk|GB|\$)|%\d+\.\d{1,2}\b"}


class LanguagesSmoke(unittest.TestCase):
    maxDiff = None

    @classmethod
    def serve(cls, server):
        cls.addClassCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}/"

    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        build(root / SLUG)
        cls.url = cls.serve(Server(("127.0.0.1", 0), partial(QuietHandler, directory=root))) + SLUG + "/"
        cls.local = cls.serve(Studio(("127.0.0.1", 0), LocalHandler))
        cls.runner = cls.serve(Server(("127.0.0.1", 0), partial(QuietHandler, directory=root / SLUG)))
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)
        cls.labs = {stop["page"]: stop for stop in stops() if stop["kind"] == "lab"}

    def learner(self, language, address, wide=False, answered=None):
        """Open a lab in a new browser that remembers a language. wide: with the wide font of CI, see design_smoke.py.
        answered: the picture that this browser has answered before, so that the strip has more to say."""
        context = self.browser.new_context(viewport={"width": 1280, "height": 900}, reduced_motion="reduce")
        self.addCleanup(context.close)
        context.add_init_script(f"localStorage.getItem('studio-language') ?? localStorage.setItem('studio-language', '{language}')")
        if answered:
            saved = {"guesses": {answered: {"first": True, "right": True, "tries": 1, "day": "2026-01-01"}}}
            context.add_init_script(f"localStorage.setItem('studio-progress-v1', '{json.dumps(saved)}')")
        if wide:
            context.add_init_script(f"addEventListener('DOMContentLoaded', {STRETCH})")
        page = context.new_page()
        page.errors, page.questions = [], []
        page.on("pageerror", lambda error: page.errors.append(str(error)))
        page.on("dialog", lambda dialog: (page.questions.append(dialog.message), dialog.accept()))
        page.goto(address)
        return page

    def walks(self, studio=True):
        """Name, address and walk of each lab that belongs to this process."""
        labs = [(name, f"{self.url}{name}.html", walk) for name, walk in WALKS.items()]
        labs += [(name + " with the local runner", f"{self.runner}{name}.html", walk) for name, walk in RUNNER.items()]
        if studio:
            labs += [(name + " in the local Studio", self.local + name, walk) for name, walk in LOCAL.items()]
        part, parts = map(int, os.environ.get("STUDIO_TEST_PART", "1/1").split("/"))
        return labs[part - 1::parts]

    def test_no_english_is_left(self):
        """The words of the English page may not stand on that of another language. Each step also changes the language and back."""
        for name, address, walk in self.walks():
            with self.subTest(lab=name):
                page, english, changed = self.learner("en", address), set(), {}
                for step in walk(page):
                    texts, state, spoken = page.evaluate(READ), page.evaluate(STATE), page.evaluate(SPOKEN)
                    english.update(*map(words_of, texts))
                    for language in OTHERS:
                        page.evaluate(SPEAK, language)
                        changed[language, step] = page.evaluate(READ)
                        self.assertEqual(page.evaluate(STATE), state, f"{step}: the lab is another one after a change of the language")
                        self.assertEqual(page.evaluate(SPOKEN), spoken, f"{step}: a text has no twin in {language}")
                    page.evaluate(SPEAK, "en")
                    self.assertEqual(page.evaluate(READ), texts, f"{step}: the English words did not come back")
                english.update(*map(words_of, page.questions))
                self.assertGreater(len(english), 100)
                self.assertEqual(page.errors, [])
                questions = len(page.questions)
                for language in OTHERS:
                    self.visit(language, address, walk, english - SAME[language], changed, questions)

    def visit(self, language, address, walk, english, changed, questions):
        """Take the same way in another language. It has to show the words that a change of the language gave, and none of the English ones."""
        page, left = self.learner(language, address), {}
        self.assertEqual(page.locator("html").get_attribute("lang"), language)
        expect(page.locator(".st-path")).not_to_contain_text(ENGLISH_ONLY[language])
        for step in walk(page):
            texts = page.evaluate(READ)
            self.assertEqual(texts, changed[language, step], f"{step}: a change of the language gives other words than a new visit")
            self.assertEqual(page.evaluate(GUESS), [], f"{step}: a guess at the picture changes the lab")
            for text in texts:
                self.assertNotRegex(text, POINT[language], step)
                for word in words_of(text) & english:
                    left.setdefault(word, f"{step}: {text[:120]}")
        self.assertEqual(len(page.questions), questions)
        for text in page.questions:  # The browser asks them in a window of its own.
            self.assertEqual(words_of(text) & english, set(), text)
        self.assertEqual(left, {})
        self.assertEqual(page.errors, [])

    def test_words_have_room(self):
        for (name, address, walk), language in product(self.walks(studio=False), OTHERS):  # The local Studio says almost the same words.
            with self.subTest(lab=name, language=language):
                page, found = self.learner(language, address, wide=True, answered=self.labs[name.split()[0]]["scene"]), {}
                expect(page.locator(".st-done")).to_be_visible()
                for step in walk(page):
                    for width in (320, 390, 1280):
                        page.set_viewport_size({"width": width, "height": 900})
                        page.wait_for_function("width => innerWidth === width", arg=width)
                        for fault in page.evaluate(ROOM):
                            found.setdefault(f"{fault} at {width}", step)
                self.assertEqual(found, {})
                self.assertEqual(page.errors, [])

    def test_another_tab_changes_the_language_and_the_focus_stays(self):
        for (name, address, walk), language in product(self.walks(), OTHERS):
            with self.subTest(lab=name, language=language):
                page, tried = self.learner(language, address), 0
                for step in walk(page):
                    result = page.evaluate(FOCUS)
                    self.assertEqual(result["lost"], [], step)
                    tried = max(tried, result["tried"])
                self.assertGreater(tried, 8)

    def test_the_strip_says_which_labs_are_still_english(self):
        self.assertEqual({name for name, stop in self.labs.items() if not stop["english"]}, set(WALKS), "a lab that speaks more than English needs a walk")
        name = next(name for name, stop in self.labs.items() if stop["english"])
        for language in OTHERS:
            page = self.learner(language, f"{self.url}{name}.html")
            expect(page.locator(".st-path")).to_contain_text(ENGLISH_ONLY[language])
            self.assertEqual(page.locator("html").get_attribute("lang"), "en")


if __name__ == "__main__":
    unittest.main()
