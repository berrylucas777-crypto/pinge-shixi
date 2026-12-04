"""Author-approved public project notes and non-identifying discussion topics."""
import os
import json
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from .db import connect
from .employers import prioritize
from .project_tags import LABEL_GROUP, PATTERNS

AUTHOR = "王新越"
# Author-provided resume. Company and team names are self-reported.
POSITIONS = prioritize([
    {"company":"抖音", "department":"社交与互动线", "role":"产品经理",
     "body":"参与新用户增长、好友推荐和熟人社交互动，做过邀请链路、互动玩法和产品体验优化。"},
    {"company":"Soul", "department":"群聊业务组 · AI 业务探索线", "role":"AI 产品经理",
     "body":"围绕群聊 AI 的发言时机、群主开关和群组互动做策略设计，整理 badcase 并建立评测集。"},
])
PROJECTS = (
    {"title": "暨了么", "tags": ["AI Agent", "RAG", "内容社区"],
     "body": "做过校园智能助手，把课程资料、课评和办事知识接入检索。", "question": ""},
    {"title": "Soul 群聊 AI 助手", "tags": ["产品", "模型评测", "策略优化"],
     "body": POSITIONS[1]["body"], "question": ""},
    {"title": "妆辩", "tags": ["AI Agent", "电商交易", "原型验证"],
     "body": "在黑客松做过美妆导购原型。", "question": ""},
)

# Frequency of allowlisted tags across 38 initially checked exchange, open-discussion
# or offer rows. One row counts once per tag. No raw quotes or identifiers.
TOPICS = (("AI Agent", 8), ("产品经理", 8), ("电商运营", 7), ("市场营销", 6), ("商业化", 6), ("出海", 4))


def edition(conn, query, uid):
    terms = query.strip().casefold().split()
    evidence = " ".join([AUTHOR, *(str(v) for p in POSITIONS for v in p.values()),
                         *(str(v) for p in PROJECTS for v in p.values())]).casefold()
    if not all(t in evidence or any(p.fullmatch(t) and p.search(evidence) for p in PATTERNS.values()) for t in terms):
        return None
    projects = [p for p in PROJECTS if not terms or all(t in str(p).casefold() for t in terms)]
    # Only the configured author's verified account with a currently published topic
    # accepts invitations. Never guess from a display name or expose their address.
    owner = os.getenv("PLAZA_AUTHOR_EMAIL", "").strip().lower()
    row = conn.execute("""SELECT u.id FROM users u JOIN talk_topics t ON t.user_id=u.id
        WHERE u.email=? AND u.is_seed=0 AND u.email NOT LIKE '%@pingo.local' AND trim(t.topic)!=''""",
        (owner,)).fetchone() if owner else None
    return {"name": AUTHOR, "positions": POSITIONS, "tags":["产品", "AI Agent", "社交", "增长"], "projects": projects, "recipient_id": row[0] if row and row[0] != uid else None,
            "own": bool(row and row[0] == uid)}

ARCHIVE = [{**card, "positions": prioritize(card["positions"])} for card in
           json.loads(Path(__file__).with_name("community_archive.json").read_text(encoding="utf-8"))]


def archive(conn, query):
    hidden = {r[0] for r in conn.execute("SELECT card_id FROM hidden_archive_cards")}
    terms = query.strip().casefold().split()
    def relevant(card):
        text = (card["name"] + " " + card["offer"] + " " + card["seek"] + " " + str(card["positions"])).casefold()
        return all(t in text or any(p.fullmatch(t) and p.search(text) for p in PATTERNS.values()) for t in terms)
    visible = [card for card in ARCHIVE if card["id"] not in hidden and relevant(card)]
    return sorted(visible, key=lambda c: (not c["named_company"], not any(p["company"] != "公司未公开" and "初创" not in p["company"] for p in c["positions"]), not bool(c["offer"]), c["id"]))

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
