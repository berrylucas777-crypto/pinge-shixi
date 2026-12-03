"""Read the public listings delivered to an anonymous visitor on ByteDance careers pages."""
from __future__ import annotations
import os
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

PORTALS = {
    'campus': ('校园招聘', 'https://jobs.bytedance.com/campus/position', 100),
    'experienced': ('社会招聘', 'https://jobs.bytedance.com/experienced/position', 100),
    'global': ('全球招聘', 'https://joinbytedance.com/search', 12),
}
# Routes used by these public pages themselves. Never call the endpoints separately.
LIST_PATH = {'/api/v1/search/job/posts', '/api/v1/public/supplier/search/job/posts'}


# Never present staffing agency, advisor or unknown contracts as direct ByteDance openings.
DIRECT_RECRUIT = {'正式','实习','实习生','全职','校招','应届','固定期限员工','regular','intern','graduate','full-time'}


def direct_hire(row):
    return (row.get('recruit') or '').strip().lower() in DIRECT_RECRUIT


def parse_page(payload):
    data = payload.get('data') if isinstance(payload, dict) else None
    if not isinstance(data, dict) or payload.get('code') != 0:
        raise ValueError('官网未返回公开列表')
    rows, total = data.get('job_post_list'), data.get('count')
    if not isinstance(rows, list) or type(total) is not int or total < len(rows):
        raise ValueError('官网分页格式有变')
    if any(not isinstance(row, dict) or not re.fullmatch(r'[0-9]+', str(row.get('id', '')))
           or not isinstance(row.get('title'), str) or not row['title'].strip() for row in rows):
        raise ValueError('官网岗位缺少 ID 或标题')
    return rows, total


def public_fields(row):
    """Discard employer-internal metadata, tracking fields and street addresses."""
    def label(obj):
        return (obj or {}).get('name') or ''
    city = row.get('city_info') or {}
    places = row.get('city_list') or [city]
    # The overseas portal puts country above state and city in the location tree.
    parent = city
    while parent and parent.get('location_type') != 1:
        parent = parent.get('parent')
    addresses = (row.get('job_post_info') or {}).get('address_list') or []
    countries = list(dict.fromkeys(filter(None, [label(a.get('country')) for a in addresses] + [label(parent)])))
    return {'id': str(row['id']), 'title': row['title'].strip(),
            'cities': list(dict.fromkeys(label(c) for c in places if label(c))), 'countries': countries,
            'recruit': label(row.get('recruit_type')), 'official_category': label(row.get('job_category')),
            'description': row.get('description') or '', 'requirement': row.get('requirement') or '',
            'publish_time': row.get('publish_time')}


@dataclass
class Snapshot:
    rows: dict = field(default_factory=dict)
    pages: int = 0
    total: int | None = None
    complete: bool = False
    note: str = ''
    omitted: int = 0  # Non-direct listings counted by the portal but omitted from an exported index.


def collect(portal, pages, max_pages=None, progress=None, resume=None):
    result = resume or Snapshot()
    first_total, moved = result.total or None, False
    result.note = ''
    try:
        for items, total, page_size in pages:
            if not items:
                if not result.pages:
                    result.total = total
                raise ValueError('官网列表为空，暂不下架历史岗位')
            first_total = total if first_total is None else first_total
            old = len(result.rows)
            result.pages += 1
            for item in items:
                result.rows[item['id']] = item
            result.total = total
            moved |= total != first_total or len(result.rows) - old != len(items)
            if progress:
                progress(portal, result)
            if len(result.rows) == old:
                raise ValueError('官网返回了重复页')
            # Check the last page by its offset, even if a posting moved during the scan.
            if (result.pages - 1) * page_size + len(items) >= total:
                result.complete = len(result.rows) == total and not moved
                result.note = '' if result.complete else '翻页期间列表发生变化，保留未读到的历史岗位'
                break
            if len(items) != page_size:
                raise ValueError('官网提前结束了分页')
            if max_pages and result.pages >= max_pages:
                result.note = '已到本次页数上限'
                break
        else:
            result.note = '未确认官网末页'
    except Exception as exc:
        # Do not persist browser traces, cookies or query strings in the database.
        result.note = str(exc) if type(exc) is ValueError else type(exc).__name__
    return result


def permitted_interval(url):
    loc = urlsplit(url)
    robots_url = f'{loc.scheme}://{loc.netloc}/robots.txt'
    rules = RobotFileParser()
    identity = 'PingeShixi-JobSync'
    try:
        with urlopen(Request(robots_url, headers={'User-Agent': identity}), timeout=20) as response:
            rules.parse(response.read(512000).decode('utf-8', 'replace').splitlines())
    except HTTPError as exc:
        if exc.code != 404:
            raise ValueError('无法确认官网抓取规则') from exc
        return 2
    if not rules.can_fetch(identity, url):
        raise ValueError('官网抓取规则未开放该页面')
    return max(2, rules.crawl_delay(identity) or 0)


def seek_global(page, target, size, interval):
    """The global site resets deep links to page one. Use its visible page buttons."""
    if target == 1:
        return
    page.get_by_role('button', name='2', exact=True).wait_for()
    decline = page.get_by_role('button', name='Decline all', exact=True)
    if decline.is_visible():
        decline.click()
    current = 1
    while current != target:
        numbers = [int(t.strip()) for t in page.get_by_role('button').all_text_contents() if t.strip().isdigit()]
        candidates = [n for n in numbers if abs(n-target) < abs(current-target)]
        if not candidates:
            raise ValueError('全球招聘分页未展示下一步')
        number = min(candidates, key=lambda n: abs(n-target))
        page.get_by_role('button', name=str(number), exact=True).click()
        if number != target:
            page.wait_for_url(re.compile(r'[?&]offset=' + str((number-1)*size) + r'(?:&|$)'))
            time.sleep(interval)
        current = number


def public_pages(portal, start_page=1):
    from playwright.sync_api import sync_playwright

    _, url, size = PORTALS[portal]
    interval = permitted_interval(url)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path=os.getenv('JOB_BROWSER_EXECUTABLE') or None)
        try:
            page = browser.new_page(locale='zh-CN', viewport={'width': 1280, 'height': 900})
            page.set_default_timeout(30000)
            responses = []

            def capture(response):
                loc = urlsplit(response.url)
                if loc.hostname == 'jobs.bytedance.com' and loc.path in LIST_PATH and response.request.method == 'POST':
                    responses.append(response)

            page.on('response', capture)
            number = start_page
            while True:
                offset = (number - 1) * size
                target = (f'{url}?limit={size}&offset={offset}' if portal == 'global'
                          else f'{url}?current={number}&limit={size}')
                for attempt in range(2):
                    responses.clear()
                    if attempt or number > start_page:
                        time.sleep(max(interval, 12 if attempt else 0))
                    previous = page.get_by_role('button', name=str(number - 1), exact=True)
                    if portal == 'global' and attempt and number > 1 and previous.is_visible():
                        previous.click()
                        page.wait_for_url(re.compile(r'[?&]offset=' + str(offset-size) + r'(?:&|$)'))
                        time.sleep(interval)
                        page.get_by_role('button', name=str(number), exact=True).click()
                    elif number == start_page or attempt:
                        nav = page.goto(url if portal == 'global' else target, wait_until='domcontentloaded', timeout=60000)
                        if not nav or nav.status >= 400 or urlsplit(page.url).hostname != urlsplit(url).hostname:
                            raise ValueError('官网列表页暂不可读取')
                        if portal == 'global':
                            seek_global(page, number, size, interval)
                    elif portal == 'global':
                        decline = page.get_by_role('button', name='Decline all', exact=True)
                        if decline.is_visible():
                            decline.click()
                        page.get_by_role('button', name=str(number), exact=True).click()
                    else:
                        later = page.get_by_role('button', name='稍后再说', exact=True)
                        if later.is_visible():
                            later.click()
                        page.get_by_role('listitem', name='下一页', exact=True).click()
                    deadline = time.monotonic() + 18
                    items = []
                    while time.monotonic() < deadline and not items:
                        if not responses:
                            page.wait_for_timeout(150)
                            continue
                        response = responses.pop(0)
                        query = response.request.post_data_json or {}
                        if (query.get('offset'), query.get('limit')) != (offset, size):
                            continue
                        if response.status != 200:
                            raise ValueError(f'官网 HTTP {response.status}，停止翻页')
                        items, total = parse_page(response.json())
                    if items:
                        break
                    if page.get_by_text(re.compile('安全验证|人机验证|请完成验证|verify you are human|captcha', re.I)).first.is_visible():
                        raise ValueError('官网要求人工验证，停止翻页')
                if not items:
                    raise ValueError('官网未提供此页有效数据，已保留本轮进度')
                yield [public_fields(row) for row in items], total, size
                number += 1
        finally:
            browser.close()


def review_head(portal, snap):
    """Include newly surfaced IDs after a moving scan, without certifying removals."""
    pages = public_pages(portal)
    try:
        head = collect(portal, pages, max_pages=2)
    finally:
        pages.close()
    if head.pages:
        snap.rows.update(head.rows)
        snap.total = head.total
        snap.note = f'翻页期间列表发生变化，已复核前 {head.pages} 页，保留未读到的历史岗位'
    return snap


def fetch_portal(portal, max_pages=None, progress=None, resume=None):
    pages = public_pages(portal, (resume.pages if resume else 0) + 1)
    try:
        snap = collect(portal, pages, max_pages, progress, resume=resume)
    finally:
        pages.close()
    if max_pages is None and snap.note.startswith('翻页期间'):
        return review_head(portal, snap)
    return snap
