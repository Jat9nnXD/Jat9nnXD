"""Animated SVG generators for GitHub Profile Makeover (pure CSS @keyframes, no SMIL/JS/external URLs)."""

from __future__ import annotations

import math
import random
from typing import Any
from xml.sax.saxutils import escape

FONT_SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif"
FONT_MONO = "'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace"

THEMES: dict[str, dict[str, Any]] = {
    "dark": {
        "bg0": "#03050b",
        "bg1": "#070b17",
        "bg2": "#0b1124",
        "card_bg": "#0a0f20",
        "card_border": "#a5b4fc",
        "aurora1": "#1e1b4b",
        "aurora2": "#3730a3",
        "aurora3": "#0f2942",
        "text_main": "#f1f5f9",
        "text_accent": "#c4b5fd",
        "text_sub": "#94a3b8",
        "text_muted": "#64748b",
        "accent_hex": "#a5b4fc",
        "accent_rgb": (165, 180, 252),
        "rim_rgb": (196, 181, 253),
        "bloom_rgb": (99, 102, 241),
        "portrait_tint_rgb": (165, 180, 252),
        "id_bg_top": (12, 16, 34),
        "id_bg_bottom": (5, 8, 18),
        # 3 colour-blind-safe chart colours (Okabe-Ito dark-adapted)
        "chart_colors": ["#7dd3fc", "#fbbf24", "#f472b6"],
    },
    "lavender": {
        "bg0": "#090714",
        "bg1": "#120e29",
        "bg2": "#1b143d",
        "card_bg": "#14102b",
        "card_border": "#c4b5fd",
        "aurora1": "#4c1d95",
        "aurora2": "#6d28d9",
        "aurora3": "#312e81",
        "text_main": "#f8fafc",
        "text_accent": "#ddd6fe",
        "text_sub": "#cbd5e1",
        "text_muted": "#94a3b8",
        "accent_hex": "#c4b5fd",
        "accent_rgb": (196, 181, 253),
        "rim_rgb": (221, 214, 254),
        "bloom_rgb": (139, 92, 246),
        "portrait_tint_rgb": (196, 181, 253),
        "id_bg_top": (24, 18, 52),
        "id_bg_bottom": (10, 8, 24),
        "chart_colors": ["#7dd3fc", "#fbbf24", "#f472b6"],
    },
    "teal": {
        "bg0": "#030a0c",
        "bg1": "#061519",
        "bg2": "#0a2228",
        "card_bg": "#08191e",
        "card_border": "#5eead4",
        "aurora1": "#115e59",
        "aurora2": "#0e7490",
        "aurora3": "#164e63",
        "text_main": "#f0fdfa",
        "text_accent": "#5eead4",
        "text_sub": "#99f6e4",
        "text_muted": "#64748b",
        "accent_hex": "#5eead4",
        "accent_rgb": (94, 234, 212),
        "rim_rgb": (153, 246, 228),
        "bloom_rgb": (20, 184, 166),
        "portrait_tint_rgb": (94, 234, 212),
        "id_bg_top": (10, 30, 36),
        "id_bg_bottom": (4, 12, 16),
        "chart_colors": ["#5eead4", "#fbbf24", "#f472b6"],
    },
}


def get_theme(name: str) -> dict[str, Any]:
    return THEMES.get(name.lower(), THEMES["dark"])


def _estimate_text_width(text: str, font_size: float, mono: bool = False) -> float:
    """Conservative proportional character width estimator to prevent text overflow."""
    if not text:
        return 0.0
    if mono:
        return len(text) * font_size * 0.55
    wide = set("MWQG@%&[]#")
    narrow = set("ilIjtf1.,:;|! ")
    total = 0.0
    for ch in text:
        if ch in wide:
            total += font_size * 0.78
        elif ch in narrow:
            total += font_size * 0.34
        elif ch.isupper():
            total += font_size * 0.66
        else:
            total += font_size * 0.54
    return total


def fit_font_size(
    text: str,
    max_width: float,
    base_size: float,
    min_size: float = 11.0,
    mono: bool = False,
) -> float:
    size = base_size
    while size > min_size and _estimate_text_width(text, size, mono=mono) > max_width:
        size -= 0.5
    return round(size, 1)


def wrap_lines(text: str, max_width: float, font_size: float, max_lines: int = 2) -> list[str]:
    words = text.split()
    if not words:
        return []
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        cand = f"{cur} {w}"
        if _estimate_text_width(cand, font_size) <= max_width:
            cur = cand
        else:
            lines.append(cur)
            cur = w
            if len(lines) == max_lines - 1:
                break
    # Append remaining words if we stopped early, clamping cleanly if needed
    used_words = sum(len(ln.split()) for ln in lines)
    if used_words < len(words):
        rem = " ".join(words[used_words:])
        while _estimate_text_width(rem, font_size) > max_width and len(rem) > 4:
            rem = rem[:-4].rstrip() + "..."
        lines.append(rem)
    else:
        lines.append(cur)
    return lines[:max_lines]


def clamp_line(text: str, max_width: float, font_size: float, mono: bool = False) -> str:
    if _estimate_text_width(text, font_size, mono=mono) <= max_width:
        return text
    s = text
    while len(s) > 4 and _estimate_text_width(s + "...", font_size, mono=mono) > max_width:
        s = s[:-1]
    return s.rstrip() + "..."


def _atmosphere_defs_and_bg(
    w: int,
    h: int,
    theme: dict[str, Any],
    seed: int,
    clip_id: str,
    radius: int = 18,
) -> tuple[str, str]:
    """Shared dreamy dark gradient, aurora blobs, faint dot grid, bokeh, and twinkling stars."""
    rng = random.Random(seed)
    defs = f"""
    <clipPath id="{clip_id}">
      <rect x="0" y="0" width="{w}" height="{h}" rx="{radius}"/>
    </clipPath>
    <linearGradient id="bgGrad_{seed}" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{theme['bg0']}"/>
      <stop offset="55%" stop-color="{theme['bg1']}"/>
      <stop offset="100%" stop-color="{theme['bg2']}"/>
    </linearGradient>
    <pattern id="dotGrid_{seed}" width="24" height="24" patternUnits="userSpaceOnUse">
      <circle cx="12" cy="12" r="0.85" fill="{theme['accent_hex']}" fill-opacity="0.11"/>
    </pattern>
    <filter id="blurBig_{seed}" x="-30%" y="-30%" width="160%" height="160%">
      <feGaussianBlur stdDeviation="44"/>
    </filter>
    <filter id="blurBokeh_{seed}" x="-50%" y="-50%" width="200%" height="200%">
      <feGaussianBlur stdDeviation="7"/>
    </filter>
    <filter id="softGlow_{seed}" x="-20%" y="-20%" width="140%" height="140%">
      <feGaussianBlur stdDeviation="3.2" result="g"/>
      <feMerge>
        <feMergeNode in="g"/>
        <feMergeNode in="SourceGraphic"/>
      </feMerge>
    </filter>
    """

    # Drifting aurora blobs
    b1x, b1y = int(w * 0.18), int(h * 0.25)
    b2x, b2y = int(w * 0.78), int(h * 0.72)
    b3x, b3y = int(w * 0.52), int(h * 0.16)
    blobs = f"""
    <g filter="url(#blurBig_{seed})">
      <ellipse class="aur1" cx="{b1x}" cy="{b1y}" rx="{int(w*0.26)}" ry="{int(h*0.36)}" fill="{theme['aurora1']}" fill-opacity="0.52"/>
      <ellipse class="aur2" cx="{b2x}" cy="{b2y}" rx="{int(w*0.24)}" ry="{int(h*0.34)}" fill="{theme['aurora2']}" fill-opacity="0.28"/>
      <ellipse class="aur3" cx="{b3x}" cy="{b3y}" rx="{int(w*0.20)}" ry="{int(h*0.28)}" fill="{theme['aurora3']}" fill-opacity="0.40"/>
    </g>
    """

    # Soft bokeh dots
    bokeh_parts: list[str] = []
    for i in range(7):
        bx = rng.randint(40, w - 40)
        by = rng.randint(30, h - 30)
        br = rng.randint(12, 32)
        op = round(rng.uniform(0.04, 0.10), 3)
        dur = round(rng.uniform(9.0, 15.0), 1)
        dl = round(rng.uniform(0.0, 4.0), 1)
        bokeh_parts.append(
            f'<circle class="bokeh" cx="{bx}" cy="{by}" r="{br}" fill="{theme["accent_hex"]}" '
            f'fill-opacity="{op}" style="animation-duration:{dur}s;animation-delay:-{dl}s"/>'
        )

    # Twinkling light dots (not space, soft ambient glints)
    star_parts: list[str] = []
    num_stars = max(8, int((w * h) / 28000))
    for i in range(num_stars):
        sx = rng.randint(24, w - 24)
        sy = rng.randint(20, h - 20)
        sr = round(rng.uniform(0.9, 1.8), 2)
        dur = round(rng.uniform(2.8, 5.8), 1)
        dl = round(rng.uniform(0.0, 5.0), 1)
        star_parts.append(
            f'<circle class="twinkle" cx="{sx}" cy="{sy}" r="{sr}" fill="{theme["text_accent"]}" '
            f'style="animation-duration:{dur}s;animation-delay:-{dl}s"/>'
        )

    bg_group = f"""
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#bgGrad_{seed})"/>
    {blobs}
    <rect x="0" y="0" width="{w}" height="{h}" fill="url(#dotGrid_{seed})"/>
    <g filter="url(#blurBokeh_{seed})">{''.join(bokeh_parts)}</g>
    <g>{''.join(star_parts)}</g>
    <rect x="0.75" y="0.75" width="{w-1.5}" height="{h-1.5}" rx="{radius}" fill="none" stroke="{theme['card_border']}" stroke-opacity="0.18" stroke-width="1.2"/>
    """
    return defs, bg_group


def _base_atmosphere_css() -> str:
    return """
    @keyframes aurDriftA {
      0%, 100% { transform: translate(0px, 0px) scale(1); }
      50% { transform: translate(28px, 16px) scale(1.06); }
    }
    @keyframes aurDriftB {
      0%, 100% { transform: translate(0px, 0px) scale(1); }
      50% { transform: translate(-26px, -18px) scale(1.05); }
    }
    @keyframes bokehFloat {
      0%, 100% { transform: translateY(0px); }
      50% { transform: translateY(-10px); }
    }
    @keyframes twinklePulse {
      0%, 100% { opacity: 0.14; }
      50% { opacity: 0.78; }
    }
    .aur1 { animation: aurDriftA 18s ease-in-out infinite; }
    .aur2 { animation: aurDriftB 21s ease-in-out infinite; }
    .aur3 { animation: aurDriftA 15s ease-in-out -4s infinite; }
    .bokeh { animation: bokehFloat 12s ease-in-out infinite; }
    .twinkle { animation: twinklePulse 4s ease-in-out infinite; }
    """


def _typewriter_tspans(
    text: str,
    start_s: float,
    char_step_s: float,
) -> tuple[str, float]:
    """Return one <tspan> per character with staggered fill-opacity typing animation."""
    parts: list[str] = []
    t = start_s
    for ch in text:
        esc = escape(ch)
        parts.append(f'<tspan class="tc" style="animation-delay:{t:.2f}s">{esc}</tspan>')
        t += char_step_s
    return "".join(parts), t


def render_hero_svg(
    cfg: dict[str, Any],
    portrait: dict[str, Any],
    theme: dict[str, Any],
    hero_x0: float = 570.0,
    hero_y0: float = 36.0,
) -> str:
    w, h = 1000, 480
    defs, bg_group = _atmosphere_defs_and_bg(w, h, theme, seed=101, clip_id="heroClip")
    rng = random.Random(42)

    # Flying intro dots
    dot_elems: list[str] = []
    for cx, cy, r, col in portrait["dots"]:
        tx = rng.randint(40, w - 40)
        ty = rng.randint(25, h - 25)
        dx = round(tx - cx, 1)
        dy = round(ty - cy, 1)
        dl = round(rng.uniform(0.0, 1.05), 2)
        dot_elems.append(
            f'<circle class="pd" cx="{cx}" cy="{cy}" r="{r}" fill="{col}" '
            f'style="--dx:{dx}px;--dy:{dy}px;--dl:{dl}s"/>'
        )

    pw, ph = portrait["width"], portrait["height"]
    portrait_uri = portrait["portrait_uri"]

    # Text layout on LEFT (strictly bounded to max_x = 532 so it never touches portrait at 570)
    left_x = 52
    max_text_w = 480.0

    hi_text = "HI, I'M"
    name_text = cfg["name"]
    role_text = cfg["role"]
    extra_text = cfg["extra"]
    tagline_text = cfg["tagline"]
    phrases = cfg["phrases"][:3]

    name_size = fit_font_size(name_text, max_text_w, base_size=36.0, min_size=21.0)
    role_size = fit_font_size(role_text, max_text_w, base_size=16.5, min_size=12.0)
    extra_size = fit_font_size(extra_text, max_text_w, base_size=14.0, min_size=11.0)
    tag_size = 13.5
    tag_lines = wrap_lines(tagline_text, max_text_w, tag_size, max_lines=2)

    # Typing timings
    hi_tspans, t = _typewriter_tspans(hi_text, start_s=0.30, char_step_s=0.05)
    name_tspans, t = _typewriter_tspans(name_text, start_s=t + 0.15, char_step_s=0.045)
    role_tspans, t = _typewriter_tspans(role_text, start_s=t + 0.18, char_step_s=0.025)
    extra_tspans, t = _typewriter_tspans(extra_text, start_s=t + 0.15, char_step_s=0.022)

    tag_svg_lines: list[str] = []
    tag_y = 264 if name_size >= 30 else 256
    for idx, ln in enumerate(tag_lines):
        ln_tspans, t = _typewriter_tspans(ln, start_s=t + 0.12, char_step_s=0.020)
        tag_svg_lines.append(
            f'<text x="{left_x}" y="{tag_y + idx * 21}" font-family="{FONT_SANS}" font-size="{tag_size}" '
            f'fill="{theme["text_sub"]}" font-style="italic">{ln_tspans}</text>'
        )

    # Phrase loop starts cleanly after intro typing finishes
    phrase_start = max(4.8, round(t + 0.2, 2))
    phrase_elems: list[str] = []
    for idx, ph_txt in enumerate(phrases):
        clamped_ph = clamp_line(f"> {ph_txt}", max_text_w - 36, 14.0, mono=True)
        cls = f"ph ph{idx + 1}"
        cx_end = left_x + 16 + round(_estimate_text_width(clamped_ph, 14.0, mono=True), 1)
        phrase_elems.append(
            f'<g class="{cls}">'
            f'<text x="{left_x + 16}" y="392" font-family="{FONT_MONO}" font-size="14" fill="{theme["text_accent"]}">{escape(clamped_ph)}</text>'
            f'<rect class="cursor" x="{cx_end + 5}" y="379" width="8" height="16" rx="2" fill="{theme["text_accent"]}"/>'
            f'</g>'
        )

    # Light sweep gradient across portrait
    extra_defs = f"""
    <linearGradient id="sweepGrad" x1="0%" y1="0%" x2="100%" y2="30%">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
      <stop offset="45%" stop-color="#ffffff" stop-opacity="0.16"/>
      <stop offset="55%" stop-color="{theme['text_accent']}" stop-opacity="0.24"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="portraitBoxClip">
      <rect x="{hero_x0}" y="{hero_y0}" width="{pw}" height="{ph}" rx="12"/>
    </clipPath>
    """

    css = _base_atmosphere_css() + f"""
    @keyframes dotFly {{
      0% {{ transform: translate(var(--dx), var(--dy)) scale(0.35); opacity: 0; }}
      18% {{ opacity: 0.92; }}
      88% {{ opacity: 1; }}
      100% {{ transform: translate(0px, 0px) scale(1); opacity: 1; }}
    }}
    @keyframes swarmFade {{
      0%, 82% {{ opacity: 1; }}
      100% {{ opacity: 0; }}
    }}
    @keyframes portraitIn {{
      0% {{ opacity: 0; transform: scale(0.985); }}
      100% {{ opacity: 1; transform: scale(1); }}
    }}
    @keyframes lightSweep {{
      0% {{ transform: translateX(-240px) skewX(-18deg); opacity: 0; }}
      20% {{ opacity: 0.9; }}
      80% {{ opacity: 0.9; }}
      100% {{ transform: translateX(480px) skewX(-18deg); opacity: 0; }}
    }}
    @keyframes typeChar {{
      0% {{ fill-opacity: 0; }}
      100% {{ fill-opacity: 1; }}
    }}
    @keyframes fadePanel {{
      0% {{ opacity: 0; transform: translateY(8px); }}
      100% {{ opacity: 1; transform: translateY(0px); }}
    }}
    @keyframes phrase1 {{
      0%, 30% {{ opacity: 1; }}
      33.3%, 100% {{ opacity: 0; }}
    }}
    @keyframes phrase2 {{
      0%, 33.2% {{ opacity: 0; }}
      33.4%, 63.3% {{ opacity: 1; }}
      66.6%, 100% {{ opacity: 0; }}
    }}
    @keyframes phrase3 {{
      0%, 66.5% {{ opacity: 0; }}
      66.7%, 96.6% {{ opacity: 1; }}
      100% {{ opacity: 0; }}
    }}
    @keyframes blinkCursor {{
      0%, 49% {{ opacity: 1; }}
      50%, 100% {{ opacity: 0.12; }}
    }}
    .pd {{
      animation: dotFly 2.2s cubic-bezier(0.22, 1, 0.36, 1) var(--dl) both;
    }}
    .dot-swarm {{
      animation: swarmFade 3.8s ease-out 0s forwards;
    }}
    .portrait-final {{
      transform-origin: {hero_x0 + pw/2}px {hero_y0 + ph/2}px;
      animation: portraitIn 1.0s ease-out 2.95s both;
    }}
    .sweep-bar {{
      animation: lightSweep 1.6s ease-in-out 3.6s both;
    }}
    .tc {{
      fill-opacity: 0;
      animation: typeChar 0.05s linear forwards;
    }}
    .prompt-box {{
      animation: fadePanel 0.6s ease-out {phrase_start - 0.3:.2f}s both;
    }}
    .ph {{ opacity: 0; }}
    .ph1 {{ animation: phrase1 12s linear {phrase_start:.2f}s infinite; }}
    .ph2 {{ animation: phrase2 12s linear {phrase_start:.2f}s infinite; }}
    .ph3 {{ animation: phrase3 12s linear {phrase_start:.2f}s infinite; }}
    .cursor {{ animation: blinkCursor 0.9s steps(2, start) infinite; }}
    """

    name_y = 148
    role_y = 192
    extra_y = 224

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(name_text)} animated GitHub hero">
  <title>{escape(name_text)} — GitHub Profile Hero</title>
  <defs>
    {defs}
    {extra_defs}
  </defs>
  <style>{css}</style>
  <g clip-path="url(#heroClip)">
    {bg_group}

    <!-- Subtle decorative dot cluster behind left column -->
    <line x1="{left_x}" y1="74" x2="{left_x + 42}" y2="74" stroke="{theme['accent_hex']}" stroke-opacity="0.45" stroke-width="2" stroke-linecap="round"/>

    <!-- Left column typewriter intro -->
    <text x="{left_x}" y="102" font-family="{FONT_MONO}" font-size="13.5" font-weight="600" letter-spacing="3.5" fill="{theme['text_accent']}" filter="url(#softGlow_101)">{hi_tspans}</text>
    <text x="{left_x}" y="{name_y}" font-family="{FONT_SANS}" font-size="{name_size}" font-weight="700" fill="{theme['text_main']}" filter="url(#softGlow_101)">{name_tspans}</text>
    <text x="{left_x}" y="{role_y}" font-family="{FONT_SANS}" font-size="{role_size}" font-weight="500" fill="{theme['text_accent']}">{role_tspans}</text>
    <text x="{left_x}" y="{extra_y}" font-family="{FONT_SANS}" font-size="{extra_size}" fill="{theme['text_sub']}">{extra_tspans}</text>
    {''.join(tag_svg_lines)}

    <!-- Looping terminal phrase bar -->
    <g class="prompt-box">
      <rect x="{left_x}" y="364" width="474" height="44" rx="10" fill="{theme['card_bg']}" fill-opacity="0.82" stroke="{theme['card_border']}" stroke-opacity="0.22" stroke-width="1"/>
      {''.join(phrase_elems)}
    </g>

    <!-- Status micro-pill bottom left -->
    <g opacity="0.82">
      <circle cx="{left_x + 7}" cy="436" r="4" fill="#34d399"/>
      <text x="{left_x + 18}" y="440" font-family="{FONT_MONO}" font-size="11.5" fill="{theme['text_muted']}">@{escape(cfg['username'])} • live profile</text>
    </g>

    <!-- Right side: 6,000+ flying hex dots -> high-res dot portrait + light sweep -->
    <g class="dot-swarm">
      {''.join(dot_elems)}
    </g>
    <g clip-path="url(#portraitBoxClip)">
      <image class="portrait-final" x="{hero_x0}" y="{hero_y0}" width="{pw}" height="{ph}" href="{portrait_uri}" preserveAspectRatio="xMidYMax meet"/>
      <rect class="sweep-bar" x="{hero_x0 - 60}" y="{hero_y0}" width="120" height="{ph}" fill="url(#sweepGrad)"/>
    </g>
  </g>
</svg>
"""


def _generate_barcode_rects(seed_str: str, x0: float, y0: float, total_w: float, h: float) -> str:
    rng = random.Random(seed_str)
    rects: list[str] = []
    cx = x0
    while cx < x0 + total_w - 3:
        bw = rng.choice([1.5, 2.2, 3.2, 1.8])
        gap = rng.choice([1.5, 2.2, 3.0])
        if cx + bw > x0 + total_w:
            break
        bh = h if rng.random() > 0.15 else h * 0.85
        rects.append(f'<rect x="{cx:.1f}" y="{y0:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="0.6"/>')
        cx += bw + gap
    return "".join(rects)


def render_about_svg(
    cfg: dict[str, Any],
    gh: dict[str, Any],
    portrait: dict[str, Any],
    theme: dict[str, Any],
) -> str:
    w, h = 1000, 540
    defs, bg_group = _atmosphere_defs_and_bg(w, h, theme, seed=202, clip_id="aboutClip")

    id_name = cfg.get("id_name") or cfg["name"]
    id_role = cfg.get("id_role") or cfg["role"]
    id_extra = cfg.get("id_extra") or cfg["extra"]

    id_name_size = fit_font_size(id_name, 212, 20.0, 12.0)
    id_name_fit = clamp_line(id_name, 212, id_name_size)
    id_role_fit = clamp_line(id_role, 212, 13.0)
    id_extra_fit = clamp_line(id_extra, 212, 12.0)

    barcode = _generate_barcode_rects(cfg["username"], x0=84, y0=438, total_w=208, h=22)

    # Repo cards (max 4, most-starred first)
    repos = gh.get("top_repos", [])[:4]
    card_x = 362
    card_w = 594
    count = max(1, len(repos))
    if count <= 3:
        card_h = 114
        gap = 18
        start_y = 84 + (3 - count) * 30
    else:
        card_h = 94
        gap = 13
        start_y = 76

    repo_cards: list[str] = []
    for idx, repo in enumerate(repos):
        cy = start_y + idx * (card_h + gap)
        rname = clamp_line(repo["name"], 350, 16.5)
        desc = clamp_line(repo["description"], card_w - 48, 13.0)
        lang = repo.get("language") or "None"
        lang_col = theme["chart_colors"][idx % len(theme["chart_colors"])]
        if lang == "None":
            lang_label = "Initialized"
            lang_col = theme["text_muted"]
        else:
            lang_label = lang
        stars = repo.get("stars", 0)
        forks = repo.get("forks", 0)
        upd = repo.get("updated_at", "")
        delay = 0.25 + idx * 0.16

        # Vertical spacing inside card adapts cleanly for 3 vs 4 cards
        title_y = cy + 28
        desc_y = cy + (54 if card_h >= 110 else 49)
        meta_y = cy + card_h - 18

        repo_cards.append(f"""
        <g class="rcard" style="animation-delay:{delay:.2f}s">
          <rect x="{card_x}" y="{cy}" width="{card_w}" height="{card_h}" rx="14" fill="{theme['card_bg']}" fill-opacity="0.82" stroke="{theme['card_border']}" stroke-opacity="0.20" stroke-width="1"/>
          <rect x="{card_x}" y="{cy + 14}" width="3" height="{card_h - 28}" rx="1.5" fill="{lang_col}" fill-opacity="0.85"/>
          <!-- Repo icon -->
          <path d="M4 2.5A1.5 1.5 0 0 1 5.5 1h8A1.5 1.5 0 0 1 15 2.5v11a.5.5 0 0 1-.8.4L12 12.25 9.8 13.9a.5.5 0 0 1-.6 0L7 12.25 4.8 13.9A.5.5 0 0 1 4 13.5v-11z" transform="translate({card_x + 20}, {title_y - 13}) scale(1.05)" fill="none" stroke="{theme['text_accent']}" stroke-width="1.4"/>
          <text x="{card_x + 44}" y="{title_y}" font-family="{FONT_SANS}" font-size="16.5" font-weight="600" fill="{theme['text_main']}">{escape(rname)}</text>
          <rect x="{card_x + card_w - 78}" y="{title_y - 14}" width="58" height="18" rx="9" fill="{theme['accent_hex']}" fill-opacity="0.12" stroke="{theme['accent_hex']}" stroke-opacity="0.30" stroke-width="0.8"/>
          <text x="{card_x + card_w - 49}" y="{title_y - 1.5}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" fill="{theme['text_accent']}">PUBLIC</text>
          <text x="{card_x + 22}" y="{desc_y}" font-family="{FONT_SANS}" font-size="13" fill="{theme['text_sub']}">{escape(desc)}</text>

          <!-- Metadata row -->
          <circle cx="{card_x + 27}" cy="{meta_y - 4}" r="4.5" fill="{lang_col}"/>
          <text x="{card_x + 38}" y="{meta_y}" font-family="{FONT_MONO}" font-size="11.5" fill="{theme['text_sub']}">{escape(lang_label)}</text>

          <!-- Star icon + count -->
          <path d="M6 0.8l1.6 3.3 3.6.5-2.6 2.5.6 3.6L6 9l-3.2 1.7.6-3.6L.8 4.6l3.6-.5z" transform="translate({card_x + 150}, {meta_y - 10})" fill="{theme['chart_colors'][1]}" fill-opacity="0.9"/>
          <text x="{card_x + 167}" y="{meta_y}" font-family="{FONT_MONO}" font-size="11.5" fill="{theme['text_sub']}">{stars}</text>

          <!-- Fork icon + count -->
          <circle cx="{card_x + 214}" cy="{meta_y - 8}" r="2" fill="none" stroke="{theme['text_sub']}" stroke-width="1.2"/>
          <circle cx="{card_x + 222}" cy="{meta_y - 8}" r="2" fill="none" stroke="{theme['text_sub']}" stroke-width="1.2"/>
          <circle cx="{card_x + 218}" cy="{meta_y - 1}" r="2" fill="none" stroke="{theme['text_sub']}" stroke-width="1.2"/>
          <path d="M214 -6 v2 h8 v-2 M218 -4 v1" transform="translate({card_x}, {meta_y})" fill="none" stroke="{theme['text_sub']}" stroke-width="1.2"/>
          <text x="{card_x + 229}" y="{meta_y}" font-family="{FONT_MONO}" font-size="11.5" fill="{theme['text_sub']}">{forks}</text>

          <text x="{card_x + card_w - 22}" y="{meta_y}" text-anchor="end" font-family="{FONT_MONO}" font-size="11" fill="{theme['text_muted']}">Updated {escape(upd)}</text>
        </g>
        """)

    css = _base_atmosphere_css() + """
    @keyframes swingBadge {
      0%, 100% { transform: rotate(-2.2deg); }
      50% { transform: rotate(2.2deg); }
    }
    @keyframes cardRise {
      0% { opacity: 0; transform: translateY(10px); }
      100% { opacity: 1; transform: translateY(0px); }
    }
    .lanyard-swing {
      transform-origin: 188px 8px;
      animation: swingBadge 5.5s ease-in-out infinite;
    }
    .rcard {
      animation: cardRise 0.6s ease-out both;
    }
    """

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Developer ID Card and Top GitHub Repositories">
  <title>{escape(id_name)} — ID Card &amp; Repositories</title>
  <defs>
    {defs}
    <clipPath id="idPhotoClip">
      <rect x="110" y="138" width="156" height="176" rx="14"/>
    </clipPath>
    <linearGradient id="lanyardGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{theme['aurora2']}" stop-opacity="0.9"/>
      <stop offset="100%" stop-color="{theme['accent_hex']}" stop-opacity="0.65"/>
    </linearGradient>
    <linearGradient id="idCardGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#111833" stop-opacity="0.92"/>
      <stop offset="100%" stop-color="#070b18" stop-opacity="0.95"/>
    </linearGradient>
  </defs>
  <style>{css}</style>
  <g clip-path="url(#aboutClip)">
    {bg_group}

    <!-- Left: Swinging ID Card on Lanyard -->
    <g class="lanyard-swing">
      <!-- Lanyard ribbons -->
      <path d="M168 -10 L182 64 L194 64 L208 -10" fill="none" stroke="url(#lanyardGrad)" stroke-width="11" stroke-linejoin="round"/>
      <!-- Metal clasp -->
      <rect x="176" y="54" width="24" height="22" rx="5" fill="#1e293b" stroke="{theme['accent_hex']}" stroke-opacity="0.45" stroke-width="1.2"/>
      <circle cx="188" cy="64" r="3.5" fill="{theme['text_accent']}"/>

      <!-- ID Card body -->
      <rect x="58" y="74" width="260" height="422" rx="18" fill="url(#idCardGrad)" stroke="{theme['card_border']}" stroke-opacity="0.28" stroke-width="1.2"/>
      <!-- Slot cutout -->
      <rect x="168" y="86" width="40" height="7" rx="3.5" fill="{theme['bg0']}" stroke="{theme['card_border']}" stroke-opacity="0.35" stroke-width="0.9"/>

      <!-- Card Header -->
      <text x="80" y="120" font-family="{FONT_MONO}" font-size="10.5" letter-spacing="1.6" fill="{theme['text_accent']}">ID // {escape(cfg.get('handle', 'DEV'))}</text>
      <circle cx="288" cy="116" r="4" fill="#34d399"/>
      <text x="278" y="120" text-anchor="end" font-family="{FONT_MONO}" font-size="9.5" fill="#6ee7b7">ACTIVE</text>

      <!-- Headshot WebP -->
      <g clip-path="url(#idPhotoClip)">
        <image x="110" y="138" width="156" height="176" href="{portrait['id_headshot_uri']}" preserveAspectRatio="xMidYMid slice"/>
      </g>
      <rect x="110" y="138" width="156" height="176" rx="14" fill="none" stroke="{theme['card_border']}" stroke-opacity="0.38" stroke-width="1.2"/>

      <!-- Identity info -->
      <text x="188" y="344" text-anchor="middle" font-family="{FONT_SANS}" font-size="{id_name_size}" font-weight="700" fill="{theme['text_main']}" filter="url(#softGlow_202)">{escape(id_name_fit)}</text>
      <text x="188" y="366" text-anchor="middle" font-family="{FONT_MONO}" font-size="11.5" fill="{theme['text_accent']}">@{escape(cfg['username'])}</text>
      <text x="188" y="390" text-anchor="middle" font-family="{FONT_SANS}" font-size="13" font-weight="500" fill="{theme['text_sub']}">{escape(id_role_fit)}</text>
      <text x="188" y="410" text-anchor="middle" font-family="{FONT_SANS}" font-size="12" fill="{theme['text_muted']}">{escape(id_extra_fit)}</text>

      <!-- Divider & Barcode -->
      <line x1="80" y1="426" x2="296" y2="426" stroke="{theme['card_border']}" stroke-opacity="0.18" stroke-width="1"/>
      <g fill="{theme['text_sub']}" fill-opacity="0.72">
        {barcode}
      </g>
      <text x="188" y="478" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="2" fill="{theme['text_muted']}">VERIFIED // GITHUB</text>
    </g>

    <!-- Right: Top Public Non-Fork Repositories -->
    <text x="{card_x}" y="52" font-family="{FONT_MONO}" font-size="12.5" letter-spacing="2.2" fill="{theme['text_accent']}">PUBLIC REPOSITORIES</text>
    <text x="{card_x + card_w}" y="52" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" fill="{theme['text_muted']}">Sorted by stars • {len(repos)} shown</text>
    {''.join(repo_cards)}
  </g>
</svg>
"""


def _build_line_chart_svg(
    x0: float,
    y0: float,
    cw: float,
    ch: float,
    title: str,
    series: list[dict[str, Any]],
    color: str,
    theme: dict[str, Any],
    grad_id: str,
    cls_name: str,
    delay_s: float,
) -> str:
    pad_l, pad_r, pad_t, pad_b = 42, 20, 48, 34
    plot_x = x0 + pad_l
    plot_y = y0 + pad_t
    plot_w = cw - pad_l - pad_r
    plot_h = ch - pad_t - pad_b

    vals = [p["count"] for p in series]
    max_v = max(vals) if vals else 0
    y_top = max(4, int(math.ceil(max_v * 1.25)))

    n = max(2, len(series))
    pts: list[tuple[float, float, int, str]] = []
    for i, item in enumerate(series):
        px = plot_x + (i / (n - 1)) * plot_w
        ratio = item["count"] / y_top if y_top > 0 else 0.0
        # Keep 0-line just slightly visible above bottom axis
        py = plot_y + plot_h - ratio * plot_h
        pts.append((px, py, item["count"], item["date"]))

    path_d = " ".join(
        f"{'M' if i == 0 else 'L'} {px:.1f} {py:.1f}"
        for i, (px, py, _, _) in enumerate(pts)
    )
    area_d = (
        f"M {pts[0][0]:.1f} {plot_y + plot_h:.1f} "
        + " ".join(f"L {px:.1f} {py:.1f}" for px, py, _, _ in pts)
        + f" L {pts[-1][0]:.1f} {plot_y + plot_h:.1f} Z"
    )

    # Approximate total polyline length for stroke-dashoffset draw-in animation
    path_len = 0.0
    for i in range(1, len(pts)):
        path_len += math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
    path_len = max(10.0, round(path_len + 10.0, 1))

    # Grid lines (3 horizontal)
    grid_lines: list[str] = []
    for tick_idx in range(3):
        frac = tick_idx / 2.0
        gy = plot_y + plot_h * (1.0 - frac)
        val_lbl = int(round(y_top * frac))
        grid_lines.append(
            f'<line x1="{plot_x:.1f}" y1="{gy:.1f}" x2="{plot_x + plot_w:.1f}" y2="{gy:.1f}" '
            f'stroke="{theme["card_border"]}" stroke-opacity="0.12" stroke-dasharray="3 4"/>'
            f'<text x="{plot_x - 8:.1f}" y="{gy + 3.5:.1f}" text-anchor="end" font-family="{FONT_MONO}" '
            f'font-size="10" fill="{theme["text_muted"]}">{val_lbl}</text>'
        )

    # X axis date labels (first, middle, last)
    x_labels = ""
    if series:
        idxs = [0, len(series) // 2, len(series) - 1]
        lbls: list[str] = []
        for idx in idxs:
            anchor = "start" if idx == 0 else ("end" if idx == len(series) - 1 else "middle")
            lbls.append(
                f'<text x="{pts[idx][0]:.1f}" y="{plot_y + plot_h + 18:.1f}" text-anchor="{anchor}" '
                f'font-family="{FONT_MONO}" font-size="10" fill="{theme["text_muted"]}">{escape(series[idx]["date"][5:])}</text>'
            )
        x_labels = "".join(lbls)

    dots_svg = "".join(
        f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3.2" fill="{color}" stroke="{theme["card_bg"]}" stroke-width="1.2"/>'
        for px, py, c, _ in pts
        if c > 0
    )

    latest_total = sum(vals) if "Contributions" in title else (vals[-1] if vals else 0)
    badge_txt = f"{latest_total} total" if "Contributions" in title else f"{latest_total} forks"

    return f"""
    <g>
      <rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" rx="14" fill="{theme['card_bg']}" fill-opacity="0.82" stroke="{theme['card_border']}" stroke-opacity="0.18" stroke-width="1"/>
      <text x="{x0 + 20}" y="{y0 + 28}" font-family="{FONT_SANS}" font-size="14.5" font-weight="600" fill="{theme['text_main']}">{escape(title)}</text>
      <text x="{x0 + cw - 20}" y="{y0 + 28}" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" fill="{color}">{escape(badge_txt)}</text>
      {''.join(grid_lines)}
      {x_labels}
      <path class="area-fade" d="{area_d}" fill="url(#{grad_id})" style="animation-delay:{delay_s + 0.4:.2f}s"/>
      <path class="{cls_name}" d="{path_d}" fill="none" stroke="{color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"
            style="--plen:{path_len};stroke-dasharray:{path_len};stroke-dashoffset:{path_len};animation-delay:{delay_s:.2f}s"/>
      <g class="area-fade" style="animation-delay:{delay_s + 0.8:.2f}s">{dots_svg}</g>
    </g>
    """


def _build_donut_svg(
    x0: float,
    y0: float,
    cw: float,
    ch: float,
    title: str,
    items: list[tuple[str, int, str]],
    empty_label: str,
    theme: dict[str, Any],
    center_sub: str,
    delay_s: float,
) -> str:
    colors = theme["chart_colors"]
    cx = x0 + 104
    cy = y0 + 126
    r = 52.0
    circumference = 2.0 * math.pi * r
    total = sum(v for _, v, _ in items)

    segments: list[str] = []
    legend_rows: list[str] = []

    if total <= 0:
        segments.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{theme["card_border"]}" stroke-opacity="0.18" stroke-width="17"/>'
        )
        legend_rows.append(
            f'<text x="{x0 + 206}" y="{cy + 4}" font-family="{FONT_SANS}" font-size="13" fill="{theme["text_muted"]}">{escape(empty_label)}</text>'
        )
        center_val = "0"
    else:
        # Collapse beyond top 2 into "Other" so we strictly use 3 colour-blind-safe colours
        grouped: list[tuple[str, int, str]] = []
        if len(items) <= 3:
            grouped = items
        else:
            grouped = items[:2]
            other_val = sum(v for _, v, _ in items[2:])
            if "Languages" in title:
                other_disp = f"{other_val / 1024:.1f} KB" if other_val >= 1024 else f"{other_val} B"
            else:
                other_disp = f"{other_val} ★"
            grouped.append(("Other", other_val, other_disp))

        offset = 0.0
        for idx, (label, val, display_val) in enumerate(grouped):
            frac = val / total
            seg_len = frac * circumference
            col = colors[idx % len(colors)]
            gap_trim = 3.0 if len(grouped) > 1 else 0.0
            draw_len = max(2.0, seg_len - gap_trim)
            segments.append(
                f'<circle class="donut-seg" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{col}" stroke-width="17" '
                f'stroke-linecap="round" transform="rotate(-90 {cx} {cy})" '
                f'style="--dlen:{draw_len:.2f};--circ:{circumference:.2f};stroke-dasharray:{draw_len:.2f} {circumference:.2f};'
                f'stroke-dashoffset:{-offset:.2f};animation-delay:{delay_s + idx * 0.2:.2f}s"/>'
            )
            offset += seg_len

            ly = y0 + 88 + idx * 36
            pct = round(frac * 100, 1)
            lbl_fit = clamp_line(label, 128, 12.5)
            legend_rows.append(
                f'<rect x="{x0 + 198}" y="{ly - 10}" width="10" height="10" rx="3" fill="{col}"/>'
                f'<text x="{x0 + 216}" y="{ly - 1}" font-family="{FONT_SANS}" font-size="13" font-weight="500" fill="{theme["text_main"]}">{escape(lbl_fit)}</text>'
                f'<text x="{x0 + cw - 20}" y="{ly - 1}" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" fill="{theme["text_sub"]}">{pct}% ({escape(display_val)})</text>'
            )
        center_val = f"{len(items)}" if "Languages" in title else f"{total}"

    return f"""
    <g>
      <rect x="{x0}" y="{y0}" width="{cw}" height="{ch}" rx="14" fill="{theme['card_bg']}" fill-opacity="0.82" stroke="{theme['card_border']}" stroke-opacity="0.18" stroke-width="1"/>
      <text x="{x0 + 20}" y="{y0 + 28}" font-family="{FONT_SANS}" font-size="14.5" font-weight="600" fill="{theme['text_main']}">{escape(title)}</text>
      <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{theme['card_border']}" stroke-opacity="0.10" stroke-width="17"/>
      {''.join(segments)}
      <text x="{cx}" y="{cy + 3}" text-anchor="middle" font-family="{FONT_SANS}" font-size="20" font-weight="700" fill="{theme['text_main']}">{escape(center_val)}</text>
      <text x="{cx}" y="{cy + 19}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" fill="{theme['text_muted']}">{escape(center_sub)}</text>
      {''.join(legend_rows)}
    </g>
    """


def render_stats_svg(cfg: dict[str, Any], gh: dict[str, Any], theme: dict[str, Any]) -> str:
    w, h = 1000, 680
    defs, bg_group = _atmosphere_defs_and_bg(w, h, theme, seed=303, clip_id="statsClip")

    st = gh["stats"]
    tiles_data = [
        ("TOTAL STARS", st["stars"], theme["chart_colors"][1]),
        ("TOTAL FORKS", st["forks"], theme["chart_colors"][0]),
        ("FOLLOWERS", st["followers"], theme["chart_colors"][2]),
        ("CONTRIBS (1Y)", st["contributions_last_year"], theme["accent_hex"]),
        ("PUBLIC REPOS", st["public_repos"], theme["chart_colors"][0]),
    ]

    tiles_svg: list[str] = []
    tile_w = 172
    gap = 13
    start_x = 44
    for idx, (label, val, col) in enumerate(tiles_data):
        tx = start_x + idx * (tile_w + gap)
        delay = 0.15 + idx * 0.10
        tiles_svg.append(f"""
        <g class="tile" style="animation-delay:{delay:.2f}s">
          <rect x="{tx}" y="36" width="{tile_w}" height="96" rx="14" fill="{theme['card_bg']}" fill-opacity="0.82" stroke="{theme['card_border']}" stroke-opacity="0.20" stroke-width="1"/>
          <rect x="{tx + 18}" y="36" width="{tile_w - 36}" height="2.5" rx="1.2" fill="{col}" fill-opacity="0.85"/>
          <text x="{tx + 20}" y="78" font-family="{FONT_SANS}" font-size="28" font-weight="700" fill="{theme['text_main']}" filter="url(#softGlow_303)">{val}</text>
          <text x="{tx + 20}" y="108" font-family="{FONT_MONO}" font-size="10.5" letter-spacing="1.2" fill="{theme['text_sub']}">{escape(label)}</text>
        </g>
        """)

    chart_colors = theme["chart_colors"]
    extra_defs = f"""
    <linearGradient id="areaGrad1" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{chart_colors[0]}" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="{chart_colors[0]}" stop-opacity="0.0"/>
    </linearGradient>
    <linearGradient id="areaGrad2" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{chart_colors[1]}" stop-opacity="0.32"/>
      <stop offset="100%" stop-color="{chart_colors[1]}" stop-opacity="0.0"/>
    </linearGradient>
    """

    line1 = _build_line_chart_svg(
        x0=44,
        y0=154,
        cw=448,
        ch=244,
        title="Daily Contributions (30d)",
        series=gh.get("daily_contributions_30d", []),
        color=chart_colors[0],
        theme=theme,
        grad_id="areaGrad1",
        cls_name="line-draw",
        delay_s=0.45,
    )
    line2 = _build_line_chart_svg(
        x0=508,
        y0=154,
        cw=448,
        ch=244,
        title="Cumulative Forks (30d)",
        series=gh.get("cumulative_forks_30d", []),
        color=chart_colors[1],
        theme=theme,
        grad_id="areaGrad2",
        cls_name="line-draw",
        delay_s=0.75,
    )

    # Languages donut
    lang_items: list[tuple[str, int, str]] = []
    for lname, bcount in gh.get("languages_bytes", {}).items():
        kb = f"{bcount / 1024:.1f} KB" if bcount >= 1024 else f"{bcount} B"
        lang_items.append((lname, int(bcount), kb))
    donut1 = _build_donut_svg(
        x0=44,
        y0=420,
        cw=448,
        ch=222,
        title="Languages by Bytes",
        items=lang_items,
        empty_label="No language bytes detected yet",
        theme=theme,
        center_sub="LANGS",
        delay_s=0.95,
    )

    # Stars by repo donut
    star_items = [
        (r["name"], int(r["stars"]), f"{r['stars']} ★")
        for r in gh.get("stars_by_repo", [])
    ]
    donut2 = _build_donut_svg(
        x0=508,
        y0=420,
        cw=448,
        ch=222,
        title="Stars by Repo",
        items=star_items,
        empty_label="No repository stars yet",
        theme=theme,
        center_sub="STARS",
        delay_s=1.15,
    )

    css = _base_atmosphere_css() + """
    @keyframes tilePop {
      0% { opacity: 0; transform: translateY(8px); }
      100% { opacity: 1; transform: translateY(0px); }
    }
    @keyframes drawLine {
      to { stroke-dashoffset: 0; }
    }
    @keyframes fadeArea {
      0% { opacity: 0; }
      100% { opacity: 1; }
    }
    @keyframes donutGrow {
      0% { stroke-dasharray: 0 var(--circ); opacity: 0.2; }
      100% { stroke-dasharray: var(--dlen) var(--circ); opacity: 1; }
    }
    .tile { animation: tilePop 0.55s ease-out both; }
    .line-draw { animation: drawLine 1.8s cubic-bezier(0.22, 1, 0.36, 1) both; }
    .area-fade { animation: fadeArea 0.9s ease-out both; }
    .donut-seg { animation: donutGrow 1.1s cubic-bezier(0.22, 1, 0.36, 1) both; }
    """

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="GitHub Activity Stats and Charts">
  <title>{escape(cfg['username'])} — GitHub Analytics</title>
  <defs>
    {defs}
    {extra_defs}
  </defs>
  <style>{css}</style>
  <g clip-path="url(#statsClip)">
    {bg_group}
    {''.join(tiles_svg)}
    {line1}
    {line2}
    {donut1}
    {donut2}
  </g>
</svg>
"""


def render_header_svg(title_text: str, subtitle_text: str, theme: dict[str, Any], seed: int) -> str:
    w, h = 1000, 64
    css = """
    @keyframes pulseDot {
      0%, 100% { opacity: 0.45; transform: scale(0.95); }
      50% { opacity: 1; transform: scale(1.15); }
    }
    .hdot { transform-origin: 24px 32px; animation: pulseDot 3s ease-in-out infinite; }
    """
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{escape(title_text)}">
  <title>{escape(title_text)}</title>
  <defs>
    <linearGradient id="hRule_{seed}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme['accent_hex']}" stop-opacity="0.65"/>
      <stop offset="100%" stop-color="{theme['accent_hex']}" stop-opacity="0.0"/>
    </linearGradient>
    <linearGradient id="hBg_{seed}" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme['bg1']}" stop-opacity="0.92"/>
      <stop offset="100%" stop-color="{theme['bg0']}" stop-opacity="0.92"/>
    </linearGradient>
  </defs>
  <style>{css}</style>
  <rect x="0" y="0" width="{w}" height="{h}" rx="12" fill="url(#hBg_{seed})" stroke="{theme['card_border']}" stroke-opacity="0.14" stroke-width="1"/>
  <circle class="hdot" cx="24" cy="32" r="4.5" fill="{theme['text_accent']}"/>
  <text x="42" y="37" font-family="{FONT_MONO}" font-size="14.5" font-weight="600" letter-spacing="2.2" fill="{theme['text_main']}">{escape(title_text)}</text>
  <text x="{w - 22}" y="36" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" fill="{theme['text_muted']}">{escape(subtitle_text)}</text>
  <rect x="42" y="48" width="420" height="1.5" rx="0.75" fill="url(#hRule_{seed})"/>
</svg>
"""


def render_divider_svg(theme: dict[str, Any]) -> str:
    w, h = 1000, 28
    css = """
    @keyframes glideDot {
      0% { transform: translateX(0px); opacity: 0; }
      15% { opacity: 0.9; }
      85% { opacity: 0.9; }
      100% { transform: translateX(880px); opacity: 0; }
    }
    .gdot { animation: glideDot 5.5s ease-in-out infinite; }
    """
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Section divider">
  <title>Divider</title>
  <defs>
    <linearGradient id="divGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{theme['accent_hex']}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{theme['accent_hex']}" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="{theme['accent_hex']}" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <style>{css}</style>
  <rect x="40" y="13" width="920" height="2" rx="1" fill="url(#divGrad)"/>
  <circle class="gdot" cx="60" cy="14" r="3" fill="{theme['text_accent']}"/>
</svg>
"""


def render_footer_svg(cfg: dict[str, Any], gh: dict[str, Any], theme: dict[str, Any]) -> str:
    w, h = 1000, 110
    defs, bg_group = _atmosphere_defs_and_bg(w, h, theme, seed=505, clip_id="footerClip", radius=14)
    css = _base_atmosphere_css()
    tagline = clamp_line(cfg["tagline"], 880, 14.0)
    updated = gh.get("fetched_at", "")[:10]
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Profile Footer">
  <title>{escape(cfg['name'])} — Footer</title>
  <defs>{defs}</defs>
  <style>{css}</style>
  <g clip-path="url(#footerClip)">
    {bg_group}
    <text x="500" y="46" text-anchor="middle" font-family="{FONT_SANS}" font-size="14.5" font-style="italic" fill="{theme['text_accent']}" filter="url(#softGlow_505)">&#8220;{escape(tagline)}&#8221;</text>
    <text x="500" y="76" text-anchor="middle" font-family="{FONT_MONO}" font-size="11.5" fill="{theme['text_muted']}">{escape(cfg['name'])}  •  @{escape(cfg['username'])}  •  Auto-synced {escape(updated)}</text>
  </g>
</svg>
"""
