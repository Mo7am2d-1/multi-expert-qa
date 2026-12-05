"""يضيف سؤالاً إلى eval_set.json بأمر واحد.

أمثلة:
  python add_question.py "Who wrote Hamlet?" --check wikipedia:contains:Shakespeare
  python add_question.py "population of India in 2020" --check worldbank:range:1.3e9:1.45e9
  python add_question.py "USD to EGP today" --check currency:no_answer
  python add_question.py "Tell me a joke"                      (بدون --check = يجب أن يرفضه النظام)
  python add_question.py "GDP of Peru 2019 and who wrote Hamlet" --check worldbank:range:2e11:2.4e11 --check wikipedia:contains:Shakespeare
القيم المسموحة للمجال: wikipedia worldbank currency sports science
للكلمات المتعددة في contains افصل بينها بفاصلة (يكفي ظهور واحدة منها).
"""
import argparse
import json
import os

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eval_set.json")
DOMAINS = ["wikipedia", "worldbank", "currency", "sports", "science"]

ap = argparse.ArgumentParser()
ap.add_argument("question")
ap.add_argument("--check", action="append", default=[])
ap.add_argument("--set", default=PATH, help="ملف الأسئلة (الافتراضي eval_set.json؛ للعربية: eval_set_ar.json)")
a = ap.parse_args()

checks = []
for c in a.check:
    p = c.split(":")
    if p[0] not in DOMAINS:
        raise SystemExit(f"مجال غير معروف: {p[0]}")
    if p[1] == "contains":
        checks.append({"d": p[0], "contains": p[2].split(",")})
    elif p[1] == "range":
        checks.append({"d": p[0], "range": [float(p[2]), float(p[3])]})
    elif p[1] == "no_answer":
        checks.append({"d": p[0], "no_answer": True})
    else:
        raise SystemExit("الصيغة: domain:contains:كلمة | domain:range:min:max | domain:no_answer")
domain = "none" if not checks else checks[0]["d"] if len({c["d"] for c in checks}) == 1 else "multi"
items = json.load(open(a.set, encoding="utf-8"))
items.append({"q": a.question, "domain": domain, "checks": checks})
json.dump(items, open(a.set, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"أُضيف ({domain}). العدد الآن: {len(items)}. شغّل: python evaluate.py --live" + (f" --set {a.set}" if a.set != PATH else ""))
