"""F4 供方词典（task-19 步骤 1）：10 家先验供方 + 别名表 + 控制集团归属 + 部署语义词。

词典落盘 `outputs/F4/provider_lexicon.json`，含规范化结构的 sha256（不含 generated_at，
保证词典指纹可复现）。
口径要点：
- 别名最长优先匹配；**不设**"阿里""微信"等高频歧义短别名（会撞阿里山/个人号）。
- 部署语义词只保留**供给关系专用动词**：`部署`/`采用`/`合作`/`携手` 等泛动词不入表——
  它们在中国新闻文体里大量用于"党中央部署改革任务""采用某做法"，会把噪声整批带进来（v1 实测
  5,825 条 `部署` 命中中绝大多数与供方无关）。强动词保留"部署上线/完成部署/私有化部署"等复合式。
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F4"

PROVIDERS = [
    {
        "provider_key": "bytedance",
        "provider_name": "字节跳动",
        "aliases": ["字节跳动", "抖音", "Douyin", "抖音电商", "巨量引擎", "飞书"],
        "control_group_id": "CG_BYTE",
        "control_group_name": "字节系",
        "ownership_note": "字节跳动自有；抖音/巨量引擎/飞书为其产品线",
        "prior_count_basis": "先验已确认有量（Lead 全库探针）",
    },
    {
        "provider_key": "alibaba",
        "provider_name": "阿里巴巴",
        "aliases": ["阿里巴巴", "阿里云", "钉钉", "Aliyun", "通义千问"],
        "control_group_id": "CG_ALI",
        "control_group_name": "阿里系",
        "ownership_note": "阿里云/钉钉/通义千问为阿里巴巴集团产品；不含蚂蚁集团（独立主体）",
        "prior_count_basis": "先验已确认有量",
    },
    {
        "provider_key": "huawei",
        "provider_name": "华为",
        "aliases": ["华为", "华为云", "Huawei"],
        "control_group_id": "CG_HUAWEI",
        "control_group_name": "华为",
        "ownership_note": "华为主体（含华为云）",
        "prior_count_basis": "先验已确认有量",
    },
    {
        "provider_key": "tencent",
        "provider_name": "腾讯",
        "aliases": ["腾讯", "腾讯云", "Tencent"],
        "control_group_id": "CG_TENCENT",
        "control_group_name": "腾讯系",
        "ownership_note": "腾讯云为腾讯产品线；不含微信个人生态",
        "prior_count_basis": "先验已确认有量",
    },
    {
        "provider_key": "iflytek",
        "provider_name": "科大讯飞",
        "aliases": ["科大讯飞", "讯飞", "iFlytek"],
        "control_group_id": "CG_IFLYTEK",
        "control_group_name": "讯飞",
        "ownership_note": "科大讯飞自有",
        "prior_count_basis": "先验已确认有量",
    },
    {
        "provider_key": "baidu",
        "provider_name": "百度",
        "aliases": ["百度", "百度智能云", "文心一言", "Baidu"],
        "control_group_id": "CG_BAIDU",
        "control_group_name": "百度",
        "ownership_note": "百度自有（含百度智能云/文心一言）",
        "prior_count_basis": "先验已确认有量",
    },
    {
        "provider_key": "h3c",
        "provider_name": "新华三",
        "aliases": ["新华三", "H3C"],
        "control_group_id": "CG_H3C",
        "control_group_name": "新华三",
        "ownership_note": "新华三技术有限公司（紫光系）",
        "prior_count_basis": "先验已确认有量",
    },
    {
        "provider_key": "chuanbo",
        "provider_name": "传播大脑",
        "aliases": ["传播大脑", "传播大脑科技"],
        "control_group_id": "CG_CHUANBO",
        "control_group_name": "传播大脑",
        "ownership_note": "传播大脑科技（浙江日报报业集团控股）；省内媒体技术底座，可能同时是同行供给方",
        "prior_count_basis": "先验已确认有量",
    },
    {
        "provider_key": "xinhua_zhiyun",
        "provider_name": "新华智云",
        "aliases": ["新华智云", "新华智云科技"],
        "control_group_id": "CG_XHZY",
        "control_group_name": "新华智云",
        "ownership_note": "新华智云（新华社技术局/新华网与阿里合资背景）；单列，HHI 需做与阿里系合并的敏感性",
        "prior_count_basis": "先验已确认有量",
    },
    {
        "provider_key": "tianmu",
        "provider_name": "天目蓝云",
        "aliases": ["天目蓝云", "天目云"],
        "control_group_id": "CG_TIANMU",
        "control_group_name": "天目蓝云",
        "ownership_note": "天目蓝云（浙江广电集团技术平台）；省域平台，可能兼作同行供给方",
        "prior_count_basis": "先验已确认有量",
    },
]

DEPLOY_VERBS = {
    "deployed": ["上线运行", "正式上线", "上线", "接入", "启用", "投入使用", "引入",
                 "部署上线", "完成部署", "私有化部署", "本地化部署"],
    "operating": ["正式运行", "稳定运行", "投入运行", "常态化运行"],
    "signed": ["签订战略合作协议", "签署战略合作协议", "达成战略合作", "签约", "签订", "签署",
               "采购", "中标", "战略合作"],
    "joint_rnd": ["联合研发", "共同研发", "合作研发", "联合打造", "共同打造", "联合成立",
                  "联合发布", "联合建设", "共建"],
}

# 噪声规则（硬性）：文档层面按 title 判定，段落层面按他行业/活动判定。
NOISE_TITLE = {
    "ad_or_market": ["广告", "软文", "招商", "加盟", "品牌合作", "推广", "营销"],
    "recruit": ["招聘", "诚聘", "招贤", "岗位", "简历", "应聘", "人才引进"],
    "stock": ["股价", "涨停", "跌停", "收盘", "开盘", "市值", "财报", "营收", "净利润", "招股", "IPO", "融资"],
    "expo_or_forum": ["展会", "博览会", "展台", "展览", "发布会", "论坛", "峰会", "颁奖", "评选", "大会"],
    "academic": ["论文", "学报", "期刊", "学术", "课题组", "实验"],
}
NOISE_OTHER_SECTOR = [
    "政务云", "智慧城市", "银行", "医院", "学校", "大学", "学院", "教育局", "公安", "税务",
    "电网", "酒店", "景区", "汽车", "物流", "工厂", "制造业", "煤矿", "农业", "保险", "证券",
]


def canonical_json() -> str:
    payload = {
        "providers": [
            {
                "provider_key": p["provider_key"],
                "provider_name": p["provider_name"],
                "aliases": p["aliases"],
                "control_group_id": p["control_group_id"],
            }
            for p in PROVIDERS
        ],
        "deploy_verbs": DEPLOY_VERBS,
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def lexicon_sha256() -> str:
    return hashlib.sha256(canonical_json().encode("utf-8")).hexdigest()


def provider_pattern() -> str:
    aliases = sorted({a for p in PROVIDERS for a in p["aliases"]}, key=len, reverse=True)
    return "|".join(aliases)


def verb_pattern() -> str:
    return "|".join(sorted({v for vs in DEPLOY_VERBS.values() for v in vs}, key=len, reverse=True))


def alias_to_provider() -> dict[str, str]:
    return {a: p["provider_key"] for p in PROVIDERS for a in p["aliases"]}


def write_lexicon(path: Path | None = None) -> tuple[Path, str]:
    path = path or (OUT / "provider_lexicon.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    sha = lexicon_sha256()
    doc = {
        "lexicon_version": "f4_provider_lexicon_v2",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "n_providers": len(PROVIDERS),
        "n_aliases": len(alias_to_provider()),
        "provider_pattern": provider_pattern(),
        "verb_pattern": verb_pattern(),
        "lexicon_sha256": sha,
        "sha256_basis": "sha256(canonical_json(providers[provider_key,provider_name,aliases,control_group_id],deploy_verbs))",
        "providers": PROVIDERS,
        "deploy_verbs": DEPLOY_VERBS,
        "noise_title": NOISE_TITLE,
        "noise_other_sector": NOISE_OTHER_SECTOR,
        "notes": [
            "别名按最长优先匹配；不设“阿里”“微信”等高频歧义短别名",
            "部署语义词为供给关系专用复合动词，不含泛“部署”“采用”“合作”（v1 实测泛动词噪声占 90%+）",
            "天目蓝云/传播大脑 为省域平台，可能同时是同行供给方（direction 判定需机构名同段）",
            "新华智云为新华社×阿里合资背景，HHI 需与阿里系合并做敏感性对照",
        ],
    }
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    return path, sha


if __name__ == "__main__":
    p, sha = write_lexicon()
    print(f"lexicon -> {p}")
    print(f"n_providers={len(PROVIDERS)} alias_count={len(alias_to_provider())} sha256={sha}")
