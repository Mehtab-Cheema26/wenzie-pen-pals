"""Capture Wenzie's pen-pal workflow with an isolated local server and fictional users."""

import argparse
import asyncio
import os
import secrets
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from daphne.testing import DaphneProcess
from playwright.sync_api import expect, sync_playwright


APP = Path(__file__).resolve().parents[2] / "Wenzie"
LETTER = "Dear pen pal,\n\nMy first crocus bloomed today. What small thing made you smile this week?"
REPLY = "I found a paper crane tucked inside my library book. I’m keeping it as a bookmark!"
FOLLOW_UP = "A bookmark with a story! Thanks for writing back."


def demo_application():
    from Wenzie.asgi import application
    from django.db.models.signals import post_save
    from send.models import Message

    # Give the fictional exchange consistent dates across recordings.
    def date_message(instance, created, **kwargs):
        if created:
            moment = datetime(2025, 5, 8, 14, 25, tzinfo=timezone.utc) + timedelta(minutes=instance.pk)
            Message.objects.filter(pk=instance.pk).update(timestamp=moment)
            instance.timestamp = moment

    post_save.connect(date_message, sender=Message, weak=False)
    return application


@contextmanager
def isolated_site(directory):
    os.environ.update(
        DJANGO_SETTINGS_MODULE="Wenzie.settings",
        DJANGO_SECRET_KEY=secrets.token_urlsafe(48),
        DJANGO_DEBUG="0",
        DJANGO_ALLOWED_HOSTS="127.0.0.1",
        DJANGO_CSRF_TRUSTED_ORIGINS="",
        WENZIE_DB_PATH=str(directory / "demo.sqlite3"),
        REDIS_URL="",
        redis="",
        RENDER="",
    )
    sys.path.insert(0, str(APP))
    import django

    django.setup()
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.core.management import call_command
    from django.db import connections
    from django.test import Client

    call_command("migrate", interactive=False, verbosity=0)
    sessions = {}
    for name in ("Rowan", "Sage"):
        # Unusable passwords; ephemeral sessions never leave the two browser contexts.
        user = get_user_model().objects.create_user(username=name)
        client = Client()
        client.force_login(user)
        sessions[name] = client.cookies[settings.SESSION_COOKIE_NAME].value
    connections.close_all()

    server = DaphneProcess("127.0.0.1", demo_application)
    server.start()
    try:
        if not server.ready.wait(45):
            raise RuntimeError("The isolated demo server could not start.")
        yield f"http://127.0.0.1:{server.port.value}", settings.SESSION_COOKIE_NAME, sessions
    finally:
        server.terminate()
        server.join()
        connections.close_all()


def browser_page(browser, origin, cookie, session):
    context = browser.new_context(
        viewport={"width": 1280, "height": 800},
        locale="en-US", timezone_id="UTC", color_scheme="light",
        reduced_motion="reduce", service_workers="block", accept_downloads=False,
    )
    context.route(
        "**/*",
        lambda route: route.continue_() if route.request.url.startswith(origin + "/") else route.abort(),
    )
    socket_origin = "ws://" + urlsplit(origin).netloc
    context.route_web_socket(
        "**/*",
        lambda route: route.connect_to_server() if route.url.startswith(socket_origin + "/") else route.close(),
    )
    context.add_cookies([{"name": cookie, "value": session, "url": origin, "httpOnly": True}])
    return context.new_page()


def frame(page, path):
    page.evaluate("document.fonts.ready")
    page.screenshot(path=str(path), animations="disabled", caret="hide")


def capture(browser, origin, cookie, sessions, output):
    writer = browser_page(browser, origin, cookie, sessions["Rowan"])
    reader = browser_page(browser, origin, cookie, sessions["Sage"])
    writer.goto(origin + "/letter/")
    expect(writer.locator("#outbox-status")).to_contain_text("Your sent letters")
    writer.locator(".mail-hero-art img").evaluate("image => image.decode()")
    frame(writer, output / "01-desk.png")

    writer.get_by_role("link", name="Write a letter").click()
    composer = writer.locator("#letter-body")
    # Use real input events so the draft state and character counter update on screen.
    for step in range(1, 9):
        composer.fill(LETTER[:len(LETTER) * step // 9])
        frame(writer, output / "typing" / f"{step:02d}.png")
    composer.fill(LETTER)
    frame(writer, output / "02-compose.png")
    writer.locator("#send-letter").click()
    expect(writer.locator("#compose-result")).to_contain_text("Letter sent!")
    expect(writer.locator("#outbox-list")).to_contain_text("Pending")
    frame(writer, output / "02-delivered.png")

    reader.goto(origin + "/notifications/")
    expect(reader.locator(".letter-content")).to_have_text(LETTER)
    frame(reader, output / "03-incoming.png")
    reader.get_by_role("button", name="Accept letter").click()
    expect(reader.locator("#decision-result a")).to_be_visible()
    frame(reader, output / "04-accepted.png")
    reader.locator("#decision-result a").click()
    expect(reader.locator("#ib-history")).to_contain_text(LETTER)
    reader.locator("#ib-message").fill(REPLY)
    frame(reader, output / "04-reply.png")
    reader.locator("#ib-send").click()
    expect(reader.locator("#ib-history")).to_contain_text(REPLY)

    writer.goto(origin + "/inbox/?with=Sage")
    expect(writer.locator("#ib-history")).to_contain_text(REPLY)
    writer.locator("#ib-message").fill(FOLLOW_UP)
    writer.locator("#ib-send").click()
    expect(reader.locator("#ib-history")).to_contain_text(FOLLOW_UP)
    reader.locator("#ib-message").blur()
    frame(reader, output / "05-chat.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(tempfile.gettempdir()) / "wenzie-demo-frames")
    parser.add_argument("--channel", choices=("chrome", "msedge", "chromium"), help="Installed Chromium browser channel")
    args = parser.parse_args()
    (args.output / "typing").mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="wenzie-demo-db-") as folder:
        with isolated_site(Path(folder)) as (origin, cookie, sessions):
            if sys.platform == "win32":
                # Daphne selects a selector loop. Playwright needs subprocess pipes in this process.
                asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel=args.channel)
                try:
                    capture(browser, origin, cookie, sessions, args.output)
                finally:
                    browser.close()
    print("Captured 15 walkthrough frames.")


if __name__ == "__main__":
    main()
