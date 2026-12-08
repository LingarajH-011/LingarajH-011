#!/usr/bin/env python3
"""Draws assets/commit-log.svg from your PUBLIC GitHub contribution calendar.

With GH_TOKEN set it uses the GitHub GraphQL API (exact counts). Without one it reads the public
calendar page. If both fail, the existing image is left alone and the script exits 0, so the
workflow never breaks the profile because of a network hiccup.

Env: GH_USERNAME (default LingarajH-011), GH_TOKEN (optional), OUT (default assets/commit-log.svg)
Run `python scripts/update_activity.py --demo` to preview with made-up data (never commit that).
"""
from __future__ import annotations

import html
import json
import os
import random
import re
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

LOGIN = os.getenv("GH_USERNAME", "LingarajH-011")
TOKEN = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
OUT = os.getenv("OUT", "assets/commit-log.svg")

BG, BG2, INK, MUTED, DIM, LINE, MINT = "#0A1020", "#0F1830", "#E8ECF8", "#93A0C4", "#5B6A94", "#2A3558", "#5EEAD4"
LEVELS = ["#141E38", "#134A52", "#1B7F76", "#2FBFAA", "#5EEAD4"]
CELL, PITCH, X0, Y0 = 15, 19, 118, 188
esc = html.escape


# ------------------------------------------------------------------ data
def via_graphql():
    q = ("query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{weeks{contributionDays"
         "{date contributionCount contributionLevel}}}}}}")
    req = urllib.request.Request("https://api.github.com/graphql", data=json.dumps({"query": q, "variables": {"login": LOGIN}}).encode(),
                                 headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json", "User-Agent": "profile-readme"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        raise RuntimeError(str(data["errors"])[:200])
    lv = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    return [{"date": d["date"], "count": d["contributionCount"], "level": lv.get(d["contributionLevel"], 0)}
            for w in weeks for d in w["contributionDays"]]


def parse_calendar_html(page: str):
    counts = {}
    for m in re.finditer(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>([^<]*)<', page):
        n = re.match(r"\s*(\d+)\s+contribution", m.group(2))
        counts[m.group(1)] = int(n.group(1)) if n else 0
    days = []
    for m in re.finditer(r'<td[^>]*class="ContributionCalendar-day"[^>]*>', page):
        tag = m.group(0)
        d = re.search(r'data-date="([^"]+)"', tag)
        i = re.search(r'\bid="([^"]+)"', tag)
        lv = re.search(r'data-level="(\d)"', tag)
        if d:
            days.append({"date": d.group(1), "count": counts.get(i.group(1) if i else "", 0), "level": int(lv.group(1)) if lv else 0})
    if len(days) < 300:
        raise RuntimeError(f"only parsed {len(days)} days")
    return sorted(days, key=lambda x: x["date"])


def via_public_page():
    req = urllib.request.Request(f"https://github.com/users/{LOGIN}/contributions", headers={"User-Agent": "profile-readme"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return parse_calendar_html(r.read().decode("utf-8", "replace"))


def demo_days():
    rnd, today = random.Random(5), date.today()
    out = []
    for i in range(371, -1, -1):
        d = today - timedelta(days=i)
        c = 0 if rnd.random() < 0.45 else rnd.choice([1, 1, 2, 3, 5, 8, 12])
        out.append({"date": d.isoformat(), "count": c, "level": 0 if c == 0 else min(4, 1 + c // 3)})
    return out


# ------------------------------------------------------------------ analysis
def analyse(days):
    active = [d for d in days if d["count"] > 0]
    best, cur = [], []
    for d in days:
        if d["count"] > 0:
            cur.append(d)
            if len(cur) > len(best):
                best = list(cur)
        else:
            cur = []
    busiest = max(days, key=lambda d: d["count"]) if days else None
    return {"total": sum(d["count"] for d in days), "active": len(active), "streak": best, "busiest": busiest}


def fmt(d):
    x = datetime.strptime(d, "%Y-%m-%d")
    return f"{x.day} {x.strftime('%b %Y')}"


# ------------------------------------------------------------------ drawing
def build_svg(days, placeholder=False):
    days = days[-371:]
    first = datetime.strptime(days[0]["date"], "%Y-%m-%d").date()
    start = first - timedelta(days=(first.weekday() + 1) % 7)        # back to Sunday
    pos = {}
    for d in days:
        dd = datetime.strptime(d["date"], "%Y-%m-%d").date()
        pos[d["date"]] = ((dd - start).days // 7, (dd.weekday() + 1) % 7)
    cols = max(c for c, _ in pos.values()) + 1
    a = analyse(days)
    cells, months, seen = [], [], set()
    for d in days:
        c, r = pos[d["date"]]
        x, y = X0 + c * PITCH, Y0 + r * PITCH
        delay = c * 0.028 + r * 0.012
        tip = f"{d['count']} contribution{'s' if d['count'] != 1 else ''} · {fmt(d['date'])}"
        cells.append(f'<rect class="pop" style="animation-delay:{delay:.2f}s" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="3.5" fill="{LEVELS[d["level"]]}"><title>{esc(tip)}</title></rect>')
        m = d["date"][:7]
        if m not in seen and int(d["date"][8:]) <= 7:
            seen.add(m)
            months.append(f'<text x="{x}" y="{Y0 - 14}" class="mono" font-size="12" fill="{MUTED}">{datetime.strptime(m, "%Y-%m").strftime("%b")}</text>')
    labels = "".join(f'<text x="{X0 - 14}" y="{Y0 + r * PITCH + 12}" class="mono" font-size="12" fill="{MUTED}" text-anchor="end">{n}</text>' for r, n in ((1, "Mon"), (3, "Wed"), (5, "Fri")))

    streak_svg = ""
    if len(a["streak"]) >= 2 and not placeholder:
        pts = [(X0 + pos[d["date"]][0] * PITCH + CELL / 2, Y0 + pos[d["date"]][1] * PITCH + CELL / 2) for d in a["streak"]]
        path = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        outline = "".join(f'<rect x="{x - CELL / 2 - 1.5}" y="{y - CELL / 2 - 1.5}" width="{CELL + 3}" height="{CELL + 3}" rx="5" fill="none" stroke="{MINT}" stroke-width="1.4" opacity="0" '
                          f'style="animation:in .6s ease {5 + i * 0.05:.2f}s forwards"/>' for i, (x, y) in enumerate(pts))
        lx = pts[0][0] - CELL / 2
        label = f"LONGEST STREAK · {len(a['streak'])} DAYS · {fmt(a['streak'][0]['date']).upper()} – {fmt(a['streak'][-1]['date']).upper()}"
        anchor = "end" if lx > 600 else "start"
        streak_svg = (outline + f'<path d="{path}" fill="none" stroke="{MINT}" stroke-opacity=".5" stroke-width="2" stroke-linejoin="round" stroke-dasharray="1400" stroke-dashoffset="1400" style="animation:draw 3s linear 4.5s forwards"/>'
                      f'<circle r="5" fill="{MINT}" opacity="0"><animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.05;.95;1" dur="4s" begin="4.5s" repeatCount="indefinite"/>'
                      f'<animateMotion dur="4s" begin="4.5s" repeatCount="indefinite" path="{path}"/></circle>'
                      f'<line x1="{lx + 6}" y1="{Y0 + 7 * PITCH + 2}" x2="{lx + 6}" y2="{Y0 + 7 * PITCH + 14}" stroke="{MINT}" stroke-opacity=".6"/>'
                      f'<text x="{lx + 14}" y="{Y0 + 7 * PITCH + 30}" text-anchor="{anchor}" class="mono" font-size="12" fill="{INK}" letter-spacing="1">{esc(label)}</text>')

    stat = lambda i, k, v, s: (f'<g class="in" style="animation-delay:{0.3 + i * 0.12:.2f}s"><text x="{560 + i * 160}" y="62" class="mono" font-size="11" fill="{MUTED}" letter-spacing="2">{k}</text>'
                               f'<text x="{560 + i * 160}" y="98" class="serif" font-size="36" fill="{INK}">{v}</text>'
                               f'<text x="{560 + i * 160}" y="120" class="mono" font-size="11" fill="{DIM}">{esc(s)}</text></g>')
    if placeholder:
        stats = "".join(stat(i, k, "–", "after 1st refresh") for i, k in enumerate(["CONTRIBUTIONS", "ACTIVE DAYS", "LONGEST STREAK", "BUSIEST DAY"]))
        source = "Waiting for the first refresh: the workflow loads your real public GitHub activity, then refreshes daily"
    else:
        b = a["busiest"]
        stats = (stat(0, "CONTRIBUTIONS", f"{a['total']:,}", f"past {len(days)} days")
                 + stat(1, "ACTIVE DAYS", str(a["active"]), f"of {len(days)} days")
                 + stat(2, "LONGEST STREAK", str(len(a["streak"])), "consecutive days")
                 + stat(3, "BUSIEST DAY", str(b["count"]), fmt(b["date"])))
        source = f"Source: public GitHub contribution calendar for @{LOGIN} · snapshot {fmt(date.today().isoformat())} · refreshed daily"
    legend = "".join(f'<rect x="{1020 + i * 18}" y="{Y0 + 7 * PITCH + 38}" width="12" height="12" rx="3" fill="{c}"/>' for i, c in enumerate(LEVELS))
    sweep = (f'<rect y="{Y0 - 4}" width="40" height="{7 * PITCH + 4}" fill="url(#sw)" opacity="0"><animate attributeName="x" values="{X0 - 40};{X0 + cols * PITCH}" dur="2.4s" begin="1.2s" fill="freeze"/>'
             f'<animate attributeName="opacity" values="0;.9;.9;0" keyTimes="0;.1;.9;1" dur="2.4s" begin="1.2s" fill="freeze"/></rect>')
    css = ("<style>.serif{font-family:Georgia,'Iowan Old Style','Palatino Linotype',serif}.mono{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}"
           ".in{animation:in .9s cubic-bezier(.16,1,.3,1) both}.pop{transform-box:fill-box;transform-origin:center;animation:pop .6s cubic-bezier(.34,1.56,.64,1) both}"
           "@keyframes in{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}@keyframes pop{from{opacity:0;transform:scale(.3)}to{opacity:1;transform:none}}"
           "@keyframes draw{to{stroke-dashoffset:0}}@keyframes trace{from{stroke-dashoffset:0}to{stroke-dashoffset:-100}}"
           "@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>")
    body = (f'<rect x=".5" y=".5" width="1199" height="419" rx="24" fill="{BG2}" stroke="{LINE}"/>'
            f'<rect x="1" y="1" width="1198" height="418" rx="23.5" fill="none" stroke="{MINT}" stroke-width="1.8" pathLength="100" stroke-dasharray="9 91" stroke-linecap="round" opacity=".85" style="animation:trace 14s linear infinite"/>'
            f'<text x="56" y="62" class="mono" font-size="12" fill="{MUTED}" letter-spacing="3">COMMIT LOG · REAL GITHUB ACTIVITY</text>'
            f'<text x="56" y="108" class="serif" font-size="30" fill="{INK}">A year of building, <tspan font-style="italic" fill="{MINT}">one square</tspan> at a time.</text>'
            f'{stats}{labels}{"".join(months)}{"".join(cells)}{sweep}{streak_svg}'
            f'<text x="56" y="{Y0 + 7 * PITCH + 52}" class="mono" font-size="11" fill="{DIM}">{esc(source)}</text>'
            f'<text x="990" y="{Y0 + 7 * PITCH + 48}" class="mono" font-size="11" fill="{MUTED}" text-anchor="end">Less</text>{legend}'
            f'<text x="1118" y="{Y0 + 7 * PITCH + 48}" class="mono" font-size="11" fill="{MUTED}">More</text>')
    defs = f'<linearGradient id="sw"><stop offset="0" stop-color="{MINT}" stop-opacity="0"/><stop offset=".5" stop-color="{MINT}" stop-opacity=".45"/><stop offset="1" stop-color="{MINT}" stop-opacity="0"/></linearGradient>'
    desc = (f"GitHub contribution graph for {LOGIN}: " + ("not loaded yet." if placeholder else
            f"{a['total']} contributions on {a['active']} active days, longest streak {len(a['streak'])} days."))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 420" width="1200" height="420" role="img" aria-labelledby="t d">'
            f'<title id="t">Commit log</title><desc id="d">{esc(desc)}</desc><defs>{defs}</defs>{css}{body}</svg>')


def main():
    args = sys.argv[1:]
    if "--placeholder" in args:
        today = date.today()
        days = [{"date": (today - timedelta(days=i)).isoformat(), "count": 0, "level": 0} for i in range(371, -1, -1)]
        svg = build_svg(days, placeholder=True)
    elif "--demo" in args:
        svg = build_svg(demo_days())
    else:
        days, method = None, ""
        for name, fn, need_token in (("GitHub GraphQL API", via_graphql, True), ("public calendar page", via_public_page, False)):
            try:
                if need_token and not TOKEN:
                    continue
                days, method = fn(), name
                break
            except Exception as e:                       # network or parsing trouble: try the next way
                print(f"{name} failed: {e}", file=sys.stderr)
        if not days:
            print("Could not load activity; leaving the existing image untouched.", file=sys.stderr)
            return 0
        print(f"Loaded {len(days)} days via {method}")
        svg = build_svg(days)
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
