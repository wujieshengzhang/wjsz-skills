"""Read local page arrays in the supplied order. Never contact a site or change a rule."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path


def field_path(text):
    if not re.fullmatch(r"[^.\[\]]+(?:\[\d+\])*(?:\.[^.\[\]]+(?:\[\d+\])*)*", text):
        raise argparse.ArgumentTypeError("使用字段路径，例如 data.items 或 body[0].link.url")
    return tuple(int(i) if i else key for key, i in re.findall(r"([^.\[\]]+)|\[(\d+)\]", text))


def read_field(obj, path):
    for key in path:
        if isinstance(key, str) and isinstance(obj, dict):
            obj = obj.get(key)
        elif isinstance(key, int) and isinstance(obj, list) and key < len(obj):
            obj = obj[key]
        else:
            return None
    return obj


def empty(value):
    return value is None or value == [] or value == {} or (isinstance(value, str) and not value.strip())


def scalar(value):
    if empty(value) or isinstance(value, (dict, list, bool)):
        return None
    return " ".join(str(value).split())


def audit(args):
    seen, fingerprints, distribution = {}, {}, Counter()
    issues = []
    total = 0
    previous = None
    pages = []
    for n, file in enumerate(args.files, 1):
        payload = json.loads(file.read_text(encoding="utf-8-sig"))
        rows = read_field(payload, args.path)
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise ValueError(f"第 {n} 份输入的记录路径没有命中对象数组")
        if args.page_field:
            number = scalar(read_field(payload, args.page_field))
            if not number or not number.isdecimal():
                raise ValueError(f"第 {n} 份输入缺少非负整数页码或偏移量")
            number = int(number)
            if previous is not None and number != previous + args.step:
                issues.append(f"输入 {n} 页码或偏移不连续，预期 {previous + args.step}，实际 {number}")
            previous = number
        if not rows:
            issues.append(f"输入 {n} 为空页，请核对终止条件")
        keys = []
        missing = {}
        collisions = []
        for index, row in enumerate(rows, 1):
            for path in args.require:
                if empty(read_field(row, path)):
                    missing.setdefault(".".join(map(str, path)), []).append(index)
            if args.group:
                distribution[scalar(read_field(row, args.group)) or "(空或非标量)"] += 1
            key = tuple(scalar(read_field(row, path)) for path in args.key)
            if None in key:
                missing.setdefault("(匹配键为空或非标量)", []).append(index)
                continue
            keys.append(key)
            if key in seen:
                collisions.append([index, *seen[key]])
            else:
                seen[key] = (n, index)
        fingerprint = tuple(sorted(keys))
        if keys and len(keys) == len(rows):
            if fingerprint in fingerprints:
                issues.append(f"输入 {n} 与输入 {fingerprints[fingerprint]} 的全部记录键相同")
            fingerprints.setdefault(fingerprint, n)
        if missing:
            issues.append(f"输入 {n} 有缺失字段或无效匹配键")
        if collisions:
            issues.append(f"输入 {n} 有 {len(collisions)} 行键重复，核对置顶、跨页重叠或项目匹配")
        total += len(rows)
        pages.append(dict(input=n, rows=len(rows), unique_in_page=len(set(keys)),
                          missing=missing, collisions=collisions[:10]))
    if args.expect_unique is not None and len(seen) != args.expect_unique:
        issues.append(f"预期唯一键 {args.expect_unique}，实际 {len(seen)}")
    print(json.dumps(dict(pages=pages, rows=total, unique=len(seen),
                          groups=distribution, review=issues), ensure_ascii=False, indent=2))
    return int(bool(issues))


def main():
    parser = argparse.ArgumentParser(description="离线比较按顺序给出的 JSON 样本。只核验输入数据，不能证明实际联网或完整入库。")
    parser.add_argument("files", type=Path, nargs="+", help="每份文件对应一页，按实际顺序给出")
    parser.add_argument("--path", type=field_path, default=(), help="记录数组路径，缺省为根数组")
    parser.add_argument("--key", type=field_path, action="append", required=True, help="唯一键字段，可重复指定组成联合键")
    parser.add_argument("--require", type=field_path, action="append", default=[], help="核对非空字段，可重复")
    parser.add_argument("--group", type=field_path, help="非敏感的分类字段，如 phase_number，原值将用于汇总")
    parser.add_argument("--page-field", type=field_path, help="响应中页码或偏移路径，仅对连续样本使用")
    parser.add_argument("--step", type=int, help="页码或偏移步长，默认 1")
    parser.add_argument("--expect-unique", type=int, help="输入范围内独立确认的唯一记录数")
    args = parser.parse_args()
    if args.step is not None and (not args.page_field or args.step == 0):
        parser.error("--step 需要 --page-field 且不能为零")
    if args.expect_unique is not None and args.expect_unique < 0:
        parser.error("--expect-unique 不能为负数")
    args.step = args.step or 1
    try:
        return audit(args)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
