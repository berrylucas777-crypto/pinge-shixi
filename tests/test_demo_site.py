"""Verify the published demo works without the Python backend."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import threading

import pytest

pytest.importorskip("bs4")
from deploy.build_demo_site import build, ROOT  # noqa: E402


def test_build_contains_only_public_resources(tmp_path):
    output = tmp_path / "pinge-shixi-demo"
    release = build(output, "https://yutian11-code.github.io/pinge-shixi-demo/")
    from bs4 import BeautifulSoup
    page = BeautifulSoup((output / "index.html").read_text(), "html.parser")
    assert {item.get("id") for item in page.select("main > section")} == {"landingView", "requestView", "demoResultsView"}
    assert [item["src"] for item in page.select("script")] == ["assets/lucide.min.js", "assets/demo-site.js", "assets/demo-data.js", "assets/product.js"]
    assert {item["data-destination"] for item in page.select(".workspace-nav button")} == {"home", "request", "demo-results"}
    assert page.select_one("#productRealMatch").get_text(strip=True) == "打开正式站"
    assert page.select_one("#loginDialog") is None
    assert not (output / "server").exists() and not (output / ".env").exists()
    assert release["source_branch"] == "dev/local-development"
    assert json.loads((output / "release.json").read_text())["source_commit"] == release["source_commit"]
    for item in page.select("[href], [src]"):
        for attr in ("href", "src"):
            assert not item.get(attr, "").startswith("/")
    assert (output / ".nojekyll").exists()


def test_build_rejects_source_overwrite_and_invalid_url(tmp_path):
    with pytest.raises(ValueError, match="overwrite"):
        build(ROOT, "https://example.com/demo/")
    with pytest.raises(ValueError, match="absolute"):
        build(tmp_path, "../relative/")


@pytest.fixture
def static_browser(tmp_path):
    if os.getenv("RUN_BROWSER_TESTS") != "1":
        pytest.skip("Opt-in browser verification")
    playwright = pytest.importorskip("playwright.sync_api")
    build(tmp_path / "pinge-shixi-demo", "https://yutian11-code.github.io/pinge-shixi-demo/")
    handler = partial(SimpleHTTPRequestHandler, directory=str(tmp_path))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with playwright.sync_playwright() as p:
            chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
            browser = p.chromium.launch(executable_path=chrome if Path(chrome).exists() else None)
            try:
                yield browser, f"http://127.0.0.1:{server.server_port}/pinge-shixi-demo/", playwright.expect
            finally:
                browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.mark.parametrize("width", [320, 390, 1440])
def test_static_demo_three_steps_and_invitation(static_browser, width):
    browser, url, expect = static_browser
    page = browser.new_page(viewport={"width": width, "height": 900})
    errors, api_calls, failures = [], [], []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("request", lambda request: api_calls.append(request.url) if "/api/" in request.url else None)
    page.on("requestfailed", lambda request: failures.append(request.url))
    page.goto(url)
    expect(page.locator("#landingView")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.get_by_role("button", name="体验 Demo", exact=True).click()
    expect(page.locator("#requestView")).to_be_visible()
    page.get_by_role("button", name="前端项目从开发到上线", exact=True).click()
    page.get_by_role("button", name="看看匹配结果", exact=True).click()
    expect(page.locator("#productMatchResults .product-person-card")).to_have_count(3)
    expect(page.locator("#productMatchResults .product-person-card").first).to_contain_text("许一帆")
    assert "/pinge-shixi-demo/" in page.url
    page.get_by_role("button", name="看项目经历", exact=True).first.click()
    expect(page.locator("#productPersonTitle")).to_have_text("许一帆")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="约聊看看", exact=True).first.click()
    page.get_by_role("button", name="发送演示邀请", exact=True).click()
    expect(page.locator("#productPersonContent")).to_contain_text("本次未发送消息")
    page.get_by_role("button", name="继续看看搭子", exact=True).click()
    page.reload()
    expect(page.get_by_role("button", name="已演示约聊", exact=True)).to_have_count(1)
    page.go_back()
    expect(page.locator("#requestView")).to_be_visible()
    page.go_forward()
    expect(page.locator("#productMatchResults .product-person-card")).to_have_count(3)
    page.locator(".workspace-nav [data-destination=home]").click()
    expect(page.locator("#landingView")).to_be_visible()
    page.locator("#privacyButton").click()
    expect(page.locator("#demoSiteInfo")).to_be_visible()
    page.keyboard.press("Escape")
    page.get_by_role("link", name="关于拼个实习", exact=True).click()
    expect(page.locator(".guide-summary")).to_contain_text("产品 Demo")
    page.get_by_role("link", name="体验产品 Demo", exact=True).click()
    expect(page.locator("#requestView")).to_be_visible()
    assert not errors and not api_calls and not failures
    page.close()
