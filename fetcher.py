"""جلب البيانات من الإنترنت مع ذاكرة تخزين مؤقت (cache) للعمل بدون اتصال.

الوضع (MODE):
  "offline": يقرأ فقط من data/cache.json (لا يحتاج إنترنت ولا مفتاح).
  "live"   : يجلب من الإنترنت ويحفظ كل رد في data/cache.json.
"""
import json
import os
import time
import urllib.parse
import urllib.request

CACHE_PATH = os.path.join(os.path.dirname(__file__), "data", "cache.json")
_last = {}
MODE = "offline"  # يتغير من الأمر: --live


class NoData(Exception):
    """لا توجد بيانات (لا إنترنت أو الرابط غير موجود في الـ cache)."""


def set_mode(mode):
    global MODE
    MODE = mode


def _load():
    if os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def get_json(url):
    cache = _load()
    if MODE == "offline":
        if url in cache:
            return cache[url]
        raise NoData("offline: الرابط غير محفوظ في الـ cache")
    if url in cache:                      # نستعمل ما جلبناه سابقاً (يوفر الطلبات)
        return cache[url]
    host = urllib.parse.urlparse(url).netloc
    wait = 0.7 - (time.time() - _last.get(host, 0))   # لا أكثر من طلب كل 0.7 ثانية لنفس الموقع
    if wait > 0:
        time.sleep(wait)
    data = None
    for attempt in range(4):              # إعادة المحاولة عند 429 (طلبات كثيرة)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "multi-expert-student-project/1.0 (educational)"})
            with urllib.request.urlopen(req, timeout=15) as r:
                data = json.loads(r.read().decode("utf-8"))
            _last[host] = time.time()
            break
        except Exception as e:  # شبكة، 404، إلخ
            if "429" in str(e) and attempt < 3:
                time.sleep(5 * 2 ** attempt)
                continue
            raise NoData(f"فشل الجلب: {e}")
    cache[url] = data
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)
    return data
