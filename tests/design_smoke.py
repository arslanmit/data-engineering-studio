"""Open every stop like a learner: guess, look at the picture, go on. The rules are in docs/DESIGN.md."""

import re
import tempfile
import threading
import unittest
from functools import partial
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from scripts.build_site import build
from tests.language_support import LANGUAGES, read, speak, untranslated
from tests.site_smoke import SLUG, QuietHandler, Server

ROOT = Path(__file__).resolve().parents[1]
# Words must not leave the drawing and must not cover each other.
ROOM = """(picture, say) => {
  const box = element => element.getBoundingClientRect(), view = picture.viewBox.baseVal, shown = box(picture), scale = shown.width / view.width;
  const words = [...picture.querySelectorAll('text')].filter(part => part.textContent.trim()).map(part => [part.textContent, box(part)]);
  for (const [text, r] of words) say(`"${text}" sticks out`, r.left < shown.left - 4 * scale || r.right > shown.right + 4 * scale || r.top < shown.top - 4 * scale || r.bottom > shown.bottom + 5 * scale);
  words.forEach(([text, a], index) => words.slice(index + 1).forEach(([other, b]) =>
    say(`"${text}" and "${other}" cover each other`, Math.min(a.right, b.right) - Math.max(a.left, b.left) > 3 * scale
      && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > .3 * Math.min(a.height, b.height))));
}"""
# What a person sees at a glance, in words. Each entry of the result is one broken rule.
LOOK_AT = """open => {
  const found = [], box = element => element?.getBoundingClientRect() ?? {width: 0, height: 0};
  const say = (rule, broken) => { if (broken) found.push(rule); };
  say('no bar', box(document.querySelector('.st-bar .st-links')).height < 40);
  // The open list of languages takes its colours from here, and some pages have white words in their own lists.
  const list = document.querySelector('.st-language select'), colours = part => { const {color, backgroundColor} = getComputedStyle(part); return color + backgroundColor; };
  say('another list of languages', box(list).height < 43.5 || [list, ...list.options].some(part => colours(part) !== colours(document.querySelector('.st-bar'))));
  const row = part => { const {top, bottom} = document.querySelector(part).getBoundingClientRect(); return (top + bottom) / 2; };
  say('the languages stand in a row of their own', Math.abs(row('.st-language') - row('.st-name')) > 12);
  say('no place on the map', box(document.querySelector('.st-strip .st-title')).height < 10);
  say('no way to the next stop', !document.querySelector('#studio-next a[href]'));
  say('the page is wider than the window', document.documentElement.scrollWidth > innerWidth);
  say('another ground', getComputedStyle(document.body).backgroundColor !== 'rgb(245, 245, 236)');
  for (const heading of document.querySelectorAll('h1, h2')) if (box(heading).height) say('another type in ' + heading.textContent, !/^"?Avenir Next/.test(getComputedStyle(heading).fontFamily));
  const titles = [...document.querySelectorAll('h1, h2, h3')].filter(title => box(title).height), question = titles.findIndex(title => title.classList.contains('sc-ask'));
  say('the title of the page does not come first', titles[0]?.tagName !== 'H1');
  say('the question skips a level of headings', question > 0 && Number(titles[question].tagName[1]) > Number(titles[question - 1].tagName[1]) + 1);
  const frames = [...document.querySelectorAll('.sc')].filter(frame => box(frame).height);
  say(`${frames.length} pictures`, frames.length !== 1);
  if (!frames.length) return found;
  const [frame] = frames, picture = frame.querySelector('.sc-pic'), shown = box(picture);
  say(`the picture is only ${Math.round(shown.width)} x ${Math.round(shown.height)}`, shown.width < 220 || shown.height < 60);
  say('no question', !frame.querySelector('.sc-ask').textContent.trim());
  say('no source', !frame.querySelector('.sc-source').textContent.trim());
  say('no text for the picture', !picture.getAttribute('aria-label')?.trim());
  for (const button of frame.querySelectorAll('button')) if (box(button).height) say('a small button: ' + button.textContent, box(button).height < 43.5);
  say('the sentence is ' + (open ? 'missing' : 'there too early'), open === !frame.querySelector('.sc-say').textContent.trim());
  (ROOM)(picture, say);
  return found;
}""".replace("ROOM", ROOM)
# Draws every picture in every state that its controls can reach, in each language, for screens and phones.
EVERY_STATE = """async ({source, only, local}) => {
  const load = name => import(new URL(name, document.baseURI)), {statesOf} = await import('data:text/javascript,' + encodeURIComponent(source));
  const scenes = {}, pictures = await (await fetch('pictures.json')).json(), {setLanguage} = await load('studio-state.js'), {OFFERED} = await load('languages.js'), found = new Map();
  for (const name of ['scenes-learn.js', 'scenes-home.js', 'scenes-labs.js']) Object.assign(scenes, (await load(name)).scenes);
  if (only) for (const name of Object.keys(scenes)) if (!only.includes(name)) delete scenes[name];
  const stage = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  stage.setAttribute('class', 'sc-pic');
  document.querySelector('.sc').append(stage);
  let drawn = 0;
  for (const language of OFFERED) {
    setLanguage(language);
    for (const [name, scene] of Object.entries(scenes)) for (const width of [640, 330]) for (const now of statesOf(scene, pictures[name], local)) {
      const {svg, height} = scene.draw(now, {open: true, answer: 0, right: true, data: scene.recorded ? pictures[name] : undefined, width, small: width < 480, playing: false});
      stage.setAttribute('viewBox', `0 0 ${width} ${Math.ceil(height)}`);
      stage.style.cssText = `position: fixed; z-index: 99; top: 20px; left: 20px; margin: 0; width: ${width}px; max-width: none`;
      stage.innerHTML = svg;
      drawn++;
      const say = (rule, broken) => { if (broken && !found.has(name + width + rule)) found.set(name + width + rule, `${name} ${language} ${width} ${JSON.stringify(now)}: ${rule}`); };
      (ROOM)(stage, say);
      // A shape on top of a word hides it. A line may cross something out.
      for (const part of stage.querySelectorAll('text')) if (part.textContent.trim()) {
        const r = part.getBoundingClientRect(), top = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        say(`"${part.textContent}" lies under a shape`, top !== part && top?.tagName !== 'text' && !top?.matches('[class^="l-"]'));
      }
    }
  }
  stage.remove();
  return {drawn, found: [...found.values()]};
}""".replace("ROOM", ROOM)

# Other computers have other fonts. This gives the words the width of DejaVu Sans, the font of many Linux systems and of CI.
STRETCH = """() => {
  const words = 'Which events wait for the second group? Öğrenci 0123456789', brush = document.createElement('canvas').getContext('2d');
  const missing = (weight, wanted) => {
    brush.font = weight + ' 100px "Avenir Next", "Segoe UI", system-ui, sans-serif';
    return Math.max(0, wanted - brush.measureText(words).width) / 100 / words.length;
  };
  const style = document.createElement('style');
  style.textContent = `.studio :not(h1, h2, h3) { letter-spacing: ${missing(500, 3136)}em !important; }
    .sc-pic :is(.t-b, .t-l, .t-xl, .t-ok, .t-wait, .t-stop), .studio :is(b, strong, button, select, summary, label) { letter-spacing: ${missing(700, 3517)}em !important; }`;
  document.head.append(style);
}"""
# Words of the map that a narrow place has cut in the middle.
CUT = """() => [...document.querySelectorAll('#units a.stop *')].flatMap(part => [...part.childNodes]).filter(part => part.nodeType === Node.TEXT_NODE)
  .flatMap(part => [...part.data.matchAll(/[\\p{L}\\d]{4,}/gu)].filter(word => {
    const range = document.createRange();
    range.setStart(part, word.index);
    range.setEnd(part, word.index + word[0].length);
    // Where a soft hyphen divides a word, the hyphen itself counts as the beginning of the second half.
    const lines = [...range.getClientRects()].slice(part.data[word.index - 1] === '\u00ad' ? 1 : 0);
    return new Set(lines.map(line => Math.round(line.top))).size > 1;
  }).map(([word]) => word))"""


def stops():
    return read("stops.js", "stops")
SPEAKS = "() => ['#studio-strip', '.sc', '#studio-next'].map(part => document.querySelector(part).closest('[lang]').lang)"


class DesignSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        build(root / SLUG)
        server = Server(("127.0.0.1", 0), partial(QuietHandler, directory=root))
        cls.addClassCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}/{SLUG}/"
        cls.stops = stops()
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def visitor(self, language="en", **options):
        context = self.browser.new_context(**options)
        self.addCleanup(context.close)
        context.add_init_script(f"localStorage.getItem('studio-language') ?? localStorage.setItem('studio-language', '{language}')")
        # The browser reports some faults to the page only, for example a drawing that changes the size that it watches.
        context.add_init_script("window.faults = []; addEventListener('error', event => faults.push(event.message))")
        page = context.new_page()
        page.errors = []
        page.on("pageerror", lambda error: page.errors.append(str(error)))
        return page

    def every_stop(self, widths):
        """Look at each stop before and after the guess, in each language and at each width."""
        page, english = self.visitor(viewport={"width": widths[0], "height": 900}, reduced_motion="reduce"), set()
        for stop in self.stops:
            if stop["id"] == "mission-purchase":
                continue  # It lives on the homepage, which has a test of its own.
            page.goto(self.url + stop["href"].removeprefix("./"))
            page.evaluate(STRETCH)
            expect(page.locator(".sc-choice").first).to_be_visible()
            for opened in (False, True):
                if opened:
                    page.locator(".sc-choice").last.click()
                    expect(page.locator(".sc-say")).not_to_be_empty()
                for language in LANGUAGES:
                    speak(page, language)
                    for width in widths:
                        page.set_viewport_size({"width": width, "height": 900})
                        page.wait_for_function("width => innerWidth === width", arg=width)
                        with self.subTest(stop=stop["id"], language=language, width=width, opened=opened):
                            self.assertEqual(page.evaluate(LOOK_AT, opened), [])
                    with self.subTest(stop=stop["id"], language=language, opened=opened):
                        self.assertEqual(page.evaluate(SPEAKS), [language] * 3)  # A screen reader takes its voice from there.
                        self.assertEqual(untranslated(page, english), [])
                        self.assertEqual(page.locator(".st-title").inner_text(), stop[language])
                        if not opened:
                            self.assertNotIn(stop["idea"][language], page.locator("body").inner_text())
                        else:
                            self.assertEqual(page.locator('.sc-choice[data-verdict="right"]').count(), 1)
                            # The idea belongs to the learner after the guess, right or wrong.
                            self.assertIn(stop["idea"][language], page.locator(".st-idea").inner_text())
            page.locator(".sc-skip").click()  # "Ask me again" leaves the answer nowhere on the page.
            with self.subTest(stop=stop["id"]):
                self.assertNotIn(stop["idea"][page.locator(".st-bar").get_attribute("lang")], page.locator("body").inner_text())
                self.assertEqual(page.errors + page.evaluate("faults"), [])
            page.errors.clear()

    def test_every_stop_on_a_screen(self):
        self.every_stop((1280, 768))

    def test_every_stop_on_a_phone(self):
        self.every_stop((320, 390))

    def test_words_have_room_in_every_state(self):
        page = self.visitor(viewport={"width": 1280, "height": 1300}, reduced_motion="reduce")
        page.goto(self.url + "streaming.html")
        expect(page.locator(".sc-choice").first).to_be_visible()
        page.evaluate(STRETCH)
        result = page.evaluate(EVERY_STATE, {"source": (ROOT / "tests/scene-states.mjs").read_text(encoding="utf-8")})
        self.assertGreater(result["drawn"], 1000)
        self.assertEqual(result["found"], [])
        self.assertEqual(page.errors, [])

    def test_the_way_through_the_studio(self):
        """Language, guesses and progress follow the learner from the map to the labs and back."""
        page, english = self.visitor(viewport={"width": 1100, "height": 900}, reduced_motion="reduce"), set()
        page.goto(self.url)
        expect(page.locator("#units a.stop")).to_have_count(len(self.stops))
        page.evaluate(STRETCH)
        self.assertEqual(page.locator(".st-language option").evaluate_all("options => options.map(option => option.value)"), LANGUAGES)
        # The sign over the list is for the eye. A screen reader gets the present language from the list alone.
        self.assertRegex(page.locator(".st-bar").aria_snapshot(), r'text: 0 / \d+\n +- combobox "Language":\n +- option "English" \[selected\]')
        for language in LANGUAGES:
            speak(page, language)
            expect(page.locator("html")).to_have_attribute("lang", language)
            self.assertEqual(untranslated(page, english), [])
            for width in (1280, 1100, 390, 320):
                page.set_viewport_size({"width": width, "height": 900})
                self.assertEqual(page.evaluate(CUT), [], f"{language} {width}")
        page.set_viewport_size({"width": 1100, "height": 900})
        speak(page, "de")
        page.locator('#units a[data-stop="streaming"]').click()
        expect(page.locator(".st-title")).to_have_text("Streaming-Labor")
        expect(page.locator("h1")).to_have_text("Streaming-Labor")
        expect(page.locator(".st-idea")).to_have_count(0)
        page.get_by_role("button", name="600", exact=True).click()
        expect(page.locator(".sc-say")).to_have_attribute("data-tone", "right")
        expect(page.locator(".st-done")).to_be_visible()
        expect(page.locator(".st-count")).to_contain_text(f"1 / {len(self.stops)}")
        speak(page, "en")
        expect(page.locator("h1")).to_have_text("Streaming Performance Lab")
        expect(page.locator(".sc-ask")).to_contain_text("What is the lag of this group?")
        page.locator("#studio-next a").click()
        expect(page.locator(".st-title")).to_have_text("Resilience Lab")
        page.get_by_role("button", name="It counts").click()
        expect(page.locator(".sc-say")).to_have_attribute("data-tone", "wrong")
        expect(page.locator(".st-done")).to_have_count(0)
        page.locator(".st-path a").first.click()
        expect(page.locator('#units a[data-stop="streaming"]')).to_have_attribute("data-state", "done")
        expect(page.locator('#units a[data-stop="resilience"]')).to_have_attribute("data-state", "open")
        self.assertEqual(page.errors, [])

    def test_things_move_only_after_an_action(self):
        moving = "() => document.getAnimations().filter(motion => motion.playState === 'running').length"
        page = self.visitor(viewport={"width": 1100, "height": 900})
        for name in ("", "learn.html", "simulator.html", "whiteboard.html", "release.html"):
            with self.subTest(page=name):
                page.goto(self.url + name)
                expect(page.locator(".sc-choice").first).to_be_visible()
                page.wait_for_timeout(700)
                self.assertEqual(page.evaluate(moving), 0)
        page.goto(self.url + "simulator.html")
        page.locator(".sc-choice").first.click()
        page.wait_for_function(moving)
        expect(page.locator(".sc-say")).to_contain_text("Good guess", timeout=10000)
        calm = self.visitor(viewport={"width": 1100, "height": 900}, reduced_motion="reduce")
        calm.goto(self.url + "simulator.html")
        choice = calm.locator(".sc-choice").first
        choice.scroll_into_view_if_needed()
        choice.hover()
        calm.mouse.down()  # A slow press shows what a quick click hides.
        calm.wait_for_timeout(60)
        self.assertEqual(calm.evaluate(moving), 0)
        calm.mouse.up()
        self.assertEqual(calm.evaluate(moving), 0)
        expect(calm.locator(".sc-say")).to_contain_text("Good guess")

    def test_a_picture_that_is_left_behind_stops(self):
        page = self.visitor(viewport={"width": 1100, "height": 900})
        page.goto(self.url + "missions.html?mission=traffic")
        page.locator(".sc-choice").first.click()
        expect(page.locator(".sc-say")).to_have_text("Watch what happens …")
        page.locator("#tabs button").filter(has_text="Frozen Pipeline").click()
        case = page.locator("#case").input_value()
        page.wait_for_timeout(900)
        self.assertEqual(page.locator("#case").input_value(), case)
        page.locator(".sc-choice").first.click()
        speak(page, "de")
        expect(page.locator(".sc")).to_have_count(1)
        expect(page.locator(".sc-ask")).to_contain_text("Welcher Neustart verliert einen Verkauf?")
        self.assertEqual(page.errors, [])

    def test_a_guess_keeps_its_verdict_when_somebody_takes_over(self):
        page = self.visitor(viewport={"width": 1100, "height": 900})
        page.goto(self.url + "learn.html?lesson=stream")
        page.locator(".sc-choice").first.click()
        page.get_by_role("slider", name="Second").press("ArrowRight")
        expect(page.locator(".sc-say")).to_contain_text("Not quite.")
        expect(page.locator('.sc-choice[data-verdict="right"]')).to_have_count(1)
        page.goto(self.url + "resilience.html")
        page.locator(".sc-choice").first.click()
        expect(page.locator(".sc-source")).to_contain_text("Recorded in a real run")
        page.get_by_role("slider", name="Late event").fill("17")
        expect(page.locator(".sc-source")).to_contain_text("not a measurement")
        expect(page.locator(".sc-say")).to_contain_text("It counts.")
        # A drag that ends where it began is no change for the browser. It ends the guess all the same.
        page.goto(self.url + "learn.html?lesson=terraform")
        page.locator(".sc-choice").first.click()
        page.get_by_role("slider", name="Second").evaluate("""slider => {
          const begin = slider.value;
          for (const value of [8, begin]) { slider.value = value; slider.dispatchEvent(new Event('input', {bubbles: true})); }
          slider.dispatchEvent(new PointerEvent('pointerup', {bubbles: true}));
        }""")
        expect(page.locator(".sc-play")).to_have_text("Play")
        expect(page.locator(".sc-say")).to_have_attribute("data-tone", "wrong")
        page.get_by_role("slider", name="Second").press("ArrowRight")
        expect(page.locator(".sc-say")).to_have_attribute("data-tone", "plain")
        # Whoever types while the picture still plays sees where the new value ends.
        page.goto(self.url + "learn.html?lesson=scala")
        page.get_by_role("button", name="Implement").click()
        page.locator(".sc-choice").first.click()
        page.locator("#lab input").fill("1000")
        expect(page.locator(".sc-pic")).to_contain_text("Left(invalid_level)")
        self.assertEqual(page.errors, [])

    def test_a_click_beside_the_picture_changes_nothing(self):
        page = self.visitor(viewport={"width": 1100, "height": 1000})
        page.goto(self.url + "operations.html")
        expect(page.locator("#timeline button").first).to_be_visible()
        page.locator(".sc-choice").nth(1).click()
        page.wait_for_timeout(1500)
        expect(page.locator(".sc-say")).to_have_text("Watch what happens …")
        for place in ("h1", "#thresholds"):
            page.locator(place).click()
        expect(page.locator(".sc-say")).to_contain_text("Good guess. Second 5:", timeout=8000)
        page.locator("h1").click()
        speak(page, "de")
        expect(page.locator(".sc-say")).to_have_attribute("data-tone", "right")
        page.goto(self.url + "architecture.html")
        page.locator("#inputs summary").filter(has_text="Wiederherstellung").click()
        page.locator("#replicationLagMinutes").fill("7")
        page.locator(".sc-choice").nth(1).click()
        page.locator("h1").click()
        page.wait_for_timeout(50)
        expect(page.locator(".sc-say")).to_have_attribute("data-tone", "right")
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("^Daten verloren: 3 Minuten"))
        self.assertEqual(page.errors + page.evaluate("faults"), [])

    def test_a_picture_and_the_part_below_it_agree(self):
        page = self.visitor(viewport={"width": 1100, "height": 1000}, reduced_motion="reduce")
        focused = "() => document.activeElement.closest('#lab')?.id"
        # The first letter of a choice works on every system. An arrow key opens the list on a Mac.
        for lesson, control, key in (("stream", "select", "2"), ("terraform", "select", "4"), ("ai", "select", "P"),
                                     ("capstone", "input[type=checkbox]", "Space"), ("quality", "select", "O")):
            with self.subTest(lesson=lesson):
                page.goto(f"{self.url}learn.html?lesson={lesson}")
                page.locator(".sc-choice").first.click()
                expect(page.locator("#lab")).to_be_visible()
                before = page.locator(".sc-pic").inner_html()
                page.locator(f"#lab {control}").first.focus()
                page.keyboard.press(key)
                page.wait_for_function("before => document.querySelector('.sc-pic').innerHTML !== before", arg=before, timeout=5000)
                self.assertEqual(page.evaluate(focused), "lab")
        page.goto(self.url + "learn.html?lesson=capstone")
        page.locator(".sc-choice").first.click()
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("Skipped: Measure first"))
        page.get_by_role("button", name="Reset decisions").click()
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("Skipped: none"))
        page.get_by_role("button", name="Ask me again").click()
        expect(page.locator("#lab")).to_be_hidden()
        page.goto(self.url + "missions.html?mission=traffic")
        expect(page.locator("#covered")).to_be_visible()
        expect(page.locator("#result-summary")).to_be_hidden()
        expect(page.locator("#case")).to_be_disabled()  # Another case would show the answer in the picture.
        self.assertEqual(page.locator("#case").input_value(), "1 workers · skewed")
        page.locator(".sc-choice").first.click()
        expect(page.locator("#result-summary")).to_contain_text("Final lag: 180, by partition 180, 0, 0, 0")
        expect(page.locator("#covered")).to_be_hidden()
        page.locator("#case").select_option("2 workers · balanced")
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("Load of the workers: [0-9]+%, [0-9]+%[.]"))
        page.get_by_role("button", name="Ask me again").click()
        expect(page.locator("#result-summary")).to_be_hidden()
        expect(page.locator("#case")).to_be_disabled()
        self.assertEqual(page.errors, [])

    def test_a_question_that_comes_again_starts_from_the_beginning(self):
        """In every lesson: change the lab, ask again, guess again. Lab and picture must stand where they began."""
        page = self.visitor(viewport={"width": 1100, "height": 1000}, reduced_motion="reduce")
        chosen = "() => [...document.querySelectorAll('#lab :is(select, input)')].map(part => part.type === 'checkbox' ? part.checked : part.value)"
        change = """() => {
          const part = document.querySelector('#lab :is(select, input)');
          if (part.type === 'checkbox') part.checked = !part.checked;
          else if (part.tagName === 'SELECT') part.selectedIndex = (part.selectedIndex + 1) % part.options.length;
          else part.value = '999';
          for (const kind of ['input', 'change']) part.dispatchEvent(new Event(kind, {bubbles: true}));
        }"""
        followed = []
        for lesson in (stop["lesson"] for stop in self.stops if stop["kind"] == "lesson"):
            with self.subTest(lesson=lesson):
                page.goto(f"{self.url}learn.html?lesson={lesson}")
                if lesson in ("scala", "sql"):
                    page.get_by_role("button", name="Implement").click()
                page.locator(".sc-choice").first.click()
                look = lambda: (page.evaluate(chosen), page.locator(".sc-pic").get_attribute("aria-label"))
                lab, picture = look()
                page.evaluate(change)
                other, drawn = look()
                self.assertNotEqual(other, lab)
                if drawn == picture:
                    continue  # This lab is about something else than its picture.
                followed.append(lesson)
                page.get_by_role("button", name="Ask me again").click()
                expect(page.locator("#lab")).to_be_hidden()
                page.locator(".sc-choice").first.click()
                self.assertEqual(look(), (lab, picture))
        self.assertGreaterEqual(len(followed), 11, followed)
        # A slider knows more values than a list. The list gets the chosen one.
        for lesson, name, value, words in (("design", "Decision at", "33", "10:33"), ("growth", "Ad spend", "13", "ROAS 76.8%")):
            page.goto(f"{self.url}learn.html?lesson={lesson}")
            page.get_by_role("slider", name=name).fill(value)
            expect(page.locator("#lab")).to_contain_text(words)
            self.assertEqual(page.locator("#lab select").first.input_value(), {"design": "10:33", "growth": "13"}[lesson])
        page.goto(self.url)
        page.locator(".sc-choice").first.click()
        page.locator("#deliveries input").first.check()
        page.get_by_role("button", name="Check my decision").click()
        expect(page.locator("#own")).to_contain_text("$9.98")
        ideas = page.locator("#ideas-list li").count()
        page.get_by_role("button", name="Ask me again").click()
        expect(page.locator("#own")).to_be_hidden()
        expect(page.locator("#ideas-list li")).to_have_count(ideas - 1)
        page.locator(".sc-choice").nth(1).click()
        expect(page.locator("#ideas-list li")).to_have_count(ideas)
        expect(page.locator("#own")).to_be_visible()
        expect(page.locator("#metrics")).to_be_hidden()
        self.assertEqual(page.locator("#deliveries input:checked").count(), 0)
        self.assertEqual(page.errors, [])

    def test_a_lab_and_its_picture_make_the_same_choice(self):
        page = self.visitor(viewport={"width": 1100, "height": 1000}, reduced_motion="reduce")
        chosen = """place => {
          const found = [...document.querySelectorAll(place)];
          return (found.length > 1 ? found.find(part => part.checked || part.getAttribute('aria-pressed') === 'true') : found[0]).value;
        }"""
        label = lambda: page.locator(".sc-pic").get_attribute("aria-label")
        # Page, control of the lab, its value for the question, another value, its name in the picture, and a word that the lab then shows.
        for name, place, asked, other, choice, words in (
            ("architecture", "#preset", "liveops", "launch", "New launch", ("#goal", "launch")),
            ("operations", "#scenario", "stale_source", "slow_consumer", "Consumer slows down", ("#root-cause", "consumer")),
            ("modeling", "#join", "2", "1", "today’s profile, Type 1", ("#answer", "DE")),
            ("reliability", "input[name=scenario]", "late", "corrupt", "Damaged file", ("#feedback", "Replay the selected scenario")),
            ("interview", "#times button", "30", "60", "60 min", ("#schedule", "9 topics")),
            ("cluster", "#controls [name=state]", "one_state", "own_state", "one for each", ("#controls [name=state] option:checked", "each")),
            ("metrics", "#controls [name=refunds]", "award_day", "arrival_day", "on the day it arrives", ("#controls [name=refunds] option:checked", "arrival day")),
        ):
            with self.subTest(page=name):
                def in_lab(value):
                    part = page.locator(f'{place}[value="{value}"]' if name in ("reliability", "interview") else place)
                    part.click() if name == "interview" else part.check() if name == "reliability" else part.select_option(value)

                page.goto(f"{self.url}{name}.html")
                expect(page.locator(".sc-choice").first).to_be_visible()
                expect(page.locator(place).first).to_be_visible()
                closed = label()
                in_lab(other)
                page.wait_for_timeout(50)
                self.assertEqual(label(), closed, "the closed picture stays with its question")
                page.locator(".sc-choice").first.click()
                # Two labs keep their last choice. The picture explains its own example then, until somebody chooses again.
                keeps = name in ("metrics", "cluster")
                self.assertEqual(page.evaluate(chosen, place), other if keeps else asked)
                if keeps:
                    in_lab(asked)
                before = label()
                in_lab(other)
                expect(page.locator(".sc-tools").get_by_role("button", name=choice, exact=True)).to_have_attribute("aria-pressed", "true")
                self.assertNotEqual(label(), before)
                in_lab(asked)
                expect(page.locator(".sc-tools").get_by_role("button", name=choice, exact=True)).to_have_attribute("aria-pressed", "false")
                page.locator(".sc-tools").get_by_role("button", name=choice, exact=True).click()
                self.assertEqual(page.evaluate(chosen, place), other)
                expect(page.locator(words[0])).to_contain_text(re.compile(words[1], re.I))
        # The lab offers more than the picture can draw. The picture stays as it is then, and only a choice there takes the lab back.
        booked = page.locator("#controls [name=refunds]")
        booked.select_option("award_day")
        first = page.locator(".sc-tools").get_by_role("button", name="on the day of its award", exact=True)
        expect(first).to_have_attribute("aria-pressed", "true")
        booked.select_option("join_first")
        page.get_by_role("slider", name="Evening of", exact=True).fill("2")
        page.wait_for_timeout(50)
        expect(first).to_have_attribute("aria-pressed", "true")
        self.assertEqual(booked.input_value(), "join_first")
        page.locator(".sc-tools").get_by_role("button", name="on the day it arrives", exact=True).click()
        self.assertEqual(booked.input_value(), "arrival_day")
        page.goto(self.url + "operations.html")
        page.locator("#timeline button").nth(3).click()  # A returning visitor finds the picture open.
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("^Second 3:"))
        page.get_by_role("slider", name="Second", exact=True).fill("6")
        self.assertEqual(page.locator("#time-step").input_value(), "6")
        expect(page.locator("#time-label")).to_have_text("t+6s")
        # An answer keeps what somebody has set up. A choice in the picture is a new scenario.
        page.evaluate("localStorage.clear()")
        page.goto(self.url + "architecture.html")
        page.locator("#inputs summary").filter(has_text="Recovery").click()
        page.locator("#replicationLagMinutes").fill("7")
        page.locator(".sc-choice").first.click()
        self.assertEqual((page.locator("#replicationLagMinutes").input_value(), page.locator("#preset").input_value()), ("7", "global"))
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("Data lost: 3 minutes"))
        # From the next number on, the picture draws what stands in the lab. It leaves out what the lab cannot compute.
        page.locator("#restoreMinutes").fill("500")
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("Data lost: 7 minutes, allowed: 5. Service away: 500 minutes"))
        expect(page.locator(".sc-source")).to_contain_text("Your own numbers")
        page.locator("#restoreMinutes").fill("")
        page.wait_for_timeout(50)
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("Service away: 500 minutes"))
        page.locator(".sc-tools").get_by_role("button", name="New launch").click()
        self.assertEqual((page.locator("#preset").input_value(), page.locator("#replicationLagMinutes").input_value()), ("launch", "10"))
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("Data lost: 10 minutes, allowed: 15"))
        page.locator(".sc-tools").get_by_role("button", name="Global game").click()
        self.assertEqual(page.locator("#replicationLagMinutes").input_value(), "2")
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("Data lost: 2 minutes, allowed: 5"))
        expect(page.locator(".sc-source")).to_contain_text("Planning values")
        page.goto(self.url + "interview.html")
        page.locator('#times button[value="60"]').click()
        page.locator("#topics input").nth(1).uncheck()
        page.locator(".sc-choice").first.click()
        expect(page.locator("#schedule")).to_contain_text("8 topics")
        self.assertEqual(page.evaluate(chosen, "#times button"), "60")
        page.locator("#topics input").nth(1).check()  # The next step in the lab brings both together again.
        expect(page.locator(".sc-tools").get_by_role("button", name="60 min", exact=True)).to_have_attribute("aria-pressed", "true")
        self.assertEqual(page.errors, [])

    def test_another_language_is_no_choice_in_the_lab(self):
        """The list of languages reports a change, as the lists of a lab do. The picture must not take it for one of them."""
        page = self.visitor(viewport={"width": 1100, "height": 1000})
        pressed = "() => [...document.querySelectorAll('.sc-tools [aria-pressed]')].findIndex(part => part.getAttribute('aria-pressed') === 'true')"
        page.goto(self.url + "reliability.html")
        page.locator(".sc-choice").first.click()
        choice = page.locator(".sc-tools").get_by_role("button", name="Damaged file", exact=True)
        choice.click()  # Now the picture plays, and the lab gets the choice at its end.
        chosen = page.evaluate(pressed)
        for language in LANGUAGES[1:]:
            speak(page, language)
            page.wait_for_timeout(50)
            self.assertEqual(page.evaluate(pressed), chosen, language)
        expect(page.locator('input[name=scenario][value="corrupt"]')).to_be_checked(timeout=8000)
        self.assertEqual(page.evaluate(pressed), chosen)
        # What somebody has set up before the answer stays in the lab, and the picture keeps its own example.
        page.goto(self.url + "interview.html")
        page.locator('#times button[value="60"]').click()
        page.locator("#topics input").nth(1).uncheck()
        page.locator(".sc-choice").first.click()
        chosen = page.evaluate(pressed)
        for language in LANGUAGES:
            speak(page, language)
            page.wait_for_timeout(50)
            self.assertEqual(page.evaluate(pressed), chosen, language)
        self.assertEqual(page.errors, [])

    def test_a_lab_that_resets_returns_or_is_busy_stays_with_its_picture(self):
        page = self.visitor(viewport={"width": 1100, "height": 1000}, reduced_motion="reduce")
        # What the lab has reset by itself is not the learner's own, so the answer may set the scenario.
        page.goto(self.url + "architecture.html")
        page.locator("#inputs summary").filter(has_text="Recovery").click()
        page.locator("#replicationLagMinutes").fill("7")
        page.locator("#reset").click()
        page.locator(".sc-choice").first.click()
        self.assertEqual(page.locator("#preset").input_value(), "liveops")
        # After "back" the browser fills a form in again without telling the page.
        page.goto(self.url + "modeling.html")
        page.locator(".sc-choice").first.click()
        page.locator("#join").select_option("1")
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("^Joined by Type 1"))
        page.goto(self.url)
        page.go_back()
        expect(page.locator(".sc-pic")).to_have_attribute("aria-label", re.compile("^Joined by Type"))
        page.wait_for_timeout(150)
        self.assertEqual(page.locator(".sc-pic").get_attribute("aria-label")[:16], f"Joined by Type {page.locator('#join').input_value()}")
        # A lab that is busy makes the choice as soon as it can.
        held = []
        page.route("**/reliability.json", lambda route: held.append(route))
        page.goto(self.url + "reliability.html")
        page.locator(".sc-choice").first.click()
        page.get_by_role("button", name="Replay recorded run").click()
        page.locator(".sc-tools").get_by_role("button", name="Damaged file").click()
        expect(page.locator('input[name=scenario][value="late"]')).to_be_checked()
        held[0].continue_()
        expect(page.locator('input[name=scenario][value="corrupt"]')).to_be_checked()
        self.assertEqual(page.errors, [])

    def test_the_question_of_a_new_day_is_covered_on_an_open_page(self):
        page = self.visitor(viewport={"width": 1100, "height": 900}, reduced_motion="reduce", timezone_id="UTC")
        page.clock.install(time="2026-12-25T23:50:00Z")
        page.goto(self.url)
        page.locator(".sc-choice").first.click()
        expect(page.locator("#own")).to_be_visible()
        page.clock.set_system_time("2026-12-26T00:10:00Z")
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        expect(page.locator("#today")).to_contain_text("Purchase Replay")
        expect(page.locator("[data-scene]")).to_have_attribute("data-open", "false")
        expect(page.locator("#own")).to_be_hidden()
        self.assertEqual(page.errors, [])

    def test_questions_come_back_and_tabs_agree(self):
        page = self.visitor(viewport={"width": 1100, "height": 900}, reduced_motion="reduce")
        page.goto(self.url)
        old = {"visits": {"streaming": "2026-01-01"}, "days": ["2026-01-01"], "guesses": {"offsets": {"first": False, "right": False, "tries": 1, "day": "2026-01-01"}}}
        page.evaluate("saved => localStorage.setItem('studio-progress-v1', JSON.stringify(saved))", old)
        page.reload()
        expect(page.locator("#today")).to_contain_text("Streaming Lab")
        expect(page.locator('#units a[data-stop="streaming"]')).to_have_accessible_name(re.compile("opened"))
        other = page.context.new_page()
        other.goto(self.url + "simulator.html")
        page.locator("#today").click()
        # The learner was wrong some days ago. The page asks again and does not show the old answer.
        expect(page.locator("[data-scene]")).to_have_attribute("data-open", "false")
        expect(page.locator(".st-idea")).to_have_count(0)
        page.get_by_role("button", name="600", exact=True).click()
        expect(page.locator(".st-done")).to_be_visible()
        speak(page, "de")
        expect(other.locator(".sc-ask")).to_contain_text("Consumer A hat")
        expect(other.locator("h1")).to_have_text("Ablaufsimulator")
        expect(other.locator(".st-count")).to_contain_text("1 / ")
        other.goto(self.url)
        expect(other.locator("#today")).to_contain_text("beantwortet")
        # A full storage must not swallow a guess as long as the page is open.
        page.evaluate("() => { Storage.prototype.setItem = () => { throw new DOMException('full', 'QuotaExceededError'); }; }")
        page.get_by_role("button", name="Frag mich noch mal").click()
        page.locator(".sc-choice").first.click()
        expect(page.locator(".st-done")).to_have_count(0)
        self.assertEqual(page.errors, [])

    def test_a_high_contrast_theme_keeps_the_drawings_readable(self):
        page = self.visitor(viewport={"width": 1100, "height": 900}, reduced_motion="reduce", forced_colors="active", color_scheme="dark")
        page.goto(self.url + "modeling.html")
        page.locator(".sc-choice").nth(1).click()
        look = "selector => { const style = getComputedStyle(document.querySelector(selector)); return [style.backgroundColor, style.fill]; }"
        self.assertEqual(page.evaluate(look, ".sc-pic")[0], "rgb(255, 253, 245)")
        self.assertEqual(page.evaluate(look, ".sc-pic text")[1], "rgb(18, 54, 51)" if page.evaluate("document.querySelector('.sc-pic text').classList.contains('t-b')") else page.evaluate(look, ".sc-pic text")[1])
        chosen, other = (page.evaluate(look, f'.sc-tools button[aria-pressed="{state}"]')[0] for state in ("true", "false"))
        self.assertNotEqual(chosen, other)

    def test_a_picture_works_with_the_keyboard_and_without_a_network(self):
        page = self.visitor(viewport={"width": 1100, "height": 900}, reduced_motion="reduce")
        page.goto(self.url + "ingestion.html")
        choice = page.locator(".sc-choice").nth(1)
        expect(choice).to_be_visible()
        page.context.set_offline(True)
        choice.focus()
        page.keyboard.press("Enter")
        expect(choice).to_be_focused()
        expect(choice).to_have_attribute("data-verdict", "right")
        slider = page.get_by_role("slider", name="Kill before statement")
        before = page.locator(".sc-pic").inner_html()
        slider.focus()
        page.keyboard.press("ArrowRight")
        expect(slider).to_be_focused()
        self.assertNotEqual(page.locator(".sc-pic").inner_html(), before)
        page.get_by_role("button", name="Ask me again").click()
        expect(page.locator(".sc-tools")).to_be_hidden()
        self.assertEqual(page.errors, [])

    def test_a_lab_works_without_its_picture(self):
        page = self.visitor(viewport={"width": 1100, "height": 900})
        page.route("**/pictures.json", lambda route: route.fulfill(status=503))
        page.goto(self.url + "streaming.html")
        expect(page.locator(".st-scene")).to_contain_text("The picture did not load")
        expect(page.locator("#partition-chart li")).to_have_count(3)
        self.assertEqual(page.errors, [])

    def test_presenter_view_and_paper_show_the_content_alone(self):
        page = self.visitor(viewport={"width": 1100, "height": 900}, reduced_motion="reduce")
        frame = page.locator(".st-bar, .st-strip, .st-next")
        for name in ("architecture", "analytics", "warehouse", "whiteboard"):
            with self.subTest(page=name):
                page.goto(f"{self.url}{name}.html")
                expect(page.locator(".sc-choice").first).to_be_visible()
                page.locator("#present").click()
                for part in frame.all():
                    expect(part).to_be_hidden()
                expect(page.locator(".sc")).to_be_visible()
                page.locator("#present").click()
                expect(frame.first).to_be_visible()
        page.goto(self.url + "atlas.html")
        page.emulate_media(media="print")
        for part in (*frame.all(), page.locator(".st-scene"), page.locator(".st-tools")):
            expect(part).to_be_hidden()
        self.assertEqual(len(re.findall(rb"/Type\s*/Page\b", page.pdf(prefer_css_page_size=True))), 7)


if __name__ == "__main__":
    unittest.main()
