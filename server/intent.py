"""Separate what someone has done from what they would like to learn."""
import re

TOPICS = {
    "SQL": ("sql", "数据库查询"), "数据分析": ("数据分析", "留存", "漏斗", "看板", "分析师"),
    "增长": ("增长", "运营", "投放", "营销", "转化"), "产品": ("产品", "需求", "prd", "排期"),
    "用户研究": ("用户研究", "用研", "访谈", "调研"), "设计": ("设计", "交互", "视觉", "figma"),
    "开发": ("开发", "工程", "全栈", "代码", "后端", "前端", "软件", "编程"),
    "AI": ("算法", "大模型", "模型", "多模态", "ai"), "Agent": ("agent", "智能体"),
    "模型评测": ("评测", "评估集", "评测集"), "实验": ("实验", "a/b", "ab测试"),
    "求职交流": ("求职", "面试", "简历"), "ToB": ("tob", "客户", "商业化"),
    "推荐": ("搜推", "召回", "推荐系统"),
}
WANT = re.compile(r"(?:我)?(?:想(?:知道|问问|问|学|了解|转|换|尝试|去做|找|请教|补|听)|希望|打算转|正在考虑|好奇|请教|寻找)|\b(?:want to|looking to|curious about)\b", re.I)
OFFER = re.compile(r"(?:我)?(?:做过|负责过|擅长|做了|能分享|可以分享|参与过)|\b(?:I built|I worked on)\b", re.I)
QUESTION = re.compile(r"怎么|如何|什么|是否|能不能|多少|哪[些个]|[？?]")
FILLER = re.compile(r"我想|想问|知道|了解|做过|实习生?|每天|日常|工作|请教|这类|这个|主要|怎么|如何|什么|岗位|方向|一个|事情|具体|一下|分享|项目|可以|经验|负责|的是|哪些|招聘|工程师")


def infer_tags(text):
    lowered = (text or "").lower()
    tags = [tag for tag, terms in TOPICS.items() if any(term in lowered for term in terms if term != "ai")]
    if "AI" not in tags and re.search(r"(?<![a-z])(?:ai|genai|openai)(?![a-z])", lowered):
        tags.append("AI")
    return tags


def split_intro(text):
    offer, ask = [], []
    intent = "offer"
    for clause in re.split(r"[，,。；;\n]+", text.strip()):
        clause = clause.strip()
        if not clause:
            continue
        want = WANT.search(clause)
        if want:
            prefix = re.sub(r"(?:但是|而且|并且|但是我|但|也|同时)$", "", clause[:want.start()]).strip()
            if prefix and prefix not in {"我", "自己"}:
                if OFFER.search(prefix) or intent == "offer":
                    offer.append(prefix)
                else:
                    ask.append(prefix)
            request = clause[want.start():]
            # Only switch back for the speaker's own experience, not for “想知道你做过什么”.
            switches = re.search(r"(?:而我|但我|我(?:也|之前|曾经)|同时也|(?<!你)(?<!你们)也)(?=做过|负责过|擅长|参与过)", request[1:])
            if switches:
                cut = 1 + switches.start()
                ask.append(request[:cut])
                offer.append(request[cut:])
                intent = "offer"
            else:
                ask.append(request)
                intent = "ask"
        elif OFFER.search(clause):
            offer.append(clause)
            intent = "offer"
        elif intent == "ask" or QUESTION.search(clause):
            ask.append(clause)
            intent = "ask"
        else:
            offer.append(clause)
    return "，".join(offer), "，".join(ask)


def topic_overlap(question, experience, want_tags=(), offer_tags=()):
    """Use directional topic evidence plus uncommon adjacent characters for unlisted domains."""
    left = set(infer_tags(question)) | set(want_tags)
    right = set(infer_tags(experience)) | set(offer_tags)
    shared = sorted(left & right)

    def words(text):
        tokens = set()
        for value in re.findall(r"[a-z0-9+#/.]+|[\u3400-\u9fff]+", FILLER.sub(" ", text.lower())):
            if value.isascii():
                if len(value) >= 2:
                    tokens.add(value)
            else:
                tokens.update(value[i:i+2] for i in range(len(value)-1))
        return tokens

    common = words(question) & words(experience)
    return len(shared) * 4 + min(4, len(common)), shared
