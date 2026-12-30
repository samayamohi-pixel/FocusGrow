"""Headless Playwright end-to-end tests for FocusGrow."""

from __future__ import annotations

import os
import socket
import threading
import time
from pathlib import Path

import pytest
from werkzeug.serving import make_server

from app import create_app

ARTIFACT_DIR = Path(__file__).resolve().parent.parent / "test-artifacts"
VIEWPORTS = [
    ("mobile-320", 320, 568),
    ("mobile-375", 375, 812),
    ("tablet-768", 768, 1024),
    ("desktop-1280", 1280, 800),
]


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture(scope="module")
def live_server(tmp_path_factory: pytest.TempPathFactory):
    """Run FocusGrow on a free localhost port with an isolated SQLite DB and no Groq key."""
    db_file = tmp_path_factory.mktemp("e2e_db") / "focusgrow_e2e.db"
    port = _find_free_port()
    old_db = os.environ.get("DATABASE_PATH")
    old_key = os.environ.get("GROQ_API_KEY")
    old_rl = os.environ.get("RATE_LIMIT_ENABLED")
    os.environ["DATABASE_PATH"] = str(db_file)
    os.environ["GROQ_API_KEY"] = ""
    os.environ["RATE_LIMIT_ENABLED"] = "false"

    app = create_app("development")
    app.config.update(DATABASE_PATH=str(db_file), GROQ_API_KEY="", TESTING=False, DEBUG=False)

    server = make_server("127.0.0.1", port, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    time.sleep(0.3)
    yield f"http://127.0.0.1:{port}"

    server.shutdown()
    thread.join(timeout=5)
    for k, v in (("DATABASE_PATH", old_db), ("GROQ_API_KEY", old_key), ("RATE_LIMIT_ENABLED", old_rl)):
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v


@pytest.fixture()
def browser_context(live_server: str, request):
    """Launch headless Chromium with failure screenshot & video recording."""
    pw_mod = pytest.importorskip("playwright.sync_api")
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    video_dir = ARTIFACT_DIR / "videos"
    video_dir.mkdir(parents=True, exist_ok=True)

    with pw_mod.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            record_video_dir=str(video_dir),
        )
        page = context.new_page()
        console_errors: list[str] = []
        failed_requests: list[str] = []
        page_errors: list[str] = []

        # Avoid external Google Fonts DNS flakes in offline environments while keeping local requests real
        page.route(
            "https://fonts.googleapis.com/**",
            lambda route: route.fulfill(status=200, content_type="text/css", body=""),
        )
        page.route(
            "https://fonts.gstatic.com/**",
            lambda route: route.fulfill(status=200, content_type="font/woff2", body=b""),
        )

        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on(
            "console",
            lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
        )
        page.on(
            "response",
            lambda resp: failed_requests.append(f"{resp.status} {resp.url}")
            if resp.url.startswith(live_server) and resp.status >= 400
            else None,
        )
        page.on(
            "requestfailed",
            lambda req: failed_requests.append(f"FAILED {req.url}")
            if req.url.startswith(live_server)
            else None,
        )

        yield page, console_errors, failed_requests, page_errors

        if hasattr(request.node, "rep_call") and request.node.rep_call.failed:
            page.screenshot(path=str(ARTIFACT_DIR / f"{request.node.name}.png"), full_page=True)
        context.close()
        browser.close()


def _complete_onboarding(page, base_url: str, name: str = "E2E Tester"):
    page.goto(base_url, wait_until="networkidle")
    page.fill("#ob-name", name)
    page.fill("#ob-age", "22")
    page.click("#step-1 button.btn-primary")
    page.select_option("#ob-profession", "Student")
    page.select_option("#ob-interest", "Academic Excellence")
    page.click("#step-2 button.btn-primary")
    page.click("#step-3 button.btn-primary")
    page.click("#step-4 button.btn-primary")
    page.wait_for_selector("#page-home.active", timeout=5000)


def test_full_user_journey_e2e(live_server: str, browser_context):
    """Covers onboarding, tasks, XP, double-complete block, skip, HP, double-skip block, reflection,
    notification fallback, physical nudge, distraction recovery, chatbot fallback/reset, voice fallback,
    keyboard focus, accessibility labels, and XSS safety."""
    page, console_errors, failed_requests, page_errors = browser_context

    # 1. Homepage loads & 4-5. Onboarding creates a user with token
    _complete_onboarding(page, live_server, name="E2E Tester")
    assert "E2E Tester" in page.text_content("#page-home .greeting")
    has_token = page.evaluate("() => Boolean(localStorage.getItem('focusgrow_token'))")
    assert has_token is True

    # Sample card isolation: clicking a sample task must NOT affect XP or Tasks done
    assert page.locator("#home-tasks .task-card[data-sample='true']").count() >= 1
    page.locator("#home-tasks .task-card[data-sample='true'] .task-check").first.click()
    page.wait_for_timeout(150)
    assert page.text_content("#home-tasks-done") == "0"
    assert page.text_content("#home-xp") == "0"

    # 6-7. Task creation (AI fallback) & displayed in UI (sample cards removed once real tasks save)
    page.click("nav button[aria-label='Tasks']")
    page.wait_for_selector("#page-tasks.active")
    page.fill("#new-task-input", "Study calculus today and go for a walk")
    page.click("#add-task-btn")
    page.wait_for_selector("#ai-tasks-result.show", timeout=5000)
    assert page.locator(".task-card[data-task-id]").count() >= 2
    assert page.locator(".task-card[data-sample='true']").count() == 0

    # UI Preview: Pomodoro Notification fallback
    page.fill("#notif-task-input", "Study calculus")
    page.click("#notif-preview-btn")
    page.wait_for_selector("#notif-preview-result.show", timeout=5000)
    notif_text = (page.text_content("#notif-preview-result") or "").lower()
    assert "offline fallback" in notif_text
    assert "halfway" in notif_text

    # UI Preview: Physical Nudge
    page.select_option("#nudge-type-select", "fitness")
    page.click("#nudge-preview-btn")
    page.wait_for_selector("#nudge-preview-result.show", timeout=5000)
    nudge_text = (page.text_content("#nudge-preview-result") or "").lower()
    assert "stage:" in nudge_text

    # 8-10. Complete first DB-backed task (Static tab) -> XP updates -> cannot complete twice
    page.click(".tab-btn.static")
    first_card = page.locator("#static-tasks .task-card[data-task-id]").first
    first_id = first_card.get_attribute("data-task-id")
    first_card.locator(".task-check").click()
    page.wait_for_function("() => document.getElementById('home-xp').textContent === '50'", timeout=5000)
    # Clicking check again in UI must NOT increment XP
    first_card.locator(".task-check").click()
    page.wait_for_timeout(200)
    assert page.text_content("#home-xp") == "50"
    # Verify backend rejects duplicate completion with 409 (using APIRequestContext so expected 409 doesn't mask real console errors)
    token = page.evaluate("() => localStorage.getItem('focusgrow_token')")
    dup_complete = page.request.post(
        f"{live_server}/api/tasks/complete/{first_id}",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        data={"actual_mins": 25},
    )
    assert dup_complete.status == 409

    # 11-13. Skip second DB-backed task (Physical tab) -> HP updates -> cannot skip twice
    page.click(".tab-btn.physical")
    second_card = page.locator("#physical-tasks .task-card[data-task-id]").first
    second_id = second_card.get_attribute("data-task-id")
    skip_btn = second_card.locator(".task-skip-btn")
    skip_btn.click()
    page.wait_for_function("() => document.getElementById('home-hp').textContent === '90'", timeout=5000)
    assert skip_btn.is_disabled() is True
    dup_skip = page.request.post(
        f"{live_server}/api/tasks/skip/{second_id}",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        data={},
    )
    assert dup_skip.status == 409

    # Also assert onboarding screen is truly hidden after completion
    assert page.locator("#page-onboarding").is_visible() is False

    # 20. Voice input fallback (stub SpeechRecognition absent -> safe toast, no crash)
    page.evaluate("() => { delete window.SpeechRecognition; delete window.webkitSpeechRecognition; }")
    page.click("#voice-btn")
    page.wait_for_selector("#toast.show", timeout=3000)
    assert "not supported" in (page.text_content("#toast") or "").lower()

    # 14 & 25. Reflection submission + XSS safety (HTML tags rendered as literal text, never executed)
    page.click("nav button[aria-label='Reflect']")
    page.wait_for_selector("#page-reflection.active")
    xss_payload = "<img src=x onerror=\"window.__xss_ran=true\"> Felt calm after walking"
    page.fill("#learning-input", xss_payload)
    page.click("#learning-btn")
    page.wait_for_function(
        "() => document.getElementById('learning-results').textContent.includes('Felt calm after walking')",
        timeout=5000,
    )
    assert page.evaluate("() => Boolean(window.__xss_ran)") is False
    assert page.locator("#learning-results img").count() == 0

    # 15-17. Notification fallback, physical nudge, and distraction recovery API + UI check
    api_checks = page.evaluate(
        """async () => {
            const n = await fetch('/api/notifications/generate', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({task_name: 'Calculus'})
            }).then(r => r.json());
            const p = await fetch('/api/physical/nudge', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({task_type: 'fitness', progress: 0.5})
            }).then(r => r.json());
            const b = await fetch('/api/distraction/break-task', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({minutes_elapsed: 4, task_name: 'Calculus'})
            }).then(r => r.json());
            const v = await fetch('/api/distraction/verify', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({break_task: b.break_task, user_answer: b.break_task.answer})
            }).then(r => r.json());
            return {n, p, b, v};
        }"""
    )
    assert api_checks["n"]["generation_source"] == "fallback"
    assert api_checks["p"]["stage"] == "mid"
    assert api_checks["b"]["difficulty"]["tier"] == "hard"
    assert api_checks["v"]["passed"] is True

    # 18-19. Chatbot fallback when GROQ_API_KEY missing + chat reset
    page.click("nav button[aria-label='AI Assistant']")
    page.wait_for_selector("#page-chat.active")
    page.fill("#chat-input", "Hello FocusBot")
    page.click(".send-btn")
    page.wait_for_function(
        "() => document.getElementById('chat-messages').textContent.includes('unavailable')",
        timeout=5000,
    )
    page.click("#chat-reset-btn")
    page.wait_for_function(
        "() => document.getElementById('chat-messages').textContent.includes('Chat reset')",
        timeout=5000,
    )

    # 23. Keyboard focus visible check
    page.locator("#chat-input").focus()
    outline = page.evaluate(
        "() => getComputedStyle(document.activeElement).outlineStyle"
    )
    assert outline != "none"

    # 24. Accessible labels check on key controls
    for selector in (
        "nav",
        "#voice-btn",
        "#chat-input",
        ".send-btn",
        "#chat-reset-btn",
        "#new-task-input",
        "#habit-input",
        "#learning-input",
    ):
        assert page.locator(selector).get_attribute("aria-label"), f"Missing aria-label on {selector}"

    # Verify reload restores persisted user, XP=50, HP=90, Tasks done=1, and NO sample cards
    page.reload(wait_until="networkidle")
    page.wait_for_selector("#page-home.active", timeout=5000)
    assert page.text_content("#home-xp") == "50"
    assert page.text_content("#home-hp") == "90"
    assert page.text_content("#home-tasks-done") == "1"
    assert page.locator(".task-card[data-sample='true']").count() == 0
    assert page.locator("#static-tasks .task-card[data-task-id] .task-check.checked").count() == 1
    assert page.locator("#physical-tasks .task-card[data-task-id].skipped .task-skip-btn").is_disabled() is True

    # Verify explicit logout clears client token and returns to onboarding
    page.click("#logout-btn")
    page.wait_for_selector("#page-onboarding.active", timeout=5000)
    assert page.evaluate("() => localStorage.getItem('focusgrow_token')") is None

    assert page_errors == [], f"Uncaught page errors: {page_errors}"
    assert console_errors == [], f"Console errors: {console_errors}"
    assert failed_requests == [], f"Failed local requests: {failed_requests}"


@pytest.mark.parametrize("label,width,height", VIEWPORTS)
def test_responsive_layout_no_overflow(live_server: str, browser_context, label: str, width: int, height: int):
    """Verify no horizontal layout overflow across 320px, 375px, 768px, and 1280px."""
    page, console_errors, failed_requests, page_errors = browser_context
    page.set_viewport_size({"width": width, "height": height})
    _complete_onboarding(page, live_server, name=f"Resp {label}")

    for nav_label, page_sel in (
        ("Home", "#page-home.active"),
        ("Tasks", "#page-tasks.active"),
        ("Challenge", "#page-challenge.active"),
        ("Reflect", "#page-reflection.active"),
        ("AI Assistant", "#page-chat.active"),
    ):
        page.click(f"nav button[aria-label='{nav_label}']")
        page.wait_for_selector(page_sel, timeout=5000)
        overflow = page.evaluate(
            "() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth})"
        )
        assert overflow["sw"] <= overflow["iw"] + 1, (
            f"Horizontal overflow on {nav_label} at {label} ({width}x{height}): "
            f"scrollWidth={overflow['sw']} > innerWidth={overflow['iw']}"
        )

    assert page_errors == [], f"Uncaught page errors at {label}: {page_errors}"
    assert console_errors == [], f"Console errors at {label}: {console_errors}"
    assert failed_requests == [], f"Failed requests at {label}: {failed_requests}"
