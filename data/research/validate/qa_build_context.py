# -*- coding: utf-8 -*-
"""为 20 条抽样事件生成独立判定用的上下文包（±1500 字）。

刻意不写入 notes / confidence —— 避免被抽取 Agent 的结论锚定；
只给「被审计的声明字段」+ 原文上下文（引用位置用标记括起）。

顺带程序化校验 evidence_quote 是否与 body_text[start:end] 逐字一致（quote_wrong 的机械层证据）。

产出：outputs/validate/qa_ctx/E01.md … E20.md 与 qa_ctx_index.json
"""
import json, os, duckdb

BASE = os.path.dirname(os.path.abspath(__file__))
PARQUET = os.path.join(os.path.dirname(BASE), "extract", "pilot_shards.parquet")
SAMPLE = os.path.join(BASE, "qa_sample_select.json")
CTXDIR = os.path.join(BASE, "qa_ctx")
WINDOW = 1500

def main():
    os.makedirs(CTXDIR, exist_ok=True)
    data = json.load(open(SAMPLE, encoding="utf-8"))
    selected = data["selected"]
    con = duckdb.connect()
    docs = {}
    for pid in sorted({it["publication_id"] for it in selected}):
        r = con.execute(
            "select publication_id,title,publish_date,body_text,body_len,truncated,projects,media_id "
            "from read_parquet(?) where publication_id=?", [PARQUET, pid]
        ).fetchone()
        docs[pid] = dict(zip(["publication_id","title","publish_date","body_text","body_len","truncated","projects","media_id"], r))

    idx = []
    for n, it in enumerate(selected, 1):
        eid = f"E{n:02d}"
        d = docs[it["publication_id"]]
        body = d["body_text"] or ""
        s, e = it["quote_char_start"], it["quote_char_end"]
        quote_ok = body[s:e] == it["evidence_quote"]
        cs = max(0, s - WINDOW)
        ce = min(len(body), e + WINDOW)
        ctx = body[cs:ce]
        rel_s, rel_e = s - cs, e - cs
        marked = ctx[:rel_s] + "【引句起】" + ctx[rel_s:rel_e] + "【引句止】" + ctx[rel_e:]
        fn = os.path.join(CTXDIR, f"{eid}.md")
        with open(fn, "w", encoding="utf-8") as f:
            f.write(f"# {eid} ｜ {it['event_id']}\n\n")
            f.write(f"- 抽样层：{it['stratum']}（层内第 {it['stratum_idx']+1}/{it['stratum_n']}）\n")
            f.write(f"- publication_id：{it['publication_id']} ｜ 标题：{d['title']}\n")
            f.write(f"- publish_date：{d['publish_date']} ｜ body_len：{d['body_len']} ｜ truncated：{d['truncated']}\n")
            f.write(f"- 该文命中项目列：{d['projects']}\n")
            f.write(f"- 【声明】project_id={it['project_id']} ｜ event_type={it['event_type']} ｜ status={it['status']}\n")
            f.write(f"- 【声明】receiver={it['receiver_org_name']} ｜ provider={it['provider_org_name']}\n")
            f.write(f"- 【声明】event_date={it['event_date']} ｜ date_source={it['date_source']} ｜ adoption_mode={it['adoption_mode']}\n")
            f.write(f"- 引句逐字校验 body[{s}:{e}] == evidence_quote：**{quote_ok}**（引句 {len(it['evidence_quote'])} 字）\n")
            f.write(f"- 上下文切片 body[{cs}:{ce}]（±{WINDOW} 字）\n\n--- 正文开始 ---\n\n")
            f.write(marked)
            f.write("\n\n--- 正文结束 ---\n")
        idx.append({"n": eid, "event_id": it["event_id"], "publication_id": it["publication_id"],
                    "event_type": it["event_type"], "stratum": it["stratum"],
                    "quote_verbatim": quote_ok,
                    "ctx_file": os.path.relpath(fn, BASE).replace("\\", "/"),
                    "ctx_len": len(ctx)})
    json.dump(idx, open(os.path.join(BASE, "qa_ctx_index.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"written {len(idx)} context files to qa_ctx/")
    bad = [x for x in idx if not x["quote_verbatim"]]
    print("quote_verbatim failures:", bad)

if __name__ == "__main__":
    main()
