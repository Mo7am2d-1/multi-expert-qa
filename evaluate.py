"""يشغّل مجموعة التقييم ويطبع الدقة لكل مجال وللكل، وأخطاء الموجّه، والإجابات الخاطئة.

  python evaluate.py                 وضع بدون إنترنت (نفس النتائج كل مرة)
  python evaluate.py --live          مع الإنترنت
  python evaluate.py --set ملف.json  مجموعة أسئلة أخرى (الافتراضي: eval_set.json)
"""
import json
import os
import re
import sys

import aggregator
import arabic as ar
import fetcher


def first_number(text):
    t = re.split(r"[:=]", text, 1)[-1].replace(",", "")
    m = re.search(r"\d+(?:\.\d+)?", t)
    return float(m.group()) if m else None


def check_ok(check, answers):
    a = answers.get(check["d"])
    if check.get("no_answer"):          # الصحيح هنا: المتخصص يعترف أنه لا يملك إجابة موثقة
        return a is not None and not a.grounded
    if not a or not a.grounded:
        return False
    if "contains" in check:
        t = a.text.lower()
        # للعربية نقارن بعد التطبيع (التشكيل والهمزات) حتى لا نظلم إجابة صحيحة مكتوبة "بَارِيس"
        return any(w.lower() in t or (ar.HAS_ARABIC.search(w) and ar.norm(w) in ar.norm(t)) for w in check["contains"])
    n = first_number(a.text)
    return n is not None and check["range"][0] <= n <= check["range"][1]


def main():
    args = sys.argv[1:]
    if "--live" in args:
        fetcher.set_mode("live")
    path = args[args.index("--set") + 1] if "--set" in args else os.path.join(os.path.dirname(os.path.abspath(__file__)), "eval_set.json")
    items = json.load(open(path, encoding="utf-8"))
    stats, router_wrong, failed = {}, [], []
    for it in items:
        r = aggregator.ask(it["q"])
        expected = sorted({c["d"] for c in it["checks"]})
        route_ok = sorted(r.routed_to) == expected
        answers = {a.specialist: a for a in r.answers}
        if it["domain"] == "none":
            ans_ok = not r.contributors      # الصحيح: لا أحد ساهم (النظام رفض أو لم يجد إجابة موثقة)
        else:
            ans_ok = all(check_ok(c, answers) for c in it["checks"])
        s = stats.setdefault(it["domain"], {"n": 0, "route": 0, "ans": 0})
        s["n"] += 1; s["route"] += route_ok; s["ans"] += ans_ok
        if not route_ok:
            router_wrong.append((it["q"], expected, r.routed_to))
        if not ans_ok:
            failed.append((it["q"], r.final[:220].replace("\n", " | ")))
    print(f"وضع: {fetcher.MODE}   مجموعة: {os.path.basename(path)}\n")
    print(f"{'domain':<12}{'n':>4}{'router':>10}{'answer':>10}")
    tn = tr = ta = 0
    for d, s in sorted(stats.items()):
        print(f"{d:<12}{s['n']:>4}{s['route']/s['n']:>10.0%}{s['ans']/s['n']:>10.0%}   ({s['route']}/{s['n']}, {s['ans']}/{s['n']})")
        tn += s["n"]; tr += s["route"]; ta += s["ans"]
    print(f"{'ALL':<12}{tn:>4}{tr/tn:>10.0%}{ta/tn:>10.0%}   ({tr}/{tn}, {ta}/{tn})")
    print(f"\nأخطاء الموجّه ({len(router_wrong)}):")
    for q, e, g in router_wrong:
        print(f"  - {q}\n      expected: {e}  got: {g}")
    print(f"\nإجابات خاطئة ({len(failed)}):")
    for q, f in failed:
        print(f"  - {q}\n      {f}")


if __name__ == "__main__":
    main()
