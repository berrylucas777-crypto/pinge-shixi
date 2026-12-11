"""Opt-in UI regression: RUN_BROWSER_TESTS=1 pytest tests/test_auth_browser.py."""
import importlib
import os
from pathlib import Path
import socket
import threading
import time

import pytest

from test_api import make_client
from test_jobs import job, put

pytestmark = pytest.mark.skipif(os.getenv("RUN_BROWSER_TESTS") != "1", reason="Opt-in browser verification")


@pytest.fixture
def browser_app(tmp_path, monkeypatch):
    playwright = pytest.importorskip("playwright.sync_api")
    import uvicorn

    _, db = make_client(tmp_path, monkeypatch)
    main = importlib.import_module("server.main")
    db.init_db()
    put([job(1), job(2, title="Data Engineering Intern")])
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
    page.goto(url + "/?view=community")
    expect(page.locator("#communityGuest")).to_be_visible()
    expect(page.locator("#loginDialog")).not_to_be_visible()
    page.get_by_role("button", name="找搭子", exact=True).click()
    expect(page.locator("#communityGuest")).to_be_visible()
    expect(page.locator("#loginDialog")).not_to_be_visible()
    expect(page.locator("#jobLogin")).not_to_be_visible()
    brand = page.locator("#aboutButton").bounding_box()
    assert brand["width"] > 1.8 * brand["height"]
    expect(page.locator(".guide-card summary").first).not_to_be_visible()
    page.locator("#guidesSection > summary").click()
    page.locator(".guide-card summary").first.click()
    expect(page.locator(".guide-card blockquote").first).to_be_visible()
    page.locator("#aboutButton").click()
    expect(page.locator("#sheetTitle")).to_have_text("拼个实习怎么玩")
    page.keyboard.press("Escape")
    expect(page.locator(".guide-card blockquote").first).to_be_visible()
    expect(page.locator("#aboutButton")).to_be_focused()
    page.locator("#notesSection > summary").click()
    expect(page.locator("#publicNotes")).to_contain_text("暂时没有已公开")
    page.get_by_role("button", name="匹配搭子", exact=True).click()
    expect(page.locator("#profileView")).to_be_visible()
    expect(page.locator("#loginDialog")).not_to_be_visible()
    page.locator(".workspace-nav [data-destination=talks]").click()
    expect(page.locator("#talksTitle")).to_have_text("我的搭子")
    expect(page.locator("#trackerLink")).not_to_be_visible()
    page.locator(".workspace-nav [data-destination=discover]").click()
    page.locator("#trackerLink").click()
    expect(page.locator("#jobsTitle")).to_have_text("收藏与进展")
    expect(page.locator("#loginDialog")).not_to_be_visible()
    page.locator(".workspace-nav [data-destination=discover]").click()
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
    page.locator(".job-save").first.click()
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
        expect(page.locator("#avatarButton")).to_be_visible()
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
    host.goto(url + "/?view=community")
    host.locator("#offerTopic").click()
    expect(host.locator("#loginDialog")).not_to_be_visible()
    topic = "做过 Software Engineer Intern，可以聊软件工程实习每天的代码评审。"
    host.locator("#offerText").fill(topic)
    host.get_by_role("button", name="公开话题并接收提问").click()
    host.get_by_role("button", name="继续浏览", exact=True).click()
    expect(host.locator("#offerText")).to_have_value(topic)
    host.get_by_role("button", name="公开话题并接收提问").click()
    verify_dialog(host, "host@example.com")
    expect(host.locator("#infoSheet")).not_to_be_visible()

    seeker.goto(url + "/?job=bytedance%3A1")
    expect(seeker.locator("#jobDialog")).to_be_visible()
    seeker.locator(".ask-about-job").click()
    expect(seeker.locator("#jobPeople")).to_contain_text(topic)
    seeker.locator("[data-job-person]").first.click()
    assert "Software" in seeker.locator("#inviteQuestion").input_value()
    seeker.locator("#inviteQuestion").fill("你们实习时的代码评审是怎么做的？")
    seeker.get_by_role("button", name="发送请教邀请").click()
    expect(seeker.locator("#loginHint")).to_contain_text("发出这个问题")
    verify_dialog(seeker, "asker@example.com")
    seeker.locator("[data-thread]").first.click()
    expect(seeker.locator("#chatDialog")).to_contain_text("邮件提醒未发出")
    seeker.locator("#chatClose").click()
    expect(seeker.locator("#talkInbox")).to_contain_text("代码评审是怎么做的")
    expect(seeker.locator("#talkInbox")).to_contain_text("Software")
    host.locator(".workspace-nav [data-destination=talks]").click()
    host.locator("[data-thread]").first.click()
    host.get_by_role("button", name="仅回复一次", exact=True).click()
    host.locator("#writtenAnswer").fill("我每周和导师一起评审两个改动。")
    host.get_by_role("button", name="发送回复").click()
    expect(host.locator("#talkInbox")).to_contain_text("已文字回复")
    expect(seeker).to_have_url(url + "/?view=talks")
    seeker.reload()
    expect(seeker.locator("#talkInbox")).to_contain_text("两个改动")
    expect(seeker.locator("#talkInbox")).not_to_contain_text("host@example.com")
    seeker.locator("[data-thread]").first.click()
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
    host.goto(url + "/?view=community")
    host.locator("#joinCommunity").click()
    expect(host.locator("#loginDialog")).not_to_be_visible()
    host.locator("#profileNotes summary").click()
    host.locator("#profileIntro").fill("做过增长产品的需求排期，想学 SQL 漏斗分析。")
    host.locator("#parseProfileIntro").click()
    expect(host.locator("#offerReview")).to_have_value("做过增长产品的需求排期")
    expect(host.locator("#askReview")).to_have_value("想学 SQL 漏斗分析")
    host.get_by_role("button", name="下一步", exact=True).click()
    host.locator("#allowPoolAsk").check()
    host.locator("#profileSubmit").click()
    expect(host.locator("#guestMatchTitle")).to_contain_text("暂时没有")
    expect(host.locator("#loginDialog")).not_to_be_visible()
    host.locator("#guestEdit").click()
    expect(host.locator("#allowPoolAsk")).to_be_checked()
    expect(host.locator("#offerReview")).to_have_value("做过增长产品的需求排期")
    host.locator("#profileSubmit").click()
    host.locator("#guestJoin").click()
    verify_dialog(host, "pool-host@example.com")
    expect(host.locator("#resultsView")).to_be_visible()

    seeker.goto(url + "/?view=community")
    seeker.locator("#talkQuestion").fill("增长产品怎么排需求")
    seeker.locator("#findPeopleForm button").click()
    expect(seeker.locator("#topicResults")).not_to_contain_text("做过增长产品的需求排期")
    seeker.locator("#findMembers").click()
    verify_dialog(seeker,"pool-asker@example.com")
    expect(seeker.locator("#topicResults")).to_contain_text("做过增长产品的需求排期")
    seeker.locator("#joinCommunity").click()
    expect(seeker.locator("#askReview")).to_have_value("增长产品怎么排需求")
    seeker.locator("#profileNotes summary").click()
    seeker.locator("#offerReview").fill("我做过 SQL 留存分析")
    seeker.get_by_role("button", name="下一步", exact=True).click()
    seeker.locator("#askReview").fill("想知道增长产品每天怎么排需求")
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
    friend = browser.new_page()
    friend.goto(share_url)
    expect(friend.locator("#sharedQuestion")).to_contain_text("增长产品每天怎么排需求")
    friend.locator("#answerFriend").click()
    answer = "先和研发确认需求成本，再按预期收益排序。"
    friend.locator("#writtenAnswer").fill(answer)
    friend.get_by_role("button",name="发送回复").click()
    friend.locator("#closeLogin").click()
    expect(friend.locator("#writtenAnswer")).to_have_value(answer)
    friend.get_by_role("button",name="发送回复").click()
    verify_dialog(friend, "friend@example.com")
    expect(friend.locator("#talkInbox")).to_contain_text(answer)
    seeker.goto(url + "/?view=talks")
    expect(seeker.locator("#talkInbox")).to_contain_text("预期收益排序")


def test_public_reading_loads_independently_of_session(browser_app):
    browser, url, _, expect = browser_app
    page = browser.new_page(viewport={"width": 320, "height": 760})
    held = []
    page.route("**/api/me", lambda route: held.append(route))
    page.route("**/api/config", lambda route: held.append(route))
    page.goto(url + "/?view=community")
    expect(page.locator(".spotlight-job")).to_have_count(0)
    page.locator("#jobSpotlight > summary").click()
    expect(page.locator(".spotlight-job")).to_have_count(2)
    expect(page.locator(".guide-card summary").first).not_to_be_visible()
    page.locator("#guidesSection > summary").click()
    page.locator(".guide-card summary").first.click()
    expect(page.locator(".guide-card blockquote").first).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator(".workspace-nav [data-destination=discover]").click()
    expect(page.locator(".job-card")).to_have_count(2)
    assert len(held) == 2
    for route in held:
        route.fulfill(status=401, json={"detail":"尚未登录"})
    expect(page.locator("#jobsView")).to_be_visible()
    expect(page.locator("#loginDialog")).not_to_be_visible()


def test_guest_writes_experience_then_reads_and_reports_published_note(browser_app):
    browser, url, db, expect = browser_app
    writer = browser.new_page(viewport={"width": 390, "height": 844})
    reader = browser.new_page()
    writer.goto(url + "/?job=bytedance%3A1")
    writer.locator(".experience-editor summary").click()
    expect(writer.locator("#loginDialog")).not_to_be_visible()
    story = "每周和导师一起梳理需求反馈，把三个访谈的问题整理成评审文档，然后向研发解释优先级。"
    form = writer.locator("#experienceForm")
    form.locator("[name=body]").fill(story)
    form.locator("[name=confirmed]").check()
    form.get_by_role("button", name="提交审核").click()
    writer.get_by_role("button", name="继续浏览").click()
    expect(form.locator("[name=body]")).to_have_value(story)
    expect(form.locator("[name=confirmed]")).to_be_checked()
    assert reader.request.get(url + "/api/talk/reading").json()["notes"] == []
    form.get_by_role("button", name="提交审核").click()
    verify_dialog(writer, "writer@example.com")
    expect(writer.locator(".experience-entry")).to_contain_text("待审核")
    assert reader.request.get(url + "/api/talk/reading").json()["notes"] == []
    with db.connect() as conn:
        assert conn.execute("SELECT count(*) FROM job_experiences").fetchone()[0] == 1
        conn.execute("UPDATE job_experiences SET status='published'")
    reader.goto(url + "/?view=community")
    reader.locator("#notesSection > summary").click()
    reader.locator(".public-note summary").click()
    expect(reader.locator(".note-body p")).to_have_text(story)
    expect(reader.locator("#loginDialog")).not_to_be_visible()
    reader.get_by_role("button", name="举报这条经历").click()
    reader.locator("#noteReason").select_option("疑似虚假经历")
    reader.get_by_role("button", name="提交举报").click()
    reader.locator("#closeLogin").click()
    expect(reader.locator("#noteReason")).to_have_value("疑似虚假经历")
    reader.get_by_role("button", name="提交举报").click()
    verify_dialog(reader, "reader@example.com")
    expect(reader.locator("#toast")).to_contain_text("举报已提交")
    with db.connect() as conn:
        assert conn.execute("SELECT reason FROM job_experience_reports").fetchone()[0] == "疑似虚假经历"


def test_public_catalog_paging_filter_and_shared_job_outside_first_page(browser_app):
    browser, url, _, expect = browser_app
    put([job(i, title='测试职位 ' + str(i)) for i in range(1, 58)])
    put([job(900, title='独有的社招工程师',recruit='正式')], 'experienced')
    page=browser.new_page(viewport={'width':390,'height':844})
    page.goto(url+'/?view=discover')
    expect(page.locator('.job-card')).to_have_count(24)
    expect(page.locator('#jobResultCount')).to_contain_text('58')
    page.locator('#jobNext').click()
    expect(page.locator('#jobRange')).to_have_text('25–48')
    page.locator('#jobKind').select_option('experienced')
    expect(page.locator('.job-card')).to_have_count(1)
    page.locator('.job-open').click()
    expect(page.locator('.detail-facts')).to_contain_text('社招')
    expect(page.locator('#loginDialog')).not_to_be_visible()
    page.locator('#jobDetailClose').click()
    page.locator('#jobKind').select_option('')
    page.locator('#jobSearch').fill('独有的')
    expect(page.locator('#jobResultCount')).to_have_text('共 1 个公开岗位')
    page.goto(url+'/?job=bytedance%3A900')
    expect(page.locator('#jobDialog')).to_be_visible()
    expect(page.locator('#jobDetailTitle')).to_have_text('独有的社招工程师')
    expect(page.locator('#jobDialog a.apply-link')).to_have_attribute('href','https://jobs.bytedance.com/experienced/position/900/detail')
    page.locator('#jobDetailClose').click()
    expect(page.locator('.job-card')).to_have_count(24)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.close()


def test_match_first_and_two_way_chat(browser_app):
    browser,url,_,expect = browser_app
    host=browser.new_page(viewport={"width":390,"height":844})
    seeker=browser.new_page(viewport={"width":320,"height":760})
    errors=[]
    for page,intro,email in [(host,"我做过 SQL 漏斗分析，想学用户访谈。","pair-host@example.com"),
                              (seeker,"我做过用户访谈，想学 SQL 漏斗分析。","pair-seeker@example.com")]:
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url + "/?view=community")
        expect(page.locator("#loginDialog")).not_to_be_visible()
        cta=page.get_by_role("button",name="匹配搭子",exact=True)
        assert cta.bounding_box()["y"] < page.locator("#findPeopleForm").bounding_box()["y"]
        cta.click()
        page.locator("#profileNotes summary").click()
        page.locator("#profileIntro").fill(intro)
        page.locator("#parseProfileIntro").click()
        page.get_by_role("button", name="下一步", exact=True).click()
        page.locator("#profileSubmit").click()
        expect(page.locator("#loginDialog")).not_to_be_visible()
        page.locator("#guestJoin" if page == host else "#guestReveal").click()
        verify_dialog(page,email)
        expect(page.locator("#resultsView")).to_be_visible()
    card=seeker.locator(".exchange-match").first
    expect(card).to_contain_text("SQL")
    expect(card.locator(".match-evidence")).not_to_be_empty()
    expect(seeker.locator("#chatDialog")).not_to_be_visible()
    # Existing matches also appear in My Partners before any invitation is sent.
    seeker.locator(".workspace-nav [data-destination=talks]").click()
    expect(seeker.locator(".suggested-partners")).to_contain_text("SQL")
    seeker.locator("[data-suggest]").first.click()
    expect(seeker.locator("#inviteQuestion")).to_have_value("想学 SQL 漏斗分析")
    seeker.get_by_role("button",name="发送请教邀请").click()
    expect(seeker.locator("[data-thread]")).to_have_count(1)
    host.locator(".workspace-nav [data-destination=talks]").click()
    expect(host.locator("#incomingCount")).to_have_text("1")
    host.locator("[data-thread]").click()
    host.get_by_role("button",name="同意站内聊").click()
    host.locator("#chatText").fill("我用漏斗比较过两个版本。")
    host.get_by_role("button",name="发送",exact=True).click()
    expect(host.locator("#chatLog")).to_contain_text("我用漏斗比较过两个版本。")
    seeker.reload()
    expect(seeker.locator(".unread")).to_be_visible()
    seeker.locator("[data-thread]").click()
    expect(seeker.locator("#chatLog")).to_contain_text("我用漏斗比较过两个版本。")
    expect(seeker.locator("#olderMessages")).not_to_be_visible()
    seeker.locator("#chatText").fill("你会先看哪一个环节？")
    seeker.locator("#chatText").press("Enter")
    expect(host.locator("#chatLog")).to_contain_text("你会先看哪一个环节？",timeout=12000)
    assert "pair-seeker@example.com" not in host.locator("#chatDialog").inner_text()
    for page in (host,seeker):
        page.locator("#chatClose").click()
        page.reload()
        expect(page.locator("[data-thread]")).to_contain_text("你会先看哪一个环节")
        page.locator("[data-thread]").click()
        expect(page.locator("#chatLog")).to_contain_text("我用漏斗比较过两个版本。")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not errors


def test_job_peer_preparation_retains_job_and_only_shows_volunteers(browser_app):
    browser,url,_,expect=browser_app
    host=browser.new_page(viewport={"width":390,"height":844})
    seeker=browser.new_page(viewport={"width":375,"height":812})
    deep=url+"/?job=bytedance%3A1"
    for page in (host,seeker):
        page.goto(deep)
        page.locator("[data-purpose=prepare]").click()
        expect(page.locator("#jobPeople")).to_contain_text("还没有人报名")
        expect(page.locator("#loginDialog")).not_to_be_visible()
    host.locator("[data-signal]").click()
    verify_dialog(host,"prep-host@example.com")
    expect(host.locator("[data-signal]")).to_contain_text("撤回")
    seeker.locator("[data-purpose=prepare]").click()
    expect(seeker.locator("#jobPeople")).to_contain_text("也想准备这个岗位")
    seeker.locator("[data-job-person]").click()
    assert "Software" in seeker.locator("#inviteQuestion").input_value()
    seeker.get_by_role("button",name="返回岗位里的搭子").click()
    expect(seeker.locator("#jobPeople")).to_be_visible()
    seeker.locator("[data-job-person]").click()
    seeker.get_by_role("button",name="发送一起准备邀请").click()
    verify_dialog(seeker,"prep-seeker@example.com")
    expect(seeker.locator("[data-thread]")).to_contain_text("一起准备")
    host.locator("#jobDetailClose").click()
    host.locator(".workspace-nav [data-destination=talks]").click()
    host.locator("summary",has_text="我开放的岗位匹配意向").click()
    host.locator(".signal-link").click()
    expect(host.locator("#jobDialog")).to_be_visible()
    expect(host.locator("[data-purpose=prepare]")).to_have_attribute("aria-pressed","true")
    expect(host.locator("[data-signal]")).to_contain_text("撤回")
    host.locator("[data-signal]").click()
    expect(host.locator("[data-signal]")).to_contain_text("我也想一起准备")
    host.locator("#jobDetailClose").click()
    host.locator(".workspace-nav [data-destination=talks]").click()
    host.locator("[data-thread]").click()
    expect(host.locator("#chatContext")).to_contain_text("Software")
    expect(host.locator("#chatContext")).to_contain_text("一起准备")
    host.get_by_role("button",name="同意站内聊").click()
    expect(host.locator("#chatComposer")).to_be_visible()


def test_matching_click_survives_slow_returning_session(browser_app):
    browser,url,_,expect=browser_app
    helper=browser.new_page()
    returning=browser.new_page(viewport={"width":390,"height":844})
    for page,addr,profile in [(helper,"mentor-late@example.com",{"experience":"做过 SQL 分析"}),
                              (returning,"ask-late@example.com",{"looking_for":"想问 SQL 分析"})]:
        page.goto(url+"/?view=talks")
        page.locator("#jobLogin").click()
        verify_dialog(page,addr)
        expect(page.locator("#loginDialog")).not_to_be_visible()
        assert page.request.post(url+"/api/me/onboard",data={**profile,"content_confirmed":True}).ok
    pending=[]
    returning.route("**/api/me",lambda route: pending.append(route))
    returning.goto(url + "/?view=community")
    returning.locator("#joinCommunity").click()
    expect(returning.locator("#profileView")).to_be_visible()
    assert pending
    pending[0].continue_()
    expect(returning.locator(".exchange-match")).to_have_count(1)
    expect(returning.locator(".exchange-match")).to_contain_text("SQL")
    expect(returning.locator("#loginDialog")).not_to_be_visible()


def test_picker_needs_no_typing_and_preserves_direction_after_login(browser_app):
    browser, url, _, expect = browser_app
    host = browser.new_page()
    host.goto(url + "/?view=talks")
    host.locator("#jobLogin").click()
    verify_dialog(host, "tag-ui-host@example.com")
    expect(host.locator("#loginDialog")).not_to_be_visible()
    assert host.request.post(url + "/api/me/onboard", data={
        "tags": ["产品", "B 端", "AI Agent"], "content_confirmed": True}).ok

    page = browser.new_page(viewport={"width": 320, "height": 760})
    page_errors, file_pickers, writes = [], [], []
    page.on("pageerror", lambda err: page_errors.append(str(err)))
    page.on("filechooser", lambda chooser: file_pickers.append(chooser))
    page.on("request", lambda req: writes.append(req.url) if req.method in {"POST","PUT","PATCH"} else None)
    page.goto(url + "/?view=matches")
    picker = page.locator("#onboardProjectTags")
    form = page.locator("#profileForm")
    scroller = form.locator(".survey-scroll")
    title = page.locator("#profileTitle")
    next_page = form.get_by_role("button", name="下一步", exact=True)
    prev_page = form.get_by_role("button", name="上一步", exact=True)

    def chip(group, label):
        return picker.get_by_role("group", name=group, exact=True).get_by_role("button", name=label, exact=True)

    expect(title).to_have_text("我做过的项目")
    expect(page.locator("#profileIntro")).not_to_be_visible()
    page.locator("#resumeKeywords").click()
    expect(page.locator("#resumeImport")).to_be_visible()
    page.locator("#closeSheet").click()
    groups = picker.get_by_role("group")
    assert groups.get_by_role("heading").all_text_contents() == ["岗位方向", "业务对象", "工作重点", "技能工具", "业务场景", "项目阶段"]
    assert picker.locator("[data-tag]").count() == 70
    bounds = [group.bounding_box() for group in groups.all()]
    assert all(abs(a["x"] - b["x"]) < 1 and a["y"] + a["height"] <= b["y"] + 1 for a, b in zip(bounds, bounds[1:]))
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight && document.querySelector('.site-shell').scrollHeight <= innerHeight")
    expect(picker.get_by_role("button", name="都可以")).to_have_count(0)
    next_page.click()  # A new member can skip their own experience.
    expect(title).to_have_text("我想找的人")
    expect(page.locator("#loginDialog")).not_to_be_visible()
    page.set_viewport_size({"width": 568, "height": 320})
    assert scroller.evaluate("el => el.clientHeight") >= 100
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.set_viewport_size({"width": 320, "height": 760})
    prev_page.click()
    chip("岗位方向", "运营").click()
    chip("项目阶段", "迭代优化").click()
    offset = scroller.evaluate("el => el.scrollTop")
    assert offset > 0
    next_page.click()
    assert scroller.evaluate("el => el.scrollTop") == 0
    expect(chip("岗位方向", "运营")).to_have_attribute("aria-pressed", "false")
    chip("岗位方向", "产品").click()
    chip("技能工具", "AI Agent").click()
    chip("业务对象", "C 端").click()
    picker.get_by_role("button", name="不限业务对象").click()
    chip("业务对象", "B 端").click()
    prev_page.click()
    assert abs(scroller.evaluate("el => el.scrollTop") - offset) < 2
    expect(chip("项目阶段", "迭代优化")).to_have_attribute("aria-pressed", "true")
    next_page.click()
    expect(chip("业务对象", "B 端")).to_have_attribute("aria-pressed", "true")
    expect(chip("技能工具", "AI Agent")).to_have_attribute("aria-pressed", "true")
    assert not file_pickers and not writes
    page.locator("#profileSubmit").click()
    expect(page.locator("#guestMatchTitle")).to_contain_text("1 位")
    expect(page.locator("#loginDialog")).not_to_be_visible()
    expect(page.locator(".exchange-match")).to_have_count(0)
    assert page.request.get(url+"/api/me").status == 401
    page.locator("#guestReveal").click()
    expect(page.locator("#loginDialog")).to_be_visible()
    page.locator("#closeLogin").click()
    expect(page.locator("#guestReveal")).to_be_focused()
    page.reload()
    expect(page.locator("#guestMatchTitle")).to_contain_text("1 位")
    page.locator("#guestEdit").click()
    expect(title).to_have_text("我想找的人")
    expect(chip("业务对象", "B 端")).to_have_attribute("aria-pressed", "true")
    expect(chip("岗位方向", "产品")).to_have_attribute("aria-pressed", "true")
    page.locator("#profileSubmit").click()
    page.locator("#guestReveal").click()
    expect(page.locator("#loginTermsText")).to_contain_text("保存脱敏问卷")
    verify_dialog(page, "tag-ui-seeker@example.com")
    card = page.locator(".exchange-match")
    expect(card).to_have_count(1)
    expect(card.locator(".match-evidence")).to_contain_text("AI Agent")
    expect(card.locator(".match-evidence")).to_contain_text("B 端")
    card.locator(".contact-button").click()
    assert "AI Agent" in page.locator("#inviteQuestion").input_value()
    page.locator("#closeSheet").click()
    page.locator("#editMatchTags").click()
    archive = page.locator("#archiveProjectTags")
    requests_before = list(writes)
    page.locator("#archiveView").get_by_role("button", name="从简历提取经历").click()
    expect(page.locator("#resumeImport")).to_be_visible()
    page.locator("#closeSheet").click()
    assert not file_pickers and writes == requests_before
    page.locator("#archiveForm").get_by_role("button", name="下一步").click()
    any_tag = archive.get_by_role("button", name="都可以", exact=True)
    any_tag.click()
    expect(any_tag).to_have_attribute("aria-pressed","true")
    page.get_by_role("button",name="保存档案").click()
    expect(page.locator(".match-evidence")).to_contain_text("都可以")
    page.reload()
    page.locator("#editMatchTags").click()
    expect(archive.get_by_role("button", name="运营", exact=True)).to_have_attribute("aria-pressed", "true")
    page.locator("#archiveForm").get_by_role("button", name="下一步").click()
    expect(any_tag).to_have_attribute("aria-pressed", "true")
    assert page.request.get(url + "/api/me").json()["user"]["learn_tags"] == []
    assert not page_errors


def test_survey_retries_catalog_on_second_page_without_losing_draft(browser_app):
    browser, url, _, expect = browser_app
    page = browser.new_page(viewport={"width": 390, "height": 844})
    catalog = "**/api/talk/project-tags"
    fail = lambda route: route.fulfill(status=503, json={"detail": "暂时无法读取"})
    page.route(catalog, fail)
    page.route("**/api/talk/preview-intro", fail)
    page.goto(url + "/?view=matches")
    form = page.locator("#profileForm")
    retry = form.get_by_role("button", name="重新读取")
    expect(retry).to_be_visible()
    form.locator("#profileNotes summary").click()
    form.locator("#profileIntro").fill("做过一次留存分析")
    form.get_by_role("button", name="下一步", exact=True).click()
    expect(form.locator("h1")).to_have_text("我想找的人")
    expect(retry).to_be_visible()
    unrestricted = form.get_by_role("button", name="都可以", exact=True)
    unrestricted.click()
    page.unroute(catalog, fail)
    retry.click()
    expect(form.locator(".survey-group")).to_have_count(6)
    expect(unrestricted).to_have_attribute("aria-pressed", "true")
    form.get_by_role("button", name="上一步", exact=True).click()
    expect(form.locator("#offerReview")).to_have_value("做过一次留存分析")
    expect(page.locator("#loginDialog")).not_to_be_visible()


@pytest.mark.parametrize("width", [390, 650, 1160])
def test_survey_shares_workspace_action_and_selection_styles(browser_app, width):
    browser, url, _, expect = browser_app
    page = browser.new_page(viewport={"width": width, "height": 820}, reduced_motion="reduce")
    page.goto(url + "/?view=community")

    def appearance(element, properties):
        return element.evaluate("(el, names) => names.map(name => getComputedStyle(el)[name])", properties)

    button_properties = ["backgroundColor", "color", "borderRadius", "fontSize", "fontWeight", "gap"]
    tag_properties = ["backgroundColor", "color", "borderColor"]
    entry = page.get_by_role("button", name="匹配搭子", exact=True)
    button_style = appearance(entry, button_properties)

    nav = page.get_by_role("navigation", name="主要导航")
    nav.get_by_role("button", name="发现实习").click()
    selected_filter = page.locator(".job-categories [aria-pressed=true]")
    expect(selected_filter).to_be_visible()
    selection_style = appearance(selected_filter, tag_properties)
    nav.get_by_role("button", name="找搭子").click()
    entry.click()
    form = page.locator("#profileForm")
    action = form.locator("[type=submit]")
    for step in (1, 2):
        expect(form.get_by_role("progressbar", name="填写进度")).to_have_attribute("aria-valuenow", str(step))
        tag = form.get_by_role("button", name="产品", exact=True)
        tag.click()
        expect(tag).to_have_attribute("aria-pressed", "true")
        assert appearance(tag, tag_properties) == selection_style
        assert appearance(action, button_properties) == button_style
        if step == 1:
            action.click()
    page.close()


@pytest.mark.parametrize("width", [320, 1160])
def test_plaza_browses_two_columns_opens_person_and_delays_login_until_send(browser_app, width):
    browser, url, db, expect = browser_app
    with db.connect() as conn:
        for idx, topic in enumerate(("做过 SQL 留存分析", "负责三轮用户访谈和原型验证", "一起复盘大模型评测", "做过研发工具")):
            uid = conn.execute("INSERT INTO users(email,referral_code) VALUES(?,?)",
                               (f"f{idx}@example.com", f"f{idx}")).lastrowid
            conn.execute("INSERT INTO talk_topics(user_id,topic) VALUES(?,?)", (uid,topic))
    page = browser.new_page(viewport={"width": width,"height":800})
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.goto(url + "/?view=community")
    cards = page.locator(".plaza-card[data-person]")
    expect(cards).to_have_count(4)
    expect(page.locator("#profileView")).not_to_be_visible()
    expect(page.locator("#guidesSection")).not_to_have_attribute("open","")
    expect(page.locator("#jobSpotlight")).not_to_have_attribute("open","")
    layout_cards = page.locator(".plaza-card")
    boxes = [layout_cards.nth(i).bounding_box() for i in range(4)]
    assert boxes[0]["y"] == boxes[1]["y"] and boxes[0]["x"] < boxes[1]["x"]
    assert len({r["x"] for r in boxes}) == 2 and max(r["x"]+r["width"] for r in boxes) <= width
    assert min(r["y"] for r in boxes[2:]) >= min(r["y"]+r["height"] for r in boxes[:2])
    cards.first.focus()
    page.keyboard.press("Enter")
    expect(page.locator(".plaza-detail")).to_contain_text("做过研发工具")
    expect(page.locator("#loginDialog")).not_to_be_visible()
    page.keyboard.press("Escape")
    expect(cards.first).to_be_focused()
    page.locator("#talkQuestion").fill("SQL")
    page.locator("#findPeopleForm button").click()
    expect(cards).to_have_count(1)
    cards.click()
    page.locator("#plazaAsk").click()
    question = "你当时是怎么定义留存指标的？"
    page.locator("#inviteQuestion").fill(question)
    page.locator("#composeInvite button").click()
    expect(page.locator("#loginDialog")).to_be_visible()
    page.get_by_role("button",name="继续浏览", exact=True).click()
    expect(page.locator("#inviteQuestion")).to_have_value(question)
    page.locator("#composeInvite button").click()
    verify_dialog(page, "plazareader@example.com")
    expect(page.locator("#talkInbox")).to_contain_text(question)
    assert not page.request.get(url + "/api/me").json()["user"]["profile_complete"]
    with db.connect() as conn:
        got = conn.execute("""SELECT e.question,u.email FROM exchanges e JOIN users u ON u.id=e.recipient_id""").fetchall()
        assert [(r["question"],r["email"]) for r in got] == [(question,"f0@example.com")]
        assert conn.execute("SELECT COUNT(*) FROM member_views").fetchone()[0] == 0
    assert not errors
    page.close()


def test_plaza_pages_can_retry_and_search_clears_the_old_cards(browser_app):
    browser, url, db, expect = browser_app
    with db.connect() as c:
        for i in range(30):
            uid = c.execute("INSERT INTO users(email,referral_code) VALUES(?,?)", (f"r{i}@example.com", f"r{i}")).lastrowid
            c.execute("INSERT INTO talk_topics(user_id,topic) VALUES(?,?)",(uid, f"做过SQL看板和留存分析，第{i}期完整项目记录。"))
    page = browser.new_page(viewport={"width":390,"height":740})
    failed = []
    def fail_once(route):
        if "before=" in route.request.url and not failed:
            failed.append(True)
            route.fulfill(status=503,json={"detail":"unavailable"})
        else:
            route.continue_()
    page.route("**/api/talk/plaza?*", fail_once)
    page.goto(url + "/?view=community")
    cards = page.locator(".plaza-card[data-person]")
    expect(cards).to_have_count(12)
    first = cards.first.get_attribute("data-person")
    page.locator("#plazaPager").scroll_into_view_if_needed()
    expect(page.locator("#browseFeedback")).to_contain_text("下一页暂时")
    assert cards.count() == 12
    page.locator("#plazaMore").click()
    expect(cards).to_have_count(24)
    assert page.evaluate("document.activeElement.dataset.person") == cards.nth(12).get_attribute("data-person")
    page.locator("#plazaMore").click()
    expect(cards).to_have_count(30)
    assert first == cards.first.get_attribute("data-person")
    assert len(set(cards.evaluate_all("cards => cards.map(b=>b.dataset.person)"))) == 30
    expect(page.locator("#plazaPager")).not_to_be_visible()
    page.locator("#talkQuestion").fill("水晶矿石")
    page.locator("#findPeopleForm button").click()
    expect(page.locator("#browseFeedback")).to_contain_text("暂时没有找到")
    expect(cards).to_have_count(0)
    page.locator("[data-command=clear]").click()
    expect(cards).to_have_count(12)
    page.close()


def test_empty_match_returns_to_plaza_and_can_publish_without_retyping(browser_app):
    browser, url, _, expect = browser_app
    owner, guest = browser.new_page(), browser.new_page()
    owner.goto(url + "/?view=talks")
    owner.locator("#jobLogin").click()
    verify_dialog(owner, "archive@example.com")
    expect(owner.locator("#loginDialog")).not_to_be_visible()
    assert owner.request.post(url+"/api/me/onboard", data={"content_confirmed":True,"tags":["SQL","产品"],
                               "target_mode":"open","ask_scope":"matches"}).ok
    owner.goto(url+"/?view=matches")
    owner.locator("#browsePlaza").click()
    expect(owner.locator("#communityGuestTitle")).to_be_visible()
    guest.goto(url + "/?view=community")
    expect(guest.locator(".plaza-project")).to_be_visible()
    expect(guest.locator(".plaza-card[data-person]")).to_have_count(0)
    owner.locator("#joinCommunity").click()
    owner.locator("#shareFromWait").click()
    expect(owner.locator("#offerText")).to_have_value("可以聊SQL、产品")
    topic = "我可以聊 SQL 和产品需求排期"
    owner.locator("#offerText").fill(topic)
    owner.get_by_role("button",name="公开话题并接收提问").click()
    expect(owner.locator("#infoSheet")).not_to_be_visible()
    expect(owner.locator("#offerLabel")).to_have_text("管理我的经验卡")
    expect(owner.locator(".plaza-project")).to_be_visible()
    expect(owner.locator(".plaza-card[data-person]")).to_have_count(0)
    guest.reload()
    expect(guest.locator(".plaza-card[data-person]")).to_contain_text(topic)
    expect(guest.locator("#loginDialog")).not_to_be_visible()
    guest.locator(".plaza-card[data-person]").click()
    guest.locator("#plazaAsk").click()
    expect(guest.locator("#inviteQuestion")).not_to_have_value("")
    owner.locator("#offerTopic").click()
    owner.locator("#stopTopic").click()
    expect(owner.locator("#infoSheet")).not_to_be_visible()
    guest.reload()
    expect(guest.locator(".plaza-project")).to_be_visible()
    expect(guest.locator(".plaza-card[data-person]")).to_have_count(0)


def test_guest_preview_error_retry_empty_and_navigation_stay_anonymous(browser_app):
    browser, url, _, expect = browser_app
    page = browser.new_page(viewport={"width":320,"height":720})
    calls = []
    page.on("request", lambda req: calls.append(req.url))
    rejected = []
    def once(route):
        if not rejected:
            rejected.append(True)
            route.fulfill(status=503,json={"detail":"稍后再试"})
        else:
            route.continue_()
    page.route("**/api/matches/preview", once)
    page.goto(url + "/?view=matches")
    page.get_by_role("button",name="下一步",exact=True).click()
    page.locator("#onboardProjectTags [data-open]").click()
    page.locator("#profileSubmit").click()
    expect(page.locator("#guestMatchError")).to_contain_text("稍后再试")
    page.get_by_role("button",name="重新匹配",exact=True).click()
    expect(page.locator("#guestMatchTitle")).to_contain_text("暂时没有")
    expect(page.locator("#guestReveal")).to_have_count(0)
    expect(page.locator("#loginDialog")).not_to_be_visible()
    page.get_by_role("button",name="逛搭子广场",exact=True).click()
    expect(page.locator("#communityGuestTitle")).to_be_visible()
    page.locator("#joinCommunity").click()
    expect(page.locator("#guestMatchTitle")).to_contain_text("暂时没有")
    page.reload()
    expect(page.locator("#guestMatchTitle")).to_contain_text("暂时没有")
    assert not any('/api/auth/' in u or '/api/me/onboard' in u or '/api/matches/claim' in u for u in calls)
    page.evaluate("""() => {const k='pingo.match-draft.v1',s=JSON.parse(sessionStorage.getItem(k));
                         s.until=Date.now()-1;sessionStorage.setItem(k,JSON.stringify(s));}""")
    page.reload()
    expect(page.locator("#profileTitle")).to_have_text("我做过的项目")
    assert page.evaluate("sessionStorage.getItem('pingo.match-draft.v1')") is None
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_reveal_existing_account_requires_a_decision_and_candidate_rechecks(browser_app):
    browser,url,db,expect=browser_app
    owner, visitor = browser.new_page(), browser.new_page()
    for endpoint,data in [("enter",{"email":"oldprofile@example.com","accept_terms":True}),
                          ("verify",{"email":"oldprofile@example.com","code":"123456"})]:
        assert owner.request.post(url+'/api/auth/'+endpoint,data=data).ok
    assert owner.request.post(url+'/api/me/onboard',data={"tags":["产品"],"content_confirmed":True}).ok
    with db.connect() as conn:
        peer = conn.execute("""INSERT INTO users(name,email,referral_code,tags,experience)
             VALUES('私密昵称','mentor-match@example.com','mentor-match','["SQL"]','只有匹配后能看到的经历')""").lastrowid
    visitor.goto(url+'/?view=matches')
    visitor.get_by_role("button",name="下一步",exact=True).click()
    visitor.locator('#onboardProjectTags [data-tag=SQL]').click()
    with visitor.expect_response(lambda r: r.url.endswith('/api/matches/preview')) as result:
        visitor.locator('#profileSubmit').click()
    assert result.value.json() == {"count":1}
    expect(visitor.locator("body")).not_to_contain_text("私密昵称")
    expect(visitor.locator("body")).not_to_contain_text("只有匹配后能看到的经历")
    visitor.locator('#guestReveal').click()
    verify_dialog(visitor,'oldprofile@example.com')
    expect(visitor.locator('#guestMatchTitle')).to_contain_text("账号已有匹配档案")
    assert visitor.request.get(url+'/api/me').json()['user']['tags']==['产品']
    with db.connect() as conn:
        conn.execute("UPDATE users SET ask_scope='off' WHERE id=?",(peer,))
    visitor.locator('#guestReplace').click()
    expect(visitor.locator('#guestMatchTitle')).to_contain_text('有变化')
    assert visitor.request.get(url+'/api/me').json()['user']['tags']==['产品']
    expect(visitor.locator('body')).not_to_contain_text("私密昵称")


def test_guest_imports_resume_to_offer_only_after_review(browser_app):
    browser, url, db, expect = browser_app
    page=browser.new_page(viewport={'width':390,'height':800})
    uploads=[]
    page.on('request',lambda r: uploads.append(r.url) if '/api/resume/preview?' in r.url else None)
    page.goto(url+'/?view=matches')
    root=page.locator('#onboardProjectTags')
    root.get_by_role('button',name='设计',exact=True).click()
    page.locator('#profileNotes > summary').click()
    page.locator('#profileIntro').fill('我做过原型设计。')
    page.locator('#resumeKeywords').click()
    file={'name':'demo.txt','mimeType':'text/plain','buffer':'我搭建过 Python 数据看板，用 SQL 分析留存。'.encode()}
    page.locator('#resumeFile').set_input_files(file)
    assert not uploads
    page.locator('#resumeRead').click()
    expect(page.locator('#resumeSummary')).to_have_value(__import__('re').compile('Python'))
    page.keyboard.press('Escape')
    expect(page.locator('#resumeImport')).to_have_count(0)
    expect(root.get_by_role('button',name='Python',exact=True)).to_have_attribute('aria-pressed','false')
    page.locator('#resumeKeywords').click()
    page.locator('#resumeFile').set_input_files(file)
    page.locator('#resumeRead').click()
    page.locator('[data-resume-tag="SQL"]').click()
    page.locator('#resumeSummary').fill('使用 Python 做过看板。')
    page.locator('#resumeApply').click()
    expect(page.locator('#offerReview')).to_have_value('我做过原型设计。\n使用 Python 做过看板。')
    expect(root.get_by_role('button',name='设计',exact=True)).to_have_attribute('aria-pressed','true')
    expect(root.get_by_role('button',name='Python',exact=True)).to_have_attribute('aria-pressed','true')
    expect(root.get_by_role('button',name='SQL',exact=True)).to_have_attribute('aria-pressed','false')
    page.locator('#profileSubmit').click()
    expect(root.get_by_role('button',name='Python',exact=True)).to_have_attribute('aria-pressed','false')
    expect(page.locator('#loginDialog')).not_to_be_visible()
    with db.connect() as conn:
        assert not conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]
    page.close()


def test_read_author_archive_search_covenant_and_job_interview(browser_app):
    browser,url,db,expect=browser_app
    page=browser.new_page(viewport={'width':390,'height':844})
    page.goto(url + "/?view=community")
    page.locator('#aboutButton').click()
    expect(page.locator('#sheetContent')).to_contain_text('我们的社区公约')
    page.locator('#closeBrandInfo').click()
    page.locator('.plaza-project').click()
    expect(page.locator('#sheetContent')).to_contain_text('抖音')
    expect(page.locator('#sheetContent')).to_contain_text('社交与互动线')
    page.locator('.person-other-projects summary').click()
    expect(page.locator('#sheetContent')).to_contain_text('妆辩')
    page.keyboard.press('Escape')
    expect(page.locator('[data-archive]')).to_have_count(4)
    page.locator('#archiveMore').click()
    expect(page.locator('[data-archive]')).to_have_count(12)
    page.locator('[data-archive]').first.click()
    expect(page.locator('#sheetContent')).to_contain_text('暂无联系方式')
    expect(page.locator('#archiveFind')).to_have_count(0)
    page.locator('#closeSheet').click()
    expect(page.locator('#loginDialog')).not_to_be_visible()
    page.goto(url+'/?job=bytedance%3A1')
    page.get_by_role('button',name=__import__('re').compile('看过往面经')).click()
    expect(page.locator('.interview-notes')).to_contain_text('这个岗位还没有已公开的面经')
    page.locator('.interview-notes .experience-editor summary').click()
    form=page.locator('#interviewForm')
    body='我在项目复盘环节被问到如何选取指标，准备具体取舍比复述项目背景有用。'
    form.locator('textarea').fill(body)
    form.locator('[name=confirmed]').check()
    form.locator('[type=submit]').click()
    expect(page.locator('#loginDialog')).to_be_visible()
    verify_dialog(page,'interviewer@example.com')
    expect(page.locator('.interview-notes')).to_contain_text('待审核')
    with db.connect() as conn:
        row=conn.execute('SELECT kind,job_id,body FROM job_experiences').fetchone()
        assert tuple(row)==('interview','bytedance:1',body)
    page.close()


def test_archive_resume_import_preserves_existing_directions_until_save(browser_app):
    browser,url,_,expect=browser_app
    page=browser.new_page()
    page.goto(url+'/?view=talks')
    page.locator('#jobLogin').click()
    verify_dialog(page,'archive-reader@example.com')
    expect(page.locator('#loginDialog')).not_to_be_visible()
    initial={'tags':['设计'],'learn_tags':['运营'],'target_mode':'tags','experience':'以前做过原型。','content_confirmed':True}
    assert page.request.post(url+'/api/me/onboard',data=initial).ok
    page.goto(url+'/?view=matches')
    page.locator('#editMatchTags').click()
    page.locator('#archiveForm [data-resume-keywords]').click()
    page.locator('#resumeFile').set_input_files({'name':'skills.txt','mimeType':'text/plain','buffer':'我使用 Python 开发了项目原型并记录测试方法。'.encode()})
    page.locator('#resumeRead').click()
    expect(page.locator('#resumeApply')).to_be_visible()
    page.locator('#resumeSummary').fill('我用 Python 做了原型。')
    page.locator('#resumeApply').click()
    expect(page.locator('#archiveExperience')).to_have_value('以前做过原型。\n我用 Python 做了原型。')
    assert page.request.get(url+'/api/me').json()['user']['tags']==['设计']
    page.locator('#archiveForm').get_by_role('button',name='下一步').click()
    expect(page.locator('#archiveProjectTags [data-tag="运营"]')).to_have_attribute('aria-pressed','true')
    page.locator('#archiveForm').get_by_role('button',name='保存档案').click()
    expect(page.locator('#archiveView')).not_to_be_visible()
    profile=page.request.get(url+'/api/me').json()['user']
    assert {'设计','Python'}<=set(profile['tags']) and profile['learn_tags']==['运营']
    assert 'Python' in profile['experience']
    page.close()


def test_person_contact_login_resumes_this_person_then_operator_reply(browser_app, monkeypatch):
    browser,url,db,expect=browser_app
    page=browser.new_page(viewport={'width':390,'height':844})
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    monkeypatch.setenv('DATA_ADMIN_EMAILS','contact-admin@example.com')
    page.goto(url + "/?view=community")
    page.locator('[data-archive="58"]').click()
    expect(page.locator('#sheetTitle')).to_have_text('七天半')
    expect(page.locator('.person-experience-list')).to_contain_text('前期参与跨境电商选品')
    expect(page.locator('#sheetContent')).to_contain_text('暂无联系方式')
    page.locator('#archiveContact').click()
    expect(page.locator('#loginDialog')).to_be_visible()
    page.get_by_role('button',name='继续浏览',exact=True).click()
    expect(page.locator('#sheetTitle')).to_have_text('七天半')
    page.locator('#archiveContact').click()
    verify_dialog(page,'contact-reader@example.com')
    expect(page.locator('#sheetTitle')).to_have_text('七天半')
    expect(page.locator('.contact-progress')).to_have_text('等待后台获取')
    expect(page.locator('#talksView')).to_be_visible()
    with db.connect() as conn:
        row=conn.execute('SELECT * FROM person_contact_requests').fetchone()
        assert row['card_id']==58 and row['status']=='pending'
        assert conn.execute('SELECT COUNT(*) FROM person_contact_requests').fetchone()[0]==1
    admin=browser.new_page()
    admin.goto(url+'/?view=talks')
    admin.locator('#jobLogin').click()
    verify_dialog(admin,'contact-admin@example.com')
    expect(admin.locator('#loginDialog')).not_to_be_visible()
    admin.goto(url+'/imports')
    form=admin.locator('[data-person-request]')
    expect(admin.locator('#personContactRequests')).to_contain_text('七天半')
    form.locator('[name=status]').select_option('provided')
    form.locator('[name=channel]').select_option('微信')
    form.locator('[name=contact]').fill('test-coffee-contact')
    form.locator('[name=consent_confirmed]').check()
    form.locator('button[type=submit]').click()
    expect(admin.locator('#personContactRequests')).to_contain_text('没有此状态的申请')
    admin.close()
    page.locator('#refreshPersonContact').click()
    expect(page.locator('#contactValue')).to_have_text('test-coffee-contact')
    page.locator('#closeSheet').click()
    page.reload()
    cell=page.locator('[data-person-contact]')
    expect(cell).to_contain_text('七天半')
    expect(cell).to_contain_text('已获取联系方式')
    cell.click()
    expect(page.locator('#contactValue')).to_have_text('test-coffee-contact')
    assert not errors
    page.close()


def test_star_archive_survives_login_reload_and_contact_joins_same_buddy(browser_app):
    browser,url,db,expect=browser_app
    page=browser.new_page(viewport={'width':390,'height':844})
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.goto(url + "/?view=community")
    tile=page.locator('.plaza-tile').filter(has=page.locator('[data-archive="58"]'))
    star=tile.locator('[data-interest-kind]')
    star.click()
    expect(page.locator('#loginDialog')).to_be_visible()
    verify_dialog(page,'interest-archive@example.com')
    expect(star).to_have_attribute('aria-pressed','true')
    expect(page.locator('#infoSheet')).not_to_be_visible()
    with db.connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM person_contact_requests').fetchone()[0]==0
        assert conn.execute('SELECT COUNT(*) FROM exchanges').fetchone()[0]==0
    page.locator('.workspace-nav [data-destination=talks]').click()
    row=page.locator('[data-buddy-key="archive:58"]')
    expect(row).to_contain_text('七天半')
    expect(row).to_contain_text('我感兴趣')
    page.screenshot(path='/tmp/pingo-buddy-saved-390.png',full_page=True)
    page.reload()
    row.click()
    expect(page.locator('.person-experience-list')).to_contain_text('前期参与跨境电商选品')
    page.locator('#archiveContact').click()
    expect(page.locator('.contact-progress')).to_have_text('等待后台获取')
    page.locator('#closeSheet').click()
    expect(page.locator('[data-buddy-key="archive:58"]')).to_have_count(1)
    expect(page.locator('[data-buddy-key="archive:58"]')).to_contain_text('人工联系')
    page.locator('.buddy-list-item [data-interest-kind]').click()
    expect(page.locator('[data-buddy-key="archive:58"]')).to_have_count(1)
    expect(page.locator('.buddy-list-item [data-interest-kind]')).to_have_attribute('aria-pressed','false')
    assert not errors
    page.close()


def test_recommendation_star_and_private_conversation_share_one_person(browser_app):
    browser,url,db,expect=browser_app
    host=browser.new_page()
    host.goto(url+'/?view=talks')
    host.locator('#jobLogin').click()
    verify_dialog(host,'star-host@example.com')
    expect(host.locator('#loginDialog')).not_to_be_visible()
    assert host.request.post(url+'/api/me/onboard',data={'experience':'在百度用 SQL 做过看板','content_confirmed':True,'ask_scope':'pool'}).ok
    assert host.request.patch(url+'/api/me',data={'name':'做看板的同学'}).ok
    hid=host.request.get(url+'/api/me').json()['user']['id']
    host.request.put(url+'/api/talk/topic',data={'topic':'在百度用 SQL 做过看板','publish':True})
    page=browser.new_page(viewport={'width':390,'height':844})
    page.goto(url+'/?view=talks')
    page.locator('#jobLogin').click()
    verify_dialog(page,'star-reader@example.com')
    expect(page.locator('#loginDialog')).not_to_be_visible()
    uid=page.request.get(url+'/api/me').json()['user']['id']
    from test_relationships import slate
    slate(db,uid,[hid],'browser-round')
    page.goto(url + "/?view=community")
    tile=page.locator('.plaza-tile').filter(has=page.locator('[data-person="'+str(hid)+'"]'))
    tile.locator('[data-interest-kind]').click()
    expect(tile.locator('[data-interest-kind]')).to_have_attribute('aria-pressed','true')
    page.locator('.workspace-nav [data-destination=talks]').click()
    key='member:'+str(hid)
    row=page.locator('[data-buddy-key="'+key+'"]')
    expect(row).to_have_count(1)
    expect(row).to_contain_text('系统推荐')
    expect(row).to_contain_text('我感兴趣')
    row.click()
    # The current slate is supplied directly for this test, so the person opens
    # their profile before composing an invitation.
    if page.locator('#plazaAsk').is_visible():
        page.locator('#plazaAsk').click()
    page.locator('#inviteQuestion').fill('想交流一下你的 SQL 项目。')
    page.locator('#composeInvite button').click()
    expect(page.locator('[data-buddy-key="'+key+'"]')).to_have_count(1)
    expect(page.locator('[data-buddy-key="'+key+'"]')).to_have_attribute('data-thread',__import__('re').compile(r'\d+'))
    page.locator('[data-buddy-key="'+key+'"]').click()
    expect(page.locator('#chatDialog')).to_be_visible()
    old_id=page.locator('[data-buddy-key="'+key+'"]').get_attribute('data-thread')
    page.locator('#chatDialog [aria-label="关闭对话"]').click()
    host.goto(url+'/?view=talks')
    host.locator('[data-thread]').click()
    host.get_by_role('button',name='同意站内聊').click()
    host.locator('#chatText').fill('之前的 SQL 项目可以继续聊。')
    host.get_by_role('button',name='发送',exact=True).click()
    response=page.request.post(url+'/api/talk/invites',data={'recipient_id':hid,'question':'另一次交流邀请'})
    assert response.ok
    page.goto(url+'/?view=talks')
    page.get_by_role('button',name='聊天中',exact=True).click()
    expect(page.locator('[data-buddy-key="'+key+'"]')).to_have_count(1)
    page.get_by_role('button',name='待回应与未读',exact=True).click()
    expect(page.locator('[data-buddy-key="'+key+'"]')).to_have_count(1)
    expect(page.locator('[data-buddy-key="'+key+'"]')).to_have_attribute('data-thread',old_id)
    page.locator('[data-buddy-key="'+key+'"]').click()
    expect(page.locator('#chatLog')).to_contain_text('之前的 SQL 项目可以继续聊。')
    page.close();host.close()
