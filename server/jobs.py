"""Public job discovery and private application tracking."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from .db import connect
from .job_sources import DOMESTIC


class JobAction(BaseModel):
    saved: Optional[bool] = None
    stage: Optional[Literal['none', 'applied', 'interview', 'offer', 'rejected']] = None


def create_router(current_user):
    router = APIRouter()

    @router.get('/api/jobs')
    def list_jobs():
        with connect() as conn:
            rows = conn.execute("""SELECT j.*, COALESCE(e.n,0) experience_count FROM jobs j
                LEFT JOIN (SELECT company,category,COUNT(*) n FROM job_experiences WHERE status='published' GROUP BY company,category) e
                ON e.company=j.company AND e.category=j.category
                WHERE j.active=1 ORDER BY j.updated_at DESC,j.id LIMIT 1000""").fetchall()
            sources = conn.execute('SELECT source, checked_at, count, error, complete FROM job_sync_runs ORDER BY source').fetchall()
        return {'jobs': [dict(row) for row in rows], 'sources': [dict(row, name=DOMESTIC[row['source']][0] if row['source'] in DOMESTIC else row['source'].title()) for row in sources]}

    @router.get('/api/jobs/mine')
    def my_jobs(user=Depends(current_user)):
        with connect() as conn:
            rows = conn.execute('SELECT j.*, a.saved, a.stage FROM job_actions a JOIN jobs j ON j.id=a.job_id WHERE a.user_id=?', (user['id'],)).fetchall()
        return {'jobs': [dict(row) for row in rows]}

    @router.get('/api/jobs/{job_id}')
    def linked_job(job_id: str):
        with connect() as conn:
            row = conn.execute('SELECT * FROM jobs WHERE id=?', (job_id,)).fetchone()
        if not row:
            raise HTTPException(404, '这个岗位已移除')
        return dict(row)

    @router.patch('/api/jobs/{job_id}/action')
    def update_action(job_id: str, body: JobAction, user=Depends(current_user)):
        with connect() as conn:
            if not conn.execute('SELECT id FROM jobs WHERE id=?', (job_id,)).fetchone():
                raise HTTPException(404, '岗位不存在')
            conn.execute('INSERT OR IGNORE INTO job_actions(user_id,job_id) VALUES(?,?)', (user['id'], job_id))
            if body.saved is not None:
                conn.execute('UPDATE job_actions SET saved=?,updated_at=datetime(\'now\') WHERE user_id=? AND job_id=?', (int(body.saved), user['id'], job_id))
            if body.stage is not None:
                conn.execute('UPDATE job_actions SET stage=?,updated_at=datetime(\'now\') WHERE user_id=? AND job_id=?', (body.stage, user['id'], job_id))
            row = conn.execute('SELECT job_id,saved,stage FROM job_actions WHERE user_id=? AND job_id=?', (user['id'], job_id)).fetchone()
        return dict(row)

    return router
