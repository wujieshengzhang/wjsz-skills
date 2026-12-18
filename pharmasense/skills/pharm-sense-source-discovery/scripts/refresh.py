"""获取公开候选快照。只读榜单和协会页面，不访问工作台或自动信任返回的外链。"""
import argparse
import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

CAP = "https://companiesmarketcap.com/pharmaceuticals/largest-pharmaceutical-companies-by-market-cap/"
EF = "https://www.efpia.eu/about-us/membership/"
IF = "https://www.ifpma.org/about-us/membership/"
CHINA = timezone(timedelta(hours=8))


def fetch(url):
    r = requests.get(url, timeout=(10, 30))
    r.raise_for_status()
    if urlsplit(r.url).hostname != urlsplit(url).hostname:
        raise ValueError("来源跨域跳转，请核实新入口")
    return BeautifulSoup(r.content, "html.parser")


def ranking(soup, url):
    rows = []
    for tr in soup.select("table.marketcap-table tbody tr"):
        name = tr.select_one(".company-name")
        if not name:
            continue
        rank = int(tr.select_one(".rank-td")["data-sort"])
        ref = urljoin(url, name.find_parent("a")["href"])
        rows.append({"rank": rank, "name": name.get_text(strip=True), "profile": ref})
    ranks = [r["rank"] for r in rows]
    if not ranks or ranks != list(range(ranks[0], ranks[0] + len(rows))):
        raise ValueError("排名为空、重复或不连续，检查榜单页面")
    nxt = next((a["href"] for a in soup.select("a[href]")
                if re.match(r"^next\b", a.get_text(" ", strip=True), re.I)), "")
    link = urljoin(url, nxt) if nxt else None
    if link and not link.startswith(CAP + "?page="):
        raise ValueError("下一页链接格式变化，请核对")
    return rows, link


def directory(soup, source):
    if source == "EFPIA":
        title = next(h for h in soup.select("h2") if "corporate members" in h.get_text().lower())
        links = title.parent.select("a.box--company-membership[href]")
        return [{"host": urlsplit(a["href"]).hostname, "link": a["href"].split("?")[0]}
                for a in links if urlsplit(a["href"]).scheme in ("http", "https")]
    title = next(h for h in soup.select("h3") if h.get_text(strip=True).lower() == "member companies")
    return [{"name": a.select_one("h4").get_text(strip=True), "profile": urljoin(IF, a["href"])}
            for a in title.parent.select("a.member[href]") if a.select_one("h4")]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--pages", type=int, default=1, help="市值榜页数，默认 1")
    args = p.parse_args()
    if args.pages < 1 or args.out.exists():
        p.error("页数必须为正，输出文件必须是新文件")
    data = {"retrieved_at": datetime.now(CHINA).isoformat(timespec="seconds"), "sources": []}

    def collect(key, url, note=""):
        entry = {"source": key, "url": url, "note": note, "items": []}
        data["sources"].append(entry)
        try:
            soup = fetch(url)
            if key == "CompaniesMarketCap":
                items, link = ranking(soup, url)
                if items[0]["rank"] != len(seen) + 1 or any(i["profile"] in seen for i in items):
                    raise ValueError("翻页重复或缺行")
                if len({i["profile"] for i in items}) != len(items):
                    raise ValueError("单页企业重复")
                seen.update(i["profile"] for i in items)
                entry["next"] = link
                if len(items) < 100:
                    entry["note"] = "本页不足 100 行，核对是否末页或结构变化"
            else:
                items = directory(soup, key)
            if not items:
                raise ValueError("未识别到企业")
            entry["items"] = items
        except (requests.RequestException, LookupError, ValueError, TypeError, AttributeError, StopIteration) as exc:
            entry["error"] = type(exc).__name__ + " " + str(exc)[:180]
        print(key, len(entry["items"]), entry.get("error", entry["note"]))
        return entry.get("next")

    seen = set()
    url = CAP
    for _ in range(args.pages):
        url = collect("CompaniesMarketCap", url)
        if not url:
            break
    collect("EFPIA", EF, "会员站点线索，含地区或旧网址")
    collect("IFPMA", IF, "仅初始可见的企业样本，需通过 Member companies → See all 补查")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    if any("error" in s for s in data["sources"]):
        raise SystemExit("已保存可用部分。对失败来源改用浏览器或其他可靠目录，不能视为零新增。")


if __name__ == "__main__":
    main()
