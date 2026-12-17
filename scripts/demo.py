"""Демонстрация на пустой базе с seed. Запустить после старта Vite и Django."""

import os
from pathlib import Path
from secrets import token_urlsafe

from dotenv import load_dotenv
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
URL = os.getenv("DEMO_URL", "http://127.0.0.1:5173/")
SALES_MANAGER = "sales_manager"
WAREHOUSE_CLERK = "warehouse_clerk"
ACCOUNTANT = "accountant"


def scenario(page, screenshots=None):
    """Провести вариант в браузере и сохранить контрольные снимки."""
    screenshots = screenshots or ROOT / "diagrams" / "screenshots"
    page.set_default_timeout(7000)
    page.on("pageerror", lambda error: print("Browser error", error))
    page.goto(URL)

    def click(text):
        """Выбрать видимую команду по точному названию."""
        page.get_by_text(text, exact=True).first.click()

    def wait(text):
        """Дождаться отображения результата команды."""
        expect(page.get_by_text(text, exact=True).first).to_be_visible()

    def shot(name):
        """Сохранить полную страницу кабинета после обновления разметки."""
        page.evaluate("window.scrollTo(0,0)")
        page.screenshot(path=screenshots / (name + ".png"), full_page=True)

    def login(role):
        """Переключиться между рабочими ролями с отзывом токена."""
        if page.locator("aside").count():
            click("Выйти")
        page.get_by_label("Логин").fill(role)
        page.get_by_label("Пароль").fill(os.environ[role.upper() + "_PASSWORD"])
        click("Войти")
        wait("Выйти")
        print(role, flush=True)

    def open_order(role):
        """Открыть единственный демонстрационный заказ отдела."""
        login(role)
        click("Открыть")

    def pay(number):
        """Ввести номер выписки, сохранить платёж и провести отдельной командой."""
        page.get_by_label("Номер выписки").fill(number)
        click("Добавить выписку")
        click("Сохранить платёж")
        wait("Провести платёж")
        shot("payment-" + number)
        click("Провести платёж")

    login(SALES_MANAGER)
    wait("Заказы продаж · 0")
    click("Новый заказ")
    # В книге дана только сумма договора. Цены для демонстрации выбраны условно.
    page.get_by_label("Цена ГП1").fill("1000000")
    page.get_by_label("Цена ГП2").fill("800000")
    pickup = page.get_by_label("План самовывоза")
    expect(pickup).to_be_visible()
    pickup.fill(pickup.get_attribute("min"))
    shot("order")
    click("Сохранить заказ")
    wait("Сумма · 2 600 000 ₽")
    expect(page.get_by_text("План самовывоза ·", exact=False)).to_be_visible()
    expect(page.get_by_label("Дата операции")).to_have_count(0)
    click("Выпустить договор и счёт")
    click("Зарезервировать")
    wait("Отметить подпись")
    shot("manager")
    click("Остатки")
    wait("Поступления из производства")
    shot("stock")
    click("Заказы")
    click("Открыть")
    page.get_by_role("button", name="Договор Д-").click()
    wait("Печать")
    shot("contract")
    click("Назад")
    open_order(ACCOUNTANT)
    pay("БВ-01")
    wait("Аванс получен")
    open_order(SALES_MANAGER)
    click("Отметить подпись")
    expect(page.get_by_text("Подписано ·", exact=False)).to_be_visible()
    open_order(ACCOUNTANT)
    click("Разрешить отгрузку")
    wait("Отгрузка разрешена")
    open_order(WAREHOUSE_CLERK)
    click("Подготовить отгрузку")
    click("Оформить комплект")
    wait("Провести отгрузку")
    shot("warehouse")
    click("Провести отгрузку")
    wait("Отгружен")
    page.goto(URL + "#reports/osv")
    wait("Доступ запрещён")
    assert (
        page.evaluate(
            """async () => (await fetch('/api/reports/osv/',{headers:{Authorization:'Token '+sessionStorage.token}})).status"""
        )
        == 403
    )
    shot("denied")
    open_order(ACCOUNTANT)
    wait("Учесть продажу")
    shot("accountant")
    click("Учесть продажу")
    pay("БВ-02")
    click("Провести операцию № 6")
    wait("Завершён")
    shot("chain")
    click("Проводки заказа →")
    wait("62.1")
    expect(page.locator("tbody tr")).to_have_count(6)
    click("Проводки")
    wait("Журнал проводок")
    wait("62.1")
    expect(page.locator("tbody tr")).to_have_count(6)
    shot("entries")
    login("director")
    wait("Открыть")
    shot("director")
    click("Отчётность")
    wait("Итого")
    shot("osv")
    click("51")
    expect(page.locator("tbody tr")).to_have_count(2)
    shot("account51")
    click("Отчётность")
    click("Бухгалтерский баланс")
    wait("146 344 880 ₽")
    shot("balance")
    click("Финансовые результаты")
    wait("731 148 ₽")
    shot("income")
    login("administrator")
    click("Добавить")
    page.get_by_label("Логин").fill("demo_assistant")
    page.get_by_label("Пароль").fill(token_urlsafe())
    page.locator('select[name="role"]').select_option(WAREHOUSE_CLERK)
    click("Сохранить")
    wait("demo_assistant")
    row = page.locator("tr").filter(has_text="demo_assistant")
    row.get_by_text("Изменить").click()
    page.locator('select[name="role"]').select_option(SALES_MANAGER)
    page.get_by_label("Активен").select_option("false")
    click("Сохранить")
    expect(row).to_contain_text("Нет")
    shot("admin")
    click("Выйти")
    wait("Войти")


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            channel=os.getenv("BROWSER_CHANNEL", "chrome")
        )
        page = browser.new_page(viewport={"width": 1440, "height": 920}, locale="ru-RU")
        try:
            scenario(page)
        except Exception:
            print(page.locator("body").inner_text()[-480:])
            raise
        finally:
            browser.close()
