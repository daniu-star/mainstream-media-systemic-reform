"""Apply manual judgments to the 100-edge raw sample; write CSV + stats.

Judgment standard: does the article body actually state that the named media
organisation adopted / deployed / procured a provider product, or signed /
co-built / jointly developed something with the provider?  Merely using a
distribution channel (Douyin account, Tencent Video release), third-party
adoption wrongly attributed to the publisher, government signing ceremonies,
advertising and generic "共建" phrases are all judged 0.

Run from 正式研究/ with the repo venv:
  PYTHONUTF8=1 ../.venv/Scripts/python.exe outputs/F4/_judge_raw.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]  # 正式研究/
OUT = ROOT / "outputs" / "F4"

# idx -> (judged_correct, reason)
J: dict[int, tuple[int, str]] = {
    1: (0, "阿里云等 8 个项目签约落户马栏山园区，采用方是园区；人民日报仅出现在署名/转载位置"),
    2: (0, "西安市数据局与阿里云签署；receiver 应为数据局，央广网是发布方"),
    3: (0, "崇左市行政审批局本地化部署通义千问；receiver 误判为左江日报"),
    4: (0, "阿里巴巴华中总部（武汉阿里中心）投入使用，供方自建楼宇，非媒体采用"),
    5: (0, "政协报告“引入腾讯、阿里巴巴等 39 家龙头企业总部”，政府招商"),
    6: (0, "“共建共治共享”为治理泛词，句内无供方项目"),
    7: (0, "雄安城市计算中心接入通义千问，receiver 误判为河北日报"),
    8: (0, "“共建一带一路”为外交泛词"),
    9: (0, "同第 7 条（河北网络广播电视台转载），receiver 非发布机构"),
    10: (0, "“共建美丽伊犁”为口号泛词"),
    11: (0, "陕投集团与腾讯/华为/阿里云签署，采用方为企业集团，非陕西日报"),
    12: (0, "镇江市政府与阿里云签署，receiver 误判为镇江日报"),
    13: (0, "开发者个人在魔搭社区接入通义千问，非媒体机构"),
    14: (0, "百度文库人名大全出现在政府采购名单，非采用证据"),
    15: (0, "智源研究院等共建，主体非媒体"),
    16: (1, "广州日报上线《大湾区 我来画》AI 作画平台，并与百度合作植入 AIGC，媒体自建平台采用供方技术"),
    17: (0, "宿州高新区与百度签约，receiver 误判为安徽日报"),
    18: (0, "百度与绵阳游仙区签署，receiver 误判为四川日报"),
    19: (0, "百度伐谋与南京林业大学联合研发，receiver 误判为新华日报"),
    20: (0, "省消防救援总队与百度地图合作，receiver 误判为南国都市报"),
    21: (0, "贵州广电内容接入人民日报分发渠道；抖音为自有渠道，非部署供方产品"),
    22: (0, "歌曲在抖音上线，渠道分发"),
    23: (0, "播客在抖音号开播，渠道运营"),
    24: (0, "抖音/视频号双平台账号矩阵上线，渠道运营"),
    25: (0, "道歉声明提及抖音，无采用关系"),
    26: (0, "抖音生活服务促销，广告性质"),
    27: (0, "农户淘宝/抖音账号，非媒体机构"),
    28: (0, "鸡汤在抖音平台销售，电商渠道"),
    29: (0, "节目在抖音渠道观看，渠道分发"),
    30: (0, "短片在抖音号发布，渠道运营"),
    31: (0, "采购+抖音直播带货，非供方部署"),
    32: (0, "新疆推荐官启用抖音账号，渠道运营"),
    33: (0, "浙江卫视与抖音联合出品微短剧，内容合作非技术采用/部署"),
    34: (0, "短剧上线后抖音话题热度，无采用关系"),
    35: (0, "非遗铁锅企业“抖音销售部门”，电商渠道"),
    36: (0, "永寿县人才交流服务中心在抖音平台直播带岗，receiver 误判"),
    37: (0, "“吉品味道 dou 来觅”抖音话题营销，吉林日报仅为报道方"),
    38: (0, "漳州市商务局通过抖音发消费券，政府消费促进"),
    39: (0, "宁波市文化馆“非遗宁波”抖音号，非媒体机构"),
    40: (0, "马栏山园区携手抖音集团，主体为园区"),
    41: (0, "天津老字号企业抖音带货账号，企业电商运营"),
    42: (0, "梅州日报社短视频专栏在抖音上线话题，渠道运营"),
    43: (0, "丰收节预热平台列表含抖音，receiver 南方日报为 nearest 误判"),
    44: (0, "抖音电商产业带报告，贵州农产品企业销售案例"),
    45: (0, "预制菜企业上线抖音电商，企业渠道"),
    46: (1, "西藏传媒集团（西藏日报社旗下）与浙江传播大脑筹建合资公司、共建技术援藏新模式"),
    47: (1, "安徽日报报业集团与传播大脑科技（浙江）签署战略合作协议，提升 AI 技术应用"),
    48: (1, "潮新闻与传播大脑三周年联合发布“178”方案；intra_group（传播大脑为浙报集团旗下）"),
    49: (0, "浙江省人民政府与新华三签署，政府主体"),
    50: (0, "天津市河北区人工智能计算中心/华为生态，政府主体"),
    51: (0, "西藏开发投资集团与华为数字能源共建联合创新中心，企业主体"),
    52: (0, "株洲九方装备与华为数字能源等联合打造超充站，企业主体"),
    53: (0, "国网甘肃省电力公司与华为签订合作协议，企业主体"),
    54: (0, "华为与三大门户“分手”、鸿蒙智行上线，供方自身业务新闻"),
    55: (0, "科研团队的“种花生”App 在华为应用市场上线，非媒体机构"),
    56: (0, "大庆华为云数据中心上线云主机，主体为市数据局/城市基础设施"),
    57: (0, "霸州市政府与华为等签订战略合作协议，政府主体"),
    58: (0, "东风汽车与华为乾崑共同打造“奕境”，车企主体"),
    59: (0, "江淮汽车与华为共同研发平台，车企主体"),
    60: (1, "川报集团与华为签约，启动鸿蒙原生应用开发，媒体自建客户端采用供方技术"),
    61: (0, "河南省政府与华为签署全面深化战略合作，政府主体"),
    62: (0, "华为云华东（芜湖）数据中心集群上线，receiver 应为集群/芜湖而非新华日报"),
    63: (0, "台州安防设备企业成为华为坤灵伙伴，receiver 误判为中国蓝新闻"),
    64: (1, "北京日报社与华为签署鸿蒙原生应用开发合作协议"),
    65: (0, "固态电池材料企业与华为建联合实验室，receiver 误判为常州日报"),
    66: (0, "盐城市“数字盐城”建设政企合作，政府主体"),
    67: (0, "福建移动与华为共同打造 5G-A 示范之城，运营商主体"),
    68: (1, "湖南日报社与华为终端合作，新湖南客户端接入鸿蒙生态"),
    69: (0, "天津电子信息职业技术学院与华为共建实训基地，院校主体"),
    70: (0, "椰速充（海南充电产业投资公司）与华为数字能源共建超充站，企业主体"),
    71: (0, "华为云（深圳·前海）数据经纪人创新中心启动，非媒体采用"),
    72: (0, "陕文投云创科技与华为共建文旅数据底座，企业主体"),
    73: (0, "海南联通联合华为部署万兆试点，运营商主体"),
    74: (0, "文化企业 30 强名单中科大讯飞上榜，无采用关系"),
    75: (0, "株洲轨道交通职业技术学校引入讯飞教育方案，院校主体"),
    76: (0, "自治区政府与科大讯飞签署，政府主体"),
    77: (0, "文化企业 30 强名单，无采用关系"),
    78: (0, "省政府与科大讯飞签署，政府主体"),
    79: (0, "人大附中海口实验学校与讯飞共建 AI 实验室，院校主体"),
    80: (0, "“一带一路”年度汉字活动的战略合作伙伴赞助，非采用"),
    81: (0, "中国移动贵州公司与科大讯飞签署，运营商主体"),
    82: (0, "浙江省政府与科大讯飞签署，政府主体"),
    83: (0, "专题片上线人民日报、腾讯视频等平台列表，渠道分发"),
    84: (0, "重庆卫视与腾讯混元共建中心；receiver 应为重庆广电/重庆卫视，非重庆日报"),
    85: (0, "短剧《东山顶上》在腾讯视频独家上线，渠道分发"),
    86: (0, "微短剧《青玉》在腾讯视频等平台上线，渠道分发"),
    87: (0, "2018 年光明日报、腾讯、京东联合发布报告，旧事重提非本期采用"),
    88: (0, "河北省人社厅、雄安管委会、腾讯主办宣传活动，政府/公益活动"),
    89: (0, "苏州市慈善总会在腾讯公益平台上线项目，公益平台使用"),
    90: (0, "微短剧在腾讯视频等平台同步上线，渠道分发"),
    91: (0, "微短剧在腾讯视频等平台上线（同 86/90 稿）"),
    92: (0, "景德镇陶博城与腾讯智慧零售合作，企业主体"),
    93: (0, "华安县与腾讯云达成战略合作，政府主体"),
    94: (0, "微短剧《青玉》腾讯视频上线（同 86/90/91 稿）"),
    95: (0, "作家编剧的悬疑剧在腾讯视频上线，渠道分发"),
    96: (1, "湖南日报社与腾讯共建音视频智媒实验室并揭牌"),
    97: (1, "海南日报与腾讯混元共建 AI 融媒体创新中心（海南日报系）"),
    98: (1, "海南日报与腾讯混元大模型签署合作协议，共建 AI 融媒体创新中心"),
    99: (0, "贵州日报报刊社联合腾讯公益发起公益行动，非技术采用"),
    100: (0, "浙产剧由央视、腾讯视频出品并上线，内容出品非媒体采用供方技术"),
}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def main() -> None:
    s = pd.read_csv(OUT / "edge_precision_sample.csv", encoding="utf-8-sig")
    assert len(s) == 100
    missing = [i for i in s.sample_idx if i not in J]
    assert not missing, f"missing judgments: {missing}"
    s["judged_correct"] = s.sample_idx.map(lambda i: J[i][0])
    s["reason"] = s.sample_idx.map(lambda i: J[i][1])
    s["judge_notes"] = s["reason"]
    s.to_csv(OUT / "edge_precision_judge.csv", index=False, encoding="utf-8-sig")

    k, n = int(s.judged_correct.sum()), len(s)
    lo, hi = wilson(k, n)
    by_prov = []
    for key, g in s.groupby("provider_key"):
        kk, nn = int(g.judged_correct.sum()), len(g)
        l, h = wilson(kk, nn)
        by_prov.append({
            "provider_key": key, "n": nn, "correct": kk,
            "precision": round(kk / nn, 4),
            "wilson_lo": round(l, 4), "wilson_hi": round(h, 4),
        })
    by_res = []
    for key, g in s.groupby("receiver_resolution"):
        kk, nn = int(g.judged_correct.sum()), len(g)
        l, h = wilson(kk, nn)
        by_res.append({
            "receiver_resolution": key, "n": nn, "correct": kk,
            "precision": round(kk / nn, 4),
            "wilson_lo": round(l, 4), "wilson_hi": round(h, 4),
        })
    stats = {
        "sample_size": n,
        "correct": k,
        "precision_raw": round(k / n, 4),
        "wilson_lo": round(lo, 4),
        "wilson_hi": round(hi, 4),
        "threshold": 0.85,
        "meets_threshold": bool((lo if k / n >= 0.85 else k / n) >= 0.85),
        "by_provider": sorted(by_prov, key=lambda r: -r["n"]),
        "by_receiver_resolution": sorted(by_res, key=lambda r: -r["n"]),
        "correct_idx": sorted(s.loc[s.judged_correct == 1, "sample_idx"].tolist()),
        "error_families": {
            "third_party_receiver": "他机构/政府/企业采用被误归到发布媒体",
            "distribution_channel": "抖音/腾讯视频等渠道分发与账号运营",
            "generic_phrase": "共建/战略合作等泛词或口号",
            "old_news_or_listing": "旧事重提、名单/榜单、活动赞助",
        },
    }
    (OUT / "edge_precision_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2)[:2000])
    print("\ncorrect idx:", stats["correct_idx"])


if __name__ == "__main__":
    main()
