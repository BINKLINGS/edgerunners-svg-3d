import math
import os
import re
import struct
import zlib

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WALLPAPER_DIR = os.path.dirname(os.path.abspath(__file__))
SCENE_SVG_PATH = os.path.join(ROOT_DIR, "scene.svg")
WALLPAPER_HTML_PATH = os.path.join(WALLPAPER_DIR, "wallpaper.html")
ICO_PATH = os.path.join(WALLPAPER_DIR, "app.ico")


def make_png(rgba_bytes: bytes, width: int, height: int) -> bytes:
    """Encode raw RGBA bytes as a lossless PNG without external dependencies."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    raw_rows = bytearray()
    stride = width * 4
    for y in range(height):
        raw_rows.append(0)
        start = y * stride
        raw_rows.extend(rgba_bytes[start : start + stride])

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def render_edgerunners_icon(size: int) -> bytes:
    """Render a crisp Edgerunners night-cyan & violet-coral emblem at `size x size` RGBA."""
    buf = bytearray(size * size * 4)
    inv = 1.0 / size
    radius = size * 0.22
    cx = size * 0.5
    cy = size * 0.5

    for y in range(size):
        py = y + 0.5
        for x in range(size):
            px = x + 0.5
            # Signed distance to rounded rectangle
            dx = max(abs(px - cx) - (size * 0.5 - 1.0 - radius), 0.0)
            dy = max(abs(py - cy) - (size * 0.5 - 1.0 - radius), 0.0)
            dist = math.hypot(dx, dy) - radius
            alpha = max(0.0, min(1.0, 0.85 - dist))
            if alpha <= 0.0:
                continue

            u = px * inv
            v = py * inv

            # Deep midnight cobalt gradient base
            r = 4.0 + (1.0 - v) * 14.0
            g = 16.0 + (1.0 - v) * 32.0
            b = 64.0 + (1.0 - v) * 68.0

            # Diagonal cyan-violet crescent glow (Lucy silhouette & Night City horizon nod)
            arc_d = math.hypot((u - 0.52) * 1.05, (v - 0.48) * 1.15)
            ring = math.exp(-((arc_d - 0.25) ** 2) / 0.0045)
            inner_glow = math.exp(-((u - 0.34) ** 2 + (v - 0.62) ** 2) / 0.06)
            coral_flare = math.exp(-((u - 0.68) ** 2 + (v - 0.66) ** 2) / 0.035)

            # Diagonal slash ribbon
            diag = abs((u - 0.24) * 0.72 + (v - 0.74) * 0.69 - 0.02)
            if 0.22 < u < 0.78 and 0.22 < v < 0.78:
                slash = math.exp(-(diag ** 2) / 0.0022)
            else:
                slash = 0.0

            r += ring * 135.0 + coral_flare * 235.0 + inner_glow * 30.0 + slash * 95.0
            g += ring * 215.0 + coral_flare * 72.0 + inner_glow * 185.0 + slash * 228.0
            b += ring * 255.0 + coral_flare * 165.0 + inner_glow * 240.0 + slash * 255.0

            # Subtle neon border rim
            rim = math.exp(-((dist + 1.2) ** 2) / 1.4)
            r += rim * (40.0 + u * 90.0)
            g += rim * (190.0 + (1.0 - u) * 55.0)
            b += rim * 245.0

            idx = (y * size + x) * 4
            buf[idx] = max(0, min(255, int(r)))
            buf[idx + 1] = max(0, min(255, int(g)))
            buf[idx + 2] = max(0, min(255, int(b)))
            buf[idx + 3] = max(0, min(255, int(alpha * 255.0)))

    return make_png(bytes(buf), size, size)


def build_ico(path: str) -> None:
    sizes = [16, 24, 32, 48, 64, 128, 256]
    pngs = [render_edgerunners_icon(s) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = bytearray()
    for s, data in zip(sizes, pngs):
        w_byte = 0 if s >= 256 else s
        entries.extend(struct.pack("<BBBBHHII", w_byte, w_byte, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
    with open(path, "wb") as f:
        f.write(header)
        f.write(entries)
        for data in pngs:
            f.write(data)


def prepare_svg_for_wallpaper(svg_markup: str) -> str:
    # Trim slight overscan (6px H, 3px V) so ±21px parallax at 1.35x never reveals edge slits,
    # and preserveAspectRatio="xMidYMid slice" fills any monitor aspect cleanly without letterbox bars.
    def repl_root(m: re.Match) -> str:
        tag = m.group(0)
        tag = re.sub(r'\swidth="[^"]*"', '', tag)
        tag = re.sub(r'\sheight="[^"]*"', '', tag)
        tag = re.sub(r'\sviewBox="[^"]*"', ' viewBox="6 3 1012 570"', tag)
        if 'preserveAspectRatio=' in tag:
            tag = re.sub(r'preserveAspectRatio="[^"]*"', 'preserveAspectRatio="xMidYMid slice"', tag)
        else:
            tag = tag[:-1] + ' preserveAspectRatio="xMidYMid slice">'
        return tag

    return re.sub(r'<svg\b[^>]*>', repl_root, svg_markup, count=1)


def build_wallpaper_html(svg_markup: str) -> str:
    wallpaper_svg = prepare_svg_for_wallpaper(svg_markup)
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Cyberpunk: Edgerunners — Live SVG Wallpaper</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 100vw;
      height: 100vh;
      overflow: hidden;
      background: #011442;
      user-select: none;
      -webkit-user-select: none;
    }}
    .wallpaper-stage {{
      position: fixed;
      inset: 0;
      width: 100vw;
      height: 100vh;
      overflow: hidden;
      background: #011442;
    }}
    /* Pure vector native SVG: no CSS 3D transforms / preserve-3d / will-change bitmap rasterization blur */
    #scene-svg {{
      display: block;
      width: 100vw;
      height: 100vh;
    }}
    .glint-overlay {{
      position: fixed;
      inset: 0;
      pointer-events: none;
      mix-blend-mode: screen;
      opacity: 0.92;
    }}
  </style>
</head>
<body>
  <div class="wallpaper-stage" id="stage">
    {wallpaper_svg}
    <div class="glint-overlay" id="glint"></div>
  </div>

  <script>
    (() => {{
      const glint = document.getElementById('glint');
      const layers = Array.from(document.querySelectorAll('#scene-svg [data-dx]')).map(el => ({{
        el,
        dx: parseFloat(el.dataset.dx || '0'),
        dy: parseFloat(el.dataset.dy || '0')
      }}));

      function parsePairs(d) {{
        const tokens = [];
        const re = /(-?\\d+(?:\\.\\d+)?),(-?\\d+(?:\\.\\d+)?)/g;
        let last = 0, m;
        while ((m = re.exec(d)) !== null) {{
          tokens.push({{ pre: d.slice(last, m.index), x: parseFloat(m[1]), y: parseFloat(m[2]) }});
          last = re.lastIndex;
        }}
        return {{ tokens, tail: d.slice(last) }};
      }}

      function renderPairs(parsed, fn) {{
        let out = '';
        for (let i = 0; i < parsed.tokens.length; i++) {{
          const p = parsed.tokens[i];
          const pt = fn(p.x, p.y);
          out += p.pre + pt[0].toFixed(2) + ',' + pt[1].toFixed(2);
        }}
        return out + parsed.tail;
      }}

      function collectPaths(ids) {{
        return ids.map(id => document.getElementById(id)).filter(Boolean).map(el => ({{
          el,
          parsed: parsePairs(el.getAttribute('d') || '')
        }}));
      }}

      const smokePaths = collectPaths(['lh_smoke_glow', 'lh_smoke_core', 'lh_smoke_branch']);
      const smokeGlowEl = document.getElementById('lh_smoke_glow');
      const hairPaths = collectPaths([
        'lh_color_lock_base',
        'lh_color_lock_ribbon',
        'lh_color_lock_hi',
        'lh_color_lock_cyan_edge',
        'lh_color_lock_shadow'
      ]);

      let active = true;
      let parallaxEnabled = true;
      let microMotionEnabled = true;
      let intensity = 1.0;

      let targetX = 0, targetY = 0;
      let curX = 0, curY = 0;
      let microAmp = 1.0;
      let wasActiveMicro = true;
      let rafId = null;

      const params = new URLSearchParams(window.location.search);
      const isStatic = params.get('static') === '1';
      if (isStatic) {{
        microMotionEnabled = false;
        parallaxEnabled = false;
        microAmp = 0.0;
      }}
      const demo = params.get('demo');
      if (demo) {{
        const [dx, dy] = demo.split(',').map(Number);
        microMotionEnabled = false;
        microAmp = 0.0;
        targetX = curX = dx || 0;
        targetY = curY = dy || 0;
      }}
      const animParam = params.get('anim');
      const fixedAnimSec = animParam !== null ? parseFloat(animParam) : null;
      if (fixedAnimSec !== null && !Number.isNaN(fixedAnimSec)) {{
        microMotionEnabled = true;
        microAmp = 1.0;
      }}

      function applyCursorNormalized(nx, ny) {{
        const clampedX = Math.max(0, Math.min(1, nx));
        const clampedY = Math.max(0, Math.min(1, ny));
        targetX = clampedX * 2 - 1;
        targetY = clampedY * 2 - 1;
      }}

      // Fallback when tested directly in regular browser
      window.addEventListener('pointermove', (e) => {{
        if (!window.chrome || !window.chrome.webview) {{
          applyCursorNormalized(e.clientX / Math.max(1, window.innerWidth), e.clientY / Math.max(1, window.innerHeight));
        }}
      }});

      // Native global mouse & config bridge from C# WebView2 host (no window focus required)
      if (window.chrome && window.chrome.webview) {{
        window.chrome.webview.addEventListener('message', (ev) => {{
          const msg = ev.data;
          if (!msg || typeof msg !== 'object') return;
          if (msg.type === 'cursor') {{
            applyCursorNormalized(Number(msg.nx), Number(msg.ny));
          }} else if (msg.type === 'config') {{
            if (typeof msg.parallax === 'boolean') parallaxEnabled = msg.parallax;
            if (typeof msg.microMotion === 'boolean') microMotionEnabled = msg.microMotion;
            if (typeof msg.strength === 'number') intensity = Math.max(0, Math.min(1.8, msg.strength));
            if (typeof msg.active === 'boolean') {{
              active = msg.active;
              if (active && rafId === null) {{
                rafId = requestAnimationFrame(tick);
              }}
            }}
          }}
        }});
      }}

      function tick(t) {{
        rafId = null;
        if (!active) return;

        const tx = parallaxEnabled ? targetX : 0;
        const ty = parallaxEnabled ? targetY : 0;
        curX += (tx - curX) * 0.11;
        curY += (ty - curY) * 0.11;

        if (fixedAnimSec === null) {{
          microAmp += ((microMotionEnabled && !isStatic ? 1.0 : 0.0) - microAmp) * 0.07;
        }}

        const gx = 50 + curX * 34;
        const gy = 38 + curY * 20;
        const mx = 50 - curX * 26;
        glint.style.background = parallaxEnabled
          ? `radial-gradient(circle at ${{gx.toFixed(1)}}% ${{gy.toFixed(1)}}%, rgba(120, 248, 255, 0.085), transparent 52%), radial-gradient(circle at ${{mx.toFixed(1)}}% 88%, rgba(255, 76, 184, 0.045), transparent 46%)`
          : 'none';

        const maxShiftX = 21.0 * intensity;
        const maxShiftY = 9.0 * intensity;
        for (const item of layers) {{
          const txPx = -curX * item.dx * maxShiftX;
          const tyPx = -curY * item.dy * maxShiftY;
          item.el.setAttribute('transform', `translate(${{txPx.toFixed(2)}}, ${{tyPx.toFixed(2)}})`);
        }}

        const sec = fixedAnimSec !== null ? fixedAnimSec : t * 0.001;
        const smokeActive = !isStatic && (microAmp > 0.003 || (parallaxEnabled && Math.abs(curX) > 0.005));
        if (smokeActive || wasActiveMicro) {{
          const amp = !isStatic && microAmp > 0.003 ? microAmp : 0.0;
          for (const sp of smokePaths) {{
            sp.el.setAttribute('d', renderPairs(sp.parsed, (x, y) => {{
              const u = Math.max(0, (348.0 - y) / 153.5);
              if (u <= 0.001) return [x, y];
              const env = Math.pow(u, 1.38);
              const wave = (Math.sin(u * 5.0 - sec * 1.55) * 2.55 + Math.sin(u * 8.6 - sec * 2.35 + 1.1) * 0.78) * env * amp;
              const lift = Math.cos(u * 4.2 - sec * 1.35) * 0.75 * env * amp;
              const breeze = parallaxEnabled ? -curX * 2.2 * intensity * env : 0.0;
              return [x + wave + breeze, y + lift];
            }}));
          }}
          if (smokeGlowEl) {{
            smokeGlowEl.setAttribute('opacity', (0.42 + Math.sin(sec * 1.45) * 0.045 * amp).toFixed(3));
          }}
          for (const hp of hairPaths) {{
            hp.el.setAttribute('d', renderPairs(hp.parsed, (x, y) => {{
              const s = Math.max(0, Math.min(1, ((614.0 - x) * 0.55 + (y - 291.0) * 0.85) / 56.0));
              if (s <= 0.04 || amp === 0.0) return [x, y];
              const bend = Math.pow(s, 1.95);
              const sway = (Math.sin(sec * 1.25 - s * 1.15) * 1.15 + Math.sin(sec * 2.15 - s * 1.65 + 0.7) * 0.28) * bend * amp;
              const dy = (Math.cos(sec * 1.25 - s * 1.0) * 0.30 - Math.abs(sway) * 0.12) * bend * amp;
              return [x + sway, y + dy];
            }}));
          }}
          wasActiveMicro = smokeActive;
        }}

        if (fixedAnimSec === null && active) {{
          rafId = requestAnimationFrame(tick);
        }}
      }}

      rafId = requestAnimationFrame(tick);
    }})();
  </script>
</body>
</html>
'''


NATIVE_ASSETS_PATH = os.path.join(WALLPAPER_DIR, "native", "embedded_assets.h")
INDEX_HTML_PATH = os.path.join(ROOT_DIR, "index.html")


def compress_raw_deflate(data: bytes) -> bytes:
    """Compress bytes using raw DEFLATE (RFC 1951, no zlib/gzip wrapper)."""
    comp = zlib.compressobj(level=9, method=zlib.DEFLATED, wbits=-15)
    return comp.compress(data) + comp.flush()


def format_c_byte_array(name: str, data: bytes) -> str:
    lines = [f"static const size_t {name}_len = {len(data)}u;", f"static const unsigned char {name}[] = {{"]
    for i in range(0, len(data), 16):
        chunk = data[i : i + 16]
        lines.append("    " + ", ".join(f"0x{b:02x}" for b in chunk) + ",")
    lines.append("};")
    return "\n".join(lines)


def build_embedded_assets_header(svg_markup: str, wallpaper_html: str) -> None:
    """Emit compressed shared SVG body and minimal shell fragments for native C++ host."""
    os.makedirs(os.path.dirname(NATIVE_ASSETS_PATH), exist_ok=True)
    with open(INDEX_HTML_PATH, "r", encoding="utf-8") as f:
        index_html = f.read()

    # Split index.html around raw scene.svg
    svg_start = index_html.find("<svg")
    svg_end = index_html.find("</svg>", svg_start) + len("</svg>")
    if svg_start < 0 or svg_end < len("</svg>") or index_html[svg_start:svg_end] != svg_markup:
        raise ValueError("index.html does not contain verbatim scene.svg")

    svg_open_end = svg_markup.find(">") + 1
    orig_svg_open = svg_markup[:svg_open_end].encode("utf-8")
    shared_svg_body = svg_markup[svg_open_end:].encode("utf-8")

    # Split wallpaper.html around its modified <svg...> opening tag + shared body
    wp_svg_start = wallpaper_html.find("<svg")
    wp_svg_open_end = wallpaper_html.find(">", wp_svg_start) + 1
    wp_body_end = wp_svg_open_end + len(shared_svg_body)
    if wallpaper_html[wp_svg_open_end:wp_body_end].encode("utf-8") != shared_svg_body:
        raise ValueError("wallpaper.html SVG inner body mismatch")

    wp_prefix = wallpaper_html[:wp_svg_open_end].encode("utf-8")
    wp_suffix = wallpaper_html[wp_body_end:].encode("utf-8")
    idx_prefix = index_html[:svg_start].encode("utf-8") + orig_svg_open
    idx_suffix = index_html[svg_end:].encode("utf-8")

    body_z = compress_raw_deflate(shared_svg_body)
    wp_prefix_z = compress_raw_deflate(wp_prefix)
    wp_suffix_z = compress_raw_deflate(wp_suffix)
    idx_prefix_z = compress_raw_deflate(idx_prefix)
    idx_suffix_z = compress_raw_deflate(idx_suffix)

    parts = [
        "// Auto-generated by build_wallpaper.py — do not edit manually.",
        "#pragma once",
        "#include <stddef.h>",
        "",
        f"static const size_t kSharedSvgBodyRawLen = {len(shared_svg_body)}u;",
        f"static const size_t kWpPrefixRawLen = {len(wp_prefix)}u;",
        f"static const size_t kWpSuffixRawLen = {len(wp_suffix)}u;",
        f"static const size_t kIdxPrefixRawLen = {len(idx_prefix)}u;",
        f"static const size_t kIdxSuffixRawLen = {len(idx_suffix)}u;",
        "",
        format_c_byte_array("kSharedSvgBodyZ", body_z),
        "",
        format_c_byte_array("kWpPrefixZ", wp_prefix_z),
        "",
        format_c_byte_array("kWpSuffixZ", wp_suffix_z),
        "",
        format_c_byte_array("kIdxPrefixZ", idx_prefix_z),
        "",
        format_c_byte_array("kIdxSuffixZ", idx_suffix_z),
        "",
    ]
    with open(NATIVE_ASSETS_PATH, "w", encoding="utf-8") as f:
        f.write("\n".join(parts))

    total_z = len(body_z) + len(wp_prefix_z) + len(wp_suffix_z) + len(idx_prefix_z) + len(idx_suffix_z)
    print(f"Generated {NATIVE_ASSETS_PATH} (compressed HTML+SVG payload: {total_z:,} bytes)")


def main() -> None:
    os.makedirs(WALLPAPER_DIR, exist_ok=True)
    with open(SCENE_SVG_PATH, "r", encoding="utf-8") as f:
        svg_markup = f.read()
    html = build_wallpaper_html(svg_markup)
    with open(WALLPAPER_HTML_PATH, "w", encoding="utf-8") as f:
        f.write(html)
    build_ico(ICO_PATH)
    build_embedded_assets_header(svg_markup, html)
    print(f"Generated {WALLPAPER_HTML_PATH} ({len(html):,} chars)")
    print(f"Generated {ICO_PATH} ({os.path.getsize(ICO_PATH):,} bytes)")


if __name__ == "__main__":
    main()
