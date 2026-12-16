"""主题筛选：主流媒体系统性变革（PRD D97）。

设计要点：
* **一次扫描、双层判定**：正则一次扫描同时判定标题与正文，避免 2M 行语料被遍历多遍。
* **归一化只做必要的**：NFKC（全角字母/数字统一）+ 去掉所有空白 + 小写化。
  中文语料里 NFKC 主要影响全角标点与数字，不影响词命中；不做繁简转换（避免误改专名）。
* **长词优先**：交替式按字符长度倒序排列，「融媒体中心」必须先于「融媒」尝试匹配。
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_WHITESPACE = re.compile(r"[\s　 ]+")


# 报纸正文结尾的署名格式（「全媒体记者 张三」）会凭空造出「全媒体」「媒体」「融媒体」三类命中：
# 「全媒体记者」同时含 B2 词「全媒体」和 context 词「媒体」，一篇普通稿件因此被判成融合报道。
# 归一化时直接抹掉这些署名前缀（它们本身不是内容）。
_BYLINE_PREFIXES = (
    "全媒体记者",
    "融媒体记者",
    "本报记者",
    "本刊记者",
    "特约记者",
    "驻站记者",
)


# 版面稿/网页稿尾部常带「来源：XX融媒体中心」「责编：李四」这类署名段。
# 这些段落本身不是报道内容，却会贡献「融媒体中心」「融媒体」等强命中，必须在归一化时抹掉。
_ATTRIBUTION = re.compile(
    r"(?:来源|稿源|供稿|编辑|责编|责任编辑|审核|监制|统筹|来源单位|新闻来源)[:：][^\s。，、]{0,25}"
)


# 网页稿件正文末尾常粘连站点页脚：主办单位、版权声明、ICP 备案、许可证号、举报电话……
# 这些是版式模板，不是报道内容，却会稳定贡献「报业集团」「广电集团」「融媒体」等命中
#（实测 v5 首跑「报业集团」命中 5,859 篇，绝大多数来自页脚「主办：XX报业集团」）。
# 网页正文尾部常拼接站点的「相关阅读/推荐阅读」侧栏，里面会引用**别的**稿件标题。
# 实测南方农村报每篇正文后面都挂着「范以锦:“新闻+政务服务商务”…」这条推荐，
# 于是任何旅游稿都会命中 B 词「新闻+政务」。命中这些标记就从标记处截断（仅当它出现在正文中后段）。
_SIDEBAR_MARKERS = re.compile(
    r"(?:相关阅读|推荐阅读|延伸阅读|猜你喜欢|热门推荐|更多精彩|相关文章|相关新闻)[:：]?"
)


# 这几个标记属于「硬截断」：无论出现在正文哪个位置，后面都不是本篇内容。
_SIDEBAR_STRONG = ("相关阅读", "相关文章", "相关新闻")


def strip_sidebar(text: str, *, min_prefix: int = 300) -> str:
    """从「相关阅读」一类侧栏标记处截断，避免把推荐位的其它稿件标题当正文。

    短正文（数字报常规稿 300–400 字）里侧栏紧跟在正文后，按位置判断会漏，
    故「相关阅读/相关文章/相关新闻」一律硬截断，其余标记只在正文中后段截断。
    """
    if not text:
        return text
    for match in _SIDEBAR_MARKERS.finditer(text):
        if text[match.start() : match.start() + 4] in _SIDEBAR_STRONG:
            return text[: match.start()]
        if match.start() >= min_prefix:
            return text[: match.start()]
    return text


_FOOTER_MARKERS = (
    "版权所有",
    "版权声明",
    "主办单位",
    "主办：",
    "主办:",
    "承办单位",
    "主管单位",
    "未经授权",
    "互联网新闻信息服务许可证",
    "信息网络传播视听节目许可证",
    "ICP备",
    "举报电话",
    "广告热线",
    "技术支持",
)


def strip_footer(text: str) -> str:
    """正文尾部 350 字内出现站点页脚标记时，从该标记处截断。"""
    if not text:
        return text
    tail_start = max(0, len(text) - 350)
    cut_at = -1
    for marker in _FOOTER_MARKERS:
        pos = text.find(marker, tail_start)
        if pos >= 0 and (cut_at < 0 or pos < cut_at):
            cut_at = pos
    return text[:cut_at] if cut_at >= 0 else text


def strip_attribution(text: str) -> str:
    """抹掉「来源：XX」「责编：李四」一类署名段。"""
    return _ATTRIBUTION.sub("", text)


def strip_bylines(text: str) -> str:
    """去掉署名前缀，避免「全媒体记者」制造全媒体/媒体命中。"""
    for prefix in _BYLINE_PREFIXES:
        text = text.replace(prefix, "")
    return text


def normalize(text: str | None) -> str:
    """归一化：NFKC → 空白压成单空格 → 小写。

    空白**不能删**：删掉后「新闻 + 政务」「要素融合 发展新质生产力」这类相邻词会拼成
    `新闻+政务`/`融合发展` 的假命中（v6 初版实测 B/C 层约三成噪声来自此），
    压成单空格既保留词内不匹配，又不影响中文词本身（词表里没有含空格的词）。
    """
    if not text:
        return ""
    value = strip_sidebar(strip_footer(unicodedata.normalize("NFKC", text)))
    value = _WHITESPACE.sub(" ", value)
    return strip_attribution(strip_bylines(value)).lower()


@dataclass(frozen=True)
class Term:
    text: str
    tier: str
    family: str


@dataclass
class Lexicon:
    version: int
    tiers: dict[str, dict[str, Any]]
    terms: list[Term]
    exclude_terms: tuple[str, ...]
    context_terms: tuple[str, ...] = ()
    strong_context: tuple[str, ...] = ()
    weak_terms: tuple[str, ...] = ()
    weak_require: tuple[str, ...] = ()
    pattern: re.Pattern[str] = field(init=False, repr=False)
    term_map: dict[str, Term] = field(init=False, repr=False)
    exclude_pattern: re.Pattern[str] | None = field(init=False, default=None, repr=False)
    context_pattern: re.Pattern[str] | None = field(init=False, default=None, repr=False)

    def __post_init__(self) -> None:
        # 长词优先：正则交替式按长度倒序，保证「融媒体中心」不被「融媒」截断。
        ordered = sorted(self.terms, key=lambda item: len(item.text), reverse=True)
        self.term_map = {item.text.lower(): item for item in ordered}
        self.pattern = re.compile("|".join(re.escape(item.text.lower()) for item in ordered))
        if self.exclude_terms:
            self.exclude_pattern = re.compile(
                "|".join(re.escape(item.lower()) for item in self.exclude_terms)
            )
        if self.context_terms:
            self.context_pattern = re.compile(
                "|".join(re.escape(item.lower()) for item in self.context_terms)
            )


def load_lexicon(path: str | Path) -> Lexicon:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    tiers = {key: dict(value) for key, value in raw["tiers"].items()}
    terms: list[Term] = []
    for tier, spec in tiers.items():
        for item in spec.get("terms") or []:
            terms.append(Term(text=str(item["term"]), tier=tier, family=str(item.get("family") or "")))
    exclude = tuple(str(item) for item in (raw.get("exclude") or {}).get("terms") or ())
    context_spec = raw.get("context") or {}
    context = tuple(str(item) for item in context_spec.get("terms") or ())
    strong = tuple(str(item) for item in context_spec.get("strong") or ())
    weak_spec = raw.get("weak") or {}
    weak_terms = tuple(
        str(item["term"])
        for spec in tiers.values()
        if spec.get("label") == "印记词"
        for item in spec.get("terms") or []
    )
    weak_require = tuple(str(item) for item in weak_spec.get("require_near") or ())
    return Lexicon(
        version=int(raw.get("version") or 1),
        tiers=tiers,
        terms=terms,
        exclude_terms=exclude,
        context_terms=context,
        strong_context=strong or context,
        weak_terms=weak_terms,
        weak_require=weak_require,
    )


@dataclass(frozen=True)
class TopicMatch:
    tier: str
    score: int
    terms: tuple[str, ...]
    families: tuple[str, ...]
    matched_fields: tuple[str, ...]
    thin: bool


def _hits(text: str, lexicon: Lexicon, limit: int = 40) -> set[str]:
    """返回文本里命中的词（去重，最多 limit 个）。"""
    found: set[str] = set()
    if not text:
        return found
    for match in lexicon.pattern.finditer(text):
        found.add(match.group(0))
        if len(found) >= limit:
            break
    return found


def _weak_admitted(
    text: str,
    weak_terms: tuple[str, ...],
    require: tuple[str, ...],
    window: int = 40,
) -> bool:
    """印记词（报业集团/新闻客户端…）是否与「变革动作」就近共现。

    数字报页脚「主办：XX报业集团」、广告「下载 XX 新闻客户端」都只有印记词、没有变革动作；
    而「XX报业集团深化改革」「客户端上线运营」这类真报道，印记词 ±window 字内必有动作词。
    """
    if not text or not weak_terms or not require:
        return False
    for term in weak_terms:
        start = 0
        while True:
            index = text.find(term, start)
            if index < 0:
                break
            segment = text[max(0, index - window) : index + len(term) + window]
            if any(word in segment for word in require):
                return True
            start = index + len(term)
    return False


# 机构名类 B 词：数字报页脚/栏目名里常常只出现一次（如「XX融媒体中心」），
# 一次命中不足以说明这篇稿子在讲它，故要求正文重复 ≥2 次（进标题则不受限）。
_REPEAT_REQUIRED = ("融媒体", "融媒体中心", "县级融媒体", "县级融媒体中心", "全媒体")


def _requires_repeat(term: str) -> bool:
    return any(key in term for key in _REPEAT_REQUIRED)


def _near_context(
    text: str,
    terms: tuple[str, ...],
    word: str,
    window: int = 60,
    exclude: tuple[str, ...] = (),
) -> bool:
    """判断某个词附近（±window 个字符）是否出现**独立**的媒体主体词。

    两个坑：
    * 「融合发展/深度融合」在任何行业稿里都高频，全文层面共现太宽松，必须限定附近；
    * 「融媒体中心」「县级融媒体」本身包含 context 词「融媒体」「媒体」，若不做排除，
      一句话提到机构名就会自证共现。这里把「是命中词子串（或包含命中词）」的 context 词滤掉。
    """
    if not text or not terms:
        return False
    blockers = (word, *exclude)
    usable = tuple(
        t for t in terms if all(t not in other and other not in t for other in blockers)
    )
    if not usable:
        return False
    start = text.find(word)
    while start >= 0:
        window_text = text[max(0, start - window) : start + len(word) + window]
        if any(term in window_text for term in usable):
            return True
        start = text.find(word, start + 1)
    return False


_MASTHEAD_TITLE = re.compile(r"^[一-龥]{2,6}(?:日报|晚报|早报|时报|商报|都市报|晨报|周报)$")


def _is_masthead_title(title_norm: str) -> bool:
    """版面报头/媒体名标题（「张掖日报」「人民日报」）不是报道。"""
    return bool(title_norm and _MASTHEAD_TITLE.match(title_norm))


def classify(
    lexicon: Lexicon,
    title: str | None,
    body: str | None,
    *,
    thin_threshold: int = 200,
) -> TopicMatch | None:
    """对一篇稿件分层。未入选（与本题无关）时返回 None。

    分层顺序：A（政策原词）→ B（融合实践词，标题命中或正文 ≥2 词）→ B2（泛用词，需共现且 ≥2 词/进标题）→ C（操作层词汇，需共现且 ≥3 词/进标题）。
    """
    title_norm = normalize(title)
    body_norm = normalize(body)

    if _is_masthead_title(title_norm):
        return None

    title_hits = _hits(title_norm, lexicon)
    body_hits = _hits(body_norm, lexicon)
    terms: set[str] = title_hits | body_hits
    if not terms:
        return None

    if lexicon.exclude_pattern is not None and title_norm and lexicon.exclude_pattern.search(title_norm):
        # 招聘/讣告/寻人一类版面稿不是报道；A 词同时出现时按真报道处理。
        if not any(lexicon.term_map[key].tier == "A" for key in terms):
            return None

    matched_fields: list[str] = []
    if title_hits:
        matched_fields.append("title")
    if body_hits:
        matched_fields.append("body")

    tiers = {key: lexicon.term_map[key].tier for key in terms}
    in_title = set(title_hits)

    context_hit = bool(
        lexicon.context_pattern is not None
        and lexicon.context_pattern.search(f"{title_norm}{body_norm}")
    )

    a_hits = {key for key, value in tiers.items() if value == "A"}
    weak_hits = {key for key, value in tiers.items() if value == "WEAK"}
    b_hits = {key for key, value in tiers.items() if value == "B"}
    b2_hits = {key for key, value in tiers.items() if value == "B2"}
    c_hits = {key for key, value in tiers.items() if value == "C"}

    if a_hits:
        tier = "A"
        effective = a_hits
        base = int(lexicon.tiers["A"].get("score") or 100)
    elif b_hits and (
        b_hits & in_title
        or any(
            (not _requires_repeat(key) or body_norm.count(key) >= 2)
            and _near_context(body_norm, lexicon.context_terms, key, exclude=tuple(b_hits))
            for key in b_hits
        )
    ):
        # v6（D103）：B 词进标题、或正文命中且**重复 ≥2 次**并 ±60 字内有媒体主体词。
        # v5 曾取消「正文重复 ≥2 次」，结果数字报页脚/栏目名一次命中就入选，B 层精度掉到约 5 成；
        # 恢复该条后「融媒体中心」这类机构名只有在正文里反复出现（真正在讲这家机构/这项业务）才计入。
        tier = "B"
        effective = b_hits
        base = int(lexicon.tiers["B"].get("score") or 70)
    elif (
        b2_hits
        and context_hit
        and (b2_hits & in_title or len(b2_hits) >= 2)
        and any(
            body_norm.count(key) >= 2
            and _near_context(body_norm, lexicon.strong_context, key, exclude=tuple(b2_hits))
            for key in b2_hits
        )
    ):
        # B2 是泛用词（融合发展/深度融合/全媒体），必须同时有媒体主体词共现且命中 ≥2 次或进标题。
        tier = "B"
        effective = b2_hits
        base = int(lexicon.tiers["B2"].get("score") or 55)
    elif weak_hits and (
        _weak_admitted(title_norm, lexicon.weak_terms, lexicon.weak_require)
        or _weak_admitted(body_norm, lexicon.weak_terms, lexicon.weak_require)
    ):
        # v6（D103）：印记词单独不入选，必须与改革动作就近共现。实测 v5 里 8,185 条 B 层
        # 只由「报业集团/传媒集团/广电集团/新闻客户端」命中，多为数字报页脚与下载广告。
        # 即便通过动作词门槛，这类稿仍以「集团/客户端名称顺带出现」为主，故单列 W 层，
        # 不污染 A/B/C 的语义强度（研究者可按需纳入或排除）。
        tier = "W"
        effective = weak_hits
        base = int(lexicon.tiers["WEAK"].get("score") or 65)
    elif (
        c_hits
        and (c_hits & in_title or len(c_hits) >= 2)
        and any(
            _near_context(body_norm, lexicon.strong_context, key, exclude=tuple(c_hits))
            for key in c_hits
        )
    ):
        tier = "C"
        effective = c_hits
        base = int(lexicon.tiers["C"].get("score") or 30)
    else:
        return None

    # 词按「层级 + 长度」排序，便于人工核对时先看强词。
    order = {"A": 0, "B": 1, "B2": 2, "WEAK": 3, "C": 4}
    ordered_terms = sorted(
        effective,
        key=lambda key: (order.get(lexicon.term_map[key].tier, 9), -len(key)),
    )
    families = sorted({lexicon.term_map[key].family for key in effective if lexicon.term_map[key].family})
    count_same = len(effective)
    if tier == "A":
        score = base
    elif tier == "B":
        score = base + min(count_same, 4) * 10
    else:
        score = base + min(count_same, 6) * 5

    return TopicMatch(
        tier=tier,
        score=min(score, 255),
        terms=tuple(ordered_terms),
        families=tuple(families),
        matched_fields=tuple(matched_fields),
        thin=len(body_norm) < thin_threshold,
    )
