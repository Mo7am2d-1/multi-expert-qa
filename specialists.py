"""خمسة متخصصين، كل واحد يجلب من مصدره الخاص ولا يجيب من الذاكرة.

كل متخصص يرجع Answer. إذا لم يجد إجابة موثقة: grounded=False.
لإضافة متخصص جديد: انظر README.
"""
import re
import time
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import arabic as ar
import fetcher


@dataclass
class Answer:
    specialist: str
    grounded: bool
    text: str
    source: str = ""


STOP = set("""who what whats what's when where which why how is are was were the a an of in on at to for
did does do has have had by from with about tell me please and or also any there it its i this that
be been as into than then so we you your explain define tell""".split())
HAS_ARABIC = re.compile(r"[\u0600-\u06FF]")


def stem(w):
    """جذر بسيط: أول 5 حروف (discovered ~ discovery ~ discover)."""
    return w[:5]


def split_sentences(text):
    """يقسم النص إلى جمل بدون كسر عند الاختصارات مثل c. أو U.S."""
    return re.split(r"(?<!\bc\.)(?<![A-Z]\.)(?<=[.!?])\s+(?=[A-Z\"(])", text)


def tokens(text):
    return [w for w in re.findall(r"[a-z0-9]+", text.lower().replace("'s", "")) if w not in STOP]


# ================================================================ 1) ويكيبيديا (إنجليزي + عربي)
AR_DISAMBIG = ("قد يشير إلى", "قد تشير إلى", "يمكن أن يشير", "يشير إلى", "may refer to", "can refer to")


class WikipediaSpecialist:
    """سؤال إنجليزي -> en.wikipedia.org ، سؤال عربي -> ar.wikipedia.org (نفس الخوارزمية)."""
    name = "wikipedia"
    label = "معرفة عامة (ويكيبيديا)"
    API = "https://en.wikipedia.org/w/api.php"
    API_AR = "https://ar.wikipedia.org/w/api.php"

    def _candidates(self, api, q, terms, arabic):
        """عناوين صفحات مرشحة: أفضل نتائج البحث + أسماء بحروف كبيرة + الكلمات المفتاحية."""
        s = fetcher.get_json(api + "?action=query&list=search&format=json&srlimit=6&srsearch="
                             + urllib.parse.quote_plus(" ".join(terms)))
        titles = [h["title"] for h in s["query"]["search"]]
        if not arabic:   # أسماء علم مثل "Great Pyramid of Giza" أو "France"
            for m in re.finditer(r"\b[A-Z][\w\-]*(?:\s+(?:of|al|the|de)?\s*[A-Z][\w\-]*)*", q):
                if m.group().lower() not in STOP:
                    titles.append(m.group())
        titles += terms                                              # كل كلمة وحدها (penicillin)
        titles += [f"{a} {b}" for a, b in zip(terms, terms[1:])]     # كل كلمتين
        seen, out = set(), []
        for t in titles:
            if t.lower() not in seen:
                seen.add(t.lower()); out.append(t)
        return out[:20]                                              # حد واجهة ويكيبيديا: 20

    def answer(self, q):
        arabic = ar.is_ar(q)
        if arabic:
            api, terms, words = self.API_AR, *ar.content_terms(q)
            stm, tok = ar.stem_ar, (lambda t: ar.content_terms(t)[1])
            split = lambda t: re.split(r"(?<=[.!?؟])\s+", t)
        else:
            api, words = self.API, tokens(q)
            terms = words
            stm, tok, split = stem, tokens, split_sentences
        if not words:
            return Answer(self.name, False, "لم أفهم موضوع السؤال.")
        try:
            titles = self._candidates(api, q, terms, arabic)
            d = fetcher.get_json(api + "?action=query&prop=extracts&exintro=1&explaintext=1&exlimit=max"
                                 "&redirects=1&format=json&titles=" + urllib.parse.quote("|".join(titles)))
        except fetcher.NoData as e:
            return Answer(self.name, False, f"لا توجد إجابة موثقة ({e}).")
        kw = {stm(w) for w in words}
        best = None
        for p in d["query"]["pages"].values():
            ext = p.get("extract", "")
            if not ext or len(ext) < 80 or any(m in ext[:300] for m in AR_DISAMBIG[:3] + AR_DISAMBIG[4:]):
                continue
            ttoks = tok(p["title"])
            tcov = sum(stm(t) in kw for t in ttoks) / max(len(ttoks), 1)   # كم من عنوان الصفحة موجود في السؤال
            tstems = {stm(t) for t in ttoks}
            sents = split(ext)[:12]
            scored = []
            for i, s in enumerate(sents):
                cov = len(kw & ({stm(t) for t in tok(s)} | tstems)) / len(kw)
                bonus = 0.0
                if arabic:
                    if re.match(r"(متى|امتى|أمتى|امتي)", q.strip()) and re.search(r"\d{3,4}", s):
                        bonus = 0.2
                else:
                    if re.match(r"(?i)(when|how many|what year)", q) and re.search(r"\d{3,4}", s):
                        bonus = 0.2
                    if re.match(r"(?i)who", q) and re.search(r"\b[A-Z][a-z]+ [A-Z][a-z]+", s):
                        bonus = 0.2
                scored.append((cov + bonus - 0.01 * i, i, s))
            top = sorted(scored, reverse=True)[:2]
            # نقبل الصفحة إذا: عنوانها يطابق السؤال وجملة تغطي أغلبه، أو جملة واحدة تغطي كل كلمات السؤال
            # (مثل صفحة "القاهرة" لسؤال "عاصمة مصر": العنوان لا يطابق لكن الجملة تجيب)
            if not ((tcov >= 0.5 and top[0][0] >= 0.6) or (len(kw) >= 2 and top[0][0] >= 0.99)):
                continue
            exact = 0.0
            if arabic:   # تطابق الكلمة تماماً (اديسون) أفضل من تطابق الجذر فقط (أديس): نفرّق بين أسماء متشابهة
                exact = sum(t in set(words) for t in ttoks) / max(len(ttoks), 1)
            score = exact + 2 * tcov + top[0][0] + 0.5 * len(tstems & kw) / len(kw) - 0.02 * len(ttoks)  # نفضّل العنوان الذي يغطي كلمات أكثر من السؤال
            if best is None or score > best[0]:
                best = (score, p["title"], top, tcov, ext)
        if not best:
            return Answer(self.name, False, "لم أجد صفحة تطابق السؤال بثقة كافية.")
        # الجواب: أول جملة من الصفحة (تعريف الموضوع) + أفضل جملتين مطابقتين للسؤال
        picked = {0: None}
        for _, i, s in best[2]:
            picked[i] = s
        lead = split(best[4])
        picked[0] = lead[0]
        text = " ".join(picked[i] if picked[i] else lead[i] for i in sorted(picked))[:700]
        host = "ar" if arabic else "en"
        url = f"https://{host}.wikipedia.org/wiki/" + urllib.parse.quote(best[1].replace(" ", "_"))
        return Answer(self.name, True, f"{best[1]}: {text}", url)


# ===================================================== 2) إحصاءات الدول (البنك الدولي)
INDICATORS = {  # اسم -> (كود المؤشر، الاسم، الوحدة، كلمات تدل عليه)
    "population": ("SP.POP.TOTL", "Population", "people",
                   ["population", "how many people", "inhabitants", "عدد سكان", "سكان", "تعداد"]),
    "gdp": ("NY.GDP.MKTP.CD", "GDP", "US$", ["gdp", "الناتج المحلي"]),
    "life": ("SP.DYN.LE00.IN", "Life expectancy at birth", "years", ["life expectancy", "متوسط العمر", "العمر المتوقع", "متوسط عمر"]),
    "area": ("AG.SRF.TOTL.K2", "Surface area", "sq. km",
             ["area of", "surface area", "square kilomet", "how big", "المساحة", "مساحة"]),
}
ALIASES = {"usa": "United States", "us": "United States", "america": "United States",
           "uk": "United Kingdom", "britain": "United Kingdom", "egypt": "Egypt, Arab Rep.",
           "russia": "Russian Federation", "korea": "Korea, Rep.", "turkey": "Turkiye",
           "iran": "Iran, Islamic Rep.", "syria": "Syrian Arab Republic"}
COUNTRIES_URL = "https://api.worldbank.org/v2/country?format=json&per_page=400"


def indicator_for(q):
    ql = q.lower()
    qn = ar.norm(q)    # للعربية: نقارن بعد التطبيع (همزات، تاء مربوطة...)
    return next((v for v in INDICATORS.values()
                 if any(k in ql or (ar.HAS_ARABIC.search(k) and ar.norm(k) in qn) for k in v[3])), None)


def find_country(q, countries):
    """يرجع (كود الدولة، الاسم) أو None. يفضل الاسم الأطول."""
    en = ar.country_in(q)            # أسماء الدول بالعربية (يتحمل: لليابان، بمصر)
    if en:
        q = q + " " + en
    ql = " " + re.sub(r"[^a-z ]", " ", q.lower().replace("'s", "")) + " "
    cands = {}
    for c in countries:
        if c["region"]["value"] == "Aggregates":
            continue
        cands[c["name"].split(",")[0].lower()] = (c["id"], c["name"])
    for alias, full in ALIASES.items():
        for c in countries:
            if c["name"] == full:
                cands[alias] = (c["id"], c["name"])
    for name in sorted(cands, key=len, reverse=True):
        if f" {name} " in ql:
            return cands[name]
    return None


class WorldBankSpecialist:
    name = "worldbank"
    label = "إحصاءات الدول (البنك الدولي)"

    def answer(self, q):
        ind = indicator_for(q)
        if not ind:
            return Answer(self.name, False, "المؤشر المطلوب غير مدعوم (المدعوم: السكان، الناتج المحلي، العمر المتوقع، المساحة).")
        try:
            countries = fetcher.get_json(COUNTRIES_URL)[1]
            country = find_country(q, countries)
            if not country:
                return Answer(self.name, False, "لم أجد اسم دولة في السؤال.")
            year = re.search(r"\b(19[6-9]\d|20[0-2]\d)\b", q)
            date = year.group(1) if year else "2022"  # بدون سنة نستخدم 2022 ليبقى الرد ثابتاً
            url = f"https://api.worldbank.org/v2/country/{country[0]}/indicator/{ind[0]}?format=json&date={date}"
            rows = fetcher.get_json(url)[1] or []
        except fetcher.NoData as e:
            return Answer(self.name, False, f"لا توجد إجابة موثقة ({e}).")
        if not rows or rows[0]["value"] is None:
            return Answer(self.name, False, f"البنك الدولي لا يملك قيمة لـ {ind[1]} في {country[1]} سنة {date}.")
        v = rows[0]["value"]
        if ar.is_ar(q):   # إجابة بالعربية (الأرقام بالإنجليزية)
            ar_name = next((a for a, e in ar.AR_COUNTRIES.items()
                            if (find_country(e, countries) or ("",))[0] == country[0]), country[1])
            text = f"{ar.INDICATOR_AR[ind[1]]} في {ar_name} عام {date}: {v:,.1f} {ar.UNIT_AR[ind[2]]}".replace(".0 ", " ")
            return Answer(self.name, True, text, url)
        return Answer(self.name, True, f"{ind[1]} of {country[1]} in {date}: {v:,.1f} {ind[2]}".replace(".0 ", " "), url)


# ============================================ 3) أسعار الصرف (Frankfurter / ECB)
CURRENCY_PHRASES = {"egyptian pound": "EGP", "egp": "EGP", "british pound": "GBP", "saudi riyal": "SAR",
                    "riyal": "SAR", "dirham": "AED", "جنيه": "EGP", "دولار": "USD", "يورو": "EUR"}
CURRENCY_WORDS = {"dollar": "USD", "usd": "USD", "euro": "EUR", "eur": "EUR", "pound": "GBP", "gbp": "GBP",
                  "yen": "JPY", "jpy": "JPY", "franc": "CHF", "chf": "CHF", "lira": "TRY", "try": "TRY",
                  "rupee": "INR", "inr": "INR", "yuan": "CNY", "cny": "CNY", "cad": "CAD", "aud": "AUD",
                  "sar": "SAR", "aed": "AED"}


def find_currencies(q):
    """يرجع رموز العملات بترتيب ظهورها (يفهم الجمع: euros، dollars)."""
    ql = q.lower()
    hits = []
    for phrase, code in CURRENCY_PHRASES.items():
        i = ql.find(phrase)
        if i >= 0:
            hits.append((i, code))
            ql = ql[:i] + " " * len(phrase) + ql[i + len(phrase):]   # لا نعدّه مرة ثانية (egyptian pound != pound)
    for m in re.finditer(r"[a-z]+", ql):
        w = m.group()
        code = CURRENCY_WORDS.get(w) or CURRENCY_WORDS.get(w.rstrip("s"))
        if code:
            hits.append((m.start(), code))
    out = []
    for _, code in sorted(hits):
        if code not in out:
            out.append(code)
    if ar.HAS_ARABIC.search(q):          # أسماء العملات بالعربية (دولار، يورو، جنيه استرليني...)
        arabic_hits = ar.find_currencies_ar(q)
        out = arabic_hits + [c for c in out if c not in arabic_hits]
    return out


class CurrencySpecialist:
    name = "currency"
    label = "أسعار الصرف (البنك المركزي الأوروبي عبر Frankfurter)"

    def answer(self, q):
        cur = find_currencies(q)
        if len(cur) < 2:
            return Answer(self.name, False, "أحتاج عملتين في السؤال (مثل USD و EUR).")
        try:
            supported = fetcher.get_json("https://api.frankfurter.dev/v1/currencies")
            missing = [c for c in cur[:2] if c not in supported]
            if missing:
                return Answer(self.name, False, f"العملة {', '.join(missing)} غير متوفرة في مصدر البنك المركزي الأوروبي.")
            date = re.search(r"\b(20\d\d-\d\d-\d\d|19\d\d-\d\d-\d\d)\b", q)
            when = date.group(1) if date else "latest"
            url = f"https://api.frankfurter.dev/v1/{when}?base={cur[0]}&symbols={cur[1]}"
            d = fetcher.get_json(url)
        except fetcher.NoData as e:
            return Answer(self.name, False, f"لا توجد إجابة موثقة ({e}).")
        rate = d["rates"].get(cur[1])
        if rate is None:
            return Answer(self.name, False, "لا يوجد سعر لهذا الزوج.")
        if ar.is_ar(q):
            n = ar.CURRENCY_NAME_AR
            return Answer(self.name, True, f"1 {n.get(cur[0], cur[0])} = {rate} {n.get(cur[1], cur[1])} بتاريخ {d['date']}", url)
        return Answer(self.name, True, f"1 {cur[0]} = {rate} {cur[1]} on {d['date']}", url)


# ============================================ 4) رياضة: كأس العالم (openfootball)
WC_URL = "https://raw.githubusercontent.com/openfootball/worldcup.json/master/{y}/worldcup.json"


def plain(s):
    """حروف صغيرة بدون علامات (Mbappé -> mbappe)."""
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def final_score(m):
    sc = m["score"]
    for k in ("et", "ft"):
        if k in sc:
            return sc[k], sc.get("p")
    return None, None


class SportsSpecialist:
    """مصدره: ملفات JSON مفتوحة لكأس العالم (github.com/openfootball/worldcup.json).
    لا يوجد مصدر مجاني بدون مفتاح موثوق للدوريات (جربنا: TheSportsDB يريد مفتاحاً، ESPN غير رسمي)،
    لذلك يدعم كأس العالم فقط ويعترف بذلك."""
    name = "sports"
    label = "كرة القدم: كأس العالم (openfootball)"

    def answer(self, q):
        arabic = ar.is_ar(q)
        ql = ar.norm(q) if arabic else plain(q)
        if arabic:
            ql = ql.replace("كاس العالم", "world cup")   # كأس العالم بعد التطبيع
        if "world cup" not in ql:
            return Answer(self.name, False, "أدعم كأس العالم فقط (لا يوجد مصدر مجاني بدون مفتاح للدوريات).")
        y = re.search(r"\b(19[3-9]\d|20[0-2]\d)\b", q)
        if not y:
            return Answer(self.name, False, "اذكر سنة كأس العالم.")
        year = y.group(1)
        try:
            data = fetcher.get_json(WC_URL.format(y=year))
        except fetcher.NoData as e:
            return Answer(self.name, False, f"لا توجد بيانات لكأس العالم {year} ({e}).")
        matches = data["matches"]
        src = WC_URL.format(y=year)
        final = next((m for m in matches if m["round"] == "Final"), None)
        goals = {}
        for m in matches:
            for g in m.get("goals1", []) + m.get("goals2", []):
                if not g.get("owngoal"):
                    goals[g["name"]] = goals.get(g["name"], 0) + 1
        # نوحّد الأسماء المختصرة: "Mbappé" و "Kylian Mbappé" لاعب واحد
        for short in [n for n in goals if " " not in n]:
            full = [n for n in goals if " " in n and plain(n.split()[-1]) == plain(short)]
            if full:
                goals[full[0]] += goals.pop(short)
        T = (lambda t: ar.TEAM_AR.get(t, t)) if arabic else (lambda t: t)
        # 1) أهداف لاعب معين (أسماء اللاعبين لاتينية في المصدر، فالسؤال يجب أن يحتوي الاسم بحروف لاتينية)
        if "goals" in ql:
            for name, n in goals.items():
                if any(len(t) >= 4 and t in ql for t in plain(name).split()):
                    return Answer(self.name, True, f"{name} scored {n} goals at World Cup {year}.", src)
        # 2) هداف البطولة
        if "scorer" in ql or "golden boot" in ql or "most goals" in ql or "هداف" in ql:
            top = max(goals.values())
            names = ", ".join(n for n, v in goals.items() if v == top)
            if arabic:
                return Answer(self.name, True, f"هداف كأس العالم {year}: {names} ({top} أهداف).", src)
            return Answer(self.name, True, f"Top scorer at World Cup {year}: {names} ({top} goals).", src)
        if not final:
            return Answer(self.name, False, "لا توجد مباراة نهائية في البيانات.")
        (a, b), pens = final_score(final)[0], final_score(final)[1]
        t1, t2 = final["team1"], final["team2"]
        line = f"World Cup {year} final: {t1} {a}-{b} {t2}" + (f" ({pens[0]}-{pens[1]} on penalties)" if pens else "")
        pens_ar = f" ({pens[0]}-{pens[1]} بركلات الترجيح)" if pens else ""
        line_ar = f"نهائي كأس العالم {year}: {T(t1)} {a}-{b} {T(t2)}{pens_ar}"
        # 3) نتيجة النهائي
        if ("score" in ql and "final" in ql) or ("نتيجه" in ql and "نهائي" in ql):
            return Answer(self.name, True, line_ar if arabic else line, src)
        # 4) البطل
        if re.search(r"\b(won|win|winner|champion|champions)\b", ql) or any(w in ql for w in ("كسب", "فاز", "بطل", "فوز", "حقق")):
            sa, sb = pens if pens else (a, b)
            champ = t1 if sa > sb else t2
            if arabic:
                return Answer(self.name, True, f"بطل كأس العالم {year}: {T(champ)}. ({line_ar})", src)
            return Answer(self.name, True, f"Winner of World Cup {year}: {champ}. ({line})", src)
        return Answer(self.name, False, "نوع السؤال الرياضي غير مدعوم (المدعوم: البطل، نتيجة النهائي، الهداف، أهداف لاعب).")


# ============================================ 5) علوم وطب (PubMed E-utilities)
EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
SCI_FILLER = set("""research study studies paper papers evidence recent say says according journal published
publish results result trial trials literature scientific science is there any on about for does what
which who how are can cause causes""".split())


def ar_wiki_langlink(word):
    """رابط يرجع العنوان الإنجليزي لأقرب صفحة عربية للكلمة (أول نتيجة بحث)."""
    return ("https://ar.wikipedia.org/w/api.php?action=query&generator=search&gsrlimit=1&redirects=1"
            "&prop=langlinks&lllang=en&format=json&gsrsearch=" + urllib.parse.quote(word))


class ScienceSpecialist:
    """يبحث في PubMed (قاعدة الأبحاث الطبية الأمريكية، مجانية بلا مفتاح).
    تنبيه: يرجع أبحاثاً ذات صلة وليس 'الحقيقة النهائية'؛ هو يدل على المصدر ولا يحكم."""
    name = "science"
    label = "علوم وطب (PubMed)"

    def answer(self, q):
        arabic = ar.is_ar(q)
        if arabic:   # PubMed بالإنجليزية: قاموس صغير أولاً، ثم روابط اللغات في ويكيبيديا العربية للكلمات الجديدة
            qn = ar.norm(q)
            raw = []
            for k, v in ar.SCIENCE_GLOSSARY.items():
                if " " in k and k in qn:
                    raw.append(v); qn = qn.replace(k, " ")
            unresolved = []
            for w in ar.WORD.findall(qn):
                n = ar.strip_prefix(w)
                if n.startswith("و") and ar.strip_prefix(n[1:]) in ar.SCIENCE_GLOSSARY:
                    n = ar.strip_prefix(n[1:])
                elif w.startswith("و") and len(w) > 3:
                    n = ar.strip_prefix(w[1:])
                if n in ar.SCIENCE_GLOSSARY:
                    raw.append(ar.SCIENCE_GLOSSARY[n])
                elif n in ar.SCIENCE_MODIFIERS:
                    if ar.SCIENCE_MODIFIERS[n]:
                        raw.append(ar.SCIENCE_MODIFIERS[n])
                elif n not in ar.AR_STOP and n not in ar.SCIENCE_FILLER_AR and not n.isdigit():
                    unresolved.append(w)
            for w in unresolved:    # ترجمة مجانية بلا مفتاح: عنوان صفحة الكلمة في ويكيبيديا العربية -> عنوانها الإنجليزي
                try:
                    r = fetcher.get_json(ar_wiki_langlink(w))
                    page = next(iter(r.get("query", {}).get("pages", {}).values()), {})
                    en = next((l["*"] for l in page.get("langlinks", []) if l["lang"] == "en"), None)
                except fetcher.NoData:
                    en = None
                if en:
                    raw.append(en)
            if not raw:
                return Answer(self.name, False, "لم أستطع ترجمة مصطلحات السؤال العلمية إلى الإنجليزية.")
        else:
            words = [w for w in tokens(q) if w not in SCI_FILLER]
            raw = [w for w in re.findall(r"[A-Za-z0-9\-]+", q) if w.lower() in set(words)]
        if not raw:
            return Answer(self.name, False, "لم أفهم موضوع البحث.")
        try:
            n_terms = len(raw)
            while True:   # إذا لم توجد نتائج بكل الكلمات نحذف الكلمة الأخيرة ونعيد (ونذكر ذلك في الجواب)
                term = urllib.parse.quote_plus(" ".join(raw[:n_terms]))
                s = fetcher.get_json(f"{EUTILS}esearch.fcgi?db=pubmed&retmode=json&retmax=3&sort=relevance&term={term}")
                ids = s["esearchresult"]["idlist"]
                if ids or n_terms <= 1:
                    break
                n_terms -= 1
            raw = raw[:n_terms]
            if not ids:
                return Answer(self.name, False, "لا توجد أبحاث مطابقة في PubMed.")
            sm = fetcher.get_json(f"{EUTILS}esummary.fcgi?db=pubmed&retmode=json&id={','.join(ids)}")["result"]
        except fetcher.NoData as e:
            return Answer(self.name, False, f"لا توجد إجابة موثقة ({e}).")
        lines = []
        for i in ids:
            r = sm[i]
            lines.append(f"{r['title']} ({r['source']}, {r['pubdate'][:4]}, PMID {i})")
        text = ((f"بحثت في PubMed عن: {' '.join(raw)}. أهم الأبحاث (العناوين بالإنجليزية): ") if arabic else "Top PubMed papers: ") + " | ".join(lines)
        return Answer(self.name, True, text, f"https://pubmed.ncbi.nlm.nih.gov/{ids[0]}/")


SPECIALISTS = {s.name: s for s in (WikipediaSpecialist(), WorldBankSpecialist(), CurrencySpecialist(),
                                   SportsSpecialist(), ScienceSpecialist())}
