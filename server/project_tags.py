"""The project vocabulary shared by the picker and directional matching."""
import json
import re
from functools import lru_cache

from .intent import split_intro

# Keys are also the saved label. Aliases let a written project description and older profiles match a chip.
GROUPS = {
    "岗位方向": {
        "产品": ("产品经理", "产品实习", "product manager"), "运营": ("operations",),
        "研发": ("开发", "软件工程", "前端", "后端", "全栈", "software engineer"),
        "设计": ("设计师", "交互", "UI/UX"), "算法": ("算法工程",), "数据分析": ("数据分析师", "data analyst"),
        "测试": ("QA", "测试开发"), "市场营销": ("市场推广", "marketing"), "商业分析": ("业务分析", "business analyst"),
        "项目管理": ("项目经理", "PMO"), "客户成功": ("客户运营", "customer success"),
    },
    "业务对象": {
        "B 端": ("B端", "ToB", "B2B", "企业客户"), "C 端": ("C端", "ToC", "B2C", "消费者"),
        "内部团队": ("内部工具", "内部员工"), "开发者": ("开发者平台",), "商家": ("商户",),
        "创作者": ("内容作者",), "政务机构": ("政务",),
    },
    "工作重点": {
        "功能设计": ("功能型", "做功能", "偏功能", "功能规划"), "策略优化": ("策略型", "偏策略", "策略制定", "策略设计", "做策略"),
        "用户研究": ("用研", "用户访谈"), "交互体验": ("交互设计", "体验设计"), "工程实现": ("工程落地", "系统实现"),
        "增长实验": ("增长试验",), "内容运营": ("内容策划",), "平台建设": ("平台搭建", "平台化"),
        "数据洞察": ("漏斗分析", "留存分析"), "商业化": ("变现",), "质量保障": ("质量保证",),
    },
    "技能工具": {
        "AI Agent": ("Agent", "智能体", "多智能体"), "RAG": ("检索增强",), "工作流编排": ("工作流", "workflow"),
        "提示词工程": ("提示词", "prompt engineering"), "大模型应用": ("大模型", "LLM"), "模型评测": ("评测集", "评估集"),
        "多模态": ("VLM",), "前端开发": ("前端", "frontend"), "后端开发": ("后端", "backend"),
        "移动开发": ("iOS", "Android", "移动端开发"), "SQL": ("数据库查询",), "Python": (),
        "数据工程": ("数据仓库", "ETL"), "A/B 测试": ("A/B测试", "AB测试", "A/B test"),
        "推荐算法": ("推荐系统", "搜推"), "原型设计": ("Figma", "Axure"), "云与运维": ("DevOps", "云原生"),
        "信息安全": ("安全工程", "安全审计"),
    },
    "业务场景": {
        "企业 SaaS": ("SaaS",), "电商交易": ("电商",), "内容社区": ("内容平台", "社区产品"),
        "搜索推荐": ("搜索引擎", "搜推"), "广告投放": ("广告平台",), "数据平台": ("数据中台",),
        "协作工具": ("协同办公", "办公软件"), "本地生活": ("到店",), "游戏": ("手游",),
        "教育": ("在线学习",), "金融科技": ("金融产品",), "供应链": ("物流履约",),
        "智能硬件": ("物联网",), "医疗健康": ("数字医疗",), "出海业务": ("出海", "跨境"),
    },
    "项目阶段": {
        "从 0 到 1": ("从0到1", "零到一", "0-1", "0到1"), "需求调研": ("需求访谈",),
        "原型验证": ("概念验证", "可用性测试"), "首次上线": ("MVP上线", "首发上线"),
        "迭代优化": ("持续迭代",), "规模化增长": ("规模化",), "交付落地": ("客户交付",),
        "技术重构": ("系统重构",),
    },
}
LABEL_GROUP = {label: group for group, options in GROUPS.items() for label in options}
MAX_TAGS = 96
# These aliases were offered by the original tag editor.
LEGACY = {"ToB": "B 端", "ToC": "C 端", "Agent": "AI Agent", "开发": "研发", "VLM": "多模态", "安全": "信息安全"}
OFFER_SQL = "(experience!='' OR tags!='[]')"
PROFILE_SQL = f"({OFFER_SQL} OR looking_for!='' OR learn_tags!='[]' OR target_mode='open')"


def tag_list(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            value = re.split(r"[\s,，、/|；;]+", value)
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    return [tag.strip() for tag in value if isinstance(tag, str) and tag.strip()]


def canonical_tags(value):
    return [LEGACY.get(tag, tag) for tag in tag_list(value)]


def offer_text(person):
    return person.get("experience") or person.get("skills") or "、".join(tag_list(person.get("tags")))


def want_text(person):
    return person.get("looking_for") or person.get("wants") or "、".join(tag_list(person.get("learn_tags")))


def _pattern(term):
    pattern = re.escape(term).replace(r"\ ", r"\s*")
    if term[0].isascii() and term[0].isalnum():
        pattern = r"(?<![a-z0-9])" + pattern
    if term[-1].isascii() and term[-1].isalnum():
        pattern += r"(?![a-z0-9])"
    return pattern


PATTERNS = {
    label: re.compile("|".join(_pattern(alias) for alias in (label, *aliases)), re.I)
    for options in GROUPS.values() for label, aliases in options.items()
}
NEGATED = re.compile(r"(?:没(?:有)?|未(?:曾)?|尚未|不(?:太|曾)?|从未|不了解|零)(?:做过|接触过?|用过|涉及|熟悉|负责过?|是|擅长)?\s*$")


@lru_cache(maxsize=512)
def labels_in_text(text):
    experience, question = split_intro(text)
    supported, denied = set(), set()
    for label, pattern in PATTERNS.items():
        if question and pattern.search(question):
            denied.add(label)
        for match in pattern.finditer(experience):
            prefix = experience[max(0, match.start() - 15):match.start()]
            if NEGATED.search(prefix):
                denied.add(label)
            else:
                supported.add(label)
    return frozenset(supported), frozenset(denied - supported)


@lru_cache(maxsize=512)
def _alias_labels(tag):
    return tuple(label for label, pattern in PATTERNS.items() if pattern.fullmatch(tag))


def selected_evidence(wanted, candidate):
    """Any label in a selected group suffices. All selected groups need project evidence."""
    requested = {}
    for value in wanted:
        label = LEGACY.get(value, value)
        requested.setdefault(LABEL_GROUP.get(label, label), []).append(label)
    offered = set()
    for tag in canonical_tags(candidate.get("tags")):
        offered.add(tag)
        if tag not in LABEL_GROUP:
            offered.update(_alias_labels(tag))
    supported, denied = labels_in_text(candidate.get("experience") or candidate.get("skills") or "")
    offered.update(supported)
    offered.difference_update(denied)
    primary, additional = [], []
    for choices in requested.values():
        hits = [tag for tag in choices if tag in offered]
        if not hits:
            return []
        primary.append(hits[0])
        additional.extend(hits[1:])
    return primary + additional
