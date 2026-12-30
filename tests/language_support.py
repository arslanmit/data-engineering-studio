"""What the browser tests know about the languages of the studio. The rules are in docs/DESIGN.md."""

import json
import subprocess
from pathlib import Path

from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parents[1]
# English sentences on the page of another language. What the page marks as English is right, because a screen reader changes its voice there.
# Hardly an English sentence does without one of these little words, and the other languages do not have them.
STILL_ENGLISH = """() => {
  if (document.querySelector('.st-bar').lang === 'en') return [];
  const little = 'the and of with for is are this that your you from to which what when how why does who its into has have'.split(' ');
  const pattern = RegExp(String.raw`(?<![\\p{L}-])(?:${little.flatMap(word => [word, word[0].toUpperCase() + word.slice(1)]).join('|')})(?![\\p{L}-])`, 'u');
  return [...document.querySelectorAll('title, body *')].filter(part => !part.closest('script, style, noscript, code, pre, samp, kbd') && part.closest('[lang]').lang !== 'en').flatMap(part =>
    [...[...part.childNodes].filter(child => child.nodeType === Node.TEXT_NODE).map(child => child.data), ...['aria-label', 'aria-valuetext', 'title', 'placeholder'].map(name => part.getAttribute(name) ?? '')])
    .filter(words => pattern.test(words)).map(words => words.trim().slice(0, 90));
}"""


def read(name, part):
    """Read the map and the languages from their only source."""
    code = f"import('./site/{name}').then(({{{part}}}) => console.log(JSON.stringify({part})))"
    return json.loads(subprocess.run(["node", "-e", code], cwd=ROOT, check=True, capture_output=True, text=True).stdout)


LANGUAGES = read("languages.js", "OFFERED")  # What the list in the bar offers, English first.


def speak(page, language):
    """Choose a language in the bar. The bar is drawn again, but the list keeps the focus, so that somebody with a keyboard can go on from there."""
    choice = page.locator(".st-language select")
    choice.focus()
    choice.select_option(language)
    expect(page.locator(".st-bar")).to_have_attribute("lang", language)
    expect(choice).to_be_focused()
