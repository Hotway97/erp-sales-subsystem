"""Собрать записку из исходного титула, HTML и снимков контрольного прогона."""

from io import BytesIO
from pathlib import Path

from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter

DOCS = Path(__file__).resolve().parents[1] / "docs"
REPORT = DOCS / "report"


def build():
    """Проверить наличие иллюстраций и свободного места для нумерации страниц."""
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        page = browser.new_page()
        page.goto((REPORT / "report.html").as_uri())
        page.emulate_media(media="print")
        assert page.evaluate("Array.from(document.images).every(i=>i.naturalWidth>0)")
        margins = page.evaluate(
            """Array.from(document.querySelectorAll('section'),s=>Math.floor(s.getBoundingClientRect().bottom-s.lastElementChild.getBoundingClientRect().bottom))"""
        )
        print("Нижние поля в px", margins)
        assert min(margins) >= 56, "Содержимое страницы заходит на номер"
        body = PdfReader(
            BytesIO(page.pdf(prefer_css_page_size=True, print_background=True))
        )
        assert len(body.pages) == len(margins)
        browser.close()
    result = PdfWriter()
    result.append(next(DOCS.glob("сканы Титул*.pdf")))
    result.append(body)
    result.write(REPORT / "variant-1.pdf")


if __name__ == "__main__":
    build()
