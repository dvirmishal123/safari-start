"""Collects cyber headlines from public RSS feeds into news.json (title, link, source, time only)."""
import html, json, os, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

EN = r"\b(cyber\w*|hack(s|ed|er|ers|ing)?|ransomware|malware|spyware|phishing|(data|security) breach\w*|zero-day|infosec)\b|Check Point|CyberArk|SentinelOne|Palo Alto Networks|Cato Networks|\bWiz\b|\bArmis\b|\bNSO\b"
HE = r"סייבר|האקר|כופרה|נוזק|רוגל|תוכנת ריגול|פישינג|אבטחת מידע|דל(ף|יפת) מידע|פרצת אבטחה|חולשת אבטחה"
CYBER = re.compile(EN + "|" + HE, re.I)
HACK_HE = re.compile(CYBER.pattern + "|הפריצה ל|פרצו ל", re.I)
ISRAEL = re.compile(r"\bIsrael(i|is|'s)?\b|\bTel Aviv\b|ישראל", re.I)
SKIP = re.compile(r"^\s*(webinar|sponsored)\b|\[webinar\]|threat intelligence report\s*$", re.I)

# (source name, feed, column, filter: None = everything in the feed is about cyber)
FEEDS = [
    ("אנשים ומחשבים", "https://www.pc.co.il/feed/", "israel", CYBER),
    ("גיקטיים", "https://www.geektime.co.il/tag/%D7%A1%D7%99%D7%99%D7%91%D7%A8/feed/", "israel", None),
    ("ynet דיגיטל", "https://www.ynet.co.il/Integration/StoryRss544.xml", "israel", HACK_HE),
    ("ynet", "https://www.ynet.co.il/Integration/StoryRss2.xml", "israel", CYBER),
    ("Globes", "https://en.globes.co.il/webservice/rss/rssfeeder.asmx/FeederNode?iID=1725", "israel", CYBER),
    ("Check Point Research", "https://research.checkpoint.com/feed/", "israel", None),
    ("BleepingComputer", "https://www.bleepingcomputer.com/feed/", "world", None),
    ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews", "world", None),
    ("The Record", "https://therecord.media/feed/", "world", None),
    ("SecurityWeek", "https://www.securityweek.com/feed/", "world", None),
]
DAYS = {"israel": 14, "world": 4}
KEEP, PER_SOURCE = 12, 4
UA = "safari-start-news/1.0 (+https://github.com/dvirmishal123/safari-start)"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25) as r:
        return r.read(8_000_000)


def parse(raw, source, column, rule):
    for it in ET.fromstring(raw.lstrip()).iter("item"):
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(it.findtext("title") or ""))).strip()
        link = (it.findtext("link") or "").strip()
        tags = " ".join(c.text or "" for c in it.findall("category"))
        # Several Israeli items only mention cyber in the feed's own category names.
        if not title or not re.match(r"https?://", link) or SKIP.search(title):
            continue
        if rule and not (rule.search(title) or re.search("אבטחת מידע וסייבר", tags)):
            continue
        try:
            when = parsedate_to_datetime(it.findtext("pubDate").strip())
        except (AttributeError, TypeError, ValueError):
            continue
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        col = "israel" if ISRAEL.search(title) else column
        yield {"t": title, "u": link, "s": source, "d": int(when.timestamp()), "c": col}


def build(items, now):
    out = {"updated": now}
    for col, days in DAYS.items():
        seen, count, rows = set(), {}, []
        for i in sorted(items, key=lambda i: -i["d"]):
            key = re.sub(r"\W+", "", i["t"]).lower()
            if i["c"] != col or key in seen or i["u"] in seen or not now - days * 86400 < i["d"] <= now + 3600:
                continue
            if count.get(i["s"], 0) >= PER_SOURCE or len(rows) >= KEEP:
                continue
            seen |= {key, i["u"]}
            count[i["s"]] = count.get(i["s"], 0) + 1
            rows.append({k: i[k] for k in "tusd"})
        out[col] = rows
    return out


def main():
    items, ok = [], 0
    for source, url, col, rule in FEEDS:
        try:
            got = list(parse(get(url), source, col, rule))
            items += got; ok += 1
            print(f"ok    {source}: {len(got)}")
        except Exception as e:
            print(f"FAIL  {source}: {type(e).__name__}: {e}")
    # Keep earlier headlines so one feed being down doesn't empty a column.
    try:
        old = json.loads(get(os.environ["OLD_NEWS"]))
        items += [{**i, "c": c} for c in DAYS for i in old.get(c, [])]
    except Exception:
        print("no earlier headlines")
    if not ok:
        sys.exit("every feed failed; leaving the published headlines as they are")
    data = build(items, int(time.time()))
    print("israel", len(data["israel"]), "world", len(data["world"]))
    with open("news.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
