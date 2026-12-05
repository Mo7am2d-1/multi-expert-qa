"""نقطة التشغيل.

  python app.py "What is photosynthesis?"          سؤال واحد (وضع بدون إنترنت)
  python app.py --live "..."                        مع الإنترنت (يحدّث الـ cache)
  python app.py --web [--live]                      واجهة ويب على http://localhost:8000
"""
import sys

import aggregator
import fetcher


def show(res):
    print("السؤال      :", res.question)
    print("الموجّه     :", res.routed_to or "لا أحد", "-", res.route_reason)
    for a in res.answers:
        print(f"  - {a.specialist} (موثق={a.grounded}): {a.text[:300]}")
    print("المساهمون   :", res.contributors or "لا أحد")
    print("الإجابة     :\n" + res.final)


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--live" in args:
        fetcher.set_mode("live")
        args.remove("--live")
    if "--web" in args:
        import web
        web.serve()
    elif args:
        show(aggregator.ask(" ".join(args)))
    else:
        print(__doc__)
