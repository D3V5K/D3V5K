#!/usr/bin/env python3
"""Build an SVG of the contribution calendar with an animated request trail."""
import argparse
import json
import os
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape
from math import hypot

QUERY = """
query ProfileCalendar($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            weekday
            contributionCount
          }
        }
      }
    }
  }
}
"""
COLORS = ("#1b2c3a", "#164753", "#216a70", "#36a9a6", "#70e1c8")


def get_calendar(username, token):
    request = Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": username}}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "ON-profile-activity",
        },
        method="POST",
    )
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError("GitHub GraphQL returned an error: " +
                           "; ".join(e.get("message", "Unknown error")
                                     for e in result["errors"]))
    try:
        return result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    except (TypeError, KeyError) as exc:
        raise RuntimeError("GitHub did not return a contribution calendar.") from exc


def render(calendar):
    weeks = calendar["weeks"]
    if not 1 <= len(weeks) <= 54:
        raise ValueError("Unexpected contribution-calendar dimensions")
    days = [d for w in weeks for d in w["contributionDays"]]
    if not days:
        raise ValueError("No days returned by GitHub")
    counts = [int(d["contributionCount"]) for d in days]
    if any(c < 0 for c in counts):
        raise ValueError("Contribution counts must be nonnegative")
    dated = [date.fromisoformat(d["date"]) for d in days]
    maximum = max(counts)
    active_days = sum(c > 0 for c in counts)
    total = int(calendar["totalContributions"])
    if total < 0:
        raise ValueError("Invalid total contribution count")

    step = 20
    cell_size = 15
    start_x = (1200 - (len(weeks) - 1) * step - cell_size) / 2
    start_y = 116
    cells, points, month_labels = [], [], []
    last_month = None
    last_label_at = -3
    # Follow actual dates, alternating direction in columns.
    for i, week in enumerate(weeks):
        week_days = sorted(week["contributionDays"],
                           key=lambda d: int(d["weekday"]),
                           reverse=bool(i % 2))
        if not week_days:
            continue
        first_day = min(date.fromisoformat(d["date"]) for d in week_days)
        if first_day.month != last_month and i - last_label_at >= 2:
            month_labels.append(
                f'<text x="{start_x + i * step:.1f}" y="102">{first_day.strftime("%b")}</text>'
            )
            last_month = first_day.month
            last_label_at = i
        for day in week_days:
            weekday = int(day["weekday"])
            if weekday not in range(7):
                raise ValueError("Unexpected weekday")
            count = int(day["contributionCount"])
            # Relative intensity, with no fake or invented counts.
            level = min(4, 1 + int(3 * count / max(maximum, 1))) if count else 0
            x, y = start_x + i * step, start_y + weekday * step
            cells.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell_size}" height="{cell_size}" '
                f'rx="3" fill="{COLORS[level]}"><title>{escape(day["date"])}: '
                f'{count} contributions</title></rect>'
            )
            points.append((x + cell_size / 2, y + cell_size / 2))
    path = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in points)
    length = sum(hypot(b[0]-a[0], b[1]-a[1]) for a, b in zip(points, points[1:]))
    duration = max(15, min(60, length / 120))
    # An SVG-native animated request trail; no scripts or external assets are embedded.
    trail = ""
    if length > 0:
        trail = f"""
        <g class="trail" pointer-events="none">
          <path d="{path}" stroke="#d5fff3" stroke-width="4.5" stroke-linecap="round"
             stroke-linejoin="round" fill="none" stroke-dasharray="85 {length + 85:.1f}"
             stroke-dashoffset="85">
            <animate attributeName="stroke-dashoffset" from="85" to="{85 - length:.1f}"
              dur="{duration:.2f}s" repeatCount="indefinite"/>
          </path>
          <circle r="4.5" fill="#f4fffc">
            <animateMotion path="{path}" dur="{duration:.2f}s" repeatCount="indefinite"/>
          </circle>
        </g>"""

    legend = "".join(f'<rect x="{990 + 19*i}" y="276" width="14" height="14" rx="3" fill="{c}"/>'
                     for i, c in enumerate(COLORS))
    start_date, end_date = min(dated), max(dated)
    stamp = datetime.now(timezone.utc).date().isoformat()
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="330" viewBox="0 0 1200 330" role="img" aria-labelledby="title desc">
  <title id="title">Contribution signal: {total} contributions across {active_days} active days</title>
  <desc id="desc">GitHub contribution calendar from {start_date} to {end_date}, with an animated request trail over the real calendar.</desc>
  <style>@media (prefers-reduced-motion: reduce) {{.trail {{display:none}}}}</style>
  <rect x="1" y="1" width="1198" height="328" rx="17" fill="#0c1825" stroke="#294454" stroke-width="2"/>
  <g font-family="Segoe UI, Helvetica, Arial, sans-serif">
    <circle cx="38" cy="35" r="5" fill="#5eead4"/>
    <text x="54" y="42" font-size="20" font-weight="700" fill="#ecf5f6">Contribution signal</text>
    <text x="1164" y="40" text-anchor="end" font-size="13" letter-spacing="1.2" fill="#89aabc">GITHUB ACTIVITY</text>
    <text x="38" y="73" font-size="15" fill="#9db6c6"><tspan fill="#72e1d2" font-weight="700">{total:,}</tspan> contributions  ·  <tspan fill="#72e1d2" font-weight="700">{active_days}</tspan> active days</text>
    <path d="M38 83H1162" stroke="#273c4c"/>
    <g fill="#8fabbc" font-size="11">{''.join(month_labels)}</g>
    <g>{''.join(cells)}</g>
    {trail}
    <text x="38" y="288" font-size="13" fill="#8fabbc">{start_date} — {end_date}</text>
    <text x="38" y="309" font-size="12" fill="#6f8c9f">Snapshot: {stamp} UTC · GitHub contribution calendar</text>
    <text x="978" y="287" text-anchor="end" font-size="12" fill="#8fabbc">Less</text>
    {legend}
    <text x="1094" y="287" font-size="12" fill="#8fabbc">More</text>
  </g>
</svg>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", default="OussamaNyqech")
    parser.add_argument("--fixture", type=Path, help="Local calendar JSON (testing only)")
    parser.add_argument("--output", type=Path,
                        default=Path(__file__).resolve().parents[1] / "assets/contribution-snake.svg")
    args = parser.parse_args()
    if args.fixture:
        calendar = json.loads(args.fixture.read_text(encoding="utf-8"))
    else:
        token = os.environ.get("GITHUB_TOKEN")
        if not token:
            parser.error("Set GITHUB_TOKEN or supply a test fixture.")
        calendar = get_calendar(args.username, token)
    svg = render(calendar)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Replace the existing image only after rendering succeeds.
    temporary = args.output.with_suffix(".svg.tmp")
    temporary.write_text(svg, encoding="utf-8")
    temporary.replace(args.output)
    print(f"Updated {args.output}")


if __name__ == "__main__":
    main()
