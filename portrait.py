"""Portrait cutout and hex-dot rendering pipeline for GitHub Profile Makeover."""

from __future__ import annotations

import base64
import io
import math
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


def ensure_source_photo(photo_path: Path, raw_screenshot_path: Path | None = None) -> Path:
    """Return a clean head-and-shoulders source photo, cropping phone UI bars if needed."""
    if photo_path.exists():
        return photo_path
    if raw_screenshot_path and raw_screenshot_path.exists():
        im = Image.open(raw_screenshot_path).convert("RGB")
        arr = np.asarray(im)
        h, w, _ = arr.shape
        row_mean = arr[:, int(w * 0.1) : int(w * 0.9)].mean(axis=(1, 2))
        non_black = np.where(row_mean > 40)[0]
        if len(non_black) > 0:
            splits = np.where(np.diff(non_black) > 5)[0] + 1
            blocks = np.split(non_black, splits)
            main_block = max(blocks, key=len)
            y0, y1 = int(main_block[0]) + 4, int(main_block[-1]) - 4
            col_mean = arr[y0:y1, :].mean(axis=(0, 2))
            non_black_cols = np.where(col_mean > 40)[0]
            x0, x1 = int(non_black_cols[0]), int(non_black_cols[-1]) + 1
            im = im.crop((x0, y0, x1, y1))
        im.save(photo_path, quality=95)
        return photo_path
    raise FileNotFoundError(f"Source photo not found at {photo_path}")


def _connected_components_largest(mask: np.ndarray) -> np.ndarray:
    """Keep only the largest 4-connected True component in a boolean mask."""
    h, w = mask.shape
    visited = np.zeros((h, w), dtype=bool)
    best_count = 0
    best_coords: list[tuple[int, int]] = []

    for sy in range(h):
        for sx in range(w):
            if not mask[sy, sx] or visited[sy, sx]:
                continue
            q = deque([(sy, sx)])
            visited[sy, sx] = True
            coords: list[tuple[int, int]] = []
            while q:
                y, x = q.popleft()
                coords.append((y, x))
                if y > 0 and mask[y - 1, x] and not visited[y - 1, x]:
                    visited[y - 1, x] = True
                    q.append((y - 1, x))
                if y + 1 < h and mask[y + 1, x] and not visited[y + 1, x]:
                    visited[y + 1, x] = True
                    q.append((y + 1, x))
                if x > 0 and mask[y, x - 1] and not visited[y, x - 1]:
                    visited[y, x - 1] = True
                    q.append((y, x - 1))
                if x + 1 < w and mask[y, x + 1] and not visited[y, x + 1]:
                    visited[y, x + 1] = True
                    q.append((y, x + 1))
            if len(coords) > best_count:
                best_count = len(coords)
                best_coords = coords

    out = np.zeros((h, w), dtype=bool)
    if best_coords:
        ys, xs = zip(*best_coords)
        out[ys, xs] = True
    return out


def _fill_interior_holes(fg: np.ndarray) -> np.ndarray:
    """Fill False holes that cannot reach the image border."""
    h, w = fg.shape
    bg = ~fg
    reachable = np.zeros((h, w), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(w):
        if bg[0, x]:
            reachable[0, x] = True
            q.append((0, x))
        if bg[h - 1, x] and not reachable[h - 1, x]:
            reachable[h - 1, x] = True
            q.append((h - 1, x))
    for y in range(h):
        if bg[y, 0] and not reachable[y, 0]:
            reachable[y, 0] = True
            q.append((y, 0))
        if bg[y, w - 1] and not reachable[y, w - 1]:
            reachable[y, w - 1] = True
            q.append((y, w - 1))

    while q:
        y, x = q.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < h and 0 <= nx < w and bg[ny, nx] and not reachable[ny, nx]:
                reachable[ny, nx] = True
                q.append((ny, nx))
    return ~reachable


def extract_foreground(im_rgb: Image.Image) -> tuple[Image.Image, np.ndarray]:
    """Cut subject out of a plain background via border flood-fill + edge smoothing."""
    work_max = 520
    orig_w, orig_h = im_rgb.size
    scale = min(1.0, work_max / max(orig_w, orig_h))
    work_w = max(64, int(round(orig_w * scale)))
    work_h = max(64, int(round(orig_h * scale)))
    small = im_rgb.resize((work_w, work_h), Image.Resampling.LANCZOS)
    arr = np.asarray(small, dtype=np.float32)

    # Sample background colour from top & upper-side margins
    top_strip = arr[:10, :, :].reshape(-1, 3)
    left_strip = arr[: int(work_h * 0.65), :10, :].reshape(-1, 3)
    right_strip = arr[: int(work_h * 0.65), -10:, :].reshape(-1, 3)
    samples = np.vstack([top_strip, left_strip, right_strip])
    bg_color = np.median(samples, axis=0)
    raw_bg_std = float(np.std(samples, axis=0).mean())
    bg_std = float(np.clip(raw_bg_std, 4.0, 20.0))

    # Color distance to estimated background
    diff = np.linalg.norm(arr - bg_color[None, None, :], axis=2)

    # Local edge gradient so flood-fill stops cleanly at hair/suit boundaries
    gx = np.abs(np.diff(arr, axis=1, prepend=arr[:, :1, :])).mean(axis=2)
    gy = np.abs(np.diff(arr, axis=0, prepend=arr[:1, :, :])).mean(axis=2)
    grad = np.hypot(gx, gy)

    sat = arr.max(axis=2) - arr.min(axis=2)
    lum = arr.mean(axis=2)
    is_grayscale = float(sat.mean()) < 3.0
    uniform_bg = raw_bg_std < 2.5

    if uniform_bg or is_grayscale:
        seed_thresh = 16.0
        dist_thresh = 18.0
        grad_stop = 18.0
    else:
        # Adaptive threshold: plain gray studio backdrop is usually within ~34-54 even near neck shadow
        dist_thresh = max(40.0, min(64.0, bg_std * 4.4 + 26.0))
        seed_thresh = dist_thresh
        grad_stop = 34.0

    # Flood-fill background starting from top, left, right
    bg_mask = np.zeros((work_h, work_w), dtype=bool)
    q: deque[tuple[int, int]] = deque()

    def try_seed(y: int, x: int) -> None:
        if not bg_mask[y, x] and diff[y, x] < seed_thresh:
            bg_mask[y, x] = True
            q.append((y, x))

    for x in range(work_w):
        try_seed(0, x)
    for y in range(int(work_h * (0.95 if uniform_bg else 0.90))):
        try_seed(y, 0)
        try_seed(y, work_w - 1)

    while q:
        y, x = q.popleft()
        for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= ny < work_h and 0 <= nx < work_w and not bg_mask[ny, nx]:
                is_neutral_wall = (
                    (not uniform_bg)
                    and (not is_grayscale)
                    and (sat[ny, nx] < 15.0)
                    and (145.0 <= lum[ny, nx] <= 232.0)
                    and (diff[ny, nx] < dist_thresh * 1.25)
                )
                if (diff[ny, nx] < dist_thresh and grad[ny, nx] < grad_stop) or is_neutral_wall:
                    bg_mask[ny, nx] = True
                    q.append((ny, nx))

    fg = ~bg_mask
    if not uniform_bg and not is_grayscale:
        # Clear any remaining detached neutral-gray wall pockets adjacent to skin/hair above chest
        chest_y = int(work_h * 0.68)
        neutral_pocket = fg & (sat < 13.0) & (lum > 150.0) & (lum < 228.0) & (diff < 52.0)
        neutral_pocket[chest_y:, :] = False
        fg = fg & (~neutral_pocket)

    # Remove detached specks and fill interior holes (like white shirt collar)
    fg = _connected_components_largest(fg)
    fg = _fill_interior_holes(fg)

    # Smooth edge alpha via morphological clean + slight inward trim + Gaussian feather
    alpha_small = Image.fromarray((fg.astype(np.uint8) * 255), mode="L")
    alpha_small = alpha_small.filter(ImageFilter.MinFilter(3))
    alpha_small = alpha_small.filter(ImageFilter.MaxFilter(3))
    alpha_small = alpha_small.filter(ImageFilter.GaussianBlur(radius=1.8))

    alpha_full = alpha_small.resize((orig_w, orig_h), Image.Resampling.BICUBIC)
    rgba = im_rgb.convert("RGBA")
    rgba.putalpha(alpha_full)
    return rgba, np.asarray(alpha_full, dtype=np.float32) / 255.0


def _encode_webp_data_uri(im: Image.Image, quality: int = 86) -> str:
    buf = io.BytesIO()
    im.save(buf, format="WEBP", quality=quality, method=6)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/webp;base64,{b64}"


def build_portrait_assets(
    photo_path: Path,
    theme: dict[str, Any],
    raw_screenshot_path: Path | None = None,
    target_w: int = 400,
    target_h: int = 440,
    hero_x0: float = 570.0,
    hero_y0: float = 20.0,
) -> dict[str, Any]:
    """Generate RGBA hex-dot portrait WebP, ID headshot WebP, and 6,000-9,000 intro dots."""
    src = ensure_source_photo(photo_path, raw_screenshot_path)
    im_raw = Image.open(src)
    has_alpha = im_raw.mode in ("RGBA", "LA") or ("transparency" in im_raw.info)
    if has_alpha:
        rgba = im_raw.convert("RGBA")
        alpha = np.asarray(rgba.getchannel("A"), dtype=np.float32) / 255.0
        has_alpha = float(alpha.min()) < 0.1
    if not has_alpha:
        im_rgb = im_raw.convert("RGB")
        rgba, alpha = extract_foreground(im_rgb)

    # Tight crop around subject with breathing room
    ys, xs = np.where(alpha > 0.15)
    h_orig, w_orig = alpha.shape
    is_sticker = has_alpha and float(alpha[-2:, :].max()) <= 0.5
    x_min, x_max = int(xs.min()), int(xs.max())
    y_min, y_max = int(ys.min()), int(ys.max())
    subj_w = x_max - x_min + 1
    subj_h = y_max - y_min + 1

    pad_x = int(subj_w * (0.04 if is_sticker else 0.08))
    pad_top = int(subj_h * (0.04 if is_sticker else 0.07))
    pad_bot = int(subj_h * 0.04) if is_sticker else 2
    crop_box = (
        max(0, x_min - pad_x),
        max(0, y_min - pad_top),
        min(w_orig, x_max + pad_x),
        min(h_orig, y_max + pad_bot),
    )
    subj_rgba = rgba.crop(crop_box)

    # Fit subject inside target_w x target_h (centered for floating stickers, bottom-anchored for portraits)
    sw, sh = subj_rgba.size
    max_frac = (0.84, 0.84) if is_sticker else (0.90, 0.92)
    fit_scale = min((target_w * max_frac[0]) / sw, (target_h * max_frac[1]) / sh)
    new_w = max(1, int(round(sw * fit_scale)))
    new_h = max(1, int(round(sh * fit_scale)))
    subj_fit = subj_rgba.resize((new_w, new_h), Image.Resampling.LANCZOS)

    canvas_rgba = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    paste_x = (target_w - new_w) // 2
    paste_y = (target_h - new_h) // 2 if is_sticker else (target_h - new_h)
    canvas_rgba.paste(subj_fit, (paste_x, paste_y))

    arr_rgba = np.asarray(canvas_rgba, dtype=np.float32)
    rgb_arr = arr_rgba[:, :, :3]
    alpha_arr = arr_rgba[:, :, 3] / 255.0

    # --- 1. Build face headshot / sticker crop for ID card ---
    if is_sticker:
        id_scale = min(148.0 / sw, 168.0 / sh)
        id_w = max(1, int(round(sw * id_scale)))
        id_h = max(1, int(round(sh * id_scale)))
        sticker_id = subj_rgba.resize((id_w, id_h), Image.Resampling.LANCZOS)
        head_rgba = Image.new("RGBA", (176, 200), (0, 0, 0, 0))
        head_rgba.paste(sticker_id, ((176 - id_w) // 2, (200 - id_h) // 2))
    else:
        head_h = int(sh * 0.78)
        head_w = int(head_h * 0.88)
        subj_a = np.asarray(subj_rgba.getchannel("A"), dtype=np.float32) / 255.0
        _, head_xs = np.where(subj_a[: max(1, int(sh * 0.35)), :] > 0.25)
        cx = int(head_xs.mean()) if len(head_xs) > 0 else (sw // 2)
        hx0 = max(0, min(sw - head_w, cx - head_w // 2))
        hx1 = min(sw, hx0 + head_w)
        hy0 = 0
        hy1 = min(sh, hy0 + head_h)
        head_rgba = subj_rgba.crop((hx0, hy0, hx1, hy1)).resize((176, 200), Image.Resampling.LANCZOS)

    # Composite onto soft dark theme backdrop with gentle radial glow
    id_bg = Image.new("RGBA", (176, 200), (0, 0, 0, 255))
    bg_draw = ImageDraw.Draw(id_bg)
    c1 = theme["id_bg_top"]
    c2 = theme["id_bg_bottom"]
    for row in range(200):
        t = row / 199.0
        col = tuple(int(c1[i] * (1 - t) + c2[i] * t) for i in range(3)) + (255,)
        bg_draw.line([(0, row), (176, row)], fill=col)
    glow = Image.new("RGBA", (176, 200), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    ac = theme["accent_rgb"]
    gdraw.ellipse((20, 14, 156, 150), fill=(ac[0], ac[1], ac[2], 70))
    glow = glow.filter(ImageFilter.GaussianBlur(24))
    id_bg = Image.alpha_composite(id_bg, glow)
    id_card_img = Image.alpha_composite(id_bg, head_rgba).convert("RGB")
    id_headshot_uri = _encode_webp_data_uri(id_card_img, quality=88)

    # --- 2. Build bloom & rim glow layer behind portrait ---
    alpha_img = Image.fromarray((alpha_arr * 255).astype(np.uint8), mode="L")
    bloom_mask = alpha_img.filter(ImageFilter.GaussianBlur(radius=20))
    dilated = alpha_img.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(radius=5))
    rim_vals = np.clip(np.asarray(dilated, dtype=np.float32) - np.asarray(alpha_img, dtype=np.float32) * 0.92, 0, 255)

    rim_rgb = theme["rim_rgb"]
    bloom_rgb = theme["bloom_rgb"]

    bg_glow = Image.new("RGBA", (target_w, target_h), (0, 0, 0, 0))
    bg_arr = np.zeros((target_h, target_w, 4), dtype=np.uint8)
    b_alpha = np.asarray(bloom_mask, dtype=np.float32) * 0.34
    r_alpha = rim_vals * 0.85
    tot_a = np.clip(b_alpha + r_alpha, 0, 255)
    mix_r = np.where(tot_a > 1, (bloom_rgb[0] * b_alpha + rim_rgb[0] * r_alpha) / np.maximum(tot_a, 1e-3), 0)
    mix_g = np.where(tot_a > 1, (bloom_rgb[1] * b_alpha + rim_rgb[1] * r_alpha) / np.maximum(tot_a, 1e-3), 0)
    mix_b = np.where(tot_a > 1, (bloom_rgb[2] * b_alpha + rim_rgb[2] * r_alpha) / np.maximum(tot_a, 1e-3), 0)
    bg_arr[:, :, 0] = np.clip(mix_r, 0, 255).astype(np.uint8)
    bg_arr[:, :, 1] = np.clip(mix_g, 0, 255).astype(np.uint8)
    bg_arr[:, :, 2] = np.clip(mix_b, 0, 255).astype(np.uint8)
    bg_arr[:, :, 3] = tot_a.astype(np.uint8)
    bg_glow = Image.fromarray(bg_arr, mode="RGBA")

    # --- 3. Hex-grid sampling (6,000-8,500 dots for intro + supersampled final WebP) ---
    # Tune hex spacing so foreground dot count stays cleanly inside [6200, 8200]
    fg_area = float((alpha_arr > 0.25).sum())
    target_dots = 7800.0
    dx = math.sqrt(max(10.0, fg_area / (target_dots * 0.866)))
    dx = float(np.clip(dx, 3.2, 5.4))
    dy = dx * 0.8660254

    theme_tint = np.array(theme["portrait_tint_rgb"], dtype=np.float32)
    ss = 2  # 2x supersampling for crisp anti-aliased WebP dots
    dots_layer = Image.new("RGBA", (target_w * ss, target_h * ss), (0, 0, 0, 0))
    ddraw = ImageDraw.Draw(dots_layer)

    coarse_dots: list[tuple[float, float, float, str]] = []
    # Also add subtle edge rim glow dots around silhouette perimeter
    row_idx = 0
    y = dy * 0.6
    while y < target_h - 1.0:
        x_offset = (dx * 0.5) if (row_idx % 2 == 1) else 0.0
        x = dx * 0.5 + x_offset
        iy = min(target_h - 1, max(0, int(round(y))))
        while x < target_w - 1.0:
            ix = min(target_w - 1, max(0, int(round(x))))
            a = float(alpha_arr[iy, ix])
            if a > 0.22:
                col = rgb_arr[iy, ix].copy()
                # Lift very dark shadows (hair/blazer) slightly so details pop against dark theme
                lum = (0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2]) / 255.0
                if lum < 0.22:
                    lift = (0.22 - lum) * 95.0
                    col = np.clip(col + np.array([lift * 0.72, lift * 0.78, lift * 1.15]), 0, 255)

                # Gentle theme tint blend (16% in mid/shadows, lighter on skin highlights; minimal for RGBA artwork)
                if has_alpha:
                    tint_weight = 0.05
                else:
                    tint_weight = 0.12 if lum > 0.50 else 0.22
                col = col * (1.0 - tint_weight) + theme_tint * tint_weight

                # Subtle bottom fade on torso bottom edge for portraits (keep full edge for floating stickers)
                bottom_fade = 1.0
                if not is_sticker and y > target_h * 0.86:
                    bottom_fade = max(0.0, 1.0 - (y - target_h * 0.86) / (target_h * 0.14))
                eff_a = a * bottom_fade
                if eff_a > 0.18:
                    r_base = dx * (0.36 + 0.16 * (0.4 + 0.6 * lum)) * (0.55 + 0.45 * min(1.0, eff_a))
                    ri, gi, bi = int(np.clip(col[0], 0, 255)), int(np.clip(col[1], 0, 255)), int(np.clip(col[2], 0, 255))
                    ai = int(np.clip(eff_a * 245, 0, 255))

                    # Draw crisp 2x supersampled dot on final WebP
                    sx, sy_ss, sr = x * ss, y * ss, r_base * ss
                    ddraw.ellipse((sx - sr, sy_ss - sr, sx + sr, sy_ss + sr), fill=(ri, gi, bi, ai))

                    # Record intro SVG dot (quantize hex slightly? full 6-char hex is only 7 bytes)
                    hex_col = f"#{ri:02x}{gi:02x}{bi:02x}"
                    coarse_dots.append((round(hero_x0 + x, 1), round(hero_y0 + y, 1), round(r_base * 0.92, 2), hex_col))
            x += dx
        y += dy
        row_idx += 1

    dots_down = dots_layer.resize((target_w, target_h), Image.Resampling.LANCZOS)
    final_portrait = Image.alpha_composite(bg_glow, dots_down)
    portrait_uri = _encode_webp_data_uri(final_portrait, quality=86)

    return {
        "portrait_uri": portrait_uri,
        "id_headshot_uri": id_headshot_uri,
        "dots": coarse_dots,
        "dot_count": len(coarse_dots),
        "width": target_w,
        "height": target_h,
    }
