"""الموجّه (Router): يقرر أي متخصص يستقبل السؤال، وأي جزء من السؤال.

لا يستخدم أي نموذج ذكاء اصطناعي: قواعد كلمات مفتاحية بسيطة، حتى تفهمها وتعدلها بسهولة.
"""
import difflib
import re

import arabic as ar
import specialists as sp

# كلمات تدل على كل مجال (إنجليزي وعربي). كلمات البنك الدولي تأتي من specialists.INDICATORS
SPORTS_WORDS = ["world cup", "premier league", "champions league", "la liga", "fifa", "top scorer",
                "football", "كأس العالم", "الدوري"]
CURRENCY_WORDS = ["rate", "convert", "exchange", "how much is", "سعر الصرف", "سعر صرف", "تحويل"]
SCIENCE_WORDS = ["research", "stud", "paper", "clinical", "trial", "evidence", "journal", "pubmed",
                 "meta-analysis", "أبحاث", "دراسات"]
WIKI_START = re.compile(r"^(also\s+)?(who|what|when|where|which|why|how|tell me about|explain|define|ما|من|متى|أين|لماذا)", re.I)
# أسئلة رأي أو شخصية أو مستقبلية أو طلب كتابة: لا يوجد لها مصدر موثق، فلا نوجهها لأحد
OUT_OF_SCOPE = ["best ", "near me", "should i", "tomorrow", "weather", "write ", "joke", "recommend",
                " my ", "hello", "will win", "next world cup", "how do i", "how to ", "how can i",
                "أفضل", "نكتة", "الطقس", "اكتب"]


# ---- العربية (الفصحى والمصرية). كل الكلمات تُقارن بعد التطبيع (ar.norm): همزات، تاء مربوطة، تشكيل
AR_OUT_OF_SCOPE = ["افضل", "احسن", "اكتب", "قصيده", "نكته", "طقس", "هتمطر", "ستمطر", "تمطر", "بكره", "غدا",
                   "انصحني", "اقترح", "رايك", "من سيفوز", "هيكسب", "القادم"]
AR_SPORTS = ["كاس العالم", "هداف", "الدوري", "كره القدم", "دوري ابطال"]
AR_CURRENCY = ["سعر", "صرف", "مقابل", "تحويل", "بكام", "كام", "يساوي", "قيمه"]
AR_SCIENCE = ["ابحاث", "بحث", "دراس", "تجارب سريريه"]
AR_WIKI_START = ["من", "ما", "ماذا", "متي", "امتي", "ايه", "اين", "فين", "ليه", "لماذا", "كيف", "ازاي",
                 "مين", "عرفني", "اشرح", "قولي", "حدثني"]
AR_WIKI_WORDS = ["عاصمه", "تاريخ", "اخترع", "اكتشف", "مؤسس", "مخترع"]


def classify_clause_ar(clause):
    """نفس خطوات classify_clause لكن للعربية، بعد تطبيع الحروف. ترتيب الأدق أولاً."""
    n = " " + ar.norm(clause).strip(" ,؟?.") + " "
    if any(" " + ar.norm(w) in n for w in AR_OUT_OF_SCOPE):          # 1) خارج النطاق (رأي، كتابة، طقس)
        return None
    if any(ar.norm(w) in n for w in AR_SPORTS):                      # 2) رياضة
        return "sports"
    if sp.indicator_for(clause):                                     # 3) إحصاءات دول
        return "worldbank"
    if len(sp.find_currencies(clause)) >= 2 and any(ar.norm(w) in n for w in AR_CURRENCY):
        return "currency"                                            # 4) عملتان + سعر
    if any(ar.norm(w) in n for w in AR_SCIENCE):                     # 5) أبحاث
        return "science"
    first = n.split()[0] if n.split() else ""
    if first.startswith("و") and first[1:] in AR_WIKI_START:         # "وايه" = "و" + "ايه"
        first = first[1:]
    close = difflib.get_close_matches(first, AR_WIKI_START, n=1, cutoff=0.8)   # يتحمل أخطاء كتابة بسيطة
    if close or any(ar.norm(w) in n for w in AR_WIKI_WORDS):
        return "wikipedia"                                           # 6) معرفة عامة (الاحتياطي الأخير)
    return None


def classify_clause(clause):
    """يرجع اسم المتخصص المناسب لجملة واحدة، أو None. الترتيب مهم: الأدق أولاً."""
    if ar.is_ar(clause):
        return classify_clause_ar(clause)
    q = " " + clause.lower().strip(" ,?.") + " "
    if any(w in q for w in OUT_OF_SCOPE):                           # 1) خارج النطاق
        return None
    if any(w in q for w in SPORTS_WORDS):                           # 2) رياضة
        return "sports"
    if sp.indicator_for(clause):                                    # 3) مؤشر إحصائي للدول
        return "worldbank"
    if len(sp.find_currencies(clause)) >= 2 and any(w in q for w in CURRENCY_WORDS + [" to ", " in "]):
        return "currency"                                           # 4) عملتان + سعر/تحويل
    if any(w in q for w in SCIENCE_WORDS):                          # 5) أبحاث علمية
        return "science"
    if WIKI_START.match(q.strip()) or any(w in q for w in ["capital of", "history of", "invented"]):
        return "wikipedia"                                          # 6) معرفة عامة (الاحتياطي الأخير)
    return None


def split_arabic_waw(text):
    """في العربية حرف العطف "و" يلتصق بالكلمة التالية (وسعر، وكم). نجرّب القطع قبل كل كلمة تبدأ بـ "و"
    ونقبل القطع فقط إذا فُهم الجزآن ووُجّها لمجالين مختلفين."""
    words = text.split()
    for i in range(1, len(words)):
        if words[i].startswith("و") and len(words[i]) > 3:
            left, right = " ".join(words[:i]), " ".join([words[i][1:]] + words[i + 1:])
            a, b = classify_clause(left), classify_clause(right)
            if a and b and a != b:
                return [left, right]
    return [text]


def route(question):
    """يرجع (parts, شرح القرار) حيث parts قائمة (اسم المتخصص، نص الجزء).

    - قائمة فارغة: السؤال لا يناسب أي متخصص.
    - أكثر من عنصر: السؤال مركّب ويناسب أكثر من مجال. نقسمه عند " and " أو "،"
      ونعطي كل متخصص الجزء الخاص به فقط.
    (ملاحظة: اسم مثل Trinidad and Tobago سيُقسم خطأً. هذا حد معروف.)
    """
    # التقسيم: " and " بالإنجليزية، و"و" العربية قبل كلمة سؤال (ومين، وايه، وكم...) أو قبل مسافة
    clauses = [c.strip(" ,?.؟،") for c in re.split(
        r"\s+and\s+|\s+و(?=\s)|\s+و(?=(?:مين|من|ايه|ما|متى|امتى|فين|اين|كم|كام|كيف|ازاي)\b)", question)]
    if len(clauses) == 1 and ar.is_ar(question):
        clauses = split_arabic_waw(clauses[0])
    parts = []
    for c in clauses:
        name = classify_clause(c)
        if name and name not in [p[0] for p in parts]:
            parts.append((name, c))
    if not parts:
        return [], "لا يطابق أي مجال أو خارج النطاق"
    if len(parts) == 1:
        return [(parts[0][0], question)], "مجال واحد"   # سؤال بسيط: نمرر النص كاملاً
    return parts, "سؤال مركّب: أكثر من مجال"
