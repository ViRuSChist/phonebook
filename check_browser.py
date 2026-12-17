import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright

for port in (8000, 8001):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))

Path("screenshots").mkdir(exist_ok=True)
procs = []
with tempfile.TemporaryDirectory() as folder:
    try:
        for module, port in [("main", 8000), ("reports", 8001)]:
            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "uvicorn",
                    module + ":app",
                    "--port",
                    str(port),
                    "--log-level",
                    "warning",
                ],
                env=dict(os.environ, PHONEBOOK_DB=str(Path(folder) / "ui.db")),
            )
            procs.append(proc)
        for i in range(50):
            assert all(p.poll() is None for p in procs)
            try:
                for port in (8000, 8001):
                    httpx.get(
                        f"http://127.0.0.1:{port}/openapi.json"
                    ).raise_for_status()
                break
            except httpx.HTTPError:
                time.sleep(0.3)
        else:
            raise RuntimeError("timeout")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            page = browser.new_page(viewport={"width": 1360, "height": 810})
            page.set_default_timeout(12000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            loc = page.locator
            click = page.click
            page.goto("http://127.0.0.1:8000")
            loc(".empty").wait_for()
            click("#newGroup")
            page.fill("[name=name]", "Учёба")
            click("#save")
            expect(loc(".group")).to_have_count(4)
            click("#newGroup")
            page.fill("[name=name]", " учёба ")
            click("#save")
            expect(loc("#warning")).to_contain_text("уже есть")
            click("dialog .cancel[title]")
            for i, (name, phone, email, group) in enumerate(
                [
                    ("Анна Волкова", "+7 (000) 123-45-67", "anna@example.org", "1"),
                    ("Денис Крылов", "+7 (000) 321-00-15", "denis@example.org", "3"),
                    ("Мария Орлова", "+7 (000) 555-23-40", "maria@example.org", "2"),
                    ("Павел Соколов", "+7 (000) 888-00-01", "pavel@example.org", "2"),
                ]
            ):
                click("#newContact")
                page.fill("[name=name]", name)
                page.fill("[name=phone]", phone)
                page.fill("[name=email]", email)
                page.select_option("select", group)
                if i == 2:
                    page.fill("textarea", "Звонить после 14:00")
                if i == 0:
                    page.fill("[name=phone]", "---")
                    click("#save")
                    expect(loc("#warning")).to_contain_text("Введите номер")
                    loc("dialog").screenshot(path="screenshots/validation.png")
                    click("dialog .cancel[title]")
                    click("#newContact")
                    page.fill("[name=name]", name)
                    page.fill("[name=phone]", phone)
                    page.fill("[name=email]", email)
                    page.select_option("select", group)
                    page.screenshot(path="screenshots/form.png")
                click("#save")
                expect(loc(".person")).to_have_count(i + 1)
            page.screenshot(path="screenshots/list.png")
            page.set_viewport_size({"width": 375, "height": 800})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path="screenshots/mobile.png", full_page=True)
            page.set_viewport_size({"width": 1360, "height": 810})
            page.fill("#search", "12345")
            expect(loc(".person")).to_have_count(1)
            click('.row button[title="Изменить контакт"]')
            page.select_option("select", "2")
            click("#save")
            expect(loc(".person")).to_have_count(4)
            click("#report")
            expect(loc(".bar b")).to_have_text(["0", "3", "1", "0"])
            page.screenshot(path="screenshots/report.png")
            loc(".group").nth(1).locator("button").first.click()
            expect(loc(".person")).to_have_count(3)
            page.fill("#search", "АНН")
            expect(loc(".person")).to_have_count(1)
            click('[title="Удалить контакт"]')
            click("#save")
            expect(loc(".person")).to_have_count(0)
            loc(".group").nth(1).locator("button").last.click()
            click("#remove")
            click("#save")
            expect(loc("#warning")).to_contain_text("Сначала перенесите")
            loc("dialog").screenshot(path="screenshots/restrict.png")
            click("dialog .cancel[title]")
            click("#report")
            expect(loc(".bar b")).to_have_text(["0", "2", "1", "0"])
            page.route("**/api/groups", lambda route: route.abort())
            click("#all")
            expect(loc("#error")).to_contain_text("Нет связи")
            expect(loc("h1")).to_have_text("Все контакты")
            expect(loc("#all.active")).to_be_visible()
            expect(loc(".bar")).to_have_count(0)
            page.unroute("**/api/groups")
            click("#content button")
            expect(loc(".person")).to_have_count(3)
            assert not errors, errors
            print("UI OK")
            browser.close()
    finally:
        for p in procs:
            p.terminate()
            p.wait()
