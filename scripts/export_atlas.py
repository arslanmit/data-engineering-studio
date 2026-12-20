"""Render the self-contained portfolio with public links for offline sharing."""
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = "https://arslanmit.github.io/data-engineering-studio/"


def export():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto((ROOT / "site/atlas.html").as_uri())
        page.evaluate("""base => {
          for (const link of document.querySelectorAll('a[href^="./"]'))
            link.href = new URL(link.getAttribute('href'), base).href;
        }""", PUBLIC)
        page.pdf(path=ROOT / "docs/Studio-Portfolio.pdf", prefer_css_page_size=True,
                 print_background=True, tagged=True, outline=True)
        browser.close()


if __name__ == "__main__":
    export()
