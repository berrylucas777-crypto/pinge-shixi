"""Refresh ByteDance's public campus, experienced and global listings."""
import argparse
import html
import json
import re
import time
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
from html.parser import HTMLParser

from .db import connect, init_db
from .job_sources import PORTALS, direct_hire, fetch_portal


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.skip += 1
        if tag in {'p', 'div', 'li', 'br', 'h1', 'h2', 'h3', 'h4'}:
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in {'script', 'style'}:
            self.skip = max(0, self.skip - 1)
        if tag in {'p', 'div', 'li'}:
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def clean_text(value):
    parser = PlainText()
    parser.feed(html.unescape(value))
    return '\n\n'.join(line.strip() for line in ''.join(parser.parts).splitlines() if line.strip())[:30000]


def category(title):
    for key, pattern in [('运营 / 市场', r'运营|市场|营销|人力|财务|商务|销售|HRBP|market|sales|operation|business'), ('产品 / 设计', r'产品|设计|策划|product|design'), ('AI / 数据', r'算法|大模型|机器学习|数据|人工智能|智能体|machine learning|\bAI\b|data|research|agent|LLM'), ('技术 / 工程', r'开发|研发|工程|测试|运维|软件|硬件|芯片|安全|engineer|develop|software|security')]:
        if re.search(pattern, title, re.I):
            return key
    return '其他方向'


REGIONS = {
    'asia': '新加坡 日本 印度 韩国 马来西亚 印度尼西亚 印度尼西亚共和国 泰国 菲律宾 越南 巴基斯坦 孟加拉国 柬埔寨 以色列 沙特阿拉伯 阿联酋 阿拉伯联合酋长国 土耳其 中国香港 中国澳门 中国台湾 香港 台湾 澳门',
    'europe': '英国 爱尔兰 德国 法国 西班牙 意大利 荷兰 瑞典 挪威 芬兰 丹麦 瑞士 波兰 比利时 卢森堡 葡萄牙 罗马尼亚 奥地利 希腊 捷克 匈牙利',
    'americas': '美国 美利坚合众国 加拿大 墨西哥 巴西 阿根廷 哥伦比亚 智利 秘鲁',
}
COUNTRY_REGION = {country: region for region, values in REGIONS.items() for country in values.split()}


def normalize_job(portal, item):
    raw_id, title = item['id'], item['title']
    if not re.fullmatch(r'[0-9]+', raw_id) or not title.strip():
        raise ValueError('岗位 ID 或标题为空')
    recruit = item['recruit']
    if re.search(r'实习|intern\b|internship', recruit, re.I):
        kind = 'intern'
    elif portal == 'campus' or re.search(r'校招|应届|毕业生|new grad|graduate\b|university grad', recruit + ' ' + title, re.I):
        kind = 'campus'
    elif portal == 'experienced' or recruit in ('正式', 'Regular', 'Regular Employee'):
        kind = 'experienced'
    else:
        kind = 'other'
    countries, cities = item['countries'], item['cities']
    region = 'china' if '中国大陆' in countries else next((COUNTRY_REGION[c] for c in countries if c in COUNTRY_REGION), 'other')
    location = ' · '.join(filter(None, ['、'.join(countries), '、'.join(cities)])) or '地点待确认'
    url = PORTALS[portal][1] + '/' + raw_id + ('' if portal == 'global' else '/detail')
    stamp = item.get('publish_time')
    updated = datetime.fromtimestamp(stamp / 1000, timezone.utc).isoformat() if stamp else ''
    content = clean_text(item['description']) + ('\n\n任职要求\n\n' + clean_text(item['requirement']) if item['requirement'] else '')
    cat = category(title)
    if cat == '其他方向':
        cat = category(item.get('official_category',''))
    return ('bytedance:' + raw_id, title, location, cat, int(bool(re.search(r'remote|远程', location, re.I))),
            url, content, updated, kind, region)


def store_snapshot(portal, snap, checked, connection=None):
    """A partial crawl can add listings, but only a complete portal can retire its own IDs."""
    if portal not in PORTALS:
        raise ValueError('Unknown careers portal')
    seen = len(snap.rows) + snap.omitted
    rows = [normalize_job(portal, r) for r in snap.rows.values() if direct_hire(r)]
    non_direct = ['bytedance:' + raw_id for raw_id, item in snap.rows.items() if not direct_hire(item)]
    if snap.complete and (not seen or seen != snap.total or not snap.pages):
        raise ValueError('无法确认本轮覆盖范围')
    with (connect() if connection is None else nullcontext(connection)) as conn:
        # The API serves a whole old or new portal result throughout this transaction.
        if snap.complete:
            conn.execute('DELETE FROM job_portal_listings WHERE portal=?', (portal,))
        elif non_direct:
            conn.executemany('DELETE FROM job_portal_listings WHERE portal=? AND job_id=?',
                             [(portal, raw_id) for raw_id in non_direct])
        rank = list(PORTALS).index(portal)
        conn.executemany("""INSERT INTO jobs(id,title,location,category,remote,url,description,updated_at,kind,region,
                checked_at,source,company,active) VALUES(?,?,?,?,?,?,?,?,?,?,?,'bytedance','字节跳动',1)
            ON CONFLICT(id) DO UPDATE SET title=excluded.title,location=excluded.location,category=excluded.category,
                remote=excluded.remote,url=excluded.url,description=excluded.description,
                updated_at=COALESCE(NULLIF(excluded.updated_at,''),jobs.updated_at),kind=excluded.kind,region=excluded.region,
                checked_at=excluded.checked_at,active=1
                WHERE NOT EXISTS (SELECT 1 FROM job_portal_listings p WHERE p.job_id=excluded.id AND
                    (CASE p.portal WHEN 'campus' THEN 0 WHEN 'experienced' THEN 1 ELSE 2 END) < ?)""",
                [r + (checked, rank) for r in rows])
        if rank:
            # Keep the Chinese listing when two portals advertise the same position.
            conn.executemany('UPDATE jobs SET active=1, checked_at=max(checked_at,?) WHERE id=?',
                             [(checked, r[0]) for r in rows])
        conn.executemany('INSERT OR IGNORE INTO job_portal_listings(portal,job_id) VALUES(?,?)',
                         [(portal, r[0]) for r in rows])
        if snap.complete or non_direct:
            conn.execute("""UPDATE jobs SET active=0 WHERE source='bytedance' AND active=1
                AND NOT EXISTS(SELECT 1 FROM job_portal_listings p WHERE p.job_id=jobs.id)""")
        # An ID can be live in two portals. Never send applicants to a retired portal URL.
        if snap.complete or non_direct:
            base = PORTALS[portal][1] + '/'
            for other, (_, other_url, _) in PORTALS.items():
                if other == portal:
                    continue
                conn.execute("""UPDATE jobs SET url=? || substr(id,length('bytedance:')+1) || ? WHERE source='bytedance' AND active=1
                    AND url LIKE ? AND id IN (SELECT job_id FROM job_portal_listings WHERE portal=?)
                    AND id NOT IN (SELECT job_id FROM job_portal_listings WHERE portal=?)""",
                             (other_url+'/', '' if other=='global' else '/detail', base+'%', other, portal))
        conn.execute("""INSERT OR REPLACE INTO job_sync_runs(source,checked_at,count,error,complete,reported_total,pages,listed_count)
                     VALUES(?,?,?,?,?,?,?,?)""", (portal, checked, seen, snap.note, int(snap.complete), snap.total, snap.pages, len(rows)))
    return {'portal': portal, 'pages': snap.pages, 'seen': seen, 'listed': len(rows), 'reported': snap.total, 'complete': snap.complete, 'note': snap.note}


def sync(portals, max_pages=None, index_path=None):
    def progress(portal, snap):
        if snap.pages == 1 or snap.pages % 10 == 0:
            print(f'{portal}  {snap.pages} pages  {len(snap.rows)}/{snap.total} listings', flush=True)
    reports, snapshots = [], {}
    started = datetime.now(timezone.utc).isoformat()
    for portal in portals:
        snap = fetch_portal(portal, max_pages, progress)
        if index_path:
            snapshots[portal] = snap
        reports.append(store_snapshot(portal, snap, datetime.now(timezone.utc).isoformat()))
    if index_path:
        from .job_catalog import write_index
        write_index(index_path, snapshots, started)
    return reports


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', choices=['bytedance', *PORTALS], action='append', help='Defaults to all three ByteDance portals')
    parser.add_argument('--interval', type=int, default=0, help='Repeat after N seconds (at least 3600)')
    parser.add_argument('--max-pages', type=int, help='Optional smoke-test limit per portal. Default reads to the last public page.')
    parser.add_argument('--write-index', type=Path, help='Export a dated public search index without JDs or user records')
    args = parser.parse_args()
    if args.write_index and (args.source or args.max_pages or args.interval):
        parser.error('--write-index requires one full three-portal run')
    if args.interval and args.interval < 3600 or args.max_pages is not None and args.max_pages < 1:
        parser.error('interval must be at least 3600 and max-pages must be positive')
    init_db()
    portals = list(PORTALS) if not args.source or 'bytedance' in args.source else list(dict.fromkeys(args.source))
    while True:
        reports = sync(portals, args.max_pages, args.write_index)
        print(json.dumps(reports, ensure_ascii=False, indent=2), flush=True)
        if not args.interval:
            break
        time.sleep(args.interval)
    raise SystemExit(0 if all(r['complete'] or r['note']=='已到本次页数上限' for r in reports) else 1)
