"""Public job discovery and private application tracking."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from .db import connect
from .job_sources import PORTALS


# A failed source can keep history without advertising old rows as currently recruiting.
RECENT = "julianday(j.checked_at) >= julianday('now', '-7 days')"
PUBLIC = "j.source='bytedance' AND j.active=1 AND " + RECENT


class JobAction(BaseModel):
    saved: Optional[bool] = None
    stage: Optional[Literal['none', 'applied', 'interview', 'offer', 'rejected']] = None


def create_router(current_user):
    router = APIRouter()

    @router.get('/api/jobs')
    def list_jobs(q: str = Query('', max_length=160), category: str = Query('', max_length=60),
                  region: Literal['', 'china', 'asia', 'europe', 'americas', 'other'] = '',
                  kind: Literal['', 'intern', 'campus', 'experienced', 'other'] = '',
                  remote: bool = False, sort: Literal['domestic', 'recent'] = 'domestic',
                  offset: int = Query(0, ge=0), limit: int = Query(24, ge=1, le=100)):
        predicates, values = [PUBLIC], []
        for col, val in [('category', category), ('region', region), ('kind', kind)]:
            if val:
                predicates.append(f'j.{col}=?')
                values.append(val)
        if q.strip():
            predicates.append("instr(lower(j.title || ' ' || j.location || ' ' || j.category || ' ' || j.company),lower(?))>0")
            values.append(q.strip())
        if remote:
            predicates.append('j.remote=1')
        where = ' WHERE ' + ' AND '.join(predicates)
        order = ("(j.region='china') DESC, CASE j.kind WHEN 'intern' THEN 0 WHEN 'campus' THEN 1 ELSE 2 END,"
                 "j.category IN ('AI / 数据','产品 / 设计','技术 / 工程') DESC,"
                 if sort == 'domestic' else '') + 'j.updated_at DESC,j.id'
        with connect() as conn:
            conn.execute('BEGIN')
            total = conn.execute('SELECT COUNT(*) FROM jobs j' + where, values).fetchone()[0]
            # Page narrow IDs before fetching descriptions, including on the last page of a large catalog.
            rows = conn.execute("WITH page AS (SELECT j.id FROM jobs j" + where + ' ORDER BY ' + order +
                " LIMIT ? OFFSET ?) SELECT j.*,COALESCE(e.n,0) experience_count FROM page JOIN jobs j ON j.id=page.id"
                " LEFT JOIN (SELECT company,category,COUNT(*) n FROM job_experiences WHERE status='published' AND kind='work'"
                " GROUP BY company,category) e ON e.company=j.company AND e.category=j.category ORDER BY " + order,
                [*values, limit, offset]).fetchall()
            runs = {r['source']: dict(r) for r in conn.execute(
                "SELECT source,checked_at,count,error,complete,reported_total,pages,listed_count FROM job_sync_runs WHERE source IN (?,?,?)", tuple(PORTALS))}
        sources = []
        for key, (name, url, _) in PORTALS.items():
            run = runs.get(key, {'checked_at': None, 'count': 0, 'error': '', 'complete': 0,
                                 'reported_total': None, 'pages': 0, 'listed_count': 0})
            sources.append({**run, 'source': key, 'name': name, 'url': url})
        return {'jobs': [dict(row) for row in rows], 'total': total, 'sources': sources,
                'next_offset': offset + len(rows) if offset + len(rows) < total else None}

    @router.get('/api/jobs/mine')
    def my_jobs(user=Depends(current_user)):
        with connect() as conn:
            rows = conn.execute(f'SELECT j.*, a.saved, a.stage, {RECENT} AS recent FROM job_actions a JOIN jobs j ON j.id=a.job_id WHERE a.user_id=?', (user['id'],)).fetchall()
        return {'jobs': [dict(row) for row in rows]}

    @router.get('/api/jobs/{job_id}')
    def linked_job(job_id: str):
        with connect() as conn:
            row = conn.execute(f"SELECT j.*, {RECENT} AS recent FROM jobs j WHERE id=? AND source='bytedance'", (job_id,)).fetchone()
        if not row:
            raise HTTPException(404, '这个岗位已移除')
        return dict(row)

    @router.patch('/api/jobs/{job_id}/action')
    def update_action(job_id: str, body: JobAction, user=Depends(current_user)):
        with connect() as conn:
            if not conn.execute("""SELECT 1 FROM jobs j WHERE id=? AND (source='bytedance'
                    OR EXISTS(SELECT 1 FROM job_actions a WHERE a.user_id=? AND a.job_id=j.id))""", (job_id,user['id'])).fetchone():
                raise HTTPException(404, '岗位不存在')
            conn.execute('INSERT OR IGNORE INTO job_actions(user_id,job_id) VALUES(?,?)', (user['id'], job_id))
            if body.saved is not None:
                conn.execute('UPDATE job_actions SET saved=?,updated_at=datetime(\'now\') WHERE user_id=? AND job_id=?', (int(body.saved), user['id'], job_id))
            if body.stage is not None:
                conn.execute('UPDATE job_actions SET stage=?,updated_at=datetime(\'now\') WHERE user_id=? AND job_id=?', (body.stage, user['id'], job_id))
            row = conn.execute('SELECT job_id,saved,stage FROM job_actions WHERE user_id=? AND job_id=?', (user['id'], job_id)).fetchone()
        return dict(row)

    return router
