"""Editorial display priority for an individual's self-reported employers."""

# A product display choice, independent of matching relevance or verification.
# Equal priority preserves the supplied order. Unnamed employers stay unnamed.
TIERS = (
    ("字节跳动", "字节", "抖音", "TikTok", "ByteDance", "腾讯", "Tencent", "阿里巴巴", "阿里", "Alibaba"),
    ("百度", "Baidu", "美团", "京东", "网易", "快手", "小红书", "拼多多",
     "微软", "Microsoft", "Google", "谷歌", "Apple", "苹果", "Amazon", "亚马逊", "Meta"),
    ("完美世界", "美客多", "Mercado Libre", "用友", "作业帮", "Soul"),
    ("掌趣",),
)
PRIORITY = {name.casefold(): len(TIERS) - index for index, names in enumerate(TIERS) for name in names}


def prioritize(positions):
    """Move the best-known supplied employer first, keeping each position intact."""
    return sorted(positions, key=lambda p: -PRIORITY.get(p.get("company", "").strip().casefold(), 0))
