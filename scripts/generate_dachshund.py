#!/usr/bin/env python3
"""
Doxie: A zero-dependency pixel Dachshund companion for GitHub Profile READMEs.
Reacts to real public GitHub activity, grows longer with your commit streak,
shifts skies with Bali (UTC+8) time of day, and outputs dark & light SVGs.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


COATS = {
    "chestnut": {
        "name": "Chestnut Red",
        "main": "#C86D3B",
        "light": "#DE8856",
        "shadow": "#9B4E26",
        "ear": "#7D3A19",
        "tan": "#DE8856",
        "nose": "#1C1917",
        "collar": "#D14949",
        "tag": "#F2C94C",
    },
    "black-tan": {
        "name": "Black & Tan",
        "main": "#2A2B33",
        "light": "#3E404D",
        "shadow": "#18191F",
        "ear": "#1F2028",
        "tan": "#D68A4A",
        "nose": "#0D0E12",
        "collar": "#D14949",
        "tag": "#F2C94C",
    },
    "cream": {
        "name": "Warm Cream",
        "main": "#DEC39E",
        "light": "#EFE0C8",
        "shadow": "#B99A72",
        "ear": "#9E7E57",
        "tan": "#EFE0C8",
        "nose": "#292524",
        "collar": "#3E7C59",
        "tag": "#F2C94C",
    },
}


THEMES = {
    "dark": {
        "bg": "#0d1117",
        "border": "#30363d",
        "ground": "#16241a",
        "ground_top": "#23422b",
        "ground_dot": "#2f5a39",
        "house_wall": "#4a3326",
        "house_shade": "#362319",
        "house_roof": "#7a3b2e",
        "house_door": "#121010",
        "bowl": "#6e7681",
        "bowl_hi": "#8b949e",
        "kibble": "#a46434",
        "text": "#8b949e",
        "text_hi": "#e6edf3",
        "sky": {
            "dawn": ("#1b1d36", "#4d2f45"),
            "day": ("#121d2d", "#1c2d42"),
            "sunset": ("#211728", "#613338"),
            "night": ("#0d1117", "#131926"),
        },
        "cloud": "#2c3b4f",
        "blanket": "#3b526b",
        "blanket_hi": "#4d6b8a",
    },
    "light": {
        "bg": "#ffffff",
        "border": "#d0d7de",
        "ground": "#d8eedb",
        "ground_top": "#9cd4a4",
        "ground_dot": "#79bd84",
        "house_wall": "#c49468",
        "house_shade": "#a8794e",
        "house_roof": "#b85644",
        "house_door": "#3b2c26",
        "bowl": "#8c959f",
        "bowl_hi": "#afb8c1",
        "kibble": "#8c5228",
        "text": "#57606a",
        "text_hi": "#1f2328",
        "sky": {
            "dawn": ("#f8e6dc", "#fdf5ef"),
            "day": ("#e8f3fc", "#f7fbff"),
            "sunset": ("#f9dfd3", "#fdf2e9"),
            "night": ("#dfe6f0", "#eef3f8"),
        },
        "cloud": "#ffffff",
        "blanket": "#5a7ca0",
        "blanket_hi": "#7598bd",
    },
}


def fetch_github_activity(username: str, token: str | None) -> dict[str, Any]:
    """Fetch public push activity and contribution streak via GitHub API."""
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "doxie-readme-companion",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    now_utc = dt.datetime.now(dt.timezone.utc)
    result: dict[str, Any] = {
        "hours_since_push": 12.0,
        "pushes_today": 1,
        "streak_days": 3,
        "last_repo": "",
        "api_ok": False,
    }

    # 1. Public events for recency and latest repo
    try:
        req = urllib.request.Request(
            f"https://api.github.com/users/{username}/events/public?per_page=30",
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            events = json.loads(resp.read().decode("utf-8"))
        push_times: list[dt.datetime] = []
        last_repo = ""
        for ev in events:
            if ev.get("type") == "PushEvent":
                created = ev.get("created_at", "")
                if created:
                    ts = dt.datetime.fromisoformat(created.replace("Z", "+00:00"))
                    push_times.append(ts)
                    if not last_repo:
                        repo_name = ev.get("repo", {}).get("name", "")
                        last_repo = repo_name.split("/")[-1] if repo_name else ""
        if push_times:
            latest = max(push_times)
            result["hours_since_push"] = max(0.0, (now_utc - latest).total_seconds() / 3600.0)
            today_str = now_utc.strftime("%Y-%m-%d")
            result["pushes_today"] = sum(
                1 for t in push_times if t.strftime("%Y-%m-%d") == today_str
            )
            result["last_repo"] = last_repo
            # Estimate streak from public event days if GraphQL is unavailable
            active_days = sorted({t.date() for t in push_times}, reverse=True)
            streak = 0
            cursor = now_utc.date()
            if active_days and active_days[0] == cursor - dt.timedelta(days=1):
                cursor = active_days[0]
            for d in active_days:
                if d == cursor:
                    streak += 1
                    cursor -= dt.timedelta(days=1)
            result["streak_days"] = max(streak, 1 if result["hours_since_push"] <= 24 else 0)
            result["api_ok"] = True
    except (urllib.error.URLError, TimeoutError, ValueError):
        pass

    # 2. GraphQL contribution calendar for exact streak when token is available
    if token:
        try:
            query = """
            query($login: String!) {
              user(login: $login) {
                contributionsCollection {
                  contributionCalendar {
                    weeks {
                      contributionDays { date contributionCount }
                    }
                  }
                }
              }
            }
            """
            body = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
            req = urllib.request.Request(
                "https://api.github.com/graphql",
                data=body,
                headers={**headers, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            weeks = (
                data.get("data", {})
                .get("user", {})
                .get("contributionsCollection", {})
                .get("contributionCalendar", {})
                .get("weeks", [])
            )
            days = [d for w in weeks for d in w.get("contributionDays", [])]
            days.sort(key=lambda x: x["date"], reverse=True)
            if days:
                today_count = int(days[0].get("contributionCount", 0))
                if today_count > 0:
                    result["hours_since_push"] = min(result["hours_since_push"], 1.0)
                    result["pushes_today"] = max(result["pushes_today"], today_count)
            streak = 0
            for idx, day in enumerate(days):
                count = int(day.get("contributionCount", 0))
                if idx == 0 and count == 0:
                    # Allow today to be in progress if yesterday had commits
                    continue
                if count > 0:
                    streak += 1
                else:
                    break
            result["streak_days"] = streak
            result["api_ok"] = True
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError):
            pass

    return result


def resolve_mood(hours_since_push: float, pushes_today: int, local_hour: int) -> str:
    if pushes_today >= 3:
        return "zoomies"
    if 0 <= local_hour < 6 and hours_since_push > 6:
        return "sleeping"
    if hours_since_push <= 24:
        return "happy"
    if hours_since_push <= 96:
        return "hungry"
    return "burrowed"


def resolve_sky_period(local_hour: int) -> str:
    if 5 <= local_hour < 8:
        return "dawn"
    if 8 <= local_hour < 17:
        return "day"
    if 17 <= local_hour < 19:
        return "sunset"
    return "night"


def resolve_time_label(local_hour: int) -> str:
    if 5 <= local_hour < 12:
        return "morning"
    if 12 <= local_hour < 17:
        return "afternoon"
    if 17 <= local_hour < 19:
        return "sunset"
    return "night"


def px(x: int, y: int, w: int, h: int, fill: str, u: int = 4, extra: str = "") -> str:
    return f'<rect x="{x * u}" y="{y * u}" width="{w * u}" height="{h * u}" fill="{fill}"{extra}/>'


def build_dachshund_standing(coat: dict[str, str], extra_len: int, mood: str) -> str:
    """Build pixel Dachshund facing right. Body stretches with streak (extra_len 0..10)."""
    u = 4
    e = max(0, min(10, extra_len))
    tail_cls = "tail-fast" if mood == "zoomies" else "tail-wag"
    ear_cls = "ear-flop" if mood == "zoomies" else "ear-bob"
    leg_a = "leg-run-a" if mood == "zoomies" else ("leg-step-a" if mood == "happy" else "")
    leg_b = "leg-run-b" if mood == "zoomies" else ("leg-step-b" if mood == "happy" else "")

    parts: list[str] = []

    # Tail pivoted near rump (3*u, 5*u)
    parts.append(f'<g transform="translate({3 * u}, {5 * u})">')
    parts.append(f'  <g class="{tail_cls}">')
    parts.append(px(-3, -2, 1, 1, coat["shadow"], u))
    parts.append(px(-2, -1, 2, 1, coat["main"], u))
    parts.append(px(-1, 0, 2, 1, coat["main"], u))
    parts.append("  </g>")
    parts.append("</g>")

    # Back stubby legs (far leg then near leg)
    parts.append(f'<g class="{leg_b}">')
    parts.append(px(5, 8, 2, 2, coat["shadow"], u))
    parts.append(px(6, 9, 2, 1, coat["tan"], u))
    parts.append("</g>")
    parts.append(f'<g class="{leg_a}">')
    parts.append(px(3, 8, 2, 2, coat["main"], u))
    parts.append(px(4, 9, 2, 1, coat["tan"], u))
    parts.append("</g>")

    # Front stubby legs
    fx = 11 + e
    parts.append(f'<g class="{leg_a}">')
    parts.append(px(fx + 2, 8, 2, 2, coat["shadow"], u))
    parts.append(px(fx + 3, 9, 2, 1, coat["tan"], u))
    parts.append("</g>")
    parts.append(f'<g class="{leg_b}">')
    parts.append(px(fx, 8, 2, 2, coat["main"], u))
    parts.append(px(fx + 1, 9, 2, 1, coat["tan"], u))
    parts.append("</g>")

    # Long sausage torso (stretches by e units!)
    body_w = 11 + e
    parts.append(px(3, 4, body_w, 4, coat["main"], u))
    parts.append(px(4, 4, body_w - 2, 1, coat["light"], u))
    parts.append(px(4, 7, body_w - 2, 1, coat["shadow"], u))
    # Proud Dachshund chest curve
    parts.append(px(12 + e, 5, 3, 3, coat["tan"], u))
    parts.append(px(13 + e, 4, 2, 2, coat["main"], u))

    # Collar + gold tag
    parts.append(px(13 + e, 3, 2, 3, coat["collar"], u))
    parts.append(px(15 + e, 5, 1, 1, coat["tag"], u))

    # Head & signature long snout
    hx = 14 + e
    parts.append(px(hx, 0, 4, 4, coat["main"], u))
    parts.append(px(hx + 1, 0, 2, 1, coat["light"], u))
    # Long snout extending right
    parts.append(px(hx + 4, 2, 3, 2, coat["tan"], u))
    parts.append(px(hx + 4, 2, 3, 1, coat["main"], u))
    # Nose tip
    parts.append(px(hx + 7, 2, 1, 1, coat["nose"], u))
    # Eye + 1px glint
    parts.append(px(hx + 3, 1, 1, 1, "#111114", u))
    parts.append(f'<rect x="{(hx + 3) * u}" y="{1 * u}" width="2" height="2" fill="#FFFFFF"/>')
    if coat["name"] == "Black & Tan":
        parts.append(f'<rect x="{(hx + 3) * u}" y="{1 * u - 3}" width="4" height="2" fill="{coat["tan"]}"/>')

    # Signature long drooping floppy ear
    parts.append(f'<g transform="translate({(hx + 1) * u}, {1 * u})">')
    parts.append(f'  <g class="{ear_cls}">')
    parts.append(px(-1, 0, 2, 4, coat["ear"], u))
    parts.append(px(0, 4, 1, 1, coat["ear"], u))
    parts.append("  </g>")
    parts.append("</g>")

    # Mood micro-accessories
    if mood == "happy":
        parts.append(f'<g transform="translate({(hx + 2) * u}, {-12})"><g class="heart-float">')
        parts.append('<rect x="0" y="2" width="4" height="4" fill="#ef6b73"/>')
        parts.append('<rect x="6" y="2" width="4" height="4" fill="#ef6b73"/>')
        parts.append('<rect x="2" y="4" width="6" height="4" fill="#ef6b73"/>')
        parts.append('<rect x="4" y="8" width="2" height="2" fill="#ef6b73"/>')
        parts.append("</g></g>")
    elif mood == "hungry":
        # Tiny pixel bone thought bubble above head
        parts.append(f'<g transform="translate({(hx + 2) * u}, {-22})"><g class="float-slow">')
        parts.append('<rect x="0" y="0" width="24" height="14" rx="3" fill="#e6edf3" opacity="0.92"/>')
        parts.append('<rect x="5" y="4" width="3" height="6" fill="#8b949e"/>')
        parts.append('<rect x="16" y="4" width="3" height="6" fill="#8b949e"/>')
        parts.append('<rect x="7" y="6" width="10" height="2" fill="#8b949e"/>')
        parts.append("</g></g>")
    elif mood == "zoomies":
        # Speed dust puffs behind back paws
        parts.append('<g class="dust-puff">')
        parts.append(px(-1, 8, 2, 1, "#8b949e", u, ' opacity="0.55"'))
        parts.append(px(-4, 7, 2, 1, "#8b949e", u, ' opacity="0.35"'))
        parts.append("</g>")

    return "\n".join(parts)


def build_dachshund_sleeping(coat: dict[str, str]) -> str:
    """Curled warm Dachshund bagel pose with floating Zzz."""
    u = 4
    parts = [
        '<g class="breathe">',
        px(2, 5, 11, 4, coat["main"], u),
        px(3, 4, 9, 1, coat["light"], u),
        px(3, 8, 9, 1, coat["shadow"], u),
        px(10, 5, 4, 3, coat["tan"], u),
        px(13, 6, 2, 2, coat["main"], u),
        px(15, 7, 1, 1, coat["nose"], u),
        px(9, 4, 2, 4, coat["ear"], u),
        px(12, 6, 1, 1, "#111114", u),  # closed peaceful eye
        "</g>",
        '<text x="58" y="4" fill="#8b949e" font-family="ui-monospace, Menlo, monospace" font-size="11" class="zzz-1">z</text>',
        '<text x="68" y="-6" fill="#8b949e" font-family="ui-monospace, Menlo, monospace" font-size="13" class="zzz-2">Z</text>',
    ]
    return "\n".join(parts)


def build_dachshund_burrowed(coat: dict[str, str], theme: dict[str, Any]) -> str:
    """Burrowed under a cozy blanket with only snout and ear poking out."""
    u = 4
    parts = [
        px(1, 4, 11, 5, theme["blanket"], u),
        px(2, 3, 9, 1, theme["blanket_hi"], u),
        # Snout and floppy ear peeking out on the right
        px(12, 5, 4, 3, coat["main"], u),
        px(15, 6, 3, 2, coat["tan"], u),
        px(18, 6, 1, 1, coat["nose"], u),
        px(12, 5, 2, 4, coat["ear"], u),
        px(15, 6, 1, 1, "#111114", u),
    ]
    return "\n".join(parts)


def render_svg(
    *,
    theme_mode: str = "dark",
    coat_key: str = "chestnut",
    mood: str = "happy",
    streak_days: int = 4,
    local_hour: int = 15,
    last_repo: str = "Antrein-Project",
    dog_name: str = "doxie",
    tz_label: str = "bali",
) -> str:
    t = THEMES[theme_mode]
    coat = COATS.get(coat_key, COATS["chestnut"])
    sky_period = resolve_sky_period(local_hour)
    sky_top, sky_bot = t["sky"][sky_period]

    # Streak determines Dachshund body length (0 to 10 extra pixel units)
    extra_len = min(10, max(0, streak_days // 2))
    show_campfire = streak_days >= 3

    # Dog placement
    if mood == "zoomies":
        dog_x = 260
        dog_y = 92
        dog_svg = f'<g class="zoom-patrol"><g transform="translate({dog_x}, {dog_y})">{build_dachshund_standing(coat, extra_len, mood)}</g></g>'
    elif mood == "happy":
        dog_x = 340
        dog_y = 92
        dog_svg = f'<g class="gentle-walk"><g transform="translate({dog_x}, {dog_y})">{build_dachshund_standing(coat, extra_len, mood)}</g></g>'
    elif mood == "hungry":
        # Sitting near empty bowl on right side
        dog_x = 520 - extra_len * 4
        dog_y = 92
        dog_svg = f'<g transform="translate({dog_x}, {dog_y})">{build_dachshund_standing(coat, extra_len, mood)}</g>'
    elif mood == "sleeping":
        dog_x = 166
        dog_y = 98
        dog_svg = f'<g transform="translate({dog_x}, {dog_y})">{build_dachshund_sleeping(coat)}</g>'
    else:
        dog_x = 166
        dog_y = 96
        dog_svg = f'<g transform="translate({dog_x}, {dog_y})">{build_dachshund_burrowed(coat, t)}</g>'

    # Celestial element (sun or moon + subtle stars)
    celestial: list[str] = []
    if sky_period == "night":
        celestial.append('<rect x="748" y="22" width="16" height="16" fill="#e6edf3" opacity="0.85"/>')
        celestial.append('<rect x="754" y="22" width="10" height="10" fill="' + sky_top + '"/>')
        for sx, sy, cls in [(140, 24, "twinkle-1"), (260, 38, "twinkle-2"), (450, 20, "twinkle-1"), (610, 34, "twinkle-2"), (700, 18, "twinkle-1")]:
            celestial.append(f'<rect x="{sx}" y="{sy}" width="3" height="3" fill="#e6edf3" class="{cls}"/>')
    elif sky_period in ("dawn", "sunset"):
        sun_col = "#f4a261" if sky_period == "dawn" else "#e76f51"
        celestial.append(f'<rect x="736" y="54" width="24" height="24" fill="{sun_col}" opacity="0.85"/>')
        celestial.append(f'<rect x="732" y="58" width="32" height="16" fill="{sun_col}" opacity="0.85"/>')
    else:
        celestial.append('<rect x="744" y="22" width="20" height="20" fill="#f6c453" opacity="0.9"/>')
        celestial.append('<rect x="740" y="26" width="28" height="12" fill="#f6c453" opacity="0.9"/>')

    # Drifting soft pixel clouds (non-night)
    clouds = ""
    if sky_period != "night":
        clouds = f"""
        <g class="cloud-drift" opacity="0.7">
          <rect x="210" y="26" width="44" height="10" fill="{t['cloud']}"/>
          <rect x="220" y="20" width="24" height="6" fill="{t['cloud']}"/>
          <rect x="520" y="34" width="52" height="10" fill="{t['cloud']}"/>
          <rect x="532" y="28" width="28" height="6" fill="{t['cloud']}"/>
        </g>"""

    # Streak campfire (only if streak >= 3)
    campfire = ""
    if show_campfire:
        campfire = f"""
        <g transform="translate(238, 114)">
          <rect x="2" y="14" width="20" height="4" fill="#6b4423"/>
          <rect x="6" y="12" width="12" height="4" fill="#8c5a2b"/>
          <g class="flame-flicker">
            <rect x="6" y="4" width="12" height="8" fill="#f97316"/>
            <rect x="8" y="0" width="8" height="6" fill="#facc15"/>
            <rect x="10" y="6" width="4" height="6" fill="#fef08a"/>
          </g>
        </g>"""

    # Tennis ball (rolls when happy/zoomies)
    ball = ""
    if mood in ("happy", "zoomies"):
        ball_cls = "ball-fast" if mood == "zoomies" else "ball-bounce"
        ball = f"""
        <g class="{ball_cls}" transform="translate(612, 120)">
          <rect x="2" y="0" width="8" height="12" fill="#b7e34a"/>
          <rect x="0" y="2" width="12" height="8" fill="#b7e34a"/>
          <rect x="4" y="2" width="4" height="2" fill="#ffffff" opacity="0.75"/>
        </g>"""

    # Kibble bowl (full when happy/zoomies/sleeping, empty when hungry/burrowed)
    kibble = ""
    if mood not in ("hungry", "burrowed"):
        kibble = f"""
        <rect x="686" y="118" width="20" height="4" fill="{t['kibble']}"/>
        <rect x="690" y="114" width="12" height="4" fill="{t['kibble']}"/>"""

    # Clean footer status line (NO em-dashes!)
    repo_part = f" · last push {last_repo}" if last_repo else ""
    streak_part = f" · streak {streak_days}d" if streak_days > 0 else ""
    length_cm = 42 + extra_len * 4
    time_label = resolve_time_label(local_hour)
    status_left = f"{dog_name} is {mood}{streak_part}{repo_part}"
    status_right = f"length {length_cm}cm · {tz_label} {time_label}"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 180" width="840" height="180" shape-rendering="crispEdges" role="img" aria-label="{dog_name} the pixel Dachshund ({mood})">
  <defs>
    <linearGradient id="sky-{theme_mode}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{sky_top}"/>
      <stop offset="100%" stop-color="{sky_bot}"/>
    </linearGradient>
    <clipPath id="frame-{theme_mode}">
      <rect x="0.5" y="0.5" width="839" height="179" rx="10"/>
    </clipPath>
    <style>
      @keyframes tailWag {{ 0%, 100% {{ transform: rotate(-10deg); }} 50% {{ transform: rotate(16deg); }} }}
      @keyframes earBob {{ 0%, 100% {{ transform: rotate(0deg); }} 50% {{ transform: rotate(7deg); }} }}
      @keyframes earFlop {{ 0%, 100% {{ transform: rotate(-16deg); }} 50% {{ transform: rotate(8deg); }} }}
      @keyframes gentleWalk {{ 0%, 100% {{ transform: translateX(0px); }} 50% {{ transform: translateX(26px); }} }}
      @keyframes zoomPatrol {{ 0%, 100% {{ transform: translateX(-20px); }} 50% {{ transform: translateX(130px); }} }}
      @keyframes legStepA {{ 0%, 100% {{ transform: translateY(0px); }} 50% {{ transform: translateY(-2px); }} }}
      @keyframes legStepB {{ 0%, 100% {{ transform: translateY(-2px); }} 50% {{ transform: translateY(0px); }} }}
      @keyframes heartFloat {{ 0%, 100% {{ transform: translateY(0px); opacity: 0.95; }} 50% {{ transform: translateY(-6px); opacity: 0.55; }} }}
      @keyframes floatSlow {{ 0%, 100% {{ transform: translateY(0px); }} 50% {{ transform: translateY(-4px); }} }}
      @keyframes ballBounce {{ 0%, 100% {{ transform: translate(612px, 120px); }} 50% {{ transform: translate(620px, 112px); }} }}
      @keyframes ballFast {{ 0%, 100% {{ transform: translate(604px, 120px); }} 50% {{ transform: translate(644px, 108px); }} }}
      @keyframes flameFlicker {{ 0%, 100% {{ transform: scaleY(1); }} 50% {{ transform: scaleY(0.86); }} }}
      @keyframes breathe {{ 0%, 100% {{ transform: scaleY(1); }} 50% {{ transform: scaleY(0.95); }} }}
      @keyframes zzz {{ 0% {{ opacity: 0; transform: translateY(4px); }} 50% {{ opacity: 0.9; }} 100% {{ opacity: 0; transform: translateY(-10px); }} }}
      @keyframes twinkle {{ 0%, 100% {{ opacity: 0.85; }} 50% {{ opacity: 0.2; }} }}
      @keyframes cloudDrift {{ 0%, 100% {{ transform: translateX(0px); }} 50% {{ transform: translateX(18px); }} }}
      @keyframes dustPuff {{ 0%, 100% {{ opacity: 0.65; transform: translateX(0px); }} 50% {{ opacity: 0.15; transform: translateX(-8px); }} }}

      .tail-wag {{ transform-origin: 0px 0px; animation: tailWag 0.65s ease-in-out infinite; }}
      .tail-fast {{ transform-origin: 0px 0px; animation: tailWag 0.24s ease-in-out infinite; }}
      .ear-bob {{ transform-origin: 0px 0px; animation: earBob 1.8s ease-in-out infinite; }}
      .ear-flop {{ transform-origin: 0px 0px; animation: earFlop 0.35s ease-in-out infinite; }}
      .gentle-walk {{ animation: gentleWalk 5.5s ease-in-out infinite; }}
      .zoom-patrol {{ animation: zoomPatrol 2.4s ease-in-out infinite; }}
      .leg-step-a {{ animation: legStepA 0.55s steps(2) infinite; }}
      .leg-step-b {{ animation: legStepB 0.55s steps(2) infinite; }}
      .leg-run-a {{ animation: legStepA 0.22s steps(2) infinite; }}
      .leg-run-b {{ animation: legStepB 0.22s steps(2) infinite; }}
      .heart-float {{ animation: heartFloat 2.2s ease-in-out infinite; }}
      .float-slow {{ animation: floatSlow 2.4s ease-in-out infinite; }}
      .ball-bounce {{ animation: ballBounce 2.2s ease-in-out infinite; }}
      .ball-fast {{ animation: ballFast 0.95s ease-in-out infinite; }}
      .flame-flicker {{ transform-origin: 12px 14px; animation: flameFlicker 0.5s ease-in-out infinite; }}
      .breathe {{ transform-origin: 30px 36px; animation: breathe 3s ease-in-out infinite; }}
      .zzz-1 {{ animation: zzz 2.8s ease-in-out infinite; }}
      .zzz-2 {{ animation: zzz 2.8s ease-in-out 1.1s infinite; }}
      .twinkle-1 {{ animation: twinkle 3.1s ease-in-out infinite; }}
      .twinkle-2 {{ animation: twinkle 4.2s ease-in-out 1.4s infinite; }}
      .cloud-drift {{ animation: cloudDrift 14s ease-in-out infinite; }}
      .dust-puff {{ animation: dustPuff 0.45s linear infinite; }}
      @media (prefers-reduced-motion: reduce) {{
        * {{ animation: none !important; }}
      }}
    </style>
  </defs>

  <g clip-path="url(#frame-{theme_mode})">
    <!-- Sky -->
    <rect x="0" y="0" width="840" height="132" fill="url(#sky-{theme_mode})"/>
    {"".join(celestial)}
    {clouds}

    <!-- Ground lawn -->
    <rect x="0" y="130" width="840" height="22" fill="{t['ground']}"/>
    <rect x="0" y="130" width="840" height="4" fill="{t['ground_top']}"/>
    <rect x="196" y="138" width="8" height="4" fill="{t['ground_dot']}"/>
    <rect x="312" y="142" width="12" height="4" fill="{t['ground_dot']}"/>
    <rect x="488" y="138" width="8" height="4" fill="{t['ground_dot']}"/>
    <rect x="640" y="142" width="10" height="4" fill="{t['ground_dot']}"/>

    <!-- Cozy wooden Doghouse (left) -->
    <g transform="translate(56, 68)">
      <rect x="8" y="22" width="76" height="40" fill="{t['house_wall']}"/>
      <rect x="72" y="22" width="12" height="40" fill="{t['house_shade']}"/>
      <!-- Sloped pixel roof -->
      <rect x="0" y="18" width="92" height="8" fill="{t['house_roof']}"/>
      <rect x="8" y="10" width="76" height="8" fill="{t['house_roof']}"/>
      <rect x="18" y="2" width="56" height="8" fill="{t['house_roof']}"/>
      <!-- Archway doorway -->
      <rect x="30" y="34" width="28" height="28" fill="{t['house_door']}"/>
      <rect x="34" y="30" width="20" height="4" fill="{t['house_door']}"/>
      <!-- Tiny bone plaque above door -->
      <rect x="36" y="22" width="16" height="4" fill="#f2c94c" opacity="0.85"/>
    </g>

    {campfire}

    <!-- Pixel Dachshund -->
    {dog_svg}

    {ball}

    <!-- Kibble Bowl (right) -->
    <g>
      {kibble}
      <rect x="680" y="122" width="32" height="10" fill="{t['bowl']}"/>
      <rect x="684" y="122" width="24" height="3" fill="{t['bowl_hi']}"/>
    </g>

    <!-- Quiet Status Footer Strip -->
    <rect x="0" y="152" width="840" height="28" fill="{t['bg']}"/>
    <line x1="0" y1="152" x2="840" y2="152" stroke="{t['border']}" stroke-width="1"/>
    <text x="18" y="170" fill="{t['text_hi']}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="12" shape-rendering="auto">{status_left}</text>
    <text x="822" y="170" text-anchor="end" fill="{t['text']}" font-family="ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace" font-size="12" shape-rendering="auto">{status_right}</text>
  </g>

  <rect x="0.5" y="0.5" width="839" height="179" rx="10" fill="none" stroke="{t['border']}" stroke-width="1"/>
</svg>
"""


def main() -> None:
    username = os.environ.get("GITHUB_USER", "Niel-1")
    token = os.environ.get("GITHUB_TOKEN") or None
    coat = os.environ.get("DOXIE_COAT", "chestnut")
    dog_name = os.environ.get("DOXIE_NAME", "doxie")
    tz_offset_hours = int(os.environ.get("TZ_OFFSET_HOURS", "8"))
    out_dir = Path(os.environ.get("OUT_DIR", "assets"))
    out_dir.mkdir(parents=True, exist_ok=True)

    activity = fetch_github_activity(username, token)
    local_now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=tz_offset_hours)
    mood = resolve_mood(
        activity["hours_since_push"],
        activity["pushes_today"],
        local_now.hour,
    )

    for mode in ("dark", "light"):
        svg = render_svg(
            theme_mode=mode,
            coat_key=coat,
            mood=mood,
            streak_days=activity["streak_days"],
            local_hour=local_now.hour,
            last_repo=activity["last_repo"],
            dog_name=dog_name,
        )
        target = out_dir / f"dachshund-{mode}.svg"
        target.write_text(svg, encoding="utf-8")
        print(f"Wrote {target} (mood={mood}, streak={activity['streak_days']}d, hour={local_now.hour:02d})")


if __name__ == "__main__":
    main()
