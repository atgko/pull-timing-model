"""Draw the league chart for LinkedIn from results/league.json, as SVG and PNG (needs Chrome).

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at "www.retrosheet.org".
"""

import json
import subprocess
import tempfile
from pathlib import Path

from pull_timing.config import data_dir

CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe"
OUT = Path(__file__).resolve().parents[1] / "docs" / "images"
WIDTH, HEIGHT = 1080, 1350
LEFT, RIGHT, TOP, ROW = 270, 1030, 292, 28.5
SPAN = 1.65  # batters shown either side of average
SURFACE, INK, SOFT, GRID = "#ffffff", "#191919", "#666666", "#e4e4e4"
BLUE, QUIET = "#257de0", "#a6a6a6"
CLOSE = 0.02  # past the range by less than this is a close call
NAMES = {
    "ANA": "Angels", "ARI": "Diamondbacks", "ATL": "Braves", "BAL": "Orioles", "BOS": "Red Sox",
    "CHA": "White Sox", "CHN": "Cubs", "CIN": "Reds", "CLE": "Guardians", "COL": "Rockies",
    "DET": "Tigers", "HOU": "Astros", "KCA": "Royals", "LAN": "Dodgers", "MIA": "Marlins",
    "MIL": "Brewers", "MIN": "Twins", "NYA": "Yankees", "NYN": "Mets", "OAK": "Athletics",
    "PHI": "Phillies", "PIT": "Pirates", "SDN": "Padres", "SEA": "Mariners", "SFN": "Giants",
    "SLN": "Cardinals", "TBA": "Rays", "TEX": "Rangers", "TOR": "Blue Jays", "WAS": "Nationals",
}  # fmt: skip


def x(value: float) -> float:
    return (LEFT + RIGHT) / 2 + value / SPAN * (RIGHT - LEFT) / 2


def text(at: tuple[float, float], words: str, size: int = 20, fill: str = INK, weight: int = 400,
         anchor: str = "start") -> str:  # fmt: skip
    return (f'<text x="{at[0]:.1f}" y="{at[1]:.1f}" font-size="{size}" fill="{fill}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{words}</text>')  # fmt: skip


def dot(at: tuple[float, float], color: str, hollow: bool = False) -> str:
    fill, stroke = (SURFACE, color) if hollow else (color, SURFACE)
    return (f'<circle cx="{at[0]:.1f}" cy="{at[1]:.1f}" r="7" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="2.5"/>')  # fmt: skip


def look(team: dict) -> tuple[str, bool]:
    """Color, and whether the dot is hollow (a close call)."""
    past = abs(team["batters_longer"]) - team["batters_longer_margin"]
    if team["pitteam"] == "TOR":
        return BLUE, False
    return (QUIET, False) if past <= 0 else (INK, past < CLOSE)


def draw(teams: list[dict]) -> str:
    teams = sorted(teams, key=lambda team: team["batters_longer"])
    bottom = TOP + ROW * len(teams)
    parts = [
        text((50, 72), "Who really has a quick hook?", 46, weight=700),
        text((50, 112), "Batters a starter faces compared with what the average manager", 24, SOFT),
        text((50, 143), "would allow in the same spots, per start, 2015 to 2025", 24, SOFT),
    ]
    # The legend also explains the line, which is the 95% range.
    keys = [(50, INK, False, "Stands out"), (290, INK, True, "Close call"),
            (460, QUIET, False, "Can't tell from average"), (770, BLUE, False, "Blue Jays")]  # fmt: skip
    for left, color, hollow, words in keys:
        parts += [(f'<line x1="{left}" x2="{left + 32}" y1="190" y2="190" stroke="{color}" '
                  f'stroke-width="2"/>'), dot((left + 16, 190), color, hollow),
                  text((left + 42, 197), words)]  # fmt: skip
    for tick in (-1.5, -1.0, -0.5, 0.5, 1.0, 1.5):
        parts.append(f'<line x1="{x(tick):.1f}" x2="{x(tick):.1f}" y1="{TOP - 14}" '
                     f'y2="{bottom}" stroke="{GRID}"/>')  # fmt: skip
        parts.append(text((x(tick), bottom + 26), f"{tick:+.1f}".replace("-", "−"), 19, SOFT,
                          anchor="middle"))  # fmt: skip
    parts += [
        (
            f'<line x1="{x(0)}" x2="{x(0)}" y1="{TOP - 14}" y2="{bottom}" stroke="{SOFT}" '
            f'stroke-width="1.5" stroke-dasharray="6 4"/>'
        ),
        text((x(0), bottom + 26), "Average", 19, SOFT, anchor="middle"),
        text((x(-0.12), TOP - 28), "← Pulled sooner", 21, INK, 600, "end"),
        text((x(0.12), TOP - 28), "Left in longer →", 21, INK, 600),
    ]
    for place, team in enumerate(teams):
        y = TOP + ROW * (place + 0.5)
        color, hollow = look(team)
        middle, margin = team["batters_longer"], team["batters_longer_margin"]
        strong = color != QUIET
        parts += [
            text((LEFT - 70, y + 7), NAMES[team["pitteam"]], 21, INK if strong else SOFT,
                 700 if strong else 400, "end"),
            (f'<line x1="{x(middle - margin):.1f}" x2="{x(middle + margin):.1f}" y1="{y}" y2="{y}" '
            f'stroke="{color}" stroke-width="2" stroke-linecap="round"/>'),
            dot((x(middle), y), color, hollow),
        ]  # fmt: skip
    parts += [
        text((50, bottom + 66), "Lines show the 95% range. By chance alone, one or two teams would "
             "stand out.", 19, SOFT),
        text((50, bottom + 92), "This shows who is different, not who is right. Independent "
             "analysis, not an MLB product. December 2026.", 19, SOFT),
        text((50, bottom + 124), "The information used here was obtained free of charge from and is "
             "copyrighted by Retrosheet. Interested", 17, SOFT),
        text((50, bottom + 146), "parties may contact Retrosheet at “www.retrosheet.org”.", 17,
             SOFT),
    ]  # fmt: skip
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" font-family="Segoe UI, Arial, sans-serif">'
            f'<rect width="100%" height="100%" fill="{SURFACE}"/>{"".join(parts)}</svg>')  # fmt: skip


def render(svg: str, name: str, height: int = HEIGHT) -> None:
    """Save a chart as SVG and PNG."""
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.svg").write_text(svg, encoding="utf8")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        page = Path(folder) / "chart.html"
        page.write_text(f'<meta charset="utf8"><body style="margin:0">{svg}', encoding="utf8")
        subprocess.run([CHROME, "--headless", "--disable-gpu", "--hide-scrollbars",
                        f"--user-data-dir={folder}/profile", "--force-device-scale-factor=2",
                        f"--window-size={WIDTH},{height}", f"--screenshot={OUT / name}.png",
                        page.as_uri()], check=True, capture_output=True, timeout=90)  # fmt: skip


def main() -> None:
    found = json.loads((data_dir() / "results" / "league.json").read_text(encoding="utf8"))
    render(draw(found["teams_2015_to_2025"]), "league-chart")


if __name__ == "__main__":
    main()
