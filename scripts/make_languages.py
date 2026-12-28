import base64
import json
import math
import re
import sys
import textwrap
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

# your Hackatime username
HACKATIME_USERNAME = "phisera"
GITHUB_USERNAME = "phisera"

# days to count, None for all time
DAYS = None

# time zone used to decide which day the activity belongs to
TIMEZONE = "UTC"

SITE = "https://hackatime.hackclub.com"

# chart text
LANGUAGES_TITLE = "what i've been coding in"
EDITORS_TITLE = "where i've been working"
TOTAL_TEXT = "spent on my projects"
ALL_TIME = "all time · hackatime"
RANGE = f"last {DAYS} days · hackatime" if DAYS else ALL_TIME

# project cards: file name, title, description, language
PROJECTS = [
    (
        "project-trust.svg",
        "Trust (Company) No. 1",
        "As a trust fund baby (literally), weed out the embezzlers and place them in Company Number 1.",
        "GDScript",
    ),
    (
        "project-last-words.svg",
        "Last Words",
        "Play as a cartomancer who helps stars send their final words.",
        "GDScript",
    ),
    (
        "project-complexity.svg",
        "Complexity Code",
        "Analyzing complexity in math textbooks, especially from older sources.",
        "Python",
    ),
]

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
# contribution squares, none to most
LEVELS = ["#fbe0ea", "#f6b3cd", "#ec7fa9", "#d8407f", "#8f2566"]

ASSETS = Path(__file__).resolve().parent.parent / "assets"
# optional art for the middle of each chart
LANGUAGES_ART = ASSETS / "chart-center.png"
EDITORS_ART = ASSETS / "editors-center.png"

FONT = "'Trebuchet MS', 'Nunito', 'Segoe UI', sans-serif"
WIDTH, HEIGHT = 720, 340
CX, CY, OUTER, INNER = 180, 170, 122, 72


def read(url):
    request = urllib.request.Request(url, headers={"User-Agent": "profile-chart"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8")


def get(path):
    try:
        return read(SITE + path)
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


# date, week column, weekday row, level and count for each day
def fetch_contributions():
    page = read(f"https://github.com/users/{quote(GITHUB_USERNAME, safe='')}/contributions")
    counts = {}
    for cell, text in re.findall(r'<tool-tip[^>]*for="(contribution-day-component-[\d-]+)"[^>]*>([^<]*)', page):
        number = re.match(r"\s*([\d,]+) contribution", text)
        counts[cell] = int(number[1].replace(",", "")) if number else 0
    days = []
    for tag in re.findall(r"<td[^>]*data-date[^>]*>", page):
        cell = re.search(r'id="(contribution-day-component-(\d+)-(\d+))"', tag)
        day = date.fromisoformat(re.search(r'data-date="([\d-]+)"', tag)[1])
        level = int(re.search(r'data-level="(\d)"', tag)[1])
        days.append((day, int(cell[3]), int(cell[2]), level, counts[cell[1]]))
    if len(days) < 300:
        raise ValueError("no contribution calendar on the page")
    return days


# adds up the tracked seconds for each day of the last year
def fetch_activity():
    zone = ZoneInfo(TIMEZONE)
    today = datetime.now(zone).date()
    sunday = today - timedelta(days=(today.weekday() + 1) % 7)
    first = sunday - timedelta(weeks=52)
    query = urlencode({"start_date": (first - timedelta(days=1)).isoformat()})
    name = quote(HACKATIME_USERNAME, safe="")
    spans = json.loads(get(f"/api/v1/users/{name}/heartbeats/spans?{query}"))["spans"]
    seconds = {}
    for span in spans:
        start = datetime.fromtimestamp(span["start_time"], zone)
        end = datetime.fromtimestamp(span["end_time"], zone)
        # activity that runs past midnight is split between the two days
        while start < end:
            next_day = datetime.combine(start.date() + timedelta(days=1), datetime.min.time(), zone)
            stop = min(end, next_day)
            seconds[start.date()] = seconds.get(start.date(), 0) + stop.timestamp() - start.timestamp()
            start = stop
    dates = [first + timedelta(days=i) for i in range((today - first).days + 1)]
    busiest = max(seconds.get(day, 0) for day in dates)
    if busiest == 0:
        raise ValueError("no activity in the last year")
    days = []
    for i, day in enumerate(dates):
        share = seconds.get(day, 0) / busiest
        # darker squares are closer to the busiest day
        level = 4 if share >= 0.7 else 3 if share >= 0.3 else 2 if share >= 0.1 else 1 if share > 0 else 0
        days.append((day, i // 7, i % 7, level, seconds.get(day, 0)))
    return days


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


def draw_calendar(days, total, label):
    weeks = max(week for _, week, *_ in days) + 1
    left, top, step = 58, 92, 12
    right = left + weeks * step - 2
    title = f"{total} {label}"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} 218" '
        f'width="{WIDTH}" height="218" role="img" font-family="{FONT}">',
        f"<title>{escape(title)}</title>",
        f'<rect x="2" y="2" width="{WIDTH - 4}" height="214" rx="28" '
        f'fill="{BACKGROUND}" stroke="{BORDER}" stroke-width="3"/>',
        f'<text x="28" y="46" font-size="20" fill="{TEXT}">'
        f'<tspan font-size="25" font-weight="700" fill="{TOTAL_COLOR}">{total}</tspan> '
        f"{escape(label)}</text>",
    ]
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        parts.append(f'<text x="28" y="{top + row * step + 9}" font-size="11" fill="{SOFT_TEXT}">{name}</text>')
    last_label = -3
    for day, week, weekday, level, _ in sorted(days):
        if day.day <= 7 and weekday == 0 and week - last_label >= 3 and week < weeks - 1:
            parts.append(
                f'<text x="{left + week * step}" y="{top - 8}" font-size="11" '
                f'fill="{SOFT_TEXT}">{day.strftime("%b")}</text>'
            )
            last_label = week
        parts.append(
            f'<rect x="{left + week * step}" y="{top + weekday * step}" '
            f'width="10" height="10" rx="3" fill="{LEVELS[level]}"/>'
        )
    parts.append(f'<text x="{right - 100}" y="198" font-size="11" text-anchor="end" fill="{SOFT_TEXT}">less</text>')
    for i, color in enumerate(LEVELS):
        parts.append(f'<rect x="{right - 92 + i * 13}" y="189" width="10" height="10" rx="3" fill="{color}"/>')
    parts.append(f'<text x="{right}" y="198" font-size="11" text-anchor="end" fill="{SOFT_TEXT}">more</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def draw_contributions(days):
    return draw_calendar(days, sum(count for *_, count in days), "contributions in the last year")


def draw_activity(days):
    return draw_calendar(days, sum(1 for *_, seconds in days if seconds > 0), "active days on hackatime in the last year")


def draw_card(title, text, language):
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 354 170" '
        f'width="354" height="170" role="img" font-family="{FONT}">',
        f"<title>{escape(title)}</title>",
        f'<rect x="2" y="2" width="350" height="166" rx="24" '
        f'fill="{BACKGROUND}" stroke="{BORDER}" stroke-width="3"/>',
        f'<text x="24" y="42" font-size="20" font-weight="700" fill="{TOTAL_COLOR}">{escape(title)}</text>',
    ]
    for i, line in enumerate(textwrap.wrap(text, 40)[:3]):
        parts.append(f'<text x="24" y="{68 + i * 20}" font-size="14" fill="{TEXT}">{escape(line)}</text>')
    parts.append(f'<circle cx="30" cy="141" r="6" fill="{SLICES[0]}"/>')
    parts.append(f'<text x="43" y="146" font-size="13" fill="{SOFT_TEXT}">{escape(language)}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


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
    save("contributions.svg", lambda: draw_contributions(fetch_contributions()))
    save("activity.svg", lambda: draw_activity(fetch_activity()))
    for name, *details in PROJECTS:
        save(name, lambda: draw_card(*details))
