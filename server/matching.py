from __future__ import annotations

from typing import Optional

from . import jev
from .intent import topic_overlap
from .project_tags import offer_text, want_text, selected_evidence, tag_list, canonical_tags


def _directional_evidence(seeker, sharer):
    wanted = canonical_tags(seeker.get("learn_tags"))
    if seeker.get("target_mode") == "tags":
        labels = selected_evidence(wanted, sharer)
        return 4 * len(labels), labels
    return topic_overlap(want_text(seeker), offer_text(sharer), wanted, canonical_tags(sharer.get("tags")))


def score_pair(user: dict, candidate: dict, preferred_id: Optional[int] = None) -> dict:
    offer, other_want = offer_text(candidate), want_text(candidate)
    direct, topics = _directional_evidence(user, candidate)
    reverse, reverse_topics = _directional_evidence(candidate, user)
    picked = user.get("target_mode") == "tags"
    if (picked and not direct) or (user.get("target_mode") == "open" and not offer):
        reverse = 0
    open_match = user.get("target_mode") == "open" and bool(offer) and not (direct or reverse)
    city = bool(user.get("prefer_same_city", True) and user.get("city") and user["city"] == candidate.get("city"))
    preferred = preferred_id == candidate["id"]
    score = min(99, min(65, 6 * direct) + min(22, 2 * reverse) + 2 * city + 9 * preferred)
    direction = "mutual" if direct and reverse else "ask" if direct else "offer" if reverse else ""
    if open_match:
        direction = "ask"
        score = 1 + int(city)
        reason = "你选择了“都可以”，可以从对方愿意分享的项目聊起。"
    elif direct:
        if picked:
            reason = f"你选的{'、'.join(topics[:6])}与对方的项目经历相符。"
        else:
            reason = f"你的问题涉及{'、'.join(topics[:2]) or '相近的项目内容'}，可以从对方的这段经历问起。"
        if reverse:
            reason += "你也有对方想了解的项目经历。"
    else:
        reason = "对方想了解的内容与你做过的事相关，可以从你的项目聊起。" if reverse else ""
    return {"candidate_id": candidate["id"], "score": score, "reason": reason, "can_share": offer,
            "wants": other_want, "shared_tags": (topics or reverse_topics)[:8], "direction": direction, "relevant": bool(direct or reverse or open_match)}


SHORTLIST = 8
FIT_LEVELS = [
    "20 分钟聊下来几乎没有可交换的具体经验",
    "只有一点共同话题，帮不了对方推进实习",
    "能认真交换工作流，至少一方能带走一个可执行做法",
    "互补很强：一方缺的正是另一方刚做过的，约下来大概率有用",
]


def _card(person: dict) -> dict:
    return {
        "id": person.get("id"),
        "role": (person.get("role") or "")[:80],
        "city": person.get("city") or "",
        "grade": person.get("grade") or "",
        "experience": offer_text(person)[:400],
        "looking_for": want_text(person)[:400],
        "tags": tag_list(person.get("tags"))[:8],
    }


def _answer(payload: dict, key: str) -> dict:
    answers = payload.get("answers") or {}
    item = answers.get(key) or {}
    return item if isinstance(item, dict) else {}


def _noul(payload: dict, key: str, default: float = 0.5) -> float:
    try:
        return max(0.0, min(1.0, float(_answer(payload, key).get("noul", default))))
    except (TypeError, ValueError):
        return default


def _score_level(payload: dict, key: str, levels: int) -> float:
    raw = _answer(payload, key).get("score")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return 0.5
    top = max(1, levels - 1)
    return max(0.0, min(1.0, value / top))


def _jev_rerank(user: dict, shortlist: list[dict], people: dict[int, dict], preferred_id: Optional[int]) -> list[dict]:
    options = {}
    questions = {}
    for item in shortlist:
        person = people[item["candidate_id"]]
        key = f"p{person['id']}"
        options[key] = (
            f"{person.get('role') or '实习生'}。"
            f"做过：{(person.get('experience') or '')[:120]}。"
            f"想补：{(person.get('looking_for') or '')[:120]}"
        )
        questions[f"fit_{key}"] = {
            "type": "score",
            "instructions": f"If the seeker spent 20 minutes with candidate {key}, how useful would the internship-experience exchange be?",
            "criteria": FIT_LEVELS,
        }
        questions[f"exchange_{key}"] = {
            "type": "noul",
            "instructions": (
                f"Would candidate {key} and the seeker help each other because one can teach what the other wants, "
                "not merely because they share a job title?"
            ),
        }
        questions[f"clone_{key}"] = {
            "type": "noul",
            "instructions": f"Are the seeker and candidate {key} too similar, so the slot would be wasted on a near-duplicate?",
        }
    questions["best"] = {
        "type": "choice",
        "instructions": "Who should get the first match slot for a useful 20-minute internship exchange?",
        "criteria": {
            **options,
            "none": "None of these people would make a useful exchange tonight",
        },
    }
    state = {
        "goal": "Match interns who can swap real project workflow, not lookalike profiles.",
        "seeker": _card(user),
        "candidates": [_card(people[item["candidate_id"]]) for item in shortlist],
    }
    payload = jev.ask(state, questions)
    best = str(_answer(payload, "best").get("choice") or "")
    if best == "none":
        return []
    ranked = []
    for item in shortlist:
        person = people[item["candidate_id"]]
        key = f"p{person['id']}"
        fit = _score_level(payload, f"fit_{key}", len(FIT_LEVELS))
        exchange = _noul(payload, f"exchange_{key}", 0.45)
        clone = _noul(payload, f"clone_{key}", 0.2)
        value = 0.42 * fit + 0.40 * exchange + 0.10 * (1.0 - clone)
        if preferred_id and preferred_id == person["id"]:
            value += 0.08
        if best == key:
            value += 0.12
        score = int(max(62, min(98, round(70 + 28 * max(0.0, min(1.0, value))))))
        ranked.append({
            **item,
            "score": score,
            "reason": "经历互补。" + item["reason"] if exchange >= 0.62 and fit >= 0.55 else item["reason"],
        })
    ranked.sort(key=lambda row: row["score"], reverse=True)
    if best in options:
        winner = int(best[1:])
        ranked.sort(key=lambda row: (row["candidate_id"] != winner, -row["score"]))
    return ranked


def rank_matches(user: dict, candidates: list[dict], preferred_id: Optional[int] = None) -> list[dict]:
    recalled = [score_pair(user, candidate, preferred_id) for candidate in candidates]
    recalled = [item for item in recalled if item["relevant"]]
    recalled.sort(key=lambda item: item["score"], reverse=True)
    if user.get("target_mode") in {"tags", "open"} or not recalled or not jev.configured():
        return recalled
    people = {person["id"]: person for person in candidates}
    shortlist = recalled[:SHORTLIST]
    try:
        reranked = _jev_rerank(user, shortlist, people, preferred_id)
    except Exception:
        return recalled
    return reranked + recalled[SHORTLIST:] if reranked else []
