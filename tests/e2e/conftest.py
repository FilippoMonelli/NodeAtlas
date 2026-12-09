"""
End-to-end tests: the real pages in Chromium (Playwright), against a live test server (pytest-django live_server).

They run with the rest of the suite when Playwright and its browser are installed:

    pip install -r requirements-dev.txt
    python -m playwright install chromium

Otherwise they are skipped, with the reason. Every test fails if the page logs a JavaScript error.
"""

import os

import pytest

playwright_api = pytest.importorskip("playwright.sync_api", reason="Playwright is not installed (requirements-dev.txt)")

# Playwright's sync API runs an event loop in this thread; the test's own ORM calls are still synchronous.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")


@pytest.fixture(scope="package")
def browser():
    # Playwright keeps an event loop running in this thread until it stops: only while the e2e tests run (last).
    with playwright_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except playwright_api.Error as error:
            pytest.skip(f"Chromium for Playwright is not installed (python -m playwright install chromium): {error}")
        yield browser
        browser.close()


@pytest.fixture
def open_page(browser, live_server):
    """open_page(user=None) -> a new page (own cookies), signed in as `user` when given."""
    contexts, errors = [], []

    def _open(user=None):
        context = browser.new_context(base_url=live_server.url, locale="it-IT", viewport={"width": 1400, "height": 900})
        contexts.append(context)
        if user is not None:
            sign_in(context, user, live_server.url)
        page = context.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: errors.append(f"{page.url}: {error}"))
        page.on("console", lambda m: report(page, m))
        return page

    def report(page, message):
        # "Failed to load resource" is an HTTP error answer (409, 403...), which the page handles itself.
        if message.type == "error" and not message.text.startswith("Failed to load resource"):
            errors.append(f"{page.url}: {message.text}")

    yield _open
    for context in contexts:
        context.close()
    assert errors == [], "JavaScript errors in the page"


def sign_in(context, user, url):
    """A session cookie for `user`, without going through the sign-in form."""
    from django.conf import settings
    from django.test import Client

    client = Client()
    client.force_login(user)
    cookie = client.cookies[settings.SESSION_COOKIE_NAME]
    context.add_cookies([{"name": cookie.key, "value": cookie.value, "url": url}])


def pytest_collection_modifyitems(items):
    """Marks the end-to-end tests and runs them last (see browser())."""
    e2e = [item for item in items if "tests/e2e/" in item.path.as_posix()]
    for item in e2e:
        item.add_marker(pytest.mark.e2e)
    items[:] = [item for item in items if item not in e2e] + e2e
