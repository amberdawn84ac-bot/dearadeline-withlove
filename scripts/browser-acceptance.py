"""Real Chromium → built Next → real Brain → disposable Postgres/Redis.

No provider credentials, network stubs for app requests, or manufactured auth
cookies. The browser uses the public learner registration and PIN login flow.
"""
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

BASE = "http://localhost:3000"
ITEM = "reference-visual-fractions"
QUESTION = "Synthetic browser test: how can two fractions name the same amount?"
PIN = "6042"
REPORT = Path("browser-acceptance-report")
REPORT.mkdir(exist_ok=True)


def assert_ok(response, description):
    assert response.ok, f"{description}: HTTP {response.status}"
    return response.json()


def limit_browser_network(route):
    url = urlparse(route.request.url)
    if url.scheme in {"data", "blob"} or (url.scheme in {"http", "https"} and url.hostname in {"localhost", "127.0.0.1"}):
        route.continue_()
    else:
        route.abort()


def register(page, name):
    page.goto(f"{BASE}/login?mode=register")
    expect(page.get_by_role("heading", name="Create your player")).to_be_visible()
    page.get_by_label("What should Adeline call you?").fill(name)
    page.get_by_label("I am 13 or older").check()
    page.get_by_label("Learning level").select_option("8")
    page.get_by_label("4-digit PIN").fill(PIN)
    with page.expect_response(lambda r: r.url.endswith("/api/student-auth") and r.request.method == "POST") as result:
        page.get_by_role("button", name="Start my adventure").click()
    assert result.value.ok, f"Registration returned HTTP {result.value.status}"
    expect(page).to_have_url(re.compile(r"/dashboard/?$"), timeout=45_000)
    session = assert_ok(page.request.get(f"{BASE}/api/student-auth?dashboard=1"), "signed-in identity")
    assert session["user"]["name"] == name
    assert session["user"]["id"] == session["student_id"]
    cookie = next(c for c in page.context.cookies() if c["name"] == "auth_token")
    assert cookie["httpOnly"] and cookie["secure"], "Authentication cookie is not protected"
    assert "auth_token=" not in page.evaluate("document.cookie")
    return session["student_id"]


def login(page, name):
    page.goto(f"{BASE}/login")
    page.get_by_label("What does Adeline call you?").fill(name)
    page.get_by_label("4-digit PIN").fill(PIN)
    page.get_by_role("button", name="Enter Dear Adeline").click()
    expect(page).to_have_url(re.compile(r"/dashboard/?$"), timeout=45_000)


def main():
    progress = []
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        learner = browser.new_context(viewport={"width": 390, "height": 844})
        second = browser.new_context(viewport={"width": 1280, "height": 900})
        for ctx in (learner, second):
            ctx.route("**/*", limit_browser_network)
        page = learner.new_page()
        other = second.new_page()
        for tab in (page, other):
            tab.on("pageerror", lambda error: errors.append(str(error)))
        try:
            page.goto(f"{BASE}/dashboard/classrooms")
            expect(page).to_have_url(re.compile(r"/login\?"))
            progress.append("Anonymous classroom route redirected to login")
            name = f"ci_a_{uuid4().hex[:10]}"
            student = register(page, name)
            progress.append("Real registration, signed identity, secure HttpOnly cookie")
            page.goto(f"{BASE}/dashboard/lesson/{ITEM}")
            page.get_by_role("button", name="Open the visual lesson").click(timeout=45_000)
            question = page.get_by_label("Talk it through with Adeline")
            expect(question).to_be_visible(timeout=60_000)
            question.fill(QUESTION)
            expect(page.get_by_text("Draft saved to your account — not submitted.", exact=True)).to_be_visible(timeout=45_000)
            base = f"{BASE}/brain/classroom/{student}/{ITEM}"
            initial = assert_ok(page.request.get(base + "/drafts"), "private draft")
            scene_id = next(key for key, slots in initial.items()
                            if ((slots.get("question") or {}).get("value") or {}).get("text") == QUESTION)
            slot = initial[scene_id]["question"]
            assert slot["revision"] > 0
            state = assert_ok(page.request.get(base), "public classroom")
            assert state["phase"] == "ready" and not state.get("responses")
            assert "private_drafts" not in state and not state.get("dialogue")
            page.reload()
            expect(question).to_have_value(QUESTION, timeout=45_000)
            progress.append("Reference classroom and unsubmitted private draft persisted across reload")
            other_student = register(other, f"ci_b_{uuid4().hex[:10]}")
            assert student != other_student
            for suffix in ("", "/drafts"):
                denied = other.request.get(base + suffix)
                assert denied.status in (403, 404), f"Cross-account read was {denied.status}"
                assert QUESTION not in denied.text()
            forbidden = other.request.post(base + "/drafts", data={
                "scene_id": scene_id, "channel": "question",
                "revision": slot["revision"], "value": None,
            })
            assert forbidden.status in (403, 404), f"Cross-account mutation was {forbidden.status}"
            assert assert_ok(page.request.get(base + "/drafts"), "draft after denied mutation") == initial
            progress.append("Unrelated signed-in learner could neither read nor erase saved work")
            stale = page.request.get(base + "/drafts", headers={"x-adeline-expected-account": other_student})
            assert stale.status == 409, f"Stale-account request was {stale.status}"
            assert_ok(page.request.delete(f"{BASE}/api/student-auth"), "sign out")
            page.goto(f"{BASE}/dashboard/classrooms")
            expect(page).to_have_url(re.compile(r"/login\?"))
            assert page.request.get(base + "/drafts").status in (401, 403)
            login(page, name)
            page.goto(f"{BASE}/dashboard/lesson/{ITEM}")
            expect(question).to_have_value(QUESTION, timeout=45_000)
            progress.append("Logout closed data access; PIN login restored the original private draft")
            assert not errors, "Uncaught browser errors: " + "; ".join(errors)
            print(json.dumps({"passed": progress, "scope": "isolated learner journeys; no paid provider or parent sign-in"}))
        except Exception:
            # Only synthetic records appear. Do not export traces, cookies or request bodies.
            page.screenshot(path=str(REPORT / "learner-failure.png"), full_page=True)
            other.screenshot(path=str(REPORT / "other-learner-failure.png"), full_page=True)
            raise
        finally:
            (REPORT / "result.json").write_text(json.dumps({"verified_steps": progress, "browser_errors": errors}, indent=2))
            browser.close()

if __name__ == "__main__":
    main()
