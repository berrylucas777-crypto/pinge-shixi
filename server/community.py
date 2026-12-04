"""Author-approved public project notes and non-identifying discussion topics."""
import os
import json
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from .db import connect
from .project_tags import LABEL_GROUP, PATTERNS

AUTHOR = "王新越"
PROJECTS = (
    {"title": "暨了么", "tags": ["AI Agent", "RAG", "内容社区"],
     "body": "在暨南大学做校园智能助手，把课程资料、课评和校园办事知识接入检索，由总控把问题分给不同的智能体。",
     "question": "同学问了一句很模糊的话，你怎么判断该由哪个智能体来接？"},
    {"title": "Soul 群聊 AI 助手", "tags": ["产品", "模型评测", "策略优化"],
     "body": "围绕群聊冷场、跨天后接不上话的问题，整理不合适的 AI 回复并建立评测集，设计何时发言、何时保持安静，也给群主保留开关。",
     "question": "群里没人说话时，你怎么区分需要 AI 接话和大家只是想安静？"},
    {"title": "妆辩", "tags": ["AI Agent", "电商交易", "原型验证"],
     "body": "在黑客松做美妆导购原型，把肤质、价位和风格整理成标签，让不同偏好的智能体比较同一件商品。",
     "question": "几个智能体意见不同时，你怎么让最后的建议对选购真的有用？"},
)

# Frequency of allowlisted tags across 38 initially checked exchange, open-discussion
# or offer rows. One row counts once per tag. No raw quotes or identifiers.
TOPICS = (("AI Agent", 8), ("产品经理", 8), ("电商运营", 7), ("市场营销", 6), ("商业化", 6), ("出海", 4))


def edition(conn, query, uid):
    terms = query.strip().casefold().split()
    projects = [p for p in PROJECTS if all(
        t in " ".join([AUTHOR, p["title"], p["body"], *p["tags"]]).casefold()
        or any(PATTERNS[label].fullmatch(t) for label in p["tags"] if label in LABEL_GROUP)
        for t in terms)]
    if not projects:
        return None
    # Only the configured author's verified account with a currently published topic
    # accepts invitations. Never guess from a display name or expose their address.
    owner = os.getenv("PLAZA_AUTHOR_EMAIL", "").strip().lower()
    row = conn.execute("""SELECT u.id FROM users u JOIN talk_topics t ON t.user_id=u.id
        WHERE u.email=? AND u.is_seed=0 AND u.email NOT LIKE '%@pingo.local' AND trim(t.topic)!=''""",
        (owner,)).fetchone() if owner else None
    return {"name": AUTHOR, "projects": projects, "recipient_id": row[0] if row and row[0] != uid else None,
            "own": bool(row and row[0] == uid)}

ARCHIVE = json.loads(Path(__file__).with_name("community_archive.json").read_text(encoding="utf-8"))


def archive(conn, query):
    hidden = {r[0] for r in conn.execute("SELECT card_id FROM hidden_archive_cards")}
    terms = query.strip().casefold().split()
    def relevant(card):
        text = (card["offer"] + " " + card["seek"]).casefold()
        return all(t in text or any(p.fullmatch(t) and p.search(text) for p in PATTERNS.values()) for t in terms)
    return [card for card in ARCHIVE if card["id"] not in hidden and relevant(card)]

class ArchiveFlag(BaseModel):
    reason: Literal["资料有误", "希望撤下这张卡", "包含隐私"]
    note: str = Field(default="", max_length=300)


class ArchiveDecision(BaseModel):
    hidden: bool


def moderation_router(current_user, data_admin, rate_limit):
    router = APIRouter()
    cards = {c["id"]: c for c in ARCHIVE}

    @router.post("/api/talk/archive/{card_id}/flag")
    def flag(card_id: int, body: ArchiveFlag, user=Depends(current_user)):
        if card_id not in cards:
            raise HTTPException(404, "没有这张历史卡")
        rate_limit(f"archive-flag:{user['id']}", 8, 3600)
        with connect() as conn:
            conn.execute("INSERT INTO archive_flags(card_id,user_id,reason,note) VALUES(?,?,?,?) "
                         "ON CONFLICT(card_id,user_id) DO UPDATE SET reason=excluded.reason,note=excluded.note",
                         (card_id, user["id"], body.reason, body.note.strip()))
        return {"ok": True}

    @router.get("/api/admin/archive-cards")
    def flagged(admin=Depends(data_admin)):
        with connect() as conn:
            hidden = {r[0] for r in conn.execute("SELECT card_id FROM hidden_archive_cards")}
            flags = {}
            for row in conn.execute("SELECT card_id,reason,note FROM archive_flags ORDER BY card_id"):
                flags.setdefault(row[0], []).append({"reason":row[1], "note":row[2]})
            return {"cards":[{**cards[key], "hidden":key in hidden, "flags":flags.get(key, [])}
                             for key in sorted(hidden | flags.keys()) if key in cards]}

    @router.patch("/api/admin/archive-cards/{card_id}")
    def decide(card_id: int, body: ArchiveDecision, admin=Depends(data_admin)):
        if card_id not in cards:
            raise HTTPException(404, "没有这张历史卡")
        with connect() as conn:
            if body.hidden:
                conn.execute("INSERT OR IGNORE INTO hidden_archive_cards VALUES(?)", (card_id,))
            else:
                conn.execute("DELETE FROM hidden_archive_cards WHERE card_id=?", (card_id,))
            conn.execute("DELETE FROM archive_flags WHERE card_id=?", (card_id,))
        return {"ok":True}

    return router
