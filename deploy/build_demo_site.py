"""Build an API-free public demo from the development branch's product views."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
ASSETS = (
    "styles.css", "jobs.css", "assets/exchange.css", "assets/product.css",
    "assets/lucide.min.js", "assets/lucide-LICENSE.txt", "assets/demo-site.js",
    "assets/demo-data.js", "assets/product.js", "assets/product-hero.webp",
    "assets/pingo-mascot.webp",
)
SCRIPTS = ("assets/lucide.min.js", "assets/demo-site.js", "assets/demo-data.js", "assets/product.js")
SOURCE_REPOSITORY = "https://github.com/berrylucas777-crypto/pinge-shixi"


def rewrite_local_links(soup):
    for tag in soup.select("[href], [src]"):
        for attr in ("href", "src"):
            value = tag.get(attr)
            if not value or not value.startswith("/") or value.startswith("//"):
                continue
            if value == "/about":
                tag[attr] = "about.html"
            elif value == "/":
                tag[attr] = "./"
            elif value.startswith("/?"):
                tag[attr] = "./?view=request"
            else:
                tag[attr] = value.lstrip("/")


def metadata(soup, url):
    soup.select_one('link[rel="canonical"]')["href"] = url
    soup.select_one('meta[property="og:url"]')["content"] = url
    soup.select_one('meta[name="robots"]')["content"] = "noindex,follow"
    for tag in soup.select('meta[property="og:image"], meta[name="twitter:image"]'):
        tag["content"] = url.rsplit("/", 1)[0] + "/assets/pingo-mascot.webp" if url.endswith("about.html") else url + "assets/pingo-mascot.webp"


def build(output: Path, site_url: str) -> dict:
    output = output.resolve()
    if output == ROOT or output in ROOT.parents:
        raise ValueError("The output must not overwrite the source repository")
    parsed = urlsplit(site_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.query or parsed.fragment:
        raise ValueError("site_url must be an absolute HTTP(S) URL without query or fragment")
    site_url = site_url.rstrip("/") + "/"
    branch = subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip()
    if branch != "dev/local-development":
        raise ValueError("Build the demo from dev/local-development")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    output.mkdir(parents=True, exist_ok=True)
    soup = BeautifulSoup((ROOT / "index.html").read_text(), "html.parser")
    for section in list(soup.select("main > section")):
        if section.get("id") not in {"landingView", "requestView", "demoResultsView"}:
            section.decompose()
    for element_id in ("sheetBackdrop", "infoSheet", "loginDialog", "chatDialog", "toast", "avatarButton"):
        element = soup.find(id=element_id)
        if element:
            element.decompose()
    for script in list(soup.find_all("script")):
        script.decompose()
    nav = soup.select_one(".workspace-nav")
    nav.clear()
    for destination, label, icon in (("home", "首页", "house"), ("request", "发布需求", "square-pen"), ("demo-results", "匹配结果", "users-round")):
        button = soup.new_tag("button", attrs={"type": "button", "data-destination": destination})
        button.append(soup.new_tag("i", attrs={"data-lucide": icon, "aria-hidden": "true"}))
        span = soup.new_tag("span")
        span.string = label
        button.append(span)
        nav.append(button)
    badge = soup.new_tag("span", attrs={"class": "product-example-label"})
    badge.string = "Demo"
    soup.select_one("#brandButton").append(badge)
    real = soup.select_one(".product-real-match")
    real.select_one("h2").string = "想和真实搭子聊聊？"
    real.select_one("p").string = "前往拼个实习正式站，登录后参与真实匹配。"
    real.select_one(".product-eyebrow").string = "继续你的实习交流"
    button = soup.select_one("#productRealMatch")
    button.clear()
    button.append("打开正式站")
    button.append(soup.new_tag("i", attrs={"data-lucide": "arrow-up-right", "aria-hidden": "true"}))
    soup.select_one(".product-faq details p").string = "Demo 使用示例人物，可以填写需求、查看匹配理由和体验约聊。需求仅保存在当前浏览器标签页，演示邀请不会发送给真人。真实交流请前往正式站。"
    info = BeautifulSoup('''<dialog id="demoSiteInfo" class="product-person-dialog" aria-labelledby="demoSiteInfoTitle"><button type="button" class="product-icon-button" data-demo-info-close aria-label="关闭隐私说明"><i data-lucide="x" aria-hidden="true"></i></button><h2 id="demoSiteInfoTitle">Demo 隐私说明</h2><p>你填写的需求和演示状态仅保存在当前浏览器标签页，不上传到服务器，也不会发出真实邀请。关闭标签页后不再保留；草稿暂存 30 分钟。</p><p>真实账号、匹配与聊天服务由拼个实习正式站提供。</p></dialog>''', "html.parser")
    soup.body.append(info.dialog)
    soup.body["data-demo-release"] = commit
    soup.title.string = "拼个实习 · 产品 Demo"
    metadata(soup, site_url)
    rewrite_local_links(soup)
    csp = soup.new_tag("meta", attrs={"http-equiv": "Content-Security-Policy", "content": "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'none'; base-uri 'self'; form-action 'self'"})
    soup.head.append(csp)
    for src in SCRIPTS:
        soup.body.append(soup.new_tag("script", src=src))
    (output / "index.html").write_text(str(soup), encoding="utf-8")

    about = BeautifulSoup((ROOT / "about.html").read_text(), "html.parser")
    metadata(about, site_url + "about.html")
    rewrite_local_links(about)
    about.select_one(".guide-summary").string = "这里是拼个实习开发分支的产品 Demo：从首页发布需求，查看示例匹配，再体验一对一约聊。真实账号、岗位和交流服务请前往正式站。"
    about.select_one(".guide-entry")["href"] = "./?demo=1"
    about.select_one(".guide-entry").string = "体验产品 Demo"
    (output / "about.html").write_text(str(about), encoding="utf-8")
    for name in ASSETS:
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    (output / ".nojekyll").write_text("")
    (output / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    manifest = {"source_repository": SOURCE_REPOSITORY, "source_branch": branch, "source_commit": commit,
                "site_url": site_url, "files": {name: hashlib.sha256((output / name).read_bytes()).hexdigest()
                 for name in (*ASSETS, "index.html", "about.html", ".nojekyll", "robots.txt")}}
    (output / "release.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "README.md").write_text(
        "# Pinge Shixi Product Demo\n\nPublished product demo with no backend APIs.\n\n"
        f"Source: {SOURCE_REPOSITORY}/tree/{branch}\n\nSource commit: `{commit}`\n\n"
        f"Live site: {site_url}\n\nThis repository contains generated public assets only.\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs" / "demo-site")
    parser.add_argument("--site-url", required=True)
    args = parser.parse_args()
    result = build(args.output, args.site_url)
    print(json.dumps({"output": str(args.output.resolve()), "source_commit": result["source_commit"], "files": len(result["files"])}, indent=2))
