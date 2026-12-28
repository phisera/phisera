import base64
import json
import math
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

API = "https://hackatime.hackclub.com/api/v1"

# chart text
TITLE = "what i've been coding in"
SUBTITLE = f"last {DAYS} days · hackatime" if DAYS else "all time · hackatime"

# languages to leave out and nicer names
IGNORE = ["Other"]
RENAME = {"GDScript3": "GDScript", "Godot Resource": "GDScript"}
MAX_SLICES = 6

# colors
BACKGROUND = "#fff5f9"
BORDER = "#f7bfd4"
TEXT = "#5c2140"
SOFT_TEXT = "#935573"
SLICES = ["#e8467f", "#7a5fd0", "#ee7d5a", "#a12c74", "#b283e6", "#d9527a"]
OTHER = "#b9a3ae"

ASSETS = Path(__file__).resolve().parent.parent / "assets"
OUTPUT = ASSETS / "languages.svg"
# optional art for the middle of the chart
CENTER_ART = ASSETS / "chart-center.png"

FONT = "'Trebuchet MS', 'Nunito', 'Segoe UI', sans-serif"
WIDTH, HEIGHT = 720, 340
CX, CY, OUTER, INNER = 180, 170, 122, 72


def fetch():
    if not HACKATIME_USERNAME:
        sys.exit("Put your Hackatime username in HACKATIME_USERNAME first.")
    query = {"features": "languages"}
    if DAYS:
        start = datetime.now(timezone.utc) - timedelta(days=DAYS)
        query["start_date"] = start.strftime("%Y-%m-%dT%H:%M:%SZ")
    url = f"{API}/users/{quote(HACKATIME_USERNAME, safe='')}/stats?{urlencode(query)}"
    request = urllib.request.Request(url, headers={"User-Agent": "profile-chart"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            languages = json.load(response)["data"]["languages"]
    except urllib.error.HTTPError as error:
        if error.code == 404:
            sys.exit("Hackatime can't find that username.")
        if error.code == 403:
            sys.exit("Turn on 'Allow public stats lookup' in Hackatime's privacy settings.")
        raise
    return [(item["name"], float(item["total_seconds"])) for item in languages]


def group(languages):
        times = {}
    for name, seconds in languages:
        if name not in IGNORE and seconds > 0:
            name = RENAME.get(name, name)
            times[name] = times.get(name, 0) + seconds
    kept = list(times.items())
    total = sum(times.values())
    if total == 0:
        return []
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


def draw(rows):
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
        f'width="{WIDTH}" height="{HEIGHT}" role="img" font-family="{FONT}">',
        "<title>" + escape(TITLE + ": " + ", ".join(f"{n} {p:.1f}%" for n, p, _ in rows)) + "</title>",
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

    if CENTER_ART.exists():
        art = base64.b64encode(CENTER_ART.read_bytes()).decode()
        parts.append(
            f'<image x="{CX - 66}" y="{CY - 66}" width="132" height="132" '
            f'href="data:image/png;base64,{art}"/>'
        )

    parts.append(f'<text x="350" y="56" font-size="23" font-weight="700" fill="{TEXT}">{escape(TITLE)}</text>')
    parts.append(f'<text x="350" y="80" font-size="14" fill="{SOFT_TEXT}">{escape(SUBTITLE)}</text>')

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


if __name__ == "__main__":
    rows = group(fetch())
    if rows:
        OUTPUT.write_text(draw(rows), encoding="utf-8")
        print(f"Saved {OUTPUT.name}")
    else:
        print("No coding time in this range, keeping the old chart.")
