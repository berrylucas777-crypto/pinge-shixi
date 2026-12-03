"""Ship a dated, metadata-only public careers index for new deployments."""
import gzip
import json
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .db import connect
from .job_sources import PORTALS, Snapshot, direct_hire

BUNDLED = Path(__file__).with_name('bytedance-index.json.gz')
HAS_RECENT = ("SELECT 1 FROM job_sync_runs WHERE source IN (?,?,?) AND count>0 "
              "AND julianday(checked_at)>=julianday(?, '-7 days') LIMIT 1")
FIELDS = ('id', 'title', 'cities', 'countries', 'recruit', 'official_category', 'publish_time')


def write_index(path, snapshots, checked):
    if set(snapshots) != set(PORTALS) or any(not s.rows for s in snapshots.values()):
        raise ValueError('三个官网入口都需要有效数据才能导出索引')
    data = {'version': 1, 'checked': checked, 'portals': {}}
    for portal, snap in snapshots.items():
        eligible = [r for _, r in sorted(snap.rows.items()) if direct_hire(r)]
        data['portals'][portal] = {'pages': snap.pages, 'total': snap.total, 'complete': snap.complete, 'note': snap.note,
                                   'omitted': len(snap.rows) - len(eligible) + snap.omitted,
                                   'rows': [[r.get(k) for k in FIELDS] for r in eligible]}
    raw = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
    temp = Path(str(path) + '.tmp')
    temp.write_bytes(gzip.compress(raw, mtime=0))
    temp.replace(path)


def load_if_fresh(path=BUNDLED, now=None):
    """Never replace a newer live scan, or present an old bundled catalog as just verified."""
    from .sync_jobs import store_snapshot
    if os.environ.get('BUNDLED_JOBS', 'true').lower() == 'false' or not path.exists():
        return False
    now = now or datetime.now(timezone.utc)
    params = (*PORTALS, now.isoformat())
    with connect() as conn:
        if conn.execute(HAS_RECENT, params).fetchone():
            return False
    try:
        with gzip.open(path, 'rb') as stream:
            raw = stream.read(32 * 1024 * 1024 + 1)
        if len(raw) > 32 * 1024 * 1024:
            raise ValueError('索引超过大小上限')
        data = json.loads(raw)
        checked = data['checked']
        age = now - datetime.fromisoformat(checked)
        if not timedelta(0) <= age < timedelta(days=7):
            return False
        if data['version'] != 1 or set(data['portals']) != set(PORTALS):
            raise ValueError('索引格式无效')
        with connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            if conn.execute(HAS_RECENT, params).fetchone():
                return False
            for portal in PORTALS:
                part = data['portals'][portal]
                rows = {}
                for fields in part['rows']:
                    if len(fields) != len(FIELDS) or not re.fullmatch(r'[0-9]+', fields[0]) or fields[0] in rows:
                        raise ValueError('岗位行无效')
                    r = dict(zip(FIELDS, fields), description='', requirement='')
                    rows[r['id']] = r
                snap = Snapshot(rows, part['pages'], part['total'], part['complete'], part['note'], part['omitted'])
                store_snapshot(portal, snap, checked, connection=conn)
        return True
    except (OSError, ValueError, KeyError, TypeError, EOFError) as exc:
        logging.getLogger(__name__).warning('跳过无效的公开岗位索引 (%s)', type(exc).__name__)
        return False
