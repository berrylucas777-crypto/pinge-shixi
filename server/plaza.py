"""Browse one real person per card, within the audience they chose."""
import hashlib
import re
from .employers import prioritize
from .intent import split_intro

from .intent import topic_overlap
from .project_tags import LABEL_GROUP, PATTERNS, canonical_tags, labels_in_text


def anonymous_name(uid):
    suffix = hashlib.blake2s(str(uid).encode(), digest_size=3).hexdigest().upper()
    return "搭子 " + suffix


# Only derive labels from the sentence this audience is already allowed to read.
# No employment verification is implied, and unknown teams remain blank.
EMPLOYERS = ("字节跳动", "抖音", "百度", "完美世界", "掌趣", "作业帮", "用友", "美客多",
             "腾讯", "阿里巴巴", "阿里", "美团", "小红书", "快手", "京东", "网易", "微软", "Soul")
ROLES = ("AI 产品经理", "产品经理", "产品运营", "用户运营", "游戏运营", "数据分析", "算法工程师",
         "前端开发", "后端开发", "研发", "设计", "广告投放", "ERP 实施", "市场营销", "运营", "产品")


def identity(text):
    offer, _ = split_intro(text)
    positions = []
    for sentence in re.split(r"[。；;\n]", offer):
        if re.search(r"想去|想了解|希望加入|求职|目标|未做过|没(?:有)?在|未在|并非|不是|想找|有谁", sentence):
            continue
        companies = [c for c in EMPLOYERS if c.casefold() in sentence.casefold()]
        # Prefer the full name when two names refer to the same source word.
        companies = [c for c in companies if not any(c != other and c in other for other in companies)]
        role = next((r for r in ROLES if r in sentence), "")
        positions.extend({"company":c, "department":"", "role":role} for c in companies)
    return prioritize(list({p["company"]:p for p in positions}.values()))


def browse(conn, uid, name_for_member, before, limit, query="", accepts_job=None):
    # Never select profile columns in the guest branch. A published topic is
    # consent to show that sentence, not a nickname, school or matching tags.
    live = "u.is_seed=0 AND u.email NOT LIKE '%@pingo.local' AND u.id!=:uid"
    if before is not None:
        live += " AND u.id<:before"
    pool = "u.ask_scope='pool' AND u.pool_status='active' AND (trim(u.experience)!='' OR u.tags!='[]')"
    if uid:
        sql = f"""SELECT u.id,t.topic,u.name,u.email,u.experience,u.tags,({pool}) AS member
            FROM users u LEFT JOIN talk_topics t ON t.user_id=u.id
            WHERE {live} AND (t.user_id IS NOT NULL OR ({pool}))"""
    else:
        sql = f"""SELECT u.id,t.topic,0 AS member FROM talk_topics t JOIN users u ON t.user_id=u.id
            WHERE {live}"""
    query_labels = {label for label, pattern in PATTERNS.items() if query and pattern.search(query)}
    needle = query.casefold()
    people = []
    for r in conn.execute(sql + " ORDER BY u.id DESC", {"uid": uid, "before": before}):
        topic = (r["topic"] or "").strip()
        member = bool(r["member"])
        experience = r["experience"].strip() if member else ""
        selected = canonical_tags(r["tags"]) if member else []
        member = bool(experience or selected)
        if not (topic or member):
            continue
        text = " ".join(filter(None, (topic, experience)))
        evidence = " ".join([text, *selected])
        if accepts_job and not accepts_job(topic, " ".join([experience, *selected])):
            continue
        supported, _ = labels_in_text(text)
        if (query and needle not in evidence.casefold() and query_labels.isdisjoint(supported)
                and query_labels.isdisjoint(selected) and not topic_overlap(query, evidence, (), selected)[0]):
            continue
        if len(people) == limit:
            return {"people": people, "next_before": people[-1]["id"]}
        tags = list(dict.fromkeys([*selected, *(label for label in LABEL_GROUP if label in supported)]))
        people.append({"id": r["id"], "name": name_for_member(r) if member else anonymous_name(r["id"]),
                       "topic": topic, "experience": experience, "tags": tags,
                       "scope": "members" if member else "public", "positions": identity(text)})
    return {"people": people, "next_before": None}
