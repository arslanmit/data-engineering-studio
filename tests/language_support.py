"""What the browser tests know about the languages of the studio. The rules are in docs/DESIGN.md."""

import json
import re
import subprocess
from pathlib import Path

from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parents[1]
# Everything that a page says. Code is no text, and what the page of another language marks as English is right there.
SAYS = """() => {
  const english = document.querySelector('.st-bar').lang === 'en';
  return [...document.querySelectorAll('title, body *')].filter(part => !part.closest('script, style, noscript, code, pre, samp, kbd') && (english || part.closest('[lang]').lang !== 'en')).flatMap(part =>
    [...[...part.childNodes].filter(child => child.nodeType === Node.TEXT_NODE).map(child => child.data), ...['aria-label', 'aria-valuetext', 'title', 'placeholder'].map(name => part.getAttribute(name) ?? '')])
    .map(words => words.trim()).filter(Boolean);
}"""
# Names that look the same in each language, the name of a file, and the SQL in an empty field.
NAMES = re.compile(r"Data Engineering Studio|Ümit Arslan|Scala · Terraform · CI/CD|\S+\.(?:json|py|sql|yml)|SELECT .*")


def read(name, part):
    """Read the map and the languages from their only source."""
    code = f"import('./site/{name}').then(({{{part}}}) => console.log(JSON.stringify({part})))"
    return json.loads(subprocess.run(["node", "-e", code], cwd=ROOT, check=True, capture_output=True, text=True).stdout)


LANGUAGES = read("languages.js", "OFFERED")  # What the list in the bar offers, English first.


def speak(page, language):
    """Choose a language in the bar. The bar is drawn again, but the list keeps the focus, so that somebody with a keyboard can go on from there."""
    choice = page.locator(".st-language select")
    choice.click(trial=True)  # A finger reaches the list, although nobody sees it.
    choice.focus()
    choice.select_option(language)
    expect(page.locator(".st-bar")).to_have_attribute("lang", language)
    expect(choice).to_be_focused()


def untranslated(page, english):
    """Texts of four words or more that look the same as on the English page. english: a set for what that page says. The English page comes first and fills it."""
    said = {text for text in page.evaluate(SAYS) if len(re.findall(r"[^\W\d_]{2,}", NAMES.sub("", text))) > 3}
    if page.locator(".st-bar").get_attribute("lang") == "en":
        english.clear()
        english.update(said)
        return []
    return sorted(said & english)
