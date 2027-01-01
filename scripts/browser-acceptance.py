"""Real Chromium → built Next → real Brain → disposable Postgres/Redis.

No provider credentials, network stubs for app requests, or manufactured auth
cookies. Learners use public registration and PIN login; a signed local parent
identity exercises the actual session endpoint without external OAuth.
"""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import asyncpg
import jwt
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


def register(page, name, grade="8"):
    page.goto(f"{BASE}/login?mode=register")
    expect(page.get_by_role("heading", name="Create your player")).to_be_visible()
    page.get_by_label("What should Adeline call you?").fill(name)
    page.get_by_label("I am 13 or older").check()
    page.get_by_label("Learning level").select_option(grade)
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



def dashboard_accessibility(page, progress):
    """Exercise keyboard navigation and the actual mobile navigation CSS."""
    menu = page.get_by_role("navigation", name="Dashboard menu")
    expect(menu).to_be_visible(timeout=45_000)
    bread = menu.get_by_role("link", name="Daily Bread", exact=True)
    expect(bread).to_be_visible()
    expect(bread).to_have_attribute("href", "/dashboard/daily-bread")

    skip = page.get_by_role("link", name="Skip to main content")
    skip.focus()
    expect(skip).to_be_focused()
    skip.press("Enter")
    expect(page.locator("main#dashboard-main")).to_be_focused()

    profile = page.get_by_role("button", name="Student profile")
    profile.focus()
    profile.press("Enter")
    signout = page.get_by_role("button", name="Sign out")
    expect(signout).to_be_visible()
    expect(profile).to_have_attribute("aria-expanded", "true")
    signout.focus()
    signout.press("Escape")
    expect(profile).to_be_focused()
    expect(profile).to_have_attribute("aria-expanded", "false")
    expect(signout).to_have_count(0)
    progress.append("Mobile Daily Bread navigation is visible; keyboard skip and account disclosure Escape restore focus")


def create_student_journey(page, progress):
    """Use the deterministic Energy map; no model or generated credit."""
    before = assert_ok(page.request.get(f"{BASE}/brain/unit-maps/adaptive/progress"), "starting academic progress")
    page.goto(f"{BASE}/dashboard/journeys")
    page.get_by_role("button", name="How does energy work?", exact=True).click(timeout=45_000)
    page.get_by_label("How far do you want to go?").select_option("One week")
    page.get_by_role("button", name="Build my learning journey").click()
    expect(page).to_have_url(re.compile(r"/dashboard/lesson/new-[a-z0-9-]+$"), timeout=60_000)
    item = urlparse(page.url).path.rsplit("/", 1)[-1]
    endpoint = f"{BASE}/brain/unit-maps/{item}"
    expect(page.get_by_role("heading", name="Explore the branches")).to_be_visible(timeout=45_000)
    initial = assert_ok(page.request.get(endpoint), "full Energy map")
    assert len(initial["parts"]) == 31
    assert len({p["section"] for p in initial["parts"]}) == 8
    assert initial["request"]["level"] == "8"
    page.get_by_role("button", name="Clear all", exact=True).click()
    electricity = page.get_by_role("region", name="Explore topic branches").locator("article").filter(
        has=page.get_by_role("button", name="Electricity", exact=True))
    electricity.get_by_role("button", name="Choose branch", exact=True).click()
    expect(page.get_by_text("3 selected · 8 to study", exact=True)).to_be_visible()
    page.get_by_role("button", name="Build my journey", exact=True).click()
    route = page.get_by_role("navigation", name="Your learning route")
    expect(route).to_be_visible(timeout=45_000)
    links = route.locator("ol a")
    expect(links).to_have_count(8)
    order = links.evaluate_all("links => links.map(link => link.getAttribute('href'))")
    saved = assert_ok(page.request.get(endpoint), "selected journey")
    assert saved["journey_started"] and saved["foundations"]
    picked = [p for p in saved["parts"] if p["selected"]]
    assert len(picked) == 3 and all(p["section"] == "Electricity" for p in picked)
    assert all(not p["lesson"] and not p["complete"] and p.get("adaptation") is None for p in saved["parts"])
    assert page.request.put(endpoint, data=initial).status == 409, "Stale journey revision was accepted"
    page.reload()
    expect(route).to_be_visible(timeout=45_000)
    expect(links).to_have_count(8)
    assert links.evaluate_all("links => links.map(link => link.getAttribute('href'))") == order
    after = assert_ok(page.request.get(f"{BASE}/brain/unit-maps/adaptive/progress"), "progress after choosing route")
    assert after["credits"] == before["credits"] and after["skills"] == before["skills"]
    progress.append("Student chose Energy branch, saved eight-step route, restored order; no mastery or credits added")
    return endpoint, saved, picked[0]["key"]



async def seed_parent(children):
    """Create a disposable household fixture, never a production account."""
    dsn = os.environ["POSTGRES_DSN"]
    db = urlparse(dsn)
    assert os.environ.get("ADELINE_ENV") == "test"
    assert os.environ.get("STUDENT_JWT_SECRET") == "disposable-browser-test-signing-key-not-production"
    assert db.hostname in {"localhost", "127.0.0.1"} and db.path == "/adeline_test"
    parent_id = str(uuid4())
    conn = await asyncpg.connect(dsn)
    try:
        async with conn.transaction():
            await conn.execute(
                """INSERT INTO "User"(id,name,email,role) VALUES($1,'CI parent',$2,'PARENT')""",
                parent_id, parent_id + "@example.test")
            for student_id in children:
                result = await conn.execute(
                    """UPDATE "User" SET "parentId"=$1 WHERE id=$2 AND role='STUDENT' AND "parentId" IS NULL""",
                    parent_id, student_id)
                assert result == "UPDATE 1"
    finally:
        await conn.close()
    return parent_id


def parent_week_acceptance(parent_page, learners, outsider, progress):
    """Exercise the built parent UI with a signed test identity, not a mock API.

    The local signer stands in for the external login provider only. The actual
    Next auth route verifies the JWT with Brain and issues the browser cookie.
    All household routing, persistence and authorization use the real app.
    """
    # Playwright sync uses a greenlet with an event loop on this thread.
    # Run the disposable asyncpg fixture on a dedicated thread instead.
    with ThreadPoolExecutor(max_workers=1) as pool:
        parent_id = pool.submit(lambda: asyncio.run(seed_parent([student_id for _, student_id, _, _ in learners]))).result(timeout=30)
    token = jwt.encode({"sub": parent_id, "aud": "authenticated", "exp": time.time() + 900},
                       os.environ["STUDENT_JWT_SECRET"], algorithm="HS256")
    session = assert_ok(parent_page.request.get(f"{BASE}/api/student-auth?dashboard=1",
                       headers={"Authorization": f"Bearer {token}"}), "verified parent session")
    assert session["parent"]["id"] == parent_id
    assert parent_page.request.post(f"{BASE}/api/stripe/create-checkout", data={"userId": parent_id, "tier": "FAMILY"}).status == 503
    assert parent_page.request.post(f"{BASE}/api/stripe/portal", data={"userId": learners[0][1]}).status == 403
    assert outsider.request.post(f"{BASE}/api/stripe/create-checkout", data={"userId": parent_id, "tier": "FAMILY"}).status == 403
    parent_page.goto(f"{BASE}/dashboard/parent")
    # Parent can open the same family's sourced passage without selecting a
    # child or starting another paid deep-dive authoring request.
    deep_calls = []
    def record_deep_request(request):
        if request.method == "POST" and request.url.endswith("/daily-bread/deep-dive"):
            deep_calls.append(request.url)
    parent_page.on("request", record_deep_request)
    parent_page.get_by_role("link", name=re.compile("Start Deep Dive Study")).click(timeout=45_000)
    expect(parent_page).to_have_url(re.compile(r"/dashboard/daily-bread/?$"))
    expect(parent_page.get_by_role("heading", name="Read and discuss together")).to_be_visible(timeout=45_000)
    expect(parent_page.get_by_role("button", name="Start family deep dive")).to_be_visible()
    assert not deep_calls, "Parent opening a shared reading initiated a deep-dive request"
    parent_page.remove_listener("request", record_deep_request)
    progress.append("Parent opened Daily Bread family reading without a child profile or automatic deep-dive call")
    parent_page.get_by_role("link", name=re.compile("Back to today")).click()
    expect(parent_page).to_have_url(re.compile(r"/dashboard/parent/?$"))
    weekly = parent_page.get_by_role("region", name="Weekly family teaching")
    expect(weekly).to_be_visible(timeout=45_000)
    assert outsider.request.get(f"{BASE}/brain/unit-maps/weekly/context").status == 403
    assert outsider.request.post(f"{BASE}/brain/unit-maps/weekly/prepare", data={
        "direction": "Energy, heat & survival", "track": "CREATION_SCIENCE"}).status == 403
    before = [assert_ok(page.request.get(f"{BASE}/brain/unit-maps/adaptive/progress"), "child progress")
              for page, _, _, _ in learners]
    with parent_page.expect_response(lambda r: r.url.endswith("/weekly/prepare") and r.request.method == "POST",
                                     timeout=60_000) as response:
        weekly.get_by_role("button", name="Open energy & winter investigation").click(timeout=45_000)
    pack = assert_ok(response.value, "four-day family teaching pack")
    item = pack["item"]
    saved = pack["unit"]
    grades = {grade for _, _, _, grade in learners}
    assert len(saved["parts"]) == 4 and saved["journey_started"]
    for part in saved["parts"]:
        guide = part["guide"]
        assert {lane["grade"] for lane in guide["lanes"]} == grades
        assert guide["reading"] and guide["teacher_key"] and guide["faith_reference"]
    expect(weekly.get_by_role("heading", name="Your learning route")).to_be_visible(timeout=45_000)
    expect(weekly.get_by_role("heading", name="Read together")).to_have_count(4)
    expect(weekly.get_by_text("Parent answer key and assessment guidance", exact=True)).to_have_count(4)
    assert assert_ok(outsider.request.get(f"{BASE}/brain/unit-maps/{item}"), "unrelated family pack") is None
    progress.append("Parent rendered four open-and-go lessons with distinct grade lanes and private answer keys")
    copies = {}
    for page, student_id, name, grade in learners:
        button = weekly.get_by_role("button", name=f"Assign to {name} · {grade}", exact=True)
        with parent_page.expect_response(lambda r: r.url.endswith("/assign-journey") and r.request.method == "POST") as sent:
            button.click(timeout=45_000)
        assigned = assert_ok(sent.value, "assign weekly journey")
        assert assigned["created"]
        link = f"{BASE}/brain/unit-maps/{assigned['item']}"
        child = assert_ok(page.request.get(link), "assigned learner copy")
        copies[student_id] = (link, child)
        assert child["request"]["level"] == grade and child["weekly"] is None
        assert child["journey"] and child["journey_started"] and len(child["parts"]) == 4
        for part in child["parts"]:
            assert len(part["guide"]["lanes"]) == 1 and part["guide"]["lanes"][0]["grade"] == grade
            assert not part["guide"]["teacher_key"] and not part["complete"] and not part["lesson"]
            assert part.get("adaptation") is None
        assert assert_ok(outsider.request.get(link), "unrelated child copy") is None
        for sibling_page, sibling_id, _, _ in learners:
            if sibling_id != student_id:
                assert assert_ok(sibling_page.request.get(link), "sibling private copy") is None
        page.goto(f"{BASE}/dashboard/journeys")
        page.get_by_role("link", name="Family week: Energy, heat & survival · 4 investigations →").click(timeout=45_000)
        expect(page.get_by_role("navigation", name="Your learning route")).to_be_visible(timeout=45_000)
        expect(page.get_by_text("Parent answer key and assessment guidance", exact=True)).to_have_count(0)
        page.reload()
        expect(page.get_by_role("navigation", name="Your learning route")).to_be_visible(timeout=45_000)
        with parent_page.expect_response(lambda r: r.url.endswith("/assign-journey") and r.request.method == "POST") as repeated:
            button.click(timeout=45_000)
        assert not assert_ok(repeated.value, "repeat assignment")["created"]
        assert assert_ok(page.request.get(link), "unchanged child copy") == child
    # Grade equality must never be treated as evidence or shared learner state.
    # Exercise a real private route edit and then repeat assignment. Being in
    # the same household and grade does not permit a sibling to read a copy.
    same_grade = next(
        (left, right) for i, left in enumerate(learners) for right in learners[i + 1:]
        if left[3] == right[3]
    )
    (left_page, left_id, left_name, grade), (right_page, right_id, _, _) = same_grade
    left_link, left_before = copies[left_id]
    right_link, right_before = copies[right_id]
    assert left_link != right_link
    assert [p["guide"]["lanes"] for p in left_before["parts"]] == [
        p["guide"]["lanes"] for p in right_before["parts"]]
    with left_page.expect_response(lambda r: r.url == left_link and r.request.method == "PUT") as changed:
        left_page.get_by_role("button", name="Set aside (no credit)", exact=True).first.click()
    assert_ok(changed.value, "same-grade sibling route edit")
    left_after = assert_ok(left_page.request.get(left_link), "edited learner route")
    assert left_after["parts"][0]["complete"] and not left_before["parts"][0]["complete"]
    assert assert_ok(right_page.request.get(right_link), "other same-grade route") == right_before
    assert assert_ok(right_page.request.get(left_link), "same-grade sibling private copy") is None
    # Reassignment must preserve the edit, not reset the sibling's work.
    with parent_page.expect_response(lambda r: r.url.endswith("/assign-journey") and r.request.method == "POST") as repeated:
        weekly.get_by_role("button", name=f"Assign to {left_name} · {grade}", exact=True).click()
    assert not assert_ok(repeated.value, "repeat assignment after edit")["created"]
    assert assert_ok(left_page.request.get(left_link), "retained edited route") == left_after
    assert assert_ok(right_page.request.get(right_link), "retained other route") == right_before
    left_page.reload()
    expect(left_page.get_by_role("navigation", name="Your learning route").locator("ol a")).to_have_count(3)
    expect(right_page.get_by_role("navigation", name="Your learning route").locator("ol a")).to_have_count(4)
    progress.append("Same-grade siblings received distinct private copies; a route edit and reassignment preserved each learner's state")
    after = [assert_ok(page.request.get(f"{BASE}/brain/unit-maps/adaptive/progress"), "child progress after assignment")
             for page, _, _, _ in learners]
    assert all(a["credits"] == b["credits"] and a["skills"] == b["skills"] for a, b in zip(after, before))
    parent_page.reload()
    expect(weekly.get_by_role("button", name="Open prepared lessons")).to_be_visible(timeout=45_000)
    progress.append("Three learners across two grades opened assigned routes; answer keys withheld; repeat assignment preserved work and added no credit")


def main():
    progress = []
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        learner = browser.new_context(viewport={"width": 390, "height": 844})
        second = browser.new_context(viewport={"width": 1280, "height": 900})
        adult = browser.new_context(viewport={"width": 1280, "height": 900})
        sibling = browser.new_context(viewport={"width": 390, "height": 844})
        twin = browser.new_context(viewport={"width": 1280, "height": 900})
        for ctx in (learner, second, adult, sibling, twin):
            ctx.route("**/*", limit_browser_network)
        page = learner.new_page()
        other = second.new_page()
        parent_page = adult.new_page()
        younger = sibling.new_page()
        same_grade = twin.new_page()
        for tab in (page, other, parent_page, younger, same_grade):
            tab.on("pageerror", lambda error: errors.append(str(error)))
        try:
            page.goto(f"{BASE}/dashboard/classrooms")
            expect(page).to_have_url(re.compile(r"/login\?"))
            progress.append("Anonymous classroom route redirected to login")
            name = f"ci_a_{uuid4().hex[:10]}"
            student = register(page, name)
            progress.append("Real registration, signed identity, secure HttpOnly cookie")
            dashboard_accessibility(page, progress)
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
            journey_endpoint, journey_saved, part_key = create_student_journey(page, progress)
            other_student = register(other, f"ci_b_{uuid4().hex[:10]}")
            assert student != other_student
            assert assert_ok(other.request.get(journey_endpoint), "unrelated journey lookup") is None
            assert other.request.get(journey_endpoint + "/readiness/" + part_key).status in (403, 404)
            assert assert_ok(page.request.get(journey_endpoint), "own journey after isolation check") == journey_saved
            progress.append("Unrelated learner could not access the journey or its readiness")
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
            assert assert_ok(page.request.get(journey_endpoint), "journey after PIN login") == journey_saved
            progress.append("PIN login also restored the exact saved learning journey")
            younger_name = f"ci_c_{uuid4().hex[:10]}"
            younger_student = register(younger, younger_name, grade="5")
            same_grade_name = f"ci_d_{uuid4().hex[:10]}"
            same_grade_student = register(same_grade, same_grade_name, grade="8")
            parent_week_acceptance(parent_page, [(page, student, name, "8"),
                                   (younger, younger_student, younger_name, "5"),
                                   (same_grade, same_grade_student, same_grade_name, "8")], other, progress)
            # The learner relationship was created during household acceptance.
            # The same-grade sibling must still be unable to read or clear the
            # original learner's private classroom draft.
            denied = same_grade.request.get(base + "/drafts")
            assert denied.status in (403, 404) and QUESTION not in denied.text()
            forbidden = same_grade.request.post(base + "/drafts", data={
                "scene_id": scene_id, "channel": "question",
                "revision": slot["revision"], "value": None,
            })
            assert forbidden.status in (403, 404)
            assert assert_ok(page.request.get(base + "/drafts"), "draft after sibling mutation denied") == initial
            progress.append("Same-grade sibling could neither read nor erase the original learner's private classroom draft")
            assert not errors, "Uncaught browser errors: " + "; ".join(errors)
            print(json.dumps({"passed": progress, "scope": "isolated learner and parent journeys; no paid provider or external parent OAuth"}))
        except Exception:
            # Only synthetic records appear. Do not export traces, cookies or request bodies.
            page.screenshot(path=str(REPORT / "learner-failure.png"), full_page=True)
            other.screenshot(path=str(REPORT / "other-learner-failure.png"), full_page=True)
            parent_page.screenshot(path=str(REPORT / "parent-failure.png"), full_page=True)
            younger.screenshot(path=str(REPORT / "sibling-failure.png"), full_page=True)
            same_grade.screenshot(path=str(REPORT / "same-grade-sibling-failure.png"), full_page=True)
            raise
        finally:
            (REPORT / "result.json").write_text(json.dumps({"verified_steps": progress, "browser_errors": errors}, indent=2))
            browser.close()

if __name__ == "__main__":
    main()
