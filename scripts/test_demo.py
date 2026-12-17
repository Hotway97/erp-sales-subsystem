"""Запуск демонстрации на изолированной тестовой базе PostgreSQL."""

import os
import subprocess
from datetime import date
from time import sleep
from urllib.request import urlopen

import pytest
from demo import ROOT, scenario
from django.core.management import call_command
from django.utils import timezone
from playwright.sync_api import sync_playwright


@pytest.mark.django_db(transaction=True)
def test_browser_demo(live_server, monkeypatch, tmp_path):
    """Проверить все роли в Chrome, направляя Vite на временный сервер Django."""
    import demo

    monkeypatch.setattr(timezone, "localdate", lambda: date(2026, 12, 17))
    call_command("seed_initial_balances")
    call_command("seed_demo_users")
    monkeypatch.setattr(demo, "URL", "http://127.0.0.1:5191/")
    env = {**os.environ, "ERP_PROXY": live_server.url}
    vite = subprocess.Popen(
        [
            "node",
            "node_modules/vite/bin/vite.js",
            "--host",
            "127.0.0.1",
            "--port",
            "5191",
            "--strictPort",
        ],
        cwd=ROOT / "frontend",
        env=env,
    )
    try:
        for _ in range(60):
            if vite.poll() is not None:
                pytest.fail("Не удалось запустить Vite")
            try:
                with urlopen(demo.URL + "api/health/", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                sleep(0.25)
        else:
            pytest.fail("Нет ответа от API")
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                channel=os.getenv("BROWSER_CHANNEL", "chrome")
            )
            try:
                scenario(
                    browser.new_page(
                        viewport={"width": 1440, "height": 920}, locale="ru-RU"
                    ),
                    screenshots=tmp_path if os.getenv("ERP_TEMP_SCREENSHOTS") else None,
                )
            finally:
                browser.close()
    finally:
        vite.terminate()
        vite.wait(timeout=10)
