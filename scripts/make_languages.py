import base64
import json
import math
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import quote, urlencode

# your Hackatime username
HACKATIME_USERNAME = "phisera"

# days to count, None for all time
DAYS = None

SITE = "https://hackatime.hackclub.com"

# chart text
LANGUAGES_TITLE = "what i've been coding in"
EDITORS_TITLE = "where i've been working"
TOTAL_TEXT = "spent on my projects"
ALL_TIME = "all time · hackatime"
RANGE = f"last {DAYS} days · hackatime" if DAYS else ALL_TIME

# languages and editors to leave out and nicer names
IGNORE = ["Other", "Unknown", "Notion", "Notes"]
RENAME = {"GDScript3": "GDScript", "Godot Resource": "GDScript"}
MAX_SLICES = 6

# colors
BACKGROUND = "#fff5f9"
BORDER = "#f7bfd4"
TEXT = "#5c2140"
SOFT_TEXT = "#935573"
SLICES = ["#e8467f", "#7a5fd0", "#ee7d5a", "#a12c74", "#b283e6", "#d9527a"]
OTHER = "#b9a3ae"
TOTAL_COLOR = "#c22f68"

ASSETS = Path(__file__).resolve().parent.parent / "assets"
# optional art for the middle of each chart
LANGUAGES_ART = ASSETS / "chart-center.png"
EDITORS_ART = ASSETS / "editors-center.png"

FONT = "'Trebuchet MS', 'Nunito', 'Segoe UI', sans-serif"
WIDTH, HEIGHT = 720, 340
CX, CY, OUTER, INNER = 180, 170, 122, 72


def get(path):
    request = urllib.request.Request(SITE + path, headers={"User-Agent": "profile-chart"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        if error.code == 404:
            sys.exit("Hackatime can't find that username.")
        if error.code == 403:
            sys.exit("Turn on 'Allow public stats lookup' in Hackatime's privacy settings.")
        raise


def user_api(path, **query):
    if DAYS:
        start = datetime.now(timezone.utc) - timedelta(days=DAYS)
        query["start_date"] = start.strftime("%Y-%m-%dT%H:%M:%SZ")
    return json.loads(get(f"/api/v1/users/{quote(HACKATIME_USERNAME, safe='')}/{path}?{urlencode(query)}"))


def fetch_languages():
    languages = user_api("stats", features="languages")["data"]["languages"]
    return [(item["name"], float(item["total_seconds"])) for item in languages]


# total for projects that aren't archived
def fetch_total():
    projects = user_api("projects/details", start_date="2000-01-01")["projects"]
    return sum(project["total_seconds"] for project in projects if not project["archived"])


# editors are only on the public profile page
def fetch_editors():
    page = get(f"/@{quote(HACKATIME_USERNAME, safe='')}")
    for block in re.findall(r"<script[^>]*application/json[^>]*>(.*?)</script>", page, re.S):
        stats = json.loads(block).get("props", {}).get("dashboard_stats")
        if stats:
            return list(stats["filterable_dashboard_data"]["editor_stats"].items())
    raise ValueError("no editor stats on the profile page")


def group(languages):
    times = {}
    for name, seconds in languages:
        if name not in IGNORE and seconds > 0:
            name = RENAME.get(name, name)
            times[name] = times.get(name, 0) + seconds
    kept = list(times.items())
    total = sum(times.values())
    if total == 0:
        raise ValueError("no time tracked")
    named = [x for x in kept if x[0] != "Other"]
    named.sort(key=lambda x: -x[1])
    rows = [(n, t * 100 / total, SLICES[i % len(SLICES)]) for i, (n, t) in enumerate(named[:MAX_SLICES])]
    rest = 100 - sum(p for _, p, _ in rows)
    if rest > 0.05:
        rows.append(("Other", rest, OTHER))
    return rows


def point(radius, turn):
    angle = 2 * math.pi * turn
    return f"{CX + radius * math.sin(angle):.2f} {CY - radius * math.cos(angle):.2f}"


def slice_path(start, end):
    end = min(end, start + 0.9999)
    big = 1 if end - start > 0.5 else 0
    return (
        f"M{point(OUTER, start)} A{OUTER} {OUTER} 0 {big} 1 {point(OUTER, end)} "
        f"L{point(INNER, end)} A{INNER} {INNER} 0 {big} 0 {point(INNER, start)}Z"
    )


def draw_chart(rows, title, subtitle, art_file):
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
        f'width="{WIDTH}" height="{HEIGHT}" role="img" font-family="{FONT}">',
        "<title>" + escape(title + ": " + ", ".join(f"{n} {p:.1f}%" for n, p, _ in rows)) + "</title>",
        f'<rect x="2" y="2" width="{WIDTH - 4}" height="{HEIGHT - 4}" rx="28" '
        f'fill="{BACKGROUND}" stroke="{BORDER}" stroke-width="3"/>',
    ]

    start = 0.0
    for _, percent, color in rows:
        end = start + percent / 100
        parts.append(
            f'<path d="{slice_path(start, end)}" fill="{color}" '
            f'stroke="{BACKGROUND}" stroke-width="2" stroke-linejoin="round"/>'
        )
        start = end

    if art_file.exists():
        art = base64.b64encode(art_file.read_bytes()).decode()
        parts.append(
            f'<image x="{CX - 66}" y="{CY - 66}" width="132" height="132" '
            f'href="data:image/png;base64,{art}"/>'
        )

    parts.append(f'<text x="350" y="56" font-size="23" font-weight="700" fill="{TEXT}">{escape(title)}</text>')
    parts.append(f'<text x="350" y="80" font-size="14" fill="{SOFT_TEXT}">{escape(subtitle)}</text>')

    for i, (name, percent, color) in enumerate(rows):
        y = 116 + i * 30
        parts.append(f'<circle cx="358" cy="{y - 6}" r="8" fill="{color}"/>')
        parts.append(f'<text x="378" y="{y}" font-size="17" fill="{TEXT}">{escape(name)}</text>')
        parts.append(
            f'<text x="672" y="{y}" font-size="17" font-weight="700" text-anchor="end" '
            f'fill="{TEXT}">{percent:.1f}%</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def draw_total(seconds):
    minutes = int(seconds) // 60
    time = f"{minutes // 60}h {minutes % 60}m"
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} 84" '
        f'width="{WIDTH}" height="84" role="img" font-family="{FONT}">',
        f"<title>{time} {escape(TOTAL_TEXT)}</title>",
        f'<rect x="2" y="2" width="{WIDTH - 4}" height="80" rx="28" '
        f'fill="{BACKGROUND}" stroke="{BORDER}" stroke-width="3"/>',
        f'<text x="{WIDTH // 2}" y="52" font-size="23" text-anchor="middle" fill="{TEXT}">'
        f'<tspan font-size="30" font-weight="700" fill="{TOTAL_COLOR}">{time}</tspan> {escape(TOTAL_TEXT)}</text>',
        "</svg>",
    ]) + "\n"


def save(name, make):
    try:
        (ASSETS / name).write_text(make(), encoding="utf-8")
        print(f"Saved {name}")
    except Exception as error:
        print(f"::warning::Kept the old {name}: {error!r}")


def make_languages():
    return draw_chart(group(fetch_languages()), LANGUAGES_TITLE, RANGE, LANGUAGES_ART)


def make_editors():
    return draw_chart(group(fetch_editors()), EDITORS_TITLE, ALL_TIME, EDITORS_ART)


def make_total():
    return draw_total(fetch_total())


if __name__ == "__main__":
    save("languages.svg", make_languages)
    save("editors.svg", make_editors)
    save("total.svg", make_total)
