"""Build script for the animated GitHub Profile Makeover."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any
from urllib.parse import quote

from github_data import fetch_github_data
from portrait import build_portrait_assets
from svg_sections import (
    get_theme,
    render_about_svg,
    render_divider_svg,
    render_footer_svg,
    render_header_svg,
    render_hero_svg,
    render_stats_svg,
)


def _shield_badge_md(link: dict[str, str], theme_bg: str) -> str:
    label = quote(link["label"], safe="")
    color = link.get("color", "181717").lstrip("#")
    logo = quote(link.get("logo", ""), safe="")
    src = f"https://img.shields.io/badge/{label}-{color}?style=for-the-badge&logo={logo}&logoColor=white"
    return f'<a href="{link["url"]}" target="_blank" rel="noopener noreferrer"><img src="{src}" alt="{link["label"]}" height="32"/></a>'


def render_readme(cfg: dict[str, Any], theme: dict[str, Any]) -> str:
    name = cfg["name"]
    badges_html = "\n  ".join(_shield_badge_md(lnk, theme["bg1"]) for lnk in cfg.get("links", []))
    return f"""<div align="center">

<img src="assets/hero.svg" width="100%" alt="{name} animated dot-portrait hero"/>

<br/>

<img src="assets/divider.svg" width="100%" alt="Section divider"/>

<img src="assets/header-about.svg" width="100%" alt="Identity and Repositories header"/>

<img src="assets/about.svg" width="100%" alt="{name} swinging ID card and top GitHub repositories"/>

<br/>

<img src="assets/divider.svg" width="100%" alt="Section divider"/>

<img src="assets/header-stats.svg" width="100%" alt="GitHub Analytics header"/>

<img src="assets/stats.svg" width="100%" alt="GitHub stats, 30-day activity charts, and language breakdowns"/>

<br/>

<img src="assets/divider.svg" width="100%" alt="Section divider"/>

<img src="assets/header-connect.svg" width="100%" alt="Connect and Links header"/>

<p align="center">
  {badges_html}
</p>

<br/>

<img src="assets/footer.svg" width="100%" alt="{name} profile footer"/>

</div>
"""


def _extract_existing_id_headshot(about_svg: Path) -> str | None:
    if not about_svg.exists():
        return None
    import re
    m = re.search(r'href="(data:image/webp;base64,[^"]+)"', about_svg.read_text(encoding="utf-8"))
    return m.group(1) if m else None


def build_all(
    root: Path,
    cfg: dict[str, Any],
    out_root: Path | None = None,
    skip_fetch: bool = False,
) -> dict[str, Any]:
    out_root = out_root or root
    assets_dir = out_root / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    cache_path = root / "data" / "github_data.json"

    theme = get_theme(cfg.get("theme", "dark"))

    if skip_fetch and cache_path.exists():
        gh = json.loads(cache_path.read_text(encoding="utf-8"))
    else:
        gh = fetch_github_data(
            username=cfg["username"],
            repo_descriptions=cfg.get("repo_descriptions", {}),
            cache_path=cache_path,
        )

    photo_path = root / cfg.get("photo", "me.jpg")
    raw_ss = root / cfg["raw_screenshot"] if cfg.get("raw_screenshot") else None
    has_photo = photo_path.exists() or (raw_ss is not None and raw_ss.exists())

    files: dict[str, str] = {}
    dot_count = 0
    if has_photo:
        portrait = build_portrait_assets(
            photo_path=photo_path,
            theme=theme,
            raw_screenshot_path=raw_ss,
            target_w=400,
            target_h=444,
            hero_x0=570.0,
            hero_y0=36.0,
        )
        dot_count = portrait["dot_count"]
        files["hero.svg"] = render_hero_svg(cfg, portrait, theme, hero_x0=570.0, hero_y0=36.0)
        id_headshot_uri = portrait["id_headshot_uri"]
    else:
        id_headshot_uri = _extract_existing_id_headshot(assets_dir / "about.svg") or ""
        portrait = {"id_headshot_uri": id_headshot_uri}

    files.update(
        {
            "about.svg": render_about_svg(cfg, gh, portrait, theme),
            "stats.svg": render_stats_svg(cfg, gh, theme),
            "header-about.svg": render_header_svg(
                "01 // IDENTITY & REPOSITORIES",
                f"@{cfg['username']} • Public Projects",
                theme,
                seed=401,
            ),
            "header-stats.svg": render_header_svg(
                "02 // GITHUB ANALYTICS",
                "Live API • 30-Day Activity & Breakdowns",
                theme,
                seed=402,
            ),
            "header-connect.svg": render_header_svg(
                "03 // CONNECT & LINKS",
                "Reach out or explore my portfolio",
                theme,
                seed=403,
            ),
            "divider.svg": render_divider_svg(theme),
            "footer.svg": render_footer_svg(cfg, gh, theme),
        }
    )

    for fname, content in files.items():
        (assets_dir / fname).write_text(content, encoding="utf-8")

    readme_content = render_readme(cfg, theme)
    (out_root / "README.md").write_text(readme_content, encoding="utf-8")

    return {
        "dot_count": dot_count,
        "assets_dir": str(assets_dir),
        "stats": gh["stats"],
        "top_repos": [r["name"] for r in gh["top_repos"]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Build animated GitHub profile SVGs and README.")
    parser.add_argument("--config", default="config.json", help="Path to config JSON.")
    parser.add_argument("--theme", default=None, help="Override theme name (dark, lavender, teal).")
    parser.add_argument("--skip-fetch", action="store_true", help="Reuse cached data/github_data.json.")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    cfg = json.loads((root / args.config).read_text(encoding="utf-8"))
    if args.theme:
        cfg["theme"] = args.theme

    summary = build_all(root=root, cfg=cfg, skip_fetch=args.skip_fetch)
    print(f"Built profile SVGs in {summary['assets_dir']}")
    print(f"Hero intro dots: {summary['dot_count']}")
    print(f"Stats: {summary['stats']}")
    print(f"Top repos: {summary['top_repos']}")


if __name__ == "__main__":
    main()
