# Multi-Expert Q&A (Arabic and English)

Ask a question in Arabic or English. A router sends it to the specialist that owns the right source, each specialist fetches a real answer, and an aggregator merges what came back into one reply with the sources listed. No API key, no paid service, no model calls: Python standard library only.

The web page (`python app.py --web`) is a small right-to-left page: a question box, the final answer with its sources, and the router's decision underneath. Ask it "دراسات عن علاج الربو عند الاطفال" (studies on treating asthma in children) and the science specialist translates the terms, searches PubMed, and returns three papers with their links.

## What it does

- Reads a question in Modern Standard Arabic, Egyptian Arabic or English, including light typos.
- Decides which of five specialists should answer. Compound questions ("population of Japan 2020 and who invented the telephone") are split and each part goes to its own specialist.
- Fetches from free sources that need no key: Wikipedia, the World Bank, the ECB reference rates, World Cup data, PubMed.
- Merges the grounded answers, labels each part with the specialist that produced it, and keeps the source URL.
- Refuses when nothing can be grounded, and says which specialist declined and why. It does not fill the gap with a guess.

## Architecture

```
question (Arabic or English)
        |
        v
   router.py          keyword rules per domain, Arabic normalisation,
                      fuzzy first word, compound split, out-of-scope refusal
        |
        v
  specialists.py      wikipedia (en + ar) | worldbank | currency | sports | science
                      each fetches from its own free source
        |
        v
 aggregator.py        keeps only grounded answers, merges them,
                      names the contributors, refuses when none are grounded
        |
        v
   app.py / web.py    command line, or a small right-to-left web page
```

**Router (`router.py`).** Rules, not a model, so you can read and change them. Per-domain keyword lists in English and Arabic, an out-of-scope list (opinion, weather, writing requests, predictions) that sends nothing, and a splitter that cuts compound questions at " and " or at an attached Arabic "و" (وسعر، ومين). A split is only accepted when both halves are understood and land on different specialists. The Arabic branch normalises the text first, then matches the first word with a fuzzy comparison so a small typo does not lose the route.

**Specialists (`specialists.py`).** Each has a `name` and `answer(question)` returning an `Answer` with a grounded flag, the text and a source URL. All network access goes through `fetcher.get_json`, so every response is cached and nothing bypasses the cache.

**Aggregator (`aggregator.py`).** Converts Arabic-Indic digits once, calls the router, collects the specialist answers, then keeps only the grounded ones. If none are grounded it returns "no grounded answer" with each specialist's reason. Answers come back in the language of the question.

**Arabic layer (`arabic.py`).** Character normalisation (tashkeel, hamza forms, ى/ي, ة/ه), prefix stripping (ال، وال، بال، لل), a light stemmer, an Egyptian-to-standard map (التليفون to الهاتف, كسب to فاز), Arabic names for countries, currencies and teams, a science glossary of about 100 terms plus modifier words, Arabic-Indic and Persian digit conversion, and fuzzy matching for country and currency names.

**Command line and web (`app.py`, `web.py`).** One question on the command line, or `--web` for a small RTL page on port 8000.

## Sources

| Specialist | Source | Answers |
|---|---|---|
| `wikipedia` | Wikipedia API, English and Arabic (search + lead section) | General knowledge: people, places, history, definitions |
| `worldbank` | World Bank API | Population, GDP, life expectancy, surface area by country and year |
| `currency` | Frankfurter, ECB reference rates | Exchange rate between two currencies on a date (about 30 currencies, no Egyptian pound) |
| `sports` | openfootball/worldcup.json on GitHub | World Cup only: champion, final score, top scorer, goals by a player |
| `science` | PubMed E-utilities (NCBI) | The three most relevant papers, with PMIDs and links |

The World Cup restriction is deliberate: TheSportsDB wants a key and ESPN has no official keyless API, so the system covers what it can verify and says so for league questions.

## How to run

Python 3.9 or newer. No packages to install.

```
git clone https://github.com/Mo7am2d-1/multi-expert-qa.git
cd multi-expert-qa

python app.py --live "What is the population of Egypt in 2020?"
python app.py --live "كم عدد سكان مصر في ٢٠٢٠"
python app.py --live --web        # http://localhost:8000
```

`--live` fetches from the internet and writes every response to `data/cache.json`. Without `--live` the system answers from that cache only, so it works offline and gives the same result every time.

The cache is not in this repository: it is about 1.1 MB of raw API responses, which nobody wants to read in a code review. The first run therefore has to be `--live`. After that, the questions you have already asked work offline.

Wikipedia rate-limits with HTTP 429 when hit quickly. `fetcher.py` spaces requests per host (0.7 s) and retries four times with backoff. If it still fails, wait a minute and rerun; everything fetched before the failure stays in the cache.

## How to add a specialist

1. In `specialists.py`, write a class with `name` and `answer(self, question)` that returns `Answer(self.name, grounded, text, source)`. Fetch data only through `fetcher.get_json(url)`. Return `grounded=False` when you find nothing, never an invented answer.
2. Add an instance to `SPECIALISTS` at the bottom of the file.
3. In `router.py`, add its keywords to `classify_clause` (and `classify_clause_ar` for Arabic). Order matters: the most specific test first, because the Wikipedia test is the fallback.
4. Add questions for it with `add_question.py`, run `python evaluate.py --live` once to fill the cache, then `python evaluate.py`.

```
python add_question.py "Who wrote Hamlet?" --check wikipedia:contains:Shakespeare
python add_question.py "population of India in 2020" --check worldbank:range:1.3e9:1.45e9
python add_question.py "USD to EGP today" --check currency:no_answer
python add_question.py "مين كتب هاملت" --check wikipedia:contains:شكسبير --set eval_set_ar.json
```

## Evaluation

**Method.** Each question set was written by hand and hashed with SHA-256 before the code changed; the hashes are in `frozen_hashes.txt`. Every item states the specialist it should route to and one check: a substring the answer must contain, a numeric range, or `no_answer`, where the correct behaviour is a refusal. Two numbers are reported per set: routing accuracy and answer accuracy. A refusal question counts as correct only when no specialist contributed, so answering confidently is a miss.

**Results for this version (v4).**

| Set | Questions | Router | Answers |
|---|---|---|---|
| `eval_set.json` (English) | 50 | 50/50 | **42/50 (84%)** |
| `eval_holdout.json` (English) | 12 | 12/12 | 10/12 |
| `eval_set_v1_20.json` (English, v1 questions) | 20 | 20/20 | 19/20 |
| `eval_holdout_ar3.json` (Arabic, unseen) | 13 | 11/13 | **7/13 (54%)** |

The honest reading of the 42/50: seven of those 42 are correct refusals, so among the 43 answerable English questions it is 35/43 (81%). The Arabic unseen number is 7/13, and one of the seven is a correct refusal, so among the 12 answerable Arabic questions it is 6/12 (50%).

**Arabic sets in order, and what each one is worth.**

| Set | Written | First run (before fixes) | After fixes |
|---|---|---|---|
| `eval_set_ar.json`, 20 | before the Arabic code | 4/20 (20%) | 19/20 (95%) |
| `eval_holdout_ar.json`, 14 | after the dev set | 7/14 (50%) | 12/14 (86%) |
| `eval_holdout_ar2.json`, 19 | before round-4 code | 11/19 (58%) | 19/19 (100%) |
| `eval_holdout_ar3.json`, 13 | before round-4 code | 7/13 (54%) | 9/13 (69%) |

Only the "first run" column is an unseen number. The "after fixes" column was measured with code written while looking at those questions, so it is a development score and should not be quoted as accuracy. The 20-question dev set was written by the same person who wrote the code, so 19/20 there is also a development score.

**Caveat that matters.** The same author wrote the code and the questions. These are not independent benchmarks. The real test is twenty Arabic questions written by someone who has never read the router keywords.

**Reproduce it.**

```
python evaluate.py --live          # fill the cache once
python evaluate.py                 # same numbers, offline, every time
python evaluate.py --set eval_holdout_ar3.json
```

The stored outputs are in `evaluation_output*.txt`; the files ending in `_FIRST_RUN.txt` are the first, pre-fix runs.

## Known limitations

- The router is keyword rules. A phrasing nobody anticipated routes wrong until its keywords are added. This is the single biggest source of Arabic misses (متوسط عمر, يساوي, بالليره).
- Superlative questions fail in both languages: "tallest mountain", "biggest country". The answer lives on a different page than the one the question names.
- Arabic names that differ by one letter can pick the wrong page (توماس إديسون returned Thomas Adès, the composer).
- Sports covers the World Cup only. Statistics, sports and PubMed are English sources; Arabic output translates labels, units and some names, but player names stay Latin, and there is no Arabic statistical source at all.
- Science coverage depends on the glossary and on Arabic Wikipedia having an English title for the term. PubMed returns the most relevant papers, which is not the same as the correct answer to a question.
- Compound splitting breaks names that contain "and", such as Trinidad and Tobago.
- The expected values in the question sets are not always right, and a wrong expectation counts as a miss. Known cases: Nigeria 2020 population, EUR/TRY on 2022-08-01, Saudi Arabia 2019 population, Canada's area. They are visible in the eval outputs.
- `data/cache.json` grows without limit. Delete it to start clean.

## Project layout

```
app.py                 command line entry point
web.py                 RTL web page (standard library http.server)
router.py              question to specialist(s)
specialists.py         the five specialists and their sources
aggregator.py          merge and refusal logic
arabic.py              Arabic normalisation, names, glossary
fetcher.py             HTTP with cache, rate spacing and retries
evaluate.py            runs a question set and prints the scores
add_question.py        append a question to a set
eval_*.json            question sets
evaluation_output*.txt stored results
frozen_hashes.txt      SHA-256 of each set, taken before code changes
README.ar.md           the Arabic README, kept as it was written
```

## Licence

MIT. See [LICENSE](LICENSE).

---

# بالعربية

نظام للأسئلة والأجوبة بالعربية والإنجليزية: موجّه يختار المتخصص المناسب، خمسة متخصصين يجلب كل منهم من مصدره المجاني بلا مفتاح، ومجمّع يكتب إجابة واحدة موثقة ويذكر المصدر. بايثون 3.9 أو أحدث، مكتبة قياسية فقط: لا مكتبات، لا مفتاح API، لا دفع.

## ما يفعله

- يقرأ السؤال بالفصحى أو بالمصرية أو بالإنجليزية، ويتحمل أخطاء كتابة بسيطة.
- يقرر أي متخصص يجيب، ويقسّم السؤال المركّب ("عدد سكان اليابان 2020 ومين اخترع التليفون") ويعطي كل جزء لمن يجيبه.
- يجلب من مصادر مجانية: ويكيبيديا (عربي وإنجليزي)، البنك الدولي، أسعار البنك المركزي الأوروبي، بيانات كأس العالم، PubMed.
- يدمج الإجابات الموثقة فقط، ويذكر من ساهم ومصدر كل جزء.
- إذا لم يجد إجابة موثقة يقول ذلك ويشرح سبب رفض كل متخصص، ولا يخمّن.

## البنية

```
السؤال
  |
  v
router.py        كلمات مفتاحية لكل مجال، تطبيع عربي، تصحيح الكلمة الأولى،
                 تقسيم الأسئلة المركّبة، ورفض الأسئلة خارج النطاق
  |
  v
specialists.py   wikipedia (en/ar) | worldbank | currency | sports | science
  |
  v
aggregator.py    يحتفظ بالموثق فقط، يدمج، يسمّي المساهمين، ويرفض إذا لم يوجد شيء موثق
  |
  v
app.py / web.py  سطر الأوامر، أو صفحة ويب صغيرة من اليمين إلى اليسار
```

`arabic.py` فيه التطبيع (التشكيل، الهمزات، ى/ي، ة/ه)، حذف السوابق (ال، وال، بال، لل)، جذر خفيف، قاموس لهجة مصرية، أسماء دول وعملات وفرق، قاموس علمي نحو 100 مصطلح، تحويل الأرقام الهندية (٢٠٢٠ إلى 2020)، ومطابقة تقريبية لأسماء الدول والعملات.

## المصادر

| المتخصص | المصدر | يجيب عن |
|---|---|---|
| `wikipedia` | Wikipedia API، إنجليزي وعربي (بحث + مقدمة الصفحة) | معرفة عامة: أشخاص، أماكن، تاريخ، تعريفات |
| `worldbank` | World Bank API | السكان، الناتج المحلي، العمر المتوقع، المساحة |
| `currency` | Frankfurter (أسعار البنك المركزي الأوروبي) | سعر الصرف بين عملتين بتاريخ (نحو 30 عملة، بدون الجنيه المصري) |
| `sports` | openfootball/worldcup.json على GitHub | كأس العالم فقط: البطل، نتيجة النهائي، الهداف، أهداف لاعب |
| `science` | PubMed E-utilities | أهم 3 أبحاث، مع PMID ورابط |

## التشغيل

```
python app.py --live "كم عدد سكان مصر في ٢٠٢٠"
python app.py --live --web        # http://localhost:8000
python evaluate.py                # التقييم على 50 سؤالاً
```

`--live` يجلب من الإنترنت ويحفظ كل رد في `data/cache.json`. بدونه يجيب من الـ cache فقط، فيعمل بلا إنترنت ويعطي نفس النتيجة كل مرة. ملف الـ cache غير مضمّن في المستودع (نحو 1.1 ميجابايت من ردود API الخام)، لذلك أول تشغيل لازم يكون بـ `--live`.

## كيف تضيف متخصصاً

1. في `specialists.py` اكتب صنفاً له `name` ودالة `answer(self, question)` ترجع `Answer(...)`. اجلب البيانات عبر `fetcher.get_json` فقط. إن لم تجد شيئاً ارجع `grounded=False`.
2. أضفه إلى `SPECIALISTS` في آخر الملف.
3. في `router.py` أضف كلماته في `classify_clause` (و `classify_clause_ar` للعربية). الترتيب مهم: الأخص أولاً، لأن اختبار ويكيبيديا هو الاحتياطي الأخير.
4. أضف أسئلة له بـ `add_question.py`، ثم `python evaluate.py --live` مرة لتحديث الـ cache، ثم `python evaluate.py`.

## التقييم

كل مجموعة أسئلة كُتبت يدوياً وحُفظت تجزئتها (SHA-256) قبل تعديل الكود، في `frozen_hashes.txt`. كل سؤال يحدد المتخصص المتوقع ونوع التحقق: كلمة يجب أن تظهر في الجواب، أو مدى رقمي، أو `no_answer` حيث الصحيح هو الرفض. ويُطبع رقمان: دقة التوجيه ودقة الإجابة. سؤال الرفض يُحسب صحيحاً فقط إذا لم يساهم أي متخصص.

| المجموعة | عدد الأسئلة | التوجيه | الإجابات |
|---|---|---|---|
| `eval_set.json` (إنجليزي) | 50 | 50/50 | **42/50 (84%)** |
| `eval_holdout.json` (إنجليزي) | 12 | 12/12 | 10/12 |
| `eval_set_v1_20.json` (إنجليزي، أسئلة النسخة الأولى) | 20 | 20/20 | 19/20 |
| `eval_holdout_ar3.json` (عربي، غير مرئي) | 13 | 11/13 | **7/13 (54%)** |

من الـ 42/50 سبعة رفض صحيح، أي أن الإجابات الصحيحة بين الأسئلة القابلة للإجابة 35/43 (81%). وفي العربية، من الـ 7/13 واحد رفض صحيح، أي 6/12 (50%) بين القابلة للإجابة.

الرقم العربي الصادق لهذه النسخة هو 7/13، وهو أول تشغيل لمجموعة من 13 سؤالاً كُتبت وحُفظت تجزئتها قبل الكود. الأرقام بعد الإصلاح (9/13، و19/19، و12/14، و19/20) تطويرية لأن الكود كُتب وهو ينظر إلى هذه الأسئلة، ولا يصح تقديمها كدقة.

تحذير مهم: نفس الشخص كتب الكود وكتب الأسئلة، فليست هذه مقاييس مستقلة. الاختبار الحقيقي عشرون سؤالاً عربياً من شخص لم يقرأ كلمات الموجّه.

## حدود معروفة

- الموجّه قواعد كلمات، وأي صياغة غير متوقعة تُوجَّه خطأً حتى تُضاف كلماتها (متوسط عمر، يساوي، بالليره).
- أسئلة "ما أعلى جبل" و"أكبر دولة" تفشل في اللغتين، لأن الجواب في صفحة أخرى غير التي سمّاها السؤال.
- أسماء عربية متشابهة تختار صفحة خاطئة أحياناً (توماس إديسون أعاد توماس أديس، المؤلف الموسيقي).
- الرياضة كأس العالم فقط. والإحصاء والرياضة وPubMed مصادرها إنجليزية: الجواب العربي يترجم العناوين والوحدات وبعض الأسماء، وأسماء اللاعبين تبقى لاتينية، ولا يوجد مصدر إحصائي عربي.
- البحث العلمي يعتمد على القاموس وعلى وجود عنوان إنجليزي للكلمة في ويكيبيديا العربية. وPubMed يرجع الأكثر صلة، وهذا ليس بالضرورة الجواب الصحيح.
- التقسيم عند "و" أو "and" يخطئ في أسماء مثل Trinidad and Tobago.
- القيم المتوقعة في مجموعات الأسئلة ليست كلها صحيحة، والخطأ فيها يُحسب خسارة: سكان نيجيريا 2020، اليورو مقابل الليرة 2022-08-01، سكان السعودية 2019، مساحة كندا. وهي ظاهرة في ملفات النتائج.
- `data/cache.json` يكبر بلا حد؛ احذفه للبدء من جديد.

## الترخيص

MIT. راجع ملف [LICENSE](LICENSE). النسخة العربية الأصلية من هذا الملف محفوظة كما كُتبت في [README.ar.md](README.ar.md).
