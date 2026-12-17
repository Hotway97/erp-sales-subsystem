"""Создать локальный файл окружения со случайными секретами и учебными паролями один раз."""

from pathlib import Path
from secrets import token_urlsafe

root = Path(__file__).resolve().parents[1]
with (root / ".env").open("x") as output:
    for line in (root / ".env.example").read_text().splitlines():
        print(line.replace("change-me", token_urlsafe(24)), file=output)
(root / ".env").chmod(0o600)
