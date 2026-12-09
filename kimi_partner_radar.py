#!/usr/bin/env python3
"""Kimi APAC Partner Radar.

Finds inference hosts, sovereign AI clouds and token factories in Asia-Pacific
(and the global hosts that serve the region) at the moment they are choosing
which open models to sell: a new token factory or model-as-a-service launch,
a rival lab partnership, or a new GPU build-out. It splits them into hosts
that already resell Kimi (licence and partner conversations under the Kimi K3
License) and hosts that sell rival open models but not Kimi yet (new business).
Scores every lead out of 100 and writes radar.json, radar.csv and index.html.

Standard library only. Runs locally or in Google Colab.

    python kimi_partner_radar.py              # live news scan + seed leads
    python kimi_partner_radar.py --no-live    # score the seed leads only
"""
import argparse
import csv
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- scoring

TRIGGER_POINTS = {             # how close the event is to a signed deal for Moonshot
    "maas_with_kimi": 30,      # resells Kimi inference now: licence / certified-partner talk
    "maas_without_kimi": 28,   # new token factory / MaaS, catalogue has rivals but no Kimi
    "rival_lab_deal": 24,      # just partnered with a rival lab: displacement or second model
    "neocloud_buildout": 22,   # GPU capacity coming online, catalogue not chosen yet
    "cloud_pivot": 20,         # model builder turning into a cloud / inference seller
    "announced": 10,
}
TRIGGER_LABEL = {
    "maas_with_kimi": "Already resells Kimi", "maas_without_kimi": "New MaaS, no Kimi yet",
    "rival_lab_deal": "Rival lab partnership", "neocloud_buildout": "GPU build-out",
    "cloud_pivot": "Pivot to cloud", "announced": "Announced",
}
REVENUE_POINTS = {   # licence economics: K3 licence needs a separate agreement above $20M / 12 months
    "over_20m": 25,      # confirmed above the K3 licence threshold
    "likely_over_20m": 18,
    "unknown": 12,
}
REVENUE_LABEL = {"over_20m": "Above $20M (licence applies)", "likely_over_20m": "Likely above $20M",
                 "unknown": "Revenue not confirmed"}
MARKET = {  # country -> (lane label used on the page, points)
    "Singapore": ("APAC", 15), "India": ("APAC", 15),
    "Malaysia": ("APAC", 13), "Indonesia": ("APAC", 13),
    "Thailand": ("APAC", 11), "Philippines": ("APAC", 11), "Vietnam": ("APAC", 11),
    "Japan": ("APAC", 11), "Korea": ("APAC", 11), "Australia": ("APAC", 11),
    "United States": ("Global", 6), "Netherlands": ("Global", 6),
}
LIVE_TRIGGERS = ("maas_with_kimi", "maas_without_kimi", "rival_lab_deal", "neocloud_buildout", "cloud_pivot")


def timing_points(event_date, today, trigger=None):
    """Model catalogues are decided in the weeks around a launch; the window closes as contracts settle."""
    if trigger == "announced":
        return 6
    if not event_date:
        return 8
    days = (today - dt.date.fromisoformat(event_date)).days
    if -30 <= days <= 60:
        return 20
    if 60 < days <= 150:
        return 15
    if 150 < days <= 300:
        return 10
    return 5


def score(lead, today):
    region, market = MARKET.get(lead.get("country", ""), ("Global", 6))
    parts = {
        "Trigger": TRIGGER_POINTS.get(lead.get("trigger_type"), 10),
        "Timing": timing_points(lead.get("event_date"), today, lead.get("trigger_type")),
        "Revenue": REVENUE_POINTS.get(lead.get("revenue_band"), 12),
        "Market": market,
        "Contact": 10 if lead.get("contact_name") else 3,
    }
    total = sum(parts.values())
    tier = "A" if total >= 85 else "B" if total >= 72 else "C"
    if not lead.get("verified") and tier == "A":
        tier = "B"
    lane = ("Global hosts" if region == "Global"
            else "Resells Kimi" if lead.get("trigger_type") == "maas_with_kimi" else "Not on Kimi yet")
    lead.update(region=lane, score=total, tier=tier, breakdown=parts,
                trigger_label=TRIGGER_LABEL.get(lead.get("trigger_type"), "Signal"),
                industry=REVENUE_LABEL.get(lead.get("revenue_band"), "Revenue not confirmed"),
                why_spot=lead.get("why_now", ""))
    lead.setdefault("who", "Head of AI Platform / Partnerships")
    lead["opener"] = opener(lead)
    return lead


def opener(lead):
    co, product = lead["company"], lead.get("product") or "your inference service"
    t = lead.get("trigger_type")
    if t == "maas_with_kimi":
        return (f"Saw that {product} already serves Kimi. Under the Kimi K3 License, model-as-a-service "
                "businesses above $20M in 12-month revenue need a direct agreement with Moonshot. A direct "
                "agreement is also how hosts like Together AI and Baseten got launch-day access to new Kimi "
                "weights. Worth 20 minutes to set that up for your next model launch?")
    if t in ("maas_without_kimi", "neocloud_buildout", "cloud_pivot"):
        return (f"Saw the launch of {product}. Your catalogue covers the other Chinese open models but not "
                "Kimi, and Kimi K3 went to #1 on Arena's frontend coding board at launch. Because the weights "
                "are open, it runs on your GPUs and customer data never leaves the country. Worth a call "
                "about adding K3 with launch-day access to future Kimi models?")
    if t == "rival_lab_deal":
        return (f"Saw that {co} built its coding product on a rival open model. Most teams that ship coding "
                "agents now route between two models. Kimi K3 ranked #1 on Arena's frontend coding board at "
                "launch and runs fully on your own sovereign cloud. Worth a call about a second-model option?")
    return f"Saw {co}'s plans for {product}. Worth a short call about adding Kimi to the catalogue?"


# ---------------------------------------------------------------- live scan

QUERIES = [
    ('"token factory" launch open models', "unknown"),
    ('"model-as-a-service" sovereign AI cloud launch Asia', "unknown"),
    ('inference service open-weight models launch India', "unknown"),
    ('sovereign AI cloud Singapore OR Malaysia OR Indonesia OR Thailand launch models', "unknown"),
    ('neocloud GPU-as-a-service launch Asia', "unknown"),
    ('"Kimi K3" available on', "unknown"),
]
TRIGGER_WORDS = [
    ("maas_with_kimi", r"\bkimi\b"),
    ("rival_lab_deal", r"\b(z\.ai|zhipu|glm|qwen|deepseek|minimax)\b.*\b(partner|partnership|built on|powered by)\b"),
    ("maas_without_kimi", r"\b(token factory|model-as-a-service|models-as-a-service|token-as-a-service|pay-per-token|inference service)\b"),
    ("neocloud_buildout", r"\b(neocloud|gpu-as-a-service|ai factory|gpus)\b"),
    ("cloud_pivot", r"\b(pivot|shifts to cloud)\b"),
]
VERB = re.compile(r"\s(launches|launched|unveils|introduces|opens|adds|brings|offers|announces|debuts|rolls out|expands)\b", re.I)
COUNTRY_WORDS = [("Singapore", "Singapore"), ("India", "India"), ("Indian", "India"), ("Bengaluru", "India"),
                 ("Mumbai", "India"), ("Malaysia", "Malaysia"), ("Johor", "Malaysia"), ("Indonesia", "Indonesia"),
                 ("Jakarta", "Indonesia"), ("Thailand", "Thailand"), ("Philippines", "Philippines"),
                 ("Vietnam", "Vietnam"), ("Japan", "Japan"), ("Korea", "Korea"), ("Australia", "Australia")]


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (lead-radar)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def classify(text, table, default):
    for name, pat in table:
        if re.search(pat, text, re.I):
            return name
    return default


def find_country(text):
    for word, c in COUNTRY_WORDS:
        if word.lower() in text.lower():
            return c
    return ""


def scan_live(days, today, limit=None):
    leads, seen = [], set()
    for q, band in QUERIES[:limit]:
        url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
            {"q": f"{q} when:{days}d", "hl": "en-US", "gl": "US", "ceid": "US:en"})
        try:
            root = ET.fromstring(fetch(url))
        except Exception as e:
            print(f"  ! skipped query ({e.__class__.__name__}): {q}", file=sys.stderr)
            continue
        for item in root.iter("item"):
            title = html.unescape(item.findtext("title") or "")
            link = item.findtext("link") or ""
            try:
                pub = dt.datetime.strptime(item.findtext("pubDate")[:16], "%a, %d %b %Y").date()
            except Exception:
                pub = today
            headline = title.rsplit(" - ", 1)[0]
            m = VERB.search(headline)
            if not m:
                continue
            company = headline[:m.start()].strip(" '\"")
            if not (2 <= len(company) <= 40) or company.lower() in seen:
                continue
            trig = classify(headline, TRIGGER_WORDS, "")
            if not trig:
                continue
            seen.add(company.lower())
            leads.append({
                "company": company, "product": "", "country": find_country(headline) or "United States",
                "trigger_type": trig, "revenue_band": band,
                "event_date": pub.isoformat(), "date_note": f"News dated {pub.isoformat()}",
                "summary": headline, "why_now": "", "proof_url": link, "verified": False, "source": "auto",
            })
    return leads


def merge(seed, live):
    names = {s["company"].lower() for s in seed}
    return seed + [l for l in live if not any(n in l["company"].lower() or l["company"].lower() in n for n in names)]


# ---------------------------------------------------------------- outputs

def write_outputs(leads, out_dir, today):
    leads.sort(key=lambda x: (-x["score"], x["company"]))
    meta = {"generated": today.isoformat(), "count": len(leads),
            "tiers": {t: sum(1 for l in leads if l["tier"] == t) for t in "ABC"}}
    data = {"meta": meta, "leads": leads}
    with open(os.path.join(out_dir, "radar.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    cols = ["tier", "score", "company", "product", "country", "region", "trigger_label", "industry",
            "event_date", "date_note", "who", "why_spot", "opener", "proof_url", "verified"]
    with open(os.path.join(out_dir, "radar.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(leads)
    tpl = os.path.join(HERE, "template.html")
    if os.path.exists(tpl):
        page = open(tpl, encoding="utf-8").read().replace(
            "/*__DATA__*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
        with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(page)
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--no-live", action="store_true", help="skip the news scan")
    ap.add_argument("--days", type=int, default=60, help="news window in days")
    ap.add_argument("--seed", default=os.path.join(HERE, "seed_leads.json"))
    ap.add_argument("--out", default=HERE)
    ap.add_argument("--today", default=None, help="score as of YYYY-MM-DD")
    a = ap.parse_args(argv)
    today = dt.date.fromisoformat(a.today) if a.today else dt.date.today()

    seed = json.load(open(a.seed, encoding="utf-8"))
    live = [] if a.no_live else scan_live(a.days, today)
    print(f"  seed {len(seed)} | live {len(live)}")
    leads = [score(l, today) for l in merge(seed, live)]
    meta = write_outputs(leads, a.out, today)
    print(f"  {meta['count']} leads: A {meta['tiers']['A']}, B {meta['tiers']['B']}, C {meta['tiers']['C']}")


if __name__ == "__main__":
    main()
