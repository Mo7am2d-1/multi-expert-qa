"""المجمّع (Aggregator): يجمع إجابات المتخصصين في إجابة نهائية واحدة."""
from dataclasses import dataclass, field

import arabic as ar
import router
import specialists as sp


@dataclass
class Result:
    question: str
    routed_to: list
    route_reason: str
    answers: list = field(default_factory=list)  # كل إجابات المتخصصين
    final: str = ""
    contributors: list = field(default_factory=list)


def ask(question):
    question = ar.ascii_digits(question)            # ٢٠٢٠ -> 2020
    parts, reason = router.route(question)          # 1) الموجّه يختار المتخصصين وأجزاءهم
    res = Result(question, [n for n, _ in parts], reason)
    for n, text in parts:                            # 2) كل متخصص يجلب من مصدره
        res.answers.append(sp.SPECIALISTS[n].answer(text))
    res.final, res.contributors = aggregate(res)    # 3) نجمع
    return res


def aggregate(res):
    """القواعد:
    - إذا لم يُوجَّه السؤال لأحد: نقول ذلك بصراحة (لا نخمّن).
    - نأخذ فقط الإجابات الموثقة (grounded) وندمجها بالترتيب، ونذكر مصدر كل جزء.
    - إذا لم تكن أي إجابة موثقة: نقول أنه لا توجد إجابة موثقة، مع سبب كل متخصص.
    """
    arabic = ar.is_ar(res.question)    # الإجابة بلغة السؤال
    if not res.routed_to:
        return ("لا يوجد متخصص مناسب لهذا السؤال، ولا أريد أن أخمّن. (لا توجد إجابة موثقة)" if arabic else
                "No specialist fits this question, and I will not guess. (No grounded answer.)"), []
    good = [a for a in res.answers if a.grounded]
    if not good:
        why = " | ".join(f"{a.specialist}: {a.text}" for a in res.answers)
        return (f"لا توجد إجابة موثقة. {why}" if arabic else f"No grounded answer. {why}"), []
    parts = [f"[{a.specialist}] {a.text}" for a in good]
    return "\n".join(parts), [a.specialist for a in good]
