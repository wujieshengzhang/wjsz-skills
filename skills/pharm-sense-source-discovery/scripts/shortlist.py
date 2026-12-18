"""对照已核实的官网、历史交付与当前规则。默认预演，不联网。"""
import argparse
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlsplit

HOME = Path.home() / "pharm-sense-sources"
TZ = timezone(timedelta(hours=8))
EQUIV = {"beigene.com": "beonemedicines.com", "sinobiopharm.com": "sbpgroup.com",
         "merck.com": "msd.com"}
ALIAS = {"msd.com": ["MSD", "默沙东", "Merck & Co"],
         "merckgroup.com": ["Merck KGaA", "Merck Group", "默克（德国）"],
         "beonemedicines.com": ["BeiGene", "BeOne Medicines", "百济神州"],
         "sbpgroup.com": ["中国生物制药", "Sino Biopharmaceutical"]}
LABEL = {"fresh": "本轮首次发现且未建规则", "known": "历史已列且未建规则", "existing": "已有规则",
         "check": "待人工核对", "unknown": "待核正式站", "initial": "首次建档且未建规则"}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def host(value):
    parsed = urlsplit(value if "://" in value else "//" + value)
    key = (parsed.hostname or "").lower().rstrip(".").removeprefix("www.")
    if "." not in key or re.search(r"\s", key):
        raise ValueError(f"无效域名 {key!r}")
    return key


def norm(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s).casefold())


def related_sites(sites):
    """只提示可能同属一家公司的子域，不能仅据此合并独立法人。"""
    keys = set()
    for site in sites:
        parts = site.split(".")
        while len(parts) > 2 and parts[0] in {
            "global", "corp", "corporate", "en", "cn", "us", "intl", "ir", "media",
            "investors", "investor", "news", "newsroom", "www", "www2"
        }:
            parts.pop(0)
        keys.add(".".join(parts))
    return keys


def identity(item):
    key = host(item["url"])
    domains = {key, *(host(x) for x in item.get("domains", []))}
    domains |= {EQUIV.get(d, d) for d in domains}
    domains |= {d for d, target in EQUIV.items() if target in domains}
    name = item["name"]
    en = re.sub(r"^[\u3400-\u9fff（）]+\s*", "", name)
    cn = re.match(r"^[\u3400-\u9fff（）]+", name)
    raw = [name, en, cn[0] if cn else "", *item.get("aliases", [])]
    for d in domains:
        raw.extend(ALIAS.get(d, []))
    names = {norm(x) for x in raw} - {"", "merck", "默克"}
    return domains, names


def history(base):
    records = []
    files = sorted(base.glob("portals-*.md"))
    for page in files:
        rows = []
        for line in page.read_text(encoding="utf-8-sig").splitlines():
            parts = line.strip().strip("|").split("|")
            if len(parts) < 2:
                continue
            m = re.search(r"https?://[^\s)>\]]+", parts[1])
            if m:
                rows.append({"name": parts[0].strip(), "url": m[0]})
        if not rows:
            raise ValueError(f"历史表格格式异常，请检查 {page}")
        records.extend(rows)
    for path in sorted(base.glob("runs/*/result.json")):
        data = read(path)
        if data["rules_checked"]:
            records.extend(r for r in data["companies"] if r["group"] in {"fresh", "initial", "known"})
    return records


def checked_rules(path, now):
    if not path:
        return None
    obj = read(path)
    stamp = datetime.fromisoformat(obj["checked_at"])
    if not stamp.tzinfo or stamp > now or stamp.astimezone(TZ).date() != now.date():
        raise ValueError("使用本次查询的带时区时间，历史规则不能替代实时检查")
    rows = obj["rows"]
    if not obj.get("complete") is True or len(rows) != obj["total"]:
        raise ValueError("规则尚未读全，请核对所有页和总数")
    if len({r["id"] for r in rows}) != len(rows) or any(not r["id"] for r in rows):
        raise ValueError("规则 ID 有空值或重复，检查是否重复翻页")
    for row in rows:
        if not row["name"].strip() or not row["status"].strip():
            raise ValueError("缺少规则名称或发布状态")
        row["site"] = host(row["host"]) if row.get("host") else ""
        row["label"] = norm(re.sub(r"(?i)[\s_-]*(?:news|events?|investors?|pipeline|publications?|新闻|管线|活动|投资者|出版物)$", "", row["name"].strip()))
    return obj


def match_rules(rows, domains, names):
    stems = {norm(d.split(".")[0]) for d in domains if d not in EQUIV} - {"merck"}
    hits = []
    for row in rows:
        if row.get("owner"):
            matched = EQUIV.get(host(row["owner"]), host(row["owner"])) in domains
        else:
            matched = (any(row["site"] == d or row["site"].endswith("." + d) for d in domains)
                       or row["label"] in names | stems)
        if matched:
            hits.append(row["status"])
    return dict(Counter(hits))


def compare(items, previous, rules):
    old_ids = [identity(r) for r in previous]
    past_sites = related_sites(d for group, _ in old_ids for d in group)
    rule_sites = related_sites(r["site"] for r in rules["rows"] if r["site"] and not r.get("owner")) if rules else set()
    seen_domains, seen_names = set(), set()
    result = []
    for item in items:
        if not all(isinstance(item.get(k), str) and item[k].strip()
                   for k in ("name", "url", "source", "method", "proof")):
            raise ValueError("候选需要公司名称、官网、来源、核验方式及依据")
        parsed = urlsplit(item["url"])
        if parsed.scheme != "https" or parsed.username is not None or parsed.fragment or parsed.query:
            raise ValueError("请使用不含凭据、片段和追踪参数的 HTTPS 官网")
        if item["method"] not in ("http", "browser", "review"):
            raise ValueError("method 必须为 http、browser 或 review")
        domains, names = identity(item)
        if domains & seen_domains or names & seen_names:
            raise ValueError(f"本轮主体或域名重复，请核实合并 {item['name']}")
        seen_domains.update(domains)
        seen_names.update(names)
        known = any(domains & d or names & n for d, n in old_ids)
        hits = match_rules(rules["rows"], domains, names) if rules is not None else {}
        roots = related_sites(domains)
        reasons = []
        if not known and roots & past_sites:
            reasons.append("疑似历史公司子域，请核实主体后填写 domains")
        if not hits and roots & rule_sites:
            reasons.append("疑似已有规则的同源子域，请核实规则 owner")
        if item["method"] == "review":
            group = "check"
        elif hits:
            group = "existing"
        elif reasons:
            group = "check"
        elif rules is None:
            group = "unknown"
        elif known:
            group = "known"
        else:
            group = "fresh" if previous else "initial"
        result.append({**item, "known": known, "group": group, "matches": hits, "review_notes": reasons})
    return result


def save(base, stamp, data, sources):
    out = base / "runs" / stamp.strftime("%Y%m%d-%H%M%S-%f")
    out.mkdir(parents=True, exist_ok=False)
    def write(name, content):
        (out / name).write_text(content, encoding="utf-8")
    for key in ("fresh", "initial", "known", "unknown", "check", "existing"):
        part = [i for i in data["companies"] if i["group"] == key]
        if not part:
            continue
        lines = [f"# {LABEL[key]} · {len(part)} 家", "", "| 公司 | 官网 |", "|---|---|"]
        for row in part:
            title = " ".join(row["name"].split()).replace("|", "／")
            lines.append(f"| {title} | <{row['url']}> |")
        write(key + ".md", "\n".join(lines) + "\n")
        if key in ("fresh", "initial", "known"):
            write(key + "-urls.txt", "".join(r["url"] + "\n" for r in part))
    if sources:
        write("sources.json", json.dumps(sources, ensure_ascii=False, indent=2))
    write("result.json", json.dumps(data, ensure_ascii=False, indent=2))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--history", type=Path, default=HOME)
    p.add_argument("--items", type=Path, help="本轮已复核候选 JSON 数组")
    p.add_argument("--rules", type=Path, help="本轮工作台规则最小快照")
    p.add_argument("--sources", type=Path, help="本轮公开来源快照")
    p.add_argument("--save", action="store_true", help="将本次结果另存到历史目录 runs 下")
    args = p.parse_args()
    previous = history(args.history)
    if not args.items:
        if args.save:
            p.error("保存结果需要 --items")
        print(json.dumps({host(r["url"]): r["name"] for r in previous}, ensure_ascii=False, indent=2))
        return
    stamp = datetime.now(TZ)
    rules = checked_rules(args.rules, stamp)
    items = read(args.items)
    if not isinstance(items, list):
        p.error("--items 应为数组")
    result = compare(items, previous, rules)
    data = {"at": stamp.isoformat(), "rules_checked": rules is not None,
            "rules_at": rules["checked_at"] if rules else None,
            "rule_count": rules["total"] if rules else None,
            "history_domain_count": len({host(r["url"]) for r in previous}),
            "counts": dict(Counter(r["group"] for r in result)), "companies": result}
    print(json.dumps(data, ensure_ascii=False, indent=2))
    if args.save:
        print(save(args.history, stamp, data, read(args.sources) if args.sources else None))


if __name__ == "__main__":
    main()
