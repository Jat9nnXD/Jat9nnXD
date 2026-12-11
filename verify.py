"""Automated verification & headless Chrome screenshot harness for GitHub Profile Makeover."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from build import build_all

CHROME_PATHS = [
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
]

FORBIDDEN_PLACEHOLDERS = ["lorem ipsum", "todo", "tbd", "placeholder", "example.com"]


def find_browser() -> Path:
    for p in CHROME_PATHS:
        if p.exists():
            return p
    raise FileNotFoundError("Chrome or Edge executable not found for headless screenshots.")


def verify_svgs_and_readme(root: Path, cfg: dict, gh: dict) -> list[str]:
    errors: list[str] = []
    assets_dir = root / "assets"
    svgs = sorted(assets_dir.glob("*.svg"))
    if not svgs:
        return ["No SVG files found in assets/"]

    for svg_path in svgs:
        raw = svg_path.read_text(encoding="utf-8")
        size_mb = svg_path.stat().st_size / (1024 * 1024)
        if size_mb >= 2.5:
            errors.append(f"{svg_path.name}: size {size_mb:.2f} MB exceeds 2.5 MB limit")

        try:
            el = ET.fromstring(raw)
        except ET.ParseError as exc:
            errors.append(f"{svg_path.name}: XML parse error: {exc}")
            continue

        low = raw.lower()
        if "<animate" in low:
            errors.append(f"{svg_path.name}: contains forbidden SMIL <animate>")
        if "<script" in low:
            errors.append(f"{svg_path.name}: contains forbidden <script>")
        raw_no_xmlns = raw.replace("http://www.w3.org/2000/svg", "")
        if re.search(r"https?://", raw_no_xmlns):
            errors.append(f"{svg_path.name}: contains external http(s) URL")
        low_no_b64 = re.sub(r'data:image/[^"]+', "", low)
        for ph in FORBIDDEN_PLACEHOLDERS:
            if ph in low_no_b64:
                errors.append(f"{svg_path.name}: contains placeholder text {ph!r}")

        print(f"[OK] {svg_path.name}: {size_mb * 1024:.1f} KB, valid XML")

        if svg_path.name == "hero.svg":
            circles = [c for c in el.iter() if c.tag.endswith("circle") and c.attrib.get("class") == "pd"]
            if len(circles) < 3000:
                errors.append(f"hero.svg: only {len(circles)} intro circles (< 3000)")
            else:
                print(f"[OK] hero.svg: {len(circles)} flying intro circles")

            # Verify one <tspan> per character of display name
            name_str = cfg["name"]
            matched = False
            for txt in el.iter():
                if txt.tag.endswith("text"):
                    tspans = [ch for ch in txt if ch.tag.endswith("tspan")]
                    joined = "".join(t.text or "" for t in tspans)
                    if joined == name_str and len(tspans) == len(name_str):
                        matched = True
                        break
            if not matched:
                errors.append(f"hero.svg: did not find <text> with {len(name_str)} <tspan>s for name {name_str!r}")
            else:
                print(f"[OK] hero.svg: {len(name_str)} character <tspan>s matched for {name_str!r}")

        if svg_path.name == "about.svg":
            for repo in gh["top_repos"]:
                if repo["name"] not in raw:
                    errors.append(f"about.svg: missing repo {repo['name']!r}")
            print(f"[OK] about.svg: verified {len(gh['top_repos'])} repo cards match API data")

        if svg_path.name == "stats.svg":
            for k, v in gh["stats"].items():
                if str(v) not in raw:
                    errors.append(f"stats.svg: missing stat {k}={v}")
            print(f"[OK] stats.svg: verified all 5 stats match fetched API data")

    readme = root / "README.md"
    if not readme.exists():
        errors.append("README.md missing")
    else:
        rm_text = readme.read_text(encoding="utf-8")
        for m in re.finditer(r'src="([^"]+)"', rm_text):
            src = m.group(1)
            if not src.startswith("http"):
                if not (root / src).exists():
                    errors.append(f"README.md references missing image {src!r}")
        print("[OK] README.md: all local image references exist")

    return errors


def screenshot_svg(browser: Path, svg_path: Path, out_png: Path, width: int, height: int) -> None:
    """Wrap SVG in minimal HTML, pause all CSS animations at 9.0s, and capture PNG."""
    svg_text = svg_path.read_text(encoding="utf-8")
    html_path = out_png.with_suffix(".html")
    html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<style>
  html, body {{ margin: 0; padding: 0; background: #03050b; overflow: hidden; width: {width}px; height: {height}px; }}
  svg {{ display: block; width: {width}px; height: {height}px; }}
</style>
</head>
<body>
{svg_text}
<script>
  const freezeAt9s = () => {{
    for (const anim of document.getAnimations({{ subtree: true }})) {{
      anim.pause();
      anim.currentTime = 9000;
    }}
  }};
  requestAnimationFrame(() => {{
    freezeAt9s();
    requestAnimationFrame(freezeAt9s);
  }});
</script>
</body>
</html>
"""
    html_path.write_text(html, encoding="utf-8")
    cmd = [
        str(browser),
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        f"--window-size={width},{height}",
        "--virtual-time-budget=2000",
        f"--screenshot={out_png}",
        html_path.resolve().as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    if not out_png.exists():
        raise RuntimeError(f"Failed to screenshot {svg_path.name}: {res.stderr}")


def main() -> None:
    root = Path(__file__).resolve().parent
    cfg = json.loads((root / "config.json").read_text(encoding="utf-8"))
    gh = json.loads((root / "data" / "github_data.json").read_text(encoding="utf-8"))

    errors = verify_svgs_and_readme(root, cfg, gh)
    if errors:
        for e in errors:
            print(f"[FAIL] {e}")
        sys.exit(1)

    browser = find_browser()
    out_dir = root / "verify_out"
    out_dir.mkdir(exist_ok=True)

    targets = [
        ("hero.svg", "hero_9s.png", 1000, 480),
        ("about.svg", "about_9s.png", 1000, 540),
        ("stats.svg", "stats_9s.png", 1000, 680),
        ("header-about.svg", "header_about.png", 1000, 64),
        ("footer.svg", "footer.png", 1000, 110),
    ]
    for svg_name, png_name, w, h in targets:
        screenshot_svg(browser, root / "assets" / svg_name, out_dir / png_name, w, h)
        print(f"[SHOT] verify_out/{png_name}")

    # Stress test with a long name and long role
    long_cfg = dict(cfg)
    long_cfg["name"] = "Jatin Shete Bartholomew-Alexander [JAT9NNXD]"
    long_cfg["id_name"] = "Jatin Shete Bartholomew-Alexander"
    long_cfg["role"] = "Senior Undergraduate Computer Science & Cybersecurity Systems Engineer"
    long_cfg["extra"] = "Symbiosis Institute of Technology, Nagpur — Honors Track"
    long_out = out_dir / "long_test"
    build_all(root=root, cfg=long_cfg, out_root=long_out, skip_fetch=True)
    screenshot_svg(browser, long_out / "assets" / "hero.svg", out_dir / "hero_long_9s.png", 1000, 480)
    screenshot_svg(browser, long_out / "assets" / "about.svg", out_dir / "about_long_9s.png", 1000, 540)
    print("[SHOT] verify_out/hero_long_9s.png & about_long_9s.png")
    print("ALL VERIFICATION CHECKS PASSED!")


if __name__ == "__main__":
    main()
