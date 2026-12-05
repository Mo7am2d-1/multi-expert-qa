"""أدوات اللغة العربية: تطبيع النص، جذور خفيفة، لهجة مصرية، قاموس علمي، أسماء فرق.

التطبيع (norm) يوحّد كتابات الحروف التي يخطئ فيها الناس:
  - الحركات (التشكيل) والتطويل (ـ) تُحذف
  - أ إ آ ٱ  ->  ا        (الهمزات)
  - ى -> ي ، ة -> ه ، ؤ -> و ، ئ -> ي
نستعمله للمقارنة والبحث عن الكلمات فقط، ولا نغيّر النص الذي يراه المستخدم.
"""
import difflib
import re

TASHKEEL = re.compile(r"[\u064B-\u0652\u0670\u0640]")
HAS_ARABIC = re.compile(r"[\u0600-\u06FF]")
WORD = re.compile(r"[\u0621-\u065F\u0670\u0671a-zA-Z0-9]+")   # بدون علامات الترقيم العربية ؟ ، ؛


def norm(s):
    s = TASHKEEL.sub("", s)
    for a in "أإآٱ":
        s = s.replace(a, "ا")
    return s.replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي").lower()


_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def ascii_digits(s):
    """الأرقام الهندية (٢٠٢٠) والفارسية -> 2020، لتفهمها كل الدوال التي تبحث عن سنة أو رقم."""
    return s.translate(_DIGITS)


def is_ar(q):
    """السؤال عربي إذا كانت الحروف العربية أكثر من اللاتينية."""
    ar = len(re.findall(r"[\u0600-\u06FF]", q))
    la = len(re.findall(r"[A-Za-z]", q))
    return ar > la


PREFIXES = ("وال", "بال", "كال", "فال", "لل", "ال")


def strip_prefix(w):
    """يحذف الألف واللام وما يسبقها: (والمدرسة، بالدولار، لليابان -> مدرسة، دولار، يابان)."""
    for p in PREFIXES:
        if w.startswith(p) and len(w) - len(p) >= 3:
            return w[len(p):]
    return w


def stem_ar(w):
    """جذر خفيف للمقارنة: بدون ال وبدون لواحق شائعة، وأول 4 حروف فقط."""
    w = strip_prefix(norm(w))
    for suf in ("ات", "ان", "ون", "ين", "ها", "ه", "ي"):
        if len(w) > 4 and w.endswith(suf):
            w = w[:-len(suf)]
            break
    return w[:4]


# كلمات لا تدل على الموضوع (أدوات سؤال بالفصحى والمصرية)، مكتوبة بعد التطبيع
AR_STOP = set(norm(w) for w in """من ما ماذا متى امتى امتي ايه إيه اين فين كم كام كيف ازاي ليه لماذا هل في على علي عن
إلى الى مع هو هي هذا هذه ده دي دا اللي الذي التي كان كانت يا قول قولي عرفني اشرح لو و او أو ان إن
هي هو كانو كانوا بتاع بتاعت عايز عاوز اعرف لي ليا لنا لك""".split())

# لهجة مصرية -> فصحى (المفتاح بعد التطبيع)
DIALECT = {norm(k): v for k, v in {
    "التليفون": "الهاتف", "تليفون": "هاتف", "التلفون": "الهاتف", "تلفون": "هاتف",
    "التانية": "الثانية", "التانيه": "الثانية", "تاني": "ثاني",
    "كسب": "فاز", "كاس": "كأس", "النهارده": "اليوم", "بكره": "غدا",
    "فين": "اين", "امتى": "متى", "مين": "من", "ايه": "ما", "كام": "كم", "ازاي": "كيف",
    "ليه": "لماذا", "احسن": "افضل", "الموبايل": "الهاتف المحمول",
}.items()}


def content_terms(q):
    """يرجع (كلمات للبحث بصيغتها الفصحى، نفس الكلمات بعد التطبيع)."""
    terms, normed = [], []
    for raw in WORD.findall(q):
        n = norm(raw)
        if n in AR_STOP:
            continue
        std = DIALECT.get(n, raw)
        if norm(std) in AR_STOP:
            continue
        terms.append(std)
        normed.append(norm(std))
    return terms, normed


# أسماء دول (للبنك الدولي) بدون ال: المفتاح بعد التطبيع وحذف ال
AR_COUNTRIES = {"مصر": "Egypt", "السعودية": "Saudi Arabia", "اليابان": "Japan", "فرنسا": "France",
                "ألمانيا": "Germany", "الصين": "China", "الهند": "India", "تركيا": "Turkey",
                "المغرب": "Morocco", "الجزائر": "Algeria", "السودان": "Sudan", "الأردن": "Jordan",
                "العراق": "Iraq", "سوريا": "Syria", "لبنان": "Lebanon", "الإمارات": "United Arab Emirates",
                "أمريكا": "United States", "بريطانيا": "United Kingdom", "البرازيل": "Brazil",
                "تونس": "Tunisia", "ليبيا": "Libya", "اليمن": "Yemen", "قطر": "Qatar", "الكويت": "Kuwait",
                "إيطاليا": "Italy", "إسبانيا": "Spain", "روسيا": "Russian Federation", "كندا": "Canada",
                "أستراليا": "Australia", "نيجيريا": "Nigeria", "إندونيسيا": "Indonesia", "باكستان": "Pakistan"}
AR_COUNTRY_KEYS = {strip_prefix(norm(k)): v for k, v in AR_COUNTRIES.items()}


def country_in(q):
    """اسم الدولة بالإنجليزية إن وُجد في سؤال عربي (يتحمل: لليابان، بمصر، والسعودية)."""
    for w in WORD.findall(q):
        n = norm(w)
        cands = {n, strip_prefix(n)}
        if n.startswith("ب") or n.startswith("و") or n.startswith("ل"):
            cands.add(strip_prefix(n[1:]))
        for c in cands:
            if c in AR_COUNTRY_KEYS:
                return AR_COUNTRY_KEYS[c]
    # لم نجد تطابقاً تاماً: نجرّب تطابقاً تقريبياً لتحمل أخطاء الكتابة (اليبان -> اليابان)
    for w in WORD.findall(q):
        n = strip_prefix(norm(w))
        if len(n) >= 4:
            close = difflib.get_close_matches(n, list(AR_COUNTRY_KEYS), n=1, cutoff=0.8)
            if close:
                return AR_COUNTRY_KEYS[close[0]]
    return None


INDICATOR_AR = {"Population": "عدد السكان", "GDP": "الناتج المحلي الإجمالي",
                "Life expectancy at birth": "متوسط العمر المتوقع", "Surface area": "المساحة"}
UNIT_AR = {"people": "نسمة", "US$": "دولار أمريكي", "years": "سنة", "sq. km": "كم²"}

# عملات: كلمة (بعد التطبيع وحذف ال) -> رمز
CURRENCY_AR = {"جنيه استرليني": "GBP", "جنيه مصري": "EGP", "استرليني": "GBP", "جنيه": "EGP",
               "دولار": "USD", "يورو": "EUR", "ريال سعودي": "SAR", "ريال": "SAR", "درهم": "AED",
               "ين": "JPY", "فرنك": "CHF", "ليره": "TRY", "روبيه": "INR", "يوان": "CNY"}
CURRENCY_NAME_AR = {"USD": "دولار أمريكي", "EUR": "يورو", "GBP": "جنيه إسترليني", "JPY": "ين ياباني",
                    "CHF": "فرنك سويسري", "TRY": "ليرة تركية", "INR": "روبية هندية", "CNY": "يوان صيني",
                    "CAD": "دولار كندي", "AUD": "دولار أسترالي", "EGP": "جنيه مصري", "SAR": "ريال سعودي",
                    "AED": "درهم إماراتي"}


def find_currencies_ar(q):
    def clean(w):               # بالين -> ين (نسمح بجذر قصير إذا كان اسم عملة معروفاً)
        w = norm(w)
        for p in PREFIXES:
            if w.startswith(p) and w[len(p):] in CURRENCY_AR:
                return w[len(p):]
        return strip_prefix(w)
    words = [clean(w) for w in WORD.findall(q)]
    hits, i = [], 0
    while i < len(words):
        two = " ".join(words[i:i + 2])
        if two in CURRENCY_AR:
            hits.append(CURRENCY_AR[two]); i += 2
        elif words[i] in CURRENCY_AR:
            hits.append(CURRENCY_AR[words[i]]); i += 1
        else:
            long_keys = [k for k in CURRENCY_AR if len(k) >= 4 and " " not in k]
            close = difflib.get_close_matches(words[i], long_keys, n=1, cutoff=0.8) if len(words[i]) >= 4 else []
            if close:                                     # خطأ كتابة: دولارر، يوروو، روبيا
                hits.append(CURRENCY_AR[close[0]])
            i += 1
    out = []
    for h in hits:
        if h not in out:
            out.append(h)
    return out


# فريق -> بالعربية (للإجابات الرياضية)
TEAM_AR = {"France": "فرنسا", "Croatia": "كرواتيا", "Argentina": "الأرجنتين", "Germany": "ألمانيا",
           "Spain": "إسبانيا", "Italy": "إيطاليا", "Brazil": "البرازيل", "Netherlands": "هولندا",
           "England": "إنجلترا", "Uruguay": "أوروغواي", "Portugal": "البرتغال", "Belgium": "بلجيكا",
           "Morocco": "المغرب", "Egypt": "مصر", "Saudi Arabia": "السعودية", "Tunisia": "تونس",
           "Algeria": "الجزائر", "Japan": "اليابان", "Mexico": "المكسيك", "Switzerland": "سويسرا",
           "Russia": "روسيا", "Sweden": "السويد", "Denmark": "الدنمارك", "Poland": "بولندا",
           "Senegal": "السنغال", "Ghana": "غانا", "Cameroon": "الكاميرون", "Nigeria": "نيجيريا",
           "Colombia": "كولومبيا", "Chile": "تشيلي", "Paraguay": "باراغواي", "Australia": "أستراليا",
           "Canada": "كندا", "Serbia": "صربيا", "Iran": "إيران", "Qatar": "قطر", "Ecuador": "الإكوادور",
           "Wales": "ويلز", "Costa Rica": "كوستاريكا", "South Korea": "كوريا الجنوبية", "USA": "الولايات المتحدة",
           "Turkey": "تركيا", "Ivory Coast": "ساحل العاج", "Slovakia": "سلوفاكيا", "Ukraine": "أوكرانيا"}

# قاموس علمي صغير عربي -> إنجليزي (PubMed بالإنجليزية). المفتاح بعد التطبيع وحذف ال
SCIENCE_GLOSSARY = {strip_prefix(norm(k)): v for k, v in {
    "فيتامين د": "vitamin D", "ضغط الدم": "hypertension", "السكر": "diabetes", "السكري": "diabetes",
    "السرطان": "cancer", "ميتفورمين": "metformin", "الميتفورمين": "metformin", "كورونا": "COVID-19",
    "كوفيد": "COVID-19", "القلب": "heart disease", "الاسبرين": "aspirin", "الصيام": "fasting",
    "النوم": "sleep", "الميلاتونين": "melatonin", "السمنه": "obesity", "الربو": "asthma",
    "الملاريا": "malaria", "اللقاح": "vaccine", "الزهايمر": "Alzheimer", "الكبد": "liver",
    "الاكتئاب": "depression", "القهوه": "coffee", "التدخين": "smoking", "الكوليسترول": "cholesterol",
}.items()}
SCIENCE_GLOSSARY.update({strip_prefix(norm(k)): v for k, v in {
    "الانفلونزا": "influenza", "الرشح": "common cold", "الصداع": "headache", "الشقيقه": "migraine",
    "الجلطه": "stroke", "السكته الدماغيه": "stroke", "الكلى": "kidney disease", "الرئه": "lung",
    "الدماغ": "brain", "الذاكره": "memory", "التوحد": "autism", "الصرع": "epilepsy", "الحساسيه": "allergy",
    "المضادات الحيويه": "antibiotics", "المضاد الحيوي": "antibiotics", "البنسلين": "penicillin",
    "الانسولين": "insulin", "الكورتيزون": "corticosteroid", "الباراسيتامول": "paracetamol",
    "الايبوبروفين": "ibuprofen", "فيتامين ج": "vitamin C", "فيتامين ب": "vitamin B", "الحديد": "iron",
    "الكالسيوم": "calcium", "الزنك": "zinc", "اوميغا 3": "omega-3", "البروبيوتيك": "probiotics",
    "التمارين": "exercise", "الرياضه": "exercise", "الوزن": "weight loss", "الحميه": "diet",
    "الملح": "sodium", "السكريات": "sugar", "الجينات": "genes", "الخلايا الجذعيه": "stem cells",
    "العلاج المناعي": "immunotherapy", "العلاج الكيميائي": "chemotherapy", "الايدز": "HIV",
    "التهاب الكبد": "hepatitis", "السل": "tuberculosis", "الجدري": "smallpox", "الحمل": "pregnancy",
    "الاطفال": "children", "كبار السن": "elderly", "المراهقين": "adolescents", "القلق": "anxiety",
    "التوتر": "stress", "الادمان": "addiction", "الكحول": "alcohol", "الشاي": "tea", "الكوفيد": "COVID-19",
    "الذكاء الاصطناعي": "artificial intelligence", "العظام": "bone", "هشاشه العظام": "osteoporosis",
    "الجلد": "skin", "العيون": "eye", "السمع": "hearing", "الاسنان": "dental", "الدم": "blood",
    "الكوليسترول": "cholesterol", "الانيميا": "anemia", "فقر الدم": "anemia", "الغده الدرقيه": "thyroid",
}.items()})
# كلمات توصيف شائعة في أسئلة الأبحاث (تُترجم أو تُسقط)
SCIENCE_MODIFIERS = {strip_prefix(norm(k)): v for k, v in {
    "علاج": "treatment", "تاثير": "effect", "اثر": "effect", "اعراض": "symptoms", "اسباب": "causes",
    "وقايه": "prevention", "فوائد": "benefits", "اضرار": "risks", "مرض": "", "امراض": "", "عند": "",
    "تمارين": "exercise", "رياضيه": "", "هل": "", "يوجد": "", "تاثيره": "effect", "علي": "", "على": "",
}.items()}
SCIENCE_FILLER_AR = set(norm(w) for w in """ابحاث بحث دراسات دراسه ورقه علميه عن حول هل يوجد في""".split())
