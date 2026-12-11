"""Opt-in product browser verification using an isolated database."""
import os
import re
from pathlib import Path

import pytest

from test_auth_browser import browser_app  # noqa: F401

pytestmark = pytest.mark.skipif(os.getenv("RUN_BROWSER_TESTS") != "1", reason="Opt-in browser verification")


def screenshot(page, name):
    output = os.getenv("BROWSER_SCREENSHOT_DIR")
    if output:
        Path(output).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(output) / (name + ".png")), full_page=True)


@pytest.mark.parametrize("width", [320, 390, 768, 1440])
def test_product_three_steps_and_invitation(browser_app, width):
    browser, url, db, expect = browser_app
    page = browser.new_page(viewport={"width": width, "height": 900})
    errors, writes = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: writes.append(request.url) if request.method == "POST" else None)
    page.goto(url)
    expect(page.locator("#landingView")).to_be_visible()
    expect(page.locator("#loginDialog")).not_to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.locator("#scenarioTitle").bounding_box()["y"] < 900
    assert page.request.get(url + "/assets/product-hero.webp").status == 200
    screenshot(page, f"product-home-{width}")
    page.get_by_role("button", name="体验 Demo", exact=True).click()
    expect(page.locator("#requestView")).to_be_visible()
    expect(page.locator("#productQuestion")).not_to_have_value("")
    screenshot(page, f"product-request-{width}")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="看看匹配结果", exact=True).click()
    expect(page.locator("#productMatchResults .product-person-card")).to_have_count(3)
    expect(page.locator("#productMatchResults .product-person-card").first).to_contain_text("林小满")
    expect(page.locator("#productMatchResults .product-person-card").first).to_contain_text("需求评审、用户研究")
    screenshot(page, f"product-results-{width}")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="看项目经历", exact=True).first.click()
    expect(page.locator("#productPersonDialog")).to_be_visible()
    expect(page.locator("#productPersonTitle")).to_have_text("林小满")
    assert page.locator("#productPersonDialog").evaluate("el => el.scrollWidth <= el.clientWidth")
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="看项目经历", exact=True).first).to_be_focused()
    page.get_by_role("button", name="约聊看看", exact=True).first.click()
    page.locator("#productInviteMessage").fill("")
    page.get_by_role("button", name="发送演示邀请", exact=True).click()
    expect(page.locator("#productInviteError")).to_contain_text("具体的问题")
    page.locator("#productInviteMessage").fill("想请教你第一次需求评审的准备过程。")
    page.get_by_role("button", name="发送演示邀请", exact=True).click()
    expect(page.locator("#productPersonContent")).to_contain_text("本次未发送消息")
    page.get_by_role("button", name="继续看看搭子", exact=True).click()
    expect(page.get_by_role("button", name="已演示约聊", exact=True)).to_have_count(1)
    page.reload()
    expect(page.locator("#productMatchResults .product-person-card")).to_have_count(3)
    expect(page.get_by_role("button", name="已演示约聊", exact=True)).to_have_count(1)
    assert not writes
    assert not errors
    page.close()


def test_product_validation_history_and_matching_changes(browser_app):
    browser, url, _, expect = browser_app
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(url + "/?view=request")
    page.get_by_role("button", name="看看匹配结果", exact=True).click()
    expect(page.locator("#productQuestionError")).to_contain_text("至少 5 个字")
    page.get_by_role("button", name="前端项目从开发到上线", exact=True).click()
    expect(page.locator("#productQuestion")).to_have_value(re.compile("前端项目"))
    page.get_by_role("button", name="看看匹配结果", exact=True).click()
    expect(page.locator("#productMatchResults .product-person-card").first).to_contain_text("许一帆")
    page.go_back()
    expect(page.locator("#requestView")).to_be_visible()
    expect(page.locator("#productQuestion")).to_have_value(re.compile("前端项目"))
    page.get_by_role("button", name="从 SQL 分析到增长实验", exact=True).click()
    page.get_by_role("button", name="看看匹配结果", exact=True).click()
    expect(page.locator("#productMatchResults .product-person-card").first).to_contain_text("宋芷")
    page.get_by_role("button", name="调整需求", exact=True).click()
    page.locator("#productTopics").get_by_role("button", name="SQL", exact=True).click()
    page.get_by_role("button", name="看看匹配结果", exact=True).click()
    expect(page.locator("#productMatchResults .product-person-card")).to_have_count(3)
    page.get_by_role("button", name="重新匹配", exact=True).click()
    page.locator(".workspace-nav [data-destination=home]").click()
    expect(page.locator("#landingView")).to_be_visible()
    page.wait_for_timeout(800)
    expect(page.locator("#demoResultsView")).not_to_be_visible()
    page.close()


def test_product_invalid_draft_and_real_match_bridge(browser_app):
    browser, url, _, expect = browser_app
    page = browser.new_page()
    page.add_init_script("sessionStorage.setItem('pingo.product-demo.v1', JSON.stringify({until:Date.now()+60000,demand:{direction:'invalid',question:7}}))")
    page.goto(url + "/?view=demo-results")
    expect(page.locator("#requestView")).to_be_visible()
    assert "view=request" in page.url
    page.get_by_role("button", name="产品实习的第一次需求评审", exact=True).click()
    page.get_by_role("button", name="看看匹配结果", exact=True).click()
    expect(page.locator("#productMatchResults .product-person-card")).to_have_count(3)
    page.get_by_role("button", name="用这份需求找真人", exact=True).click()
    expect(page.locator("#guestMatchView")).to_be_visible()
    expect(page.locator("#guestMatchTitle")).to_have_text("暂时没有合适的搭子")
    expect(page.locator("#loginDialog")).not_to_be_visible()
    page.locator(".workspace-nav [data-destination=community]").click()
    expect(page.locator("#communityGuest")).to_be_visible()
    page.locator(".workspace-nav [data-destination=discover]").click()
    expect(page.locator("#jobsView")).to_be_visible()
    page.locator(".workspace-nav [data-destination=talks]").click()
    expect(page.locator("#talksView")).to_be_visible()
    page.locator("#brandButton").click()
    expect(page.locator("#landingView")).to_be_visible()
    page.close()


def test_history_restores_job_and_shared_question_links(browser_app):
    browser, url, db, expect = browser_app
    question = "第一次需求评审应该怎样准备？"
    with db.connect() as conn:
        uid = conn.execute("INSERT INTO users(email,name,referral_code,tags) VALUES('shared@example.com','分享者','demo-share','[]')").lastrowid
        conn.execute("INSERT INTO talk_questions(owner_id,question,share_key) VALUES(?,?,?)", (uid, question, "demo-question"))
    page = browser.new_page()
    page.goto(url + "/?job=bytedance%3A1")
    expect(page.locator("#jobDialog")).to_be_visible()
    page.locator("#jobDetailClose").click()
    page.locator(".workspace-nav [data-destination=home]").click()
    page.go_back()
    expect(page.locator("#jobDialog")).to_be_visible()
    assert "job=bytedance%3A1" in page.url
    page.locator("#jobDetailClose").click()
    page.goto(url + "/?ask=demo-question")
    expect(page.locator("#sharedQuestion")).to_contain_text(question)
    page.locator(".workspace-nav [data-destination=home]").click()
    page.go_back()
    assert "ask=demo-question" in page.url
    expect(page.locator("#sharedQuestion")).to_contain_text(question)
    page.reload()
    expect(page.locator("#sharedQuestion")).to_contain_text(question)
    page.locator("#talkQuestion").fill("完全没有的水晶矿石")
    page.locator("#findPeopleForm button").click()
    page.locator("[data-command=clear]").click()
    assert page.url == url + "/?view=community"
    page.reload()
    expect(page.locator("#communityGuest")).to_be_visible()
    page.goto(url + "/?ask=demo-question")
    expect(page.locator("#sharedQuestion")).to_contain_text(question)
    page.locator(".workspace-nav [data-destination=community]").click()
    assert page.url == url + "/?view=community"
    page.reload()
    expect(page.locator("#communityGuest")).to_be_visible()
    page.close()


def test_real_matching_respects_the_required_direction(browser_app):
    browser, url, db, expect = browser_app
    with db.connect() as conn:
        conn.execute("INSERT INTO users(email,name,referral_code,tags) VALUES('product-person@example.com','产品搭子','demo-real','[\"产品\"]')")
    for direction, expected_tag, title in [("product", "产品", "找到 1 位"), ("engineering", "研发", "暂时没有")]:
        page = browser.new_page()
        payloads = []
        page.on("request", lambda request: payloads.append(request.post_data_json) if request.url.endswith("/api/matches/preview") else None)
        page.goto(url + "/?view=request")
        page.locator("[data-product-direction=" + direction + "]").click()
        page.locator("#productQuestion").fill("实习项目应该如何复盘？")
        page.get_by_role("button", name="看看匹配结果", exact=True).click()
        expect(page.locator("#productMatchResults .product-person-card")).to_have_count(3)
        page.get_by_role("button", name="用这份需求找真人", exact=True).click()
        expect(page.locator("#guestMatchTitle")).to_contain_text(title)
        assert payloads[-1]["target_mode"] == "tags"
        assert expected_tag in payloads[-1]["learn_tags"]
        page.close()
