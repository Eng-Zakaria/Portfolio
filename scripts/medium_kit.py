#!/usr/bin/env python3
"""Turn a portfolio article into a Medium-ready story with images.

Medium has no tables, no callout boxes and no SVG, and a story without pictures gets
scrolled past. This script renders the visuals as PNGs with your installed Chrome and writes a
copy of the post laid out for Medium.

    python scripts/medium_kit.py moving-two-years-of-events
    python scripts/medium_kit.py --all

Reads:
    articles/posts/<slug>.md          the article (unchanged)
    articles/medium/<slug>.yml        optional: hook stat, "by the numbers", flow diagram, extra images

Writes:
    articles/images/<slug>/cover.png       1400x788 cover (also used as the site's og:image)
    articles/images/<slug>/numbers.png     "by the numbers" card     (if `stats:` is set)
    articles/images/<slug>/flow.png        step diagram               (if `flow:` is set)
    articles/images/<slug>/table-N.png     every Markdown table, as an image
    articles/medium/<slug>.html            the Medium version (git-ignored): open it in Chrome,
                                           Ctrl+A, Ctrl+C, paste into a new Medium story

Images are referenced by their public GitHub Pages URL, so push them before pasting into Medium.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import html
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown
import yaml
from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "articles" / "posts"
KIT = ROOT / "articles" / "medium"
IMAGES = ROOT / "articles" / "images"
SITE = "https://eng-zakaria.github.io/Portfolio"
AUTHOR = "Mohammed Zakaria"
HANDLE = "eng-zakaria.github.io/Portfolio"

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "google-chrome", "chromium", "msedge",
]

# Colors match the dark architecture diagrams in docs/diagrams.
ACCENTS = ["#60a5fa", "#34d399", "#a78bfa", "#f472b6", "#fbbf24", "#22d3ee"]
PAGE_BG = "#ff00ff"  # never used inside a card, so it can be cropped away exactly

BASE_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;500;600&family=DM+Mono:wght@400;500&display=block');
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { background: %(page)s; }
body { font-family: Inter, 'Segoe UI', sans-serif; color: #e5e7eb; -webkit-font-smoothing: antialiased; }
.card { background: #0b1220; position: relative; overflow: hidden; }
.card::before { content: ""; position: absolute; inset: 0; pointer-events: none;
  background: radial-gradient(60%% 70%% at 12%% 0%%, rgba(122,165,255,.16), transparent 70%%),
              radial-gradient(60%% 70%% at 95%% 100%%, rgba(52,211,153,.12), transparent 70%%); }
.card > * { position: relative; }
.display { font-family: 'Space Grotesk', 'Segoe UI', sans-serif; letter-spacing: -0.02em; }
.mono { font-family: 'DM Mono', Consolas, monospace; }
.chip { display: inline-block; font: 500 15px 'DM Mono', monospace; color: #cbd5e1; padding: 6px 12px;
  border: 1px solid rgba(148,163,184,.35); border-radius: 999px; margin: 0 8px 8px 0; }
"""


# --------------------------------------------------------------------------- rendering

def find_chrome() -> str:
    for c in CHROME_CANDIDATES:
        if Path(c).exists() or shutil.which(c):
            return c
    sys.exit("Chrome or Edge not found. Edit CHROME_CANDIDATES in scripts/medium_kit.py.")


def render(page: str, out: Path, width: int, height: int = 2400, crop: bool = True) -> None:
    """Screenshot an HTML page at 2x and crop away the magenta page background."""
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{BASE_CSS % {'page': PAGE_BG}}</style></head><body>{page}</body></html>"
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "page.html"
        src.write_text(doc, encoding="utf-8")
        shot = Path(tmp) / "shot.png"
        subprocess.run([
            find_chrome(), "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--force-device-scale-factor=2", f"--window-size={width},{height}",
            "--virtual-time-budget=4000", "--run-all-compositor-stages-before-draw",
            f"--screenshot={shot}", src.as_uri(),
        ], check=True, capture_output=True, timeout=90)
        img = Image.open(shot).convert("RGB")
        if crop:
            bg = Image.new("RGB", img.size, PAGE_BG)
            box = ImageChops.difference(img, bg).getbbox()
            if box:
                img = img.crop(box)
        # A 256-color palette looks the same on these flat dark cards at under half the size.
        img = img.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.FLOYDSTEINBERG)
        img.save(out, optimize=True)
    print(f"  wrote {out.relative_to(ROOT)}  {img.size[0]}x{img.size[1]}")


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def inline_md(s: str) -> str:
    """**bold** and `code` inside short labels."""
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"`(.+?)`", r"<code class='mono'>\1</code>", s)


def accent_for(slug: str) -> str:
    return ACCENTS[int(hashlib.md5(slug.encode()).hexdigest(), 16) % len(ACCENTS)]


# --------------------------------------------------------------------------- images

def motif(slug: str, accent: str) -> str:
    """A small, deterministic bar-and-dot pattern, so every cover looks related but not identical."""
    h = hashlib.sha256(slug.encode()).digest()
    bars = []
    for i in range(18):
        v = 40 + h[i] % 200
        op = 0.25 + (h[i + 10] % 60) / 100
        bars.append(f"<rect x='{i * 22}' y='{260 - v}' width='12' height='{v}' rx='3' fill='{accent}' opacity='{op:.2f}'/>")
    dots = "".join(
        f"<circle cx='{(h[i] % 18) * 22 + 6}' cy='{20 + (h[i + 3] % 4) * 18}' r='3' fill='#e5e7eb' opacity='.5'/>"
        for i in range(8)
    )
    return f"<svg width='400' height='270' viewBox='0 0 400 270'>{''.join(bars)}{dots}</svg>"


def make_cover(slug: str, meta: dict, kit: dict, out: Path) -> None:
    accent = kit.get("accent") or accent_for(slug)
    hook = kit.get("hook") or {}
    tags = "".join(f"<span class='chip'>{esc(t)}</span>" for t in (meta.get("tags") or [])[:4])
    title = kit.get("cover_title") or meta["title"]
    size = 64 if len(title) < 60 else 54 if len(title) < 90 else 46
    hook_html = ""
    if hook:
        hook_html = (f"<div style='margin-top:36px;display:flex;align-items:baseline;gap:18px'>"
                     f"<div class='display' style='font-size:92px;font-weight:700;color:{accent};line-height:1'>{esc(hook['value'])}</div>"
                     f"<div style='font-size:24px;color:#cbd5e1;max-width:520px;line-height:1.3'>{inline_md(hook['label'])}</div></div>")
    page = f"""
<div class="card" style="width:1400px;height:788px;padding:72px 80px;display:flex;flex-direction:column">
  <div style="height:6px;width:120px;background:{accent};border-radius:3px;margin-bottom:28px"></div>
  <div>{tags}</div>
  <div class="display" style="font-size:{size}px;font-weight:700;line-height:1.08;color:#f8fafc;max-width:1000px;margin-top:18px">{esc(title)}</div>
  {hook_html}
  <div style="margin-top:auto;display:flex;justify-content:space-between;align-items:flex-end">
    <div class="mono" style="font-size:18px;color:#94a3b8">{esc(AUTHOR)} &nbsp;·&nbsp; {esc(HANDLE)}</div>
  </div>
  <div style="position:absolute;right:60px;bottom:60px;opacity:.9">{motif(slug, accent)}</div>
</div>"""
    render(page, out, 1400, 788, crop=False)


def make_numbers(slug: str, kit: dict, out: Path) -> None:
    accent = kit.get("accent") or accent_for(slug)
    stats = kit["stats"]
    cols = min(len(stats), 4)
    cells = "".join(
        f"<div style='padding:28px 26px;border-top:3px solid {ACCENTS[(ACCENTS.index(accent) + i) % len(ACCENTS)] if accent in ACCENTS else accent}'>"
        f"<div class='display' style='font-size:52px;font-weight:700;color:#f8fafc;line-height:1'>{esc(s['value'])}</div>"
        f"<div style='font-size:19px;color:#cbd5e1;margin-top:12px;line-height:1.35'>{inline_md(s['label'])}</div></div>"
        for i, s in enumerate(stats)
    )
    title = kit.get("stats_title", "By the numbers")
    page = f"""
<div class="card" style="width:1200px;padding:48px 52px 40px">
  <div class="mono" style="font-size:16px;letter-spacing:.14em;text-transform:uppercase;color:{accent};margin-bottom:22px">{esc(title)}</div>
  <div style="display:grid;grid-template-columns:repeat({cols},1fr);gap:22px">{cells}</div>
</div>"""
    render(page, out, 1200)


def make_flow(slug: str, kit: dict, out: Path) -> None:
    flow = kit["flow"]
    steps = flow["steps"]
    n = len(steps)
    boxes = []
    for i, s in enumerate(steps):
        c = ACCENTS[i % len(ACCENTS)]
        boxes.append(
            f"<div style='flex:1;background:#111a2e;border:1px solid {c}55;border-top:4px solid {c};border-radius:14px;padding:22px 20px'>"
            f"<div class='mono' style='font-size:14px;color:{c};letter-spacing:.1em'>STEP {i + 1}</div>"
            f"<div class='display' style='font-size:25px;font-weight:700;color:#f8fafc;margin:8px 0 10px;line-height:1.15'>{esc(s['name'])}</div>"
            f"<div style='font-size:17px;color:#cbd5e1;line-height:1.4'>{inline_md(s.get('detail', ''))}</div>"
            + (f"<div class='mono' style='margin-top:14px;font-size:14px;color:{c}'>✓ {inline_md(s['check'])}</div>" if s.get("check") else "")
            + "</div>")
        if i < n - 1:
            boxes.append("<div style='align-self:center;font-size:30px;color:#64748b;padding:0 4px'>→</div>")
    title = f"<div class='display' style='font-size:30px;font-weight:700;color:#f8fafc;margin-bottom:6px'>{esc(flow['title'])}</div>" if flow.get("title") else ""
    sub = f"<div style='font-size:18px;color:#94a3b8;margin-bottom:26px'>{inline_md(flow['subtitle'])}</div>" if flow.get("subtitle") else "<div style='height:20px'></div>"
    width = max(1200, 300 * n)
    page = f"""
<div class="card" style="width:{width}px;padding:44px 48px">
  {title}{sub}
  <div style="display:flex;gap:10px;align-items:stretch">{''.join(boxes)}</div>
</div>"""
    render(page, out, width)


TABLE_CSS = """
table { width: 100%; border-collapse: collapse; font-size: 19px; line-height: 1.4; }
th { text-align: left; font: 600 15px 'DM Mono', monospace; letter-spacing: .08em; text-transform: uppercase;
     color: ACCENT; padding: 0 18px 14px; border-bottom: 2px solid ACCENT; }
td { padding: 16px 18px; vertical-align: top; color: #d1d5db; border-bottom: 1px solid rgba(148,163,184,.18); }
td:first-child { color: #f8fafc; font-weight: 600; }
tr:last-child td { border-bottom: 0; }
td b, td strong { color: #fff; background: rgba(255,255,255,.07); padding: 0 4px; border-radius: 4px; }
code { font-family: 'DM Mono', monospace; font-size: .9em; color: #fde68a; }
"""


def make_table(slug: str, table_html: str, caption: str, out: Path, accent: str) -> None:
    ncols = table_html.count("<th")
    width = 1000 if ncols <= 2 else 1200 if ncols <= 4 else 1400
    cap = f"<div class='display' style='font-size:24px;font-weight:700;color:#f8fafc;margin-bottom:20px'>{esc(caption)}</div>" if caption else ""
    page = f"""<style>{TABLE_CSS.replace('ACCENT', accent)}</style>
<div class="card" style="width:{width}px;padding:40px 44px 32px">{cap}{table_html}</div>"""
    render(page, out, width)


def rasterize_svg(src: Path, out: Path, width: int = 1200) -> None:
    page = f"<div style='width:{width}px;line-height:0'><img src='{src.as_uri()}' style='width:{width}px;display:block'></div>"
    render(page, out, width, 4000)


# --------------------------------------------------------------------------- Medium story

def read_post(slug: str) -> tuple[dict, str]:
    raw = (POSTS / f"{slug}.md").read_text(encoding="utf-8")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, re.S)
    return yaml.safe_load(m.group(1)), m.group(2)


def heading_before(body: str, pos: int) -> str:
    hs = re.findall(r"^#{2,3}\s+(.+)$", body[:pos], re.M)
    return hs[-1].strip() if hs else ""


def absolutize(href: str) -> str:
    if re.match(r"^(https?:|mailto:|#)", href):
        return href
    if href.startswith("../"):
        return f"{SITE}/{href[3:]}"
    return f"{SITE}/articles/{href}"


def figure(url: str, alt: str, caption: str = "") -> str:
    cap = f"<figcaption>{esc(caption)}</figcaption>" if caption else ""
    return f'<figure><img src="{esc(url)}" alt="{esc(alt)}">{cap}</figure>'


def insert_after_heading(body_html: str, heading: str | None, block: str) -> str:
    """Put a block right after the paragraph that follows a heading (or after the lede if none)."""
    def norm(s: str) -> str:
        s = html.unescape(re.sub(r"<[^>]+>", "", s))
        return s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').strip()

    if heading:
        for m in re.finditer(r"<h[23][^>]*>(.*?)</h[23]>", body_html, re.S):
            if norm(m.group(1)).startswith(norm(heading)):
                after = body_html[m.end():]
                if after.lstrip().startswith("<p>"):
                    end = m.end() + after.find("</p>") + 4
                else:  # the heading is followed by a table, list or code: go right under it
                    end = m.end()
                return body_html[:end] + block + body_html[end:]
        print(f"  ! heading not found, placed after the intro: {heading}")
    first_h = re.search(r"<h2", body_html)
    at = first_h.start() if first_h else len(body_html)
    return body_html[:at] + block + body_html[at:]


def build(slug: str, skip_images: bool = False) -> None:
    print(f"{slug}")
    meta, body = read_post(slug)
    kit_path = KIT / f"{slug}.yml"
    kit = yaml.safe_load(kit_path.read_text(encoding="utf-8")) if kit_path.exists() else {}
    kit = kit or {}
    img_dir = IMAGES / slug
    img_url = f"{SITE}/articles/images/{slug}"
    accent = kit.get("accent") or accent_for(slug)

    # Tables: capture each with the heading it sits under, so captions read naturally.
    tables = []
    for m in re.finditer(r"(?:^\|.*\|[ \t]*\n)+", body, re.M):
        tables.append(heading_before(body, m.start()))

    if not skip_images:
        make_cover(slug, meta, kit, img_dir / "cover.png")
        if kit.get("stats"):
            make_numbers(slug, kit, img_dir / "numbers.png")
        if kit.get("flow"):
            make_flow(slug, kit, img_dir / "flow.png")
        for extra in kit.get("svg", []) or []:
            rasterize_svg(ROOT / extra["src"], img_dir / extra["name"])

    md = markdown.Markdown(extensions=["extra", "sane_lists", "smarty", "admonition"])
    body_html = md.convert(body)

    # Tables -> images
    count = [0]

    def table_sub(m):
        i = count[0]
        count[0] += 1
        name = f"table-{i + 1}.png"
        caption = (kit.get("table_captions") or {}).get(i + 1, "")
        if not skip_images:
            make_table(slug, m.group(0), caption, img_dir / name, accent)
        alt = caption or (tables[i] if i < len(tables) else "Table")
        return figure(f"{img_url}/{name}", alt, caption)
    body_html = re.sub(r"<table>.*?</table>", table_sub, body_html, flags=re.S)

    # Callouts -> blockquote with a bold lead (Medium renders this well)
    def adm_sub(m):
        title = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        inner = re.sub(r"</?p>", "", m.group(3)).strip()
        return f"<blockquote><strong>{title}.</strong> {inner}</blockquote>"
    body_html = re.sub(r'<div class="admonition (\w+)">\s*<p class="admonition-title">(.*?)</p>\s*(.*?)</div>',
                       adm_sub, body_html, flags=re.S)

    # Links -> absolute, so they still work on Medium
    body_html = re.sub(r'href="([^"]+)"', lambda m: f'href="{esc(absolutize(html.unescape(m.group(1))))}"', body_html)

    # Pull quote: Medium's second quote style; mark the one chosen in the kit
    if kit.get("pull_quote"):
        body_html = insert_after_heading(body_html, kit.get("pull_quote_after"),
                                         f"<blockquote class='pull'><em>{esc(kit['pull_quote'])}</em></blockquote>")
    if kit.get("flow"):
        body_html = insert_after_heading(body_html, kit.get("flow_after"),
                                         figure(f"{img_url}/flow.png", kit["flow"].get("title", "Overview"),
                                                kit["flow"].get("caption", "")))
    if kit.get("stats"):
        body_html = insert_after_heading(body_html, kit.get("stats_after"),
                                         figure(f"{img_url}/numbers.png", "By the numbers", ""))
    for extra in kit.get("svg", []) or []:
        body_html = insert_after_heading(body_html, extra.get("after"),
                                         figure(f"{img_url}/{extra['name']}", extra.get("caption", ""), extra.get("caption", "")))

    canonical = f"{SITE}/articles/{slug}.html"
    subtitle = kit.get("subtitle") or meta.get("summary", "")
    tags = ", ".join((kit.get("medium_tags") or meta.get("tags") or [])[:5])
    story = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{esc(meta['title'])} (Medium copy)</title>
<style>
body {{ max-width: 760px; margin: 40px auto; font: 20px/1.6 Georgia, serif; color: #222; padding: 0 20px; }}
img {{ max-width: 100%; }} figure {{ margin: 32px 0; }} figcaption {{ font-size: 15px; color: #777; text-align: center; }}
blockquote {{ border-left: 3px solid #222; margin: 24px 0; padding-left: 20px; }}
blockquote.pull {{ border: 0; font-size: 28px; color: #555; text-align: center; }}
pre {{ background: #f2f2f2; padding: 16px; overflow: auto; font-size: 15px; }}
.howto {{ font: 14px/1.5 system-ui, sans-serif; background: #fff8dc; border: 1px solid #e6d58a; padding: 14px 18px; margin-bottom: 40px; }}
</style></head><body>
<div class="howto"><b>Not part of the story.</b> Images must already be live on GitHub Pages.
Select from the title down to the end (skip this box), copy, and paste into a new Medium story.
Then: Story settings → Advanced → canonical link: <code>{esc(canonical)}</code> · Topics: {esc(tags)}.
For Medium's pull-quote style, click the italic quote and press Ctrl+Alt+6 twice.</div>
<h1>{esc(meta['title'])}</h1>
<h2>{esc(subtitle)}</h2>
{figure(f"{img_url}/cover.png", meta['title'])}
{body_html}
<hr>
<p><em>Originally published on <a href="{esc(canonical)}">my portfolio</a>, where the case study and code live.</em></p>
</body></html>"""
    KIT.mkdir(parents=True, exist_ok=True)
    (KIT / f"{slug}.html").write_text(story, encoding="utf-8")
    # The same story as data, served from the site so a Medium tab can fetch and paste it.
    # Subtitle as <h4>: Medium turns a small heading right after the title into the subtitle.
    paste = (f"<h1>{esc(meta['title'])}</h1>\n<h4>{esc(subtitle)}</h4>\n"
             f"{figure(f'{img_url}/cover.png', meta['title'])}\n{body_html}\n<hr>\n"
             f"<p><em>Originally published on <a href=\"{esc(canonical)}\">my portfolio</a>, "
             f"where the case study and code live.</em></p>\n")
    (KIT / f"{slug}.json").write_text(json.dumps({
        "slug": slug, "title": meta["title"], "subtitle": subtitle, "canonical": canonical,
        "topics": (kit.get("medium_tags") or meta.get("tags") or [])[:5], "html": paste,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  wrote articles/medium/{slug}.html  ({count[0]} tables as images)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("slugs", nargs="*")
    ap.add_argument("--all", action="store_true", help="every post in articles/posts")
    ap.add_argument("--no-images", action="store_true", help="rewrite the Medium HTML only")
    a = ap.parse_args()
    slugs = sorted(p.stem for p in POSTS.glob("*.md")) if a.all else a.slugs
    if not slugs:
        ap.error("give a slug or --all")
    for s in slugs:
        build(s, a.no_images)


if __name__ == "__main__":
    main()
