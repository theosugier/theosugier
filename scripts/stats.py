"""Draws assets/stats.svg and assets/stats-mobile.svg from my public GitHub data,
and writes stats.json, which my portfolio reads to show the same numbers.

Runs four times a day in GitHub Actions (see .github/workflows/stats.yml). Standard library only.
Local preview: python scripts/stats.py data.json
"""
import datetime as dt
import json
import os
import random
import sys
import urllib.request
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

from outline import outline

USER = "theosugier"
WEEKS = 18
ROOT = Path(__file__).resolve().parent.parent
QUERY = """query($u:String!){user(login:$u){
  contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}
  repositories(first:100,privacy:PUBLIC,isFork:false,ownerAffiliations:OWNER){totalCount
    nodes{name description pushedAt primaryLanguage{name} languages(first:12,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}"""
EMBERS = ["#2a1f1c", "#6b2c1c", "#b5462f", "#f0822f", "#ffc36a"]
LANGS = {"Go": "#5CC6D2", "Python": "#FFC36A", "HTML": "#FF7F5C", "CSS": "#B48CF0", "JavaScript": "#FFE08A", "C": "#8FB7FF"}


def fetch():
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": QUERY, "variables": {"u": USER}}).encode(),
        {"Authorization": "bearer " + os.environ["GITHUB_TOKEN"], "User-Agent": USER},
    )
    with urllib.request.urlopen(request, timeout=30) as answer:
        body = json.load(answer)
    if body.get("errors"):
        sys.exit(body["errors"])
    return body["data"]["user"]


def summary(user):
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [(d["date"], d["contributionCount"]) for w in calendar["weeks"] for d in w["contributionDays"]]
    streak = best_streak = 0
    for _, n in days:
        streak = streak + 1 if n else 0
        best_streak = max(best_streak, streak)
    sizes = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            sizes[edge["node"]["name"]] = sizes.get(edge["node"]["name"], 0) + edge["size"]
    total = sum(sizes.values()) or 1
    langs = [(n, s / total) for n, s in sorted(sizes.items(), key=lambda x: -x[1])]
    shown = [x for x in langs if x[1] >= 0.01][:5]
    rest = 1 - sum(p for _, p in shown)
    if rest >= 0.005:
        shown.append(("Other", rest))
    return {
        "weeks": [[(d["date"], d["contributionCount"]) for d in w["contributionDays"]] for w in calendar["weeks"]],
        "numbers": [
            (calendar["totalContributions"], "contributions in a year"),
            (sum(1 for _, n in days if n), "active days"),
            (best_streak, "days, longest streak"),
            (max(n for _, n in days), "on my best day"),
        ],
        "repos": user["repositories"]["totalCount"],
        "langs": shown,
    }


def export(user):
    """The raw numbers, for https://theosugier.vercel.app"""
    levels = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    calendar = user["contributionsCollection"]["contributionCalendar"]
    paris = dt.datetime.now(ZoneInfo("Europe/Paris"))
    repos = sorted((r for r in user["repositories"]["nodes"] if r["name"] != USER), key=lambda r: r["pushedAt"], reverse=True)
    return {
        "updated": f"{paris:%Y-%m-%d}",
        "total": calendar["totalContributions"],
        "repoCount": user["repositories"]["totalCount"],
        "days": [
            [d["date"], d["contributionCount"], levels.index(d["contributionLevel"])]
            for w in calendar["weeks"] for d in w["contributionDays"]
        ],
        "repos": [
            {
                "name": r["name"],
                "description": r["description"] or "",
                "language": (r["primaryLanguage"] or {}).get("name", ""),
                "pushed": r["pushedAt"][:10],
            }
            for r in repos
        ],
    }


def level(n):
    return 0 if not n else 1 if n < 4 else 2 if n < 10 else 3 if n < 20 else 4


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def grid(weeks, x, y, cell, gap):
    step, out, month, labels = cell + gap, "", None, []
    for i, week in enumerate(weeks):
        first = dt.date.fromisoformat(week[0][0])
        if first.month != month:
            month = first.month
            labels.append((i, f"{first:%b}"))
    for (i, name), (after, _) in zip(labels, labels[1:] + [(99, "")]):
        if after - i > 1:
            out += f'<text class="m" x="{x + i * step:.1f}" y="{y - 10}" font-size="13" fill="#b9aca0">{name}</text>'
    for i, week in enumerate(weeks):
        for date, n in week:
            row = (dt.date.fromisoformat(date).weekday() + 1) % 7
            lv = level(n)
            hot = " hot" if lv >= 3 else ""
            out += (
                f'<rect class="day{hot}" style="animation-delay:{(i + row) * 0.035:.2f}s'
                + (f',{1.6 + (i * 7 + row * 3) % 23 / 7:.2f}s' if hot else "")
                + f'" x="{x + i * step}" y="{y + row * step}" width="{cell}" height="{cell}" rx="{cell * 0.24:.1f}" fill="{EMBERS[lv]}"'
                + f"><title>{date}: {plural(n, 'contribution')}</title></rect>"
            )
    return out


def sparks(weeks, x, y, cell, gap):
    rng, out, step = random.Random(7), "", cell + gap
    hot = [(i, (dt.date.fromisoformat(d).weekday() + 1) % 7) for i, w in enumerate(weeks) for d, n in w if level(n) >= 3]
    for i, row in (hot * 3)[:24]:
        cx, cy = x + i * step + rng.uniform(3, cell - 3), y + row * step + 3
        out += (
            f'<circle class="spark" cx="{cx:.0f}" cy="{cy:.0f}" r="{rng.uniform(0.9, 2):.1f}" fill="#ffc36a" '
            f'style="--x:{rng.uniform(-16, 16):.0f}px;--y:-{rng.uniform(46, 120):.0f}px;animation-duration:{rng.uniform(2.6, 5):.1f}s;animation-delay:{rng.uniform(1.5, 6):.1f}s"/>'
        )
    return out


def languages(langs, x, y, width, step):
    out = f'<text x="{x}" y="{y - 10}" font-size="13.5" fill="#b9aca0">Languages, public code</text>'
    for i, (name, share) in enumerate(langs):
        ly, color = y + 16 + i * step, LANGS.get(name, "#8c7f76")
        out += f'<text x="{x}" y="{ly}" font-size="16" fill="#f6ebdd">{escape(name)}</text><text class="m" x="{x + width}" y="{ly}" font-size="14" text-anchor="end" fill="#b9aca0">{share * 100:.0f}%</text>'
        out += f'<rect x="{x}" y="{ly + 8}" width="{width}" height="6" rx="3" fill="#2a1f1c"/><rect class="grow" style="transform-origin:{x}px 0;animation-delay:{0.4 + i * 0.12:.2f}s" x="{x}" y="{ly + 8}" width="{max(share * width, 6):.1f}" height="6" rx="3" fill="{color}"/>'
    return out


def window(width, height, title, note, body, label):
    buttons = ""
    for i, (fill, icon) in enumerate([("#ffb04e", "M-4 0H4"), ("#3aa5b6", "M-3-3H3V3H-3z"), ("#ea5f45", "M-3-3 3 3M3-3-3 3")]):
        buttons += f'<g transform="translate({width - 92 + i * 33} 25)"><circle r="11" fill="#fff" fill-opacity=".13"/><path d="{icon}" stroke="#FFF8EE" stroke-width="1.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/></g>'
    glyphs = json.loads((ROOT / "scripts" / "glyphs.json").read_text(encoding="utf-8"))
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="{escape(label)}">
<style>.day{{animation:in .5s cubic-bezier(.2,.8,.2,1) both}}.hot{{animation:in .5s cubic-bezier(.2,.8,.2,1) both,glow 3.2s ease-in-out infinite}}
.up{{animation:up .7s cubic-bezier(.2,.8,.2,1) both}}.grow{{animation:grow 1.2s cubic-bezier(.2,.8,.2,1) both}}.spark{{opacity:0;animation:fly 3s linear infinite}}
@keyframes in{{from{{opacity:.2}}}}@keyframes glow{{50%{{fill:#ffe6b8}}}}@keyframes up{{from{{opacity:.3;transform:translateY(10px)}}}}@keyframes grow{{from{{transform:scaleX(0)}}}}
@keyframes fly{{0%{{opacity:0}}15%{{opacity:1}}100%{{opacity:0;transform:translate(var(--x),var(--y))}}}}
@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>
<defs><linearGradient id="edge" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#FFC36A" stop-opacity=".75"/><stop offset=".35" stop-color="#FF7F5C" stop-opacity=".35"/><stop offset=".7" stop-color="#fff" stop-opacity=".1"/><stop offset="1" stop-color="#2FA7B8" stop-opacity=".55"/></linearGradient>
<radialGradient id="warm" cx=".85" cy="1" r=".8"><stop stop-color="#b5462f" stop-opacity=".3"/><stop offset="1" stop-color="#b5462f" stop-opacity="0"/></radialGradient></defs>
<rect width="{width}" height="{height}" rx="15" fill="#17110f"/><path d="M0 49V15a15 15 0 0 1 15-15H{width - 15}a15 15 0 0 1 15 15V49z" fill="#33241f"/>
<path d="M1 49H{width - 1}" stroke="#fff" stroke-opacity=".08"/><rect x=".75" y=".75" width="{width - 1.5}" height="{height - 1.5}" rx="14.5" fill="none" stroke="#FFE8D0" stroke-opacity=".17" stroke-width="1.5"/>
<text class="b" x="{width / 2}" y="31" font-size="16.5" text-anchor="middle" fill="#f6ebdd">{title}</text><text x="22" y="31" font-size="14" fill="#b9aca0">{note}</text>{buttons}
{body}</svg>
"""
    return outline(svg, glyphs)


def draw(data):
    weeks = data["weeks"][-WEEKS:]
    label = ", ".join(f"{n} {t}" for n, t in data["numbers"]) + ". Languages: " + ", ".join(f"{n} {p * 100:.0f}%" for n, p in data["langs"])

    body = ""
    for i, (n, text) in enumerate(data["numbers"]):
        body += f'<g class="up" style="animation-delay:{i * 0.1:.1f}s"><text class="b" x="{26 + i * 212}" y="116" font-size="50" letter-spacing="-1.8" fill="{"#ffb557" if i == 0 else "#fff8ee"}">{n}</text><text x="{28 + i * 212}" y="142" font-size="15.5" fill="#d9cdc1">{text}</text></g>'
    body += grid(weeks, 28, 204, 26, 5.9) + sparks(weeks, 28, 204, 26, 5.9) + languages(data["langs"], 652, 204, 200, min(54, 224 // len(data["langs"])))
    (ROOT / "assets" / "stats.svg").write_text(window(880, 448, "GitHub activity", plural(data["repos"], "public repo"), body, label))

    body = ""
    for i, (n, text) in enumerate(data["numbers"]):
        x, y = 24 + (i % 2) * 204, 108 + (i // 2) * 88
        body += f'<g class="up" style="animation-delay:{i * 0.1:.1f}s"><text class="b" x="{x}" y="{y}" font-size="44" letter-spacing="-1.5" fill="{"#ffb557" if i == 0 else "#fff8ee"}">{n}</text><text x="{x + 1}" y="{y + 24}" font-size="15.5" fill="#d9cdc1">{text}</text></g>'
    body += grid(weeks[-16:], 24, 274, 19.5, 5) + sparks(weeks[-16:], 24, 274, 19.5, 5) + languages(data["langs"], 24, 494, 392, 38)
    (ROOT / "assets" / "stats-mobile.svg").write_text(window(440, 500 + 38 * len(data["langs"]), "GitHub activity", "", body, label))


if __name__ == "__main__":
    me = json.loads(Path(sys.argv[1]).read_text()) if len(sys.argv) > 1 else fetch()
    draw(summary(me))
    (ROOT / "stats.json").write_text(json.dumps(export(me), ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
