"""Opt-in UI regression: RUN_BROWSER_TESTS=1 pytest tests/test_auth_browser.py."""
import importlib
import os
from pathlib import Path
import socket
import threading
import time

import pytest

from test_api import make_client
from test_jobs import job
from server.sync_jobs import store_board

pytestmark = pytest.mark.skipif(os.getenv("RUN_BROWSER_TESTS") != "1", reason="Opt-in browser verification")


@pytest.fixture
def browser_app(tmp_path, monkeypatch):
    playwright = pytest.importorskip("playwright.sync_api")
    import uvicorn

    _, db = make_client(tmp_path, monkeypatch)
    main = importlib.import_module("server.main")
    db.init_db()
    store_board("figma", {"jobs": [job(1), job(2, title="Data Engineering Intern")]}, "2026-12-02")
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    monkeypatch.setenv("APP_URL", f"http://127.0.0.1:{port}")
    server = uvicorn.Server(uvicorn.Config(main.app, log_level="error"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.started
        with playwright.sync_playwright() as p:
            chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
            executable = os.getenv("BROWSER_EXECUTABLE") or (chrome if Path(chrome).exists() else None)
            browser = p.chromium.launch(executable_path=executable)
            try:
                yield browser, f"http://127.0.0.1:{port}", db, playwright.expect
            finally:
                browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()


@pytest.mark.parametrize("width", [320, 390, 1440])
def test_browse_cancel_verify_and_resume_saved_job(browser_app, width):
    browser, url, db, expect = browser_app
    page = browser.new_page(viewport={"width": width, "height": 900})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    expect(page.locator("#communityGuest")).to_be_visible()
    expect(page.locator("#loginDialog")).not_to_be_visible()
    page.get_by_role("button", name="找搭子", exact=True).click()
    expect(page.locator("#communityGuest")).to_be_visible()
    expect(page.locator("#loginDialog")).not_to_be_visible()
    page.get_by_role("button", name="按我的经历推荐").click()
    expect(page.locator("#loginDialog")).to_be_visible()
    page.get_by_role("button", name="继续浏览", exact=True).click()
    page.get_by_role("button", name="我的", exact=True).click()
    page.get_by_role("button", name="我的机会", exact=True).click()
    expect(page.locator("#loginDialog")).not_to_be_visible()
    page.get_by_role("button", name="发现实习", exact=True).click()
    page.locator("#jobSearch").fill("Software")
    expect(page.locator(".job-card")).to_have_count(1)
    page.locator(".job-open").click()
    expect(page.locator("#jobDialog")).to_be_visible()
    page.locator("#detailSave").click()
    expect(page.locator("#loginDialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#jobDialog")).to_be_visible()
    expect(page.locator("#detailSave")).to_have_attribute("aria-pressed", "false")
    page.locator("#detailSave").click()
    page.locator("#email").fill("browser@example.com")
    page.locator("#acceptTerms").check()
    page.get_by_role("button", name="发送验证码", exact=True).click()
    expect(page.locator("#codeField")).to_be_visible()
    expect(page.locator("#email")).to_have_attribute("readonly", "")
    expect(page.locator("#resendCode")).to_be_disabled()
    assert page.request.get(url + "/api/me").status == 401
    page.locator("#otpCode").fill("000000")
    page.locator("#loginSubmit").click()
    expect(page.locator("#formError")).to_contain_text("验证码不正确")
    page.locator("#otpCode").fill("123456")
    page.locator("#loginSubmit").click()
    expect(page.locator("#loginDialog")).not_to_be_visible()
    expect(page.locator("#jobDialog")).to_be_visible()
    expect(page.locator("#detailSave")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#jobSearch")).to_have_value("Software")
    assert page.request.get(url + "/api/jobs/mine").json()["jobs"][0]["saved"]
    page.locator("#jobDetailClose").click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors
    page.close()


def test_mail_failure_email_change_resend_and_modal_layout(browser_app, monkeypatch):
    browser, url, db, expect = browser_app
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(url + "/?view=discover")
    expect(page.locator(".job-card")).to_have_count(2)
    page.locator("#jobLogin").click()
    page.locator("#email").fill("browser@example.com")
    page.locator("#acceptTerms").check()
    monkeypatch.setattr("server.main.send_mail", lambda *args, **kw: False)
    page.locator("#loginSubmit").click()
    expect(page.locator("#formError")).to_contain_text("发送失败")
    expect(page.locator("#codeField")).not_to_be_visible()
    assert page.request.get(url + "/api/me").status == 401
    monkeypatch.setattr("server.main.send_mail", lambda *args, **kw: True)
    page.locator("#loginSubmit").click()
    expect(page.locator("#codeField")).to_be_visible()
    page.locator("#changeLoginEmail").click()
    expect(page.locator("#codeField")).not_to_be_visible()
    page.locator("#email").fill("changed@example.com")
    page.locator("#loginSubmit").click()
    expect(page.locator("#loginHint")).to_contain_text("changed@example.com")
    with db.connect() as conn:
        conn.execute("UPDATE login_codes SET expires_at=? WHERE email=?", (time.time() - 1, "changed@example.com"))
    page.locator("#otpCode").fill("123456")
    page.locator("#loginSubmit").click()
    expect(page.locator("#formError")).to_contain_text("过期")
    # Advance the UI cooldown only; server expiry and resend are exercised above and in API tests.
    page.evaluate("codeCooldowns.clear(); updateLoginControls();")
    page.locator("#resendCode").click()
    expect(page.locator("#formError")).to_have_text("")
    expect(page.locator("#resendCode")).to_be_disabled()
    for width in (320, 390, 1440):
        page.set_viewport_size({"width": width, "height": 844})
        box = page.locator("#loginDialog").bounding_box()
        assert 0 <= box["x"] and box["x"] + box["width"] <= width
        assert box["height"] <= 812
        assert page.locator("#loginDialog").evaluate("el => el.scrollWidth <= el.clientWidth")
        output = os.getenv("BROWSER_SCREENSHOT_DIR")
        if output:
            Path(output).mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(Path(output) / f"email-login-{width}.png"))
    page.locator("#otpCode").fill("123456")
    page.locator("#loginSubmit").click()
    expect(page.locator("#loginDialog")).not_to_be_visible()
    assert page.request.get(url + "/api/me").json()["user"]["email"] == "changed@example.com"
    page.close()


def test_closing_during_requests_keeps_code_step_and_cancels_pending_save(browser_app, monkeypatch):
    browser, url, db, expect = browser_app
    page = browser.new_page(viewport={"width": 390, "height": 844})
    main = importlib.import_module("server.main")
    sending, allow_send, verifying, allow_verify = (threading.Event() for _ in range(4))
    set_session = main._set_session

    def delayed_mail(*args, **kwargs):
        sending.set()
        return allow_send.wait(timeout=10)

    def delayed_session(*args, **kwargs):
        verifying.set()
        assert allow_verify.wait(timeout=10)
        return set_session(*args, **kwargs)

    monkeypatch.setattr(main, "send_mail", delayed_mail)
    monkeypatch.setattr(main, "_set_session", delayed_session)
    try:
        page.goto(url + "/?view=discover")
        expect(page.locator(".job-card")).to_have_count(2)
        page.locator(".job-open").first.click()
        page.locator("#detailSave").click()
        page.locator("#email").fill("delayed@example.com")
        page.locator("#acceptTerms").check()
        page.locator("#loginSubmit").click()
        assert sending.wait(timeout=3)
        page.locator("#closeLogin").click()
        expect(page.locator("#jobDialog")).to_be_visible()
        allow_send.set()
        # The received code remains usable after dismissing and reopening the dialog.
        page.locator("#detailSave").click()
        expect(page.locator("#codeField")).to_be_visible()
        page.locator("#otpCode").fill("123456")
        page.locator("#loginSubmit").click()
        assert verifying.wait(timeout=3)
        page.locator("#closeLogin").click()
        allow_verify.set()
        expect(page.locator("#jobLogin")).not_to_be_visible()
        expect(page.locator("#jobDialog")).to_be_visible()
        expect(page.locator("#detailSave")).to_have_attribute("aria-pressed", "false")
        assert page.request.get(url + "/api/me").status == 200
        assert page.request.get(url + "/api/jobs/mine").json()["jobs"] == []
    finally:
        allow_send.set()
        allow_verify.set()
        page.close()


def verify_dialog(page, email):
    page.locator("#email").fill(email)
    page.locator("#acceptTerms").check()
    page.locator("#loginSubmit").click()
    page.locator("#otpCode").fill("123456")
    page.locator("#loginSubmit").click()


def test_two_people_from_job_to_answer_and_private_next_step(browser_app):
    browser, url, _, expect = browser_app
    host = browser.new_page(viewport={"width": 390, "height": 844})
    seeker = browser.new_page(viewport={"width": 320, "height": 760})
    page_errors = []
    for page in (host, seeker):
        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
    host.goto(url)
    host.locator("#offerTopic").click()
    verify_dialog(host, "host@example.com")
    host.locator("#offerText").fill("做过 Software Engineer Intern，可以聊软件工程实习每天的代码评审。")
    host.get_by_role("button", name="公开话题并接收提问").click()
    expect(host.locator("#infoSheet")).not_to_be_visible()

    seeker.goto(url + "/?job=figma%3A1")
    expect(seeker.locator("#jobDialog")).to_be_visible()
    seeker.locator(".ask-about-job").click()
    expect(seeker.locator("#questionJob")).to_contain_text("Software")
    seeker.locator("[data-person]").first.click()
    expect(seeker.locator("#inviteQuestion")).to_have_value(seeker.locator("#talkQuestion").input_value())
    seeker.locator("#inviteQuestion").fill("你们实习时的代码评审是怎么做的？")
    seeker.get_by_role("button", name="发送请教邀请").click()
    expect(seeker.locator("#loginHint")).to_contain_text("发出这个问题")
    verify_dialog(seeker, "asker@example.com")
    expect(seeker.locator("#talkInbox")).to_contain_text("邮件提醒未发出")
    expect(seeker.locator("#talkInbox")).to_contain_text("代码评审是怎么做的")
    expect(seeker.locator("#talkInbox")).to_contain_text("Software")
    host.locator(".workspace-nav [data-destination=talks]").click()
    host.get_by_role("button", name="文字回复", exact=True).click()
    host.locator("#writtenAnswer").fill("我每周和导师一起评审两个改动。")
    host.get_by_role("button", name="发送回复").click()
    expect(host.locator("#talkInbox")).to_contain_text("已文字回复")
    expect(seeker).to_have_url(url + "/?view=talks")
    seeker.reload()
    expect(seeker.locator("#talkInbox")).to_contain_text("两个改动")
    expect(seeker.locator("#talkInbox")).not_to_contain_text("host@example.com")
    seeker.get_by_role("button", name="记下聊后的下一步").click()
    seeker.locator("#nextStep").fill("为自己的项目补一次代码评审")
    seeker.locator("#talkDone").check()
    seeker.get_by_role("button", name="保存记录").click()
    expect(seeker.locator("#talkInbox")).to_contain_text("我已聊过")
    host.reload()
    host.locator(".workspace-nav [data-destination=talks]").click()
    expect(host.locator("#talkInbox")).to_contain_text("两个改动")
    expect(host.locator("#talkInbox")).not_to_contain_text("补一次代码评审")
    assert seeker.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not page_errors


def test_confirm_intent_explore_direct_invite_and_share_question(browser_app):
    browser, url, _, expect = browser_app
    host = browser.new_page()
    seeker = browser.new_page(viewport={"width":390,"height":844})
    host.goto(url)
    host.locator("#joinCommunity").click()
    verify_dialog(host, "pool-host@example.com")
    host.locator("#profileIntro").fill("做过增长产品的需求排期，想学 SQL 漏斗分析。")
    host.locator("#profileSubmit").click()
    expect(host.locator("#offerReview")).to_have_value("做过增长产品的需求排期")
    expect(host.locator("#askReview")).to_have_value("想学 SQL 漏斗分析")
    host.locator("#allowPoolAsk").check()
    host.locator("#profileContentConsent").check()
    host.locator("#profileSubmit").click()
    expect(host.locator("#resultsView")).to_be_visible()

    seeker.goto(url)
    seeker.locator("#talkQuestion").fill("增长产品怎么排需求")
    seeker.locator("#findPeopleForm button").click()
    expect(seeker.locator("#topicResults")).not_to_contain_text("做过增长产品的需求排期")
    seeker.locator("#findMembers").click()
    verify_dialog(seeker,"pool-asker@example.com")
    expect(seeker.locator("#topicResults")).to_contain_text("做过增长产品的需求排期")
    seeker.locator("#joinCommunity").click()
    seeker.locator("#profileIntro").fill("我做过 SQL 留存分析，想知道增长产品每天怎么排需求。")
    seeker.locator("#profileSubmit").click()
    expect(seeker.locator("#offerReview")).to_have_value("我做过 SQL 留存分析")
    seeker.locator("#profileContentConsent").check()
    seeker.locator("#profileSubmit").click()
    seeker.locator("#exploreTab").click()
    seeker.locator(".member-row").first.click()
    seeker.locator(".candidate-contact").click()
    expect(seeker.locator("#inviteQuestion")).to_have_value("想知道增长产品每天怎么排需求")
    seeker.locator("#closeSheet").click()
    seeker.locator("#matchesTab").click()
    seeker.locator("#shareQuestionFromMatches").click()
    share_url = seeker.locator("#shareUrl").input_value()
    host.goto(share_url)
    expect(host.locator("#sharedQuestion")).to_contain_text("增长产品每天怎么排需求")
    host.locator("#answerFriend").click()
    host.locator("#writtenAnswer").fill("先和研发确认需求成本，再按预期收益排序。")
    host.get_by_role("button",name="发送回复").click()
    seeker.goto(url + "/?view=talks")
    expect(seeker.locator("#talkInbox")).to_contain_text("预期收益排序")
