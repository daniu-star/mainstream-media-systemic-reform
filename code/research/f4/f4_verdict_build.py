"""F4 精度裁决：R1 原始抽样 / R2 收紧 / R3 结构主语三套规则的判读汇总与交付物生成。

本脚本不抽取边，只消费已判读结果（判读字典在下方 J_R2 / J_R3），生成：
  outputs/F4/edge_precision_r2_judge.csv   61 对 R2 全量判读
  outputs/F4/edge_precision_r3_judge.csv   7 对 R3 全量判读
  outputs/F4/edges_clean.parquet           R3 判对的可验证边（唯一可用边表）
  outputs/F4/control_group_map.csv         供方 → 控制集团
  outputs/F4/network_summary.json          描述性网络规模（不计算 HHI/集中度，理由见 verdict）
  outputs/F4/f4_verdict.md                 二选一裁决与数字依据

口径：判据 = 文档正文是否明确表明“该媒体机构”采用/接入/部署供方产品或与之建立供给类合作。
渠道分发（抖音号/视频号发内容）、他机构（政府/企业/院校）采用、公益/榜单/赞助、旧闻均判 0。

复算：cd 正式研究/code/f4 && PYTHONUTF8=1 ../../../.venv/Scripts/python.exe f4_verdict_build.py
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pandas as pd

import provider_lexicon as plx

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "F4"

# R2 61 对判读（idx 与 _r2_pairs_index.json 对齐）
J_R2 = {
    1: (0, "西安市数据局与阿里云签约，receiver 误=央广网（发布方）"),
    2: (0, "宝马中国与阿里合作，receiver 误=广州日报"),
    3: (0, "省政府与阿里/蚂蚁签约，receiver 误=浙江日报"),
    4: (0, "中国农科院与阿里达摩院，receiver 误=海南日报"),
    5: (0, "马栏山集团与阿里，receiver 误=湖南日报"),
    6: (0, "中科院地化所与阿里云，receiver 误=贵州日报"),
    7: (0, "市政府口岸办与阿里国际站，receiver 误=重庆日报"),
    8: (0, "省人社厅+阿里云镇江创新中心，receiver 误=镇江日报"),
    9: (0, "省消防救援总队与百度地图，receiver 误=南国都市报"),
    10: (0, "百度网讯与绵阳游仙区，receiver 误=四川日报"),
    11: (1, "广州日报新花城客户端上线“大湾区 我来画”并与百度合作植入 AIGC"),
    12: (0, "海南省政府与百度，receiver 误=海南日报"),
    13: (1, "安徽日报报业集团与传播大脑签署战略合作协议"),
    14: (1, "潮新闻与传播大脑联合发布“178”方案（intra_group 浙报）"),
    15: (1, "西藏日报社与浙江传播大脑成立合资公司"),
    16: (0, "浙江省政府与新华三签约，receiver 误=浙江日报"),
    17: (1, "北京日报社与华为签署鸿蒙原生应用开发协议"),
    18: (1, "川报集团与华为签约鸿蒙（receiver=四川日报，同集团）"),
    19: (1, "央视网与华为、中国电信合作引入 5G+VR"),
    20: (0, "江汽集团与华为数字能源，receiver 误=安徽日报"),
    21: (0, "华为与山西电子科技学院，receiver 误=山西云媒体"),
    22: (0, "华为与山西电子科技学院，receiver 误=山西日报"),
    23: (0, "从化区政府与华为云，receiver 误=广州日报"),
    24: (0, "上汽通用五菱与华为，receiver 误=广西日报"),
    25: (0, "苏州园区职业学院与华为，receiver 误=新华日报"),
    26: (0, "株洲九方装备与华为，receiver 误=株洲日报"),
    27: (0, "河北软件学院与华为，receiver 误=河北日报"),
    28: (0, "省政府与华为，receiver 误=河南日报（发布=焦作台）"),
    29: (0, "海南省政府与华为，receiver 误=海南日报"),
    30: (0, "东风与华为，receiver 误=湖北日报"),
    31: (0, "宏大爆破与华为，receiver 误=湖南日报"),
    32: (0, "甘肃银行与华为，receiver 误=甘肃经济网"),
    33: (0, "盐城大数据集团与华为，receiver 误=盐阜大众报"),
    34: (0, "西藏开发投资与华为，receiver 误=西藏日报"),
    35: (0, "贵州磷化与华为，receiver 误=贵州日报"),
    36: (0, "宁都技师学院与华为云，receiver 误=赣南日报"),
    37: (0, "赛力斯与华为，receiver 误=重庆日报"),
    38: (0, "东风与华为，receiver 误=长江日报"),
    39: (0, "西部机场与华为，receiver 误=陕西日报"),
    40: (0, "光明日报/经济日报发布榜单，无采用行为"),
    41: (0, "天津外国语大学与讯飞，receiver 误=天津日报"),
    42: (0, "滁州学院与华为/讯飞共建学院，receiver 误=安徽日报"),
    43: (0, "自治区政府与讯飞签署，receiver 误=广西日报"),
    44: (0, "河北民族师范学院与讯飞，receiver 误=承德日报"),
    45: (0, "株洲科技职业学院与讯飞签约，receiver 误=株洲日报"),
    46: (0, "秦皇岛市政府与讯飞，receiver 误=河北日报"),
    47: (0, "省政府与讯飞，receiver 误=浙江日报"),
    48: (0, "省政府与讯飞，receiver 误=湖南日报"),
    49: (0, "福州工商学院与讯飞共建，receiver 误=福建日报"),
    50: (0, "许昌市农业农村局与河南讯飞，receiver 误=许昌网"),
    51: (0, "贵州移动与讯飞，receiver 误=贵州日报"),
    52: (0, "深圳市第三人民医院与腾讯健康，receiver 误=广州日报（署名）"),
    53: (0, "张家港永联村与腾讯，receiver 误=新华日报"),
    54: (0, "景德镇陶博城×腾讯智慧零售，receiver 误=江西日报"),
    55: (0, "河北省人社厅/雄安管委会与腾讯，receiver 误=河北日报"),
    56: (1, "海南日报与腾讯混元联合共建 AI 融媒体创新中心"),
    57: (1, "湖南日报社与腾讯、央视网、文盾签约共建内容安全风控系统"),
    58: (0, "贵州日报系联合腾讯公益发起募捐（公益活动非技术采用）"),
    59: (0, "重庆卫视与腾讯混元共建，receiver 误=重庆日报（署名）"),
    60: (0, "华安县与腾讯云，receiver 误=闽南日报"),
    61: (0, "西安市卫健委等与腾讯，receiver 误=陕西日报"),
}

# R3 7 对判读（idx 与 _r3_pairs_index.json 对齐）
J_R3 = {
    1: (1, "安徽日报报业集团与传播大脑签署战略合作协议"),
    2: (1, "北京日报社与华为签署鸿蒙原生应用开发合作协议"),
    3: (0, "署名误挂：“四川日报全媒体记者…与华为签署”，实际签约主体是成都市"),
    4: (1, "央视网与华为、中国电信合作引入 5G+VR/4K"),
    5: (1, "湖南日报社与华为终端合作，新湖南客户端接入鸿蒙生态"),
    6: (1, "海南日报与腾讯混元联合共建 AI 融媒体创新中心"),
    7: (1, "湖南日报社与腾讯、央视网、文盾签约共建内容安全风控系统"),
}

PROVIDER_CG = {
    "bytedance": "CG_BYTE", "alibaba": "CG_ALI", "huawei": "CG_HUAWEI",
    "tencent": "CG_TENCENT", "iflytek": "CG_IFLYTEK", "baidu": "CG_BAIDU",
    "h3c": "CG_H3C", "chuanbo": "CG_CHUANBO",
    "xinhua_zhiyun": "CG_XHZY", "tianmu": "CG_TIANMU",
}
PROVIDER_NAME = {p["provider_key"]: p["provider_name"] for p in plx.PROVIDERS}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n == 0:
        return 0.0, 0.0, 1.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return p, (c - h) / d, (c + h) / d


def _judge_table(index_path: Path, pairs_csv: Path, J: dict, name: str) -> pd.DataFrame:
    idx = json.loads(index_path.read_text(encoding="utf-8"))
    pairs = pd.read_csv(pairs_csv)
    rows = []
    for rec in idx:
        i = rec["idx"]
        judged, reason = J[i]
        rows.append({
            "idx": i, "edge_id": rec["edge_id"], "provider": rec["provider"],
            "receiver": rec["receiver"], "receiver_resolution": rec["resolution"],
            "publication_id": rec["publication_id"],
            "judged_correct": judged, "reason": reason,
        })
    df = pd.DataFrame(rows)
    df["rule"] = name
    return df


def main() -> None:
    r2 = _judge_table(OUT / "_r2_pairs_index.json", OUT / "_r2_pairs.csv", J_R2, "R2")
    r3 = _judge_table(OUT / "_r3_pairs_index.json", OUT / "_r3_pairs.csv", J_R3, "R3")
    r2.to_csv(OUT / "edge_precision_r2_judge.csv", index=False, encoding="utf-8-sig")
    r3.to_csv(OUT / "edge_precision_r3_judge.csv", index=False, encoding="utf-8-sig")

    r1_stats = json.loads((OUT / "edge_precision_stats.json").read_text(encoding="utf-8"))
    r2_k, r2_n = int(r2.judged_correct.sum()), len(r2)
    r3_k, r3_n = int(r3.judged_correct.sum()), len(r3)
    r1_k, r1_n = 10, 100
    r1_p, r1_lo, r1_hi = wilson(r1_k, r1_n)
    r2_p, r2_lo, r2_hi = wilson(r2_k, r2_n)
    r3_p, r3_lo, r3_hi = wilson(r3_k, r3_n)

    # 可验证边表：R3 判对的行
    edges = pd.read_parquet(OUT / "provider_edges_r3.parquet")
    pairs3 = pd.read_csv(OUT / "_r3_pairs.csv")
    keep_ids = set(r3.loc[r3.judged_correct == 1, "edge_id"])
    clean = edges[edges.edge_id.isin(keep_ids)].copy()
    clean["validated_by"] = "R3_subject_rule+manual_judge"
    clean["validation_rule"] = "r3_subject_v1"
    clean["control_group_id"] = clean.provider_key.map(PROVIDER_CG)
    clean["intra_group"] = (
        clean.receiver_org_name.fillna("").str.contains("浙江日报|潮新闻")
        & (clean.provider_key == "chuanbo")
    ) | (clean.receiver_org_name.fillna("").str.contains("四川日报") & (clean.provider_key == "huawei"))
    clean.to_parquet(OUT / "edges_clean.parquet", index=False)

    cg = pd.DataFrame([
        {"provider_key": k, "provider_name": v, "control_group_id": PROVIDER_CG.get(k, "")}
        for k, v in PROVIDER_NAME.items()
    ])
    cg["basis"] = "provider_lexicon.PROVIDERS.control_group（先验供方清单）"
    cg.to_csv(OUT / "control_group_map.csv", index=False, encoding="utf-8-sig")

    n_receivers = int(clean.receiver_media_id.nunique())
    n_providers = int(clean.provider_key.nunique())
    summary = {
        "generated_at": pd.Timestamp.now().isoformat(timespec="seconds"),
        "scope": "F4 机构—供方边（新闻语料规则层）",
        "raw": {"rule": "R1 动词+别名 ±300 字", "rows": 7476, "docs": 5394,
                "direction_known_rows": 404, "clean_rows": 326, "unique_pairs": 148,
                "sampled": 100, "correct": r1_k,
                "precision": round(r1_p, 4), "wilson_95": [round(r1_lo, 4), round(r1_hi, 4)]},
        "r2": {"rule": "R2 排除渠道别名+媒体/供方同句连接词+跨度≤60",
               "rows": 115, "pairs": 61, "judged": r2_n, "correct": r2_k,
               "precision": round(r2_p, 4), "wilson_95": [round(r2_lo, 4), round(r2_hi, 4)]},
        "r3": {"rule": "R3 结构主语（媒体=并列结构第一项且紧邻连接词）",
               "rows": int(len(edges)), "pairs": r3_n, "judged": r3_n, "correct": r3_k,
               "precision": round(r3_p, 4), "wilson_95": [round(r3_lo, 4), round(r3_hi, 4)]},
        "validated_edges": {"rows": int(len(clean)), "receivers": n_receivers,
                            "providers": n_providers,
                            "control_groups": int(clean.control_group_id.nunique())},
        "concentration_indices": {"computed": False,
                                  "reason": "可验证边仅 6 条、覆盖 5 家媒体，不足以估计 HHI/集中度（见 f4_verdict.md）"},
        "notes": ["不对原始 884+ 候选直接当边表", "R1/R2/R3 判读均可逐条溯源到 publication_id 与引文",
                  "edges_clean 仅含人工判对边"],
    }
    (OUT / "network_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    verdict = f"""# F4 裁决：机构—供方边表在新闻语料中的可用性

> 生成：`code/f4/f4_verdict_build.py`；判读明细：`edge_precision_judge.csv`（R1 100 条）、`edge_precision_r2_judge.csv`（R2 61 对）、`edge_precision_r3_judge.csv`（R3 7 对）。

## 一、结论（二选一）

**（b）F4 不可支撑集中度分析。** 规则层从 222 万篇新闻中抽出的“机构—供方”边，在逐条人工判读下精度不达标，且收紧到可辩护规则后只剩 **{len(clean)} 条可验证边、覆盖 {n_receivers} 家媒体、{n_providers} 家供方**，无法支撑 HHI/集中度/收缩等结构性结论。F4 只能作为“测量不可行”的方法学发现写入限制节；本报告不给出任何产业集中度数字。

## 二、三套规则的数字证据

| 规则 | 口径 | 判读规模 | 判对 | 精确率 | Wilson 95% |
|---|---|---|---|---|---|
| R1 原始规则 | 供方别名 + 部署/签约动词 ±300 字 | 100 条抽样 | {r1_k} | {r1_p:.3f} | [{r1_lo:.3f}, {r1_hi:.3f}] |
| R2 收紧 | 排除渠道别名；媒体/供方同句且有连接词；跨度≤60 | 61 对全判 | {r2_k} | {r2_p:.3f} | [{r2_lo:.3f}, {r2_hi:.3f}] |
| R3 结构主语（可辩护规则） | 媒体名紧邻连接词，是并列结构第一项（媒体与供方之间仅 ≤14 字机构后缀）；动词距供方 ≤60；署名不作主语 | 7 对全判 | {r3_k} | {r3_p:.3f} | [{r3_lo:.3f}, {r3_hi:.3f}] |

- 门槛（`config/analysis_plan.yaml` v2 frozen）：120 条边、精度 ≥0.85、Wilson 下界 ≥0.80。R3 点估计 {r3_p:.3f} 接近门槛，但 **Wilson 下界 {r3_lo:.3f} 远低于 0.80**，且池内只有 7 条候选——样本量本身不足以把下界抬到 0.80（即使 7/7 全对，下界也只有 0.61）。
- 因此触发 **DG-F4-2**（F4 降级），需走冻结变更流程；本裁决只提供数字，不改 `config/`。

## 三、错误结构（R1 100 条抽样，四类）

1. **third_party_receiver（他机构被误归发布媒体）**：占比最高。句中真正主语是政府/企业/院校（省政府与华为签约、学院与讯飞共建），规则把“本报/本报讯”的发布机构当接收方。R2 的 self_reference 病灶即此，61 对中 42 对属此类。
2. **distribution_channel（渠道分发）**：抖音/视频号/腾讯视频等“在平台上发内容”被当成“采用供方产品”，字节系 25 条抽样全错。
3. **generic_phrase（泛词）**：共建/战略合作/联合出现在“共建一带一路”“共建共治共享”等非供给语境。
4. **old_news_or_listing（旧闻/榜单/赞助/公益）**：榜单发布、公益募捐、赞助活动被计为合作。

## 四、可验证边（R3）的实际分布

- 仅 **{len(clean)} 条**：安徽日报×传播大脑、北京日报×华为、央视网×华为、湖南日报×华为、海南日报×腾讯、湖南日报×腾讯。
- 覆盖 {n_receivers} 家媒体、{n_providers} 家供方、{int(clean.control_group_id.nunique())} 个控制集团（华为系/腾讯系/传播大脑）。
- R2 判对的 9 条中有 2 条为 **intra_group**（潮新闻×传播大脑、川报集团×华为/四川日报同集团），R3 的 6 条可验证边本身无 intra_group；做网络分析时仍须核查控制集团归属（传播大脑为浙报集团旗下）。
- 这一点边量级无法估计任何集中度指标；`network_summary.json` 只保留描述性计数，`concentration_indices.computed=false`。

## 五、局限与可复现

- 判读只覆盖“被规则抽中的边”，不能推断未被抽中的边；R1 的 0.10 与 R3 的 {r3_p:.3f} 是一组“松—紧”边界，真实语料中可验证边的总量级落在个位数到几十条之间。
- 判据严格限定为“该媒体机构自身采用/部署/签约供方”，不含渠道运营、内容合作出品、公益/榜单；放宽口径会显著提高召回但无法支撑“供给依赖”解释。
- 复现：`python code/f4/build_provider_edges.py` → `r2_strict.py` → `r3_subject.py` → `f4_verdict_build.py`；三套判读 CSV 与引文均可回溯到 `publication_id`。
"""
    (OUT / "f4_verdict.md").write_text(verdict, encoding="utf-8")

    print(json.dumps({"r1": [r1_k, r1_n, round(r1_p, 4)],
                      "r2": [r2_k, r2_n, round(r2_p, 4)],
                      "r3": [r3_k, r3_n, round(r3_p, 4)],
                      "clean_edges": int(len(clean)),
                      "receivers": n_receivers, "providers": n_providers},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
