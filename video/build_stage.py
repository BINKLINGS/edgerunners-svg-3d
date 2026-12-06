"""
Builds the self-contained 1920x1080 deterministic showcase stage (video_stage.html)
for the Edgerunners SVG 3D live wallpaper video.
"""
import base64
import io
import os
from PIL import Image

VIDEO_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(VIDEO_DIR)
SCENE_SVG_PATH = os.path.join(ROOT_DIR, "scene.svg")
ORIG_IMG_PATH = os.environ.get("EDGERUNNERS_ORIG_IMAGE", os.path.join(ROOT_DIR, "reference", "original.jpg"))
APP_ICO_PATH = os.path.join(ROOT_DIR, "wallpaper", "app.ico")
OUT_HTML_PATH = os.path.join(VIDEO_DIR, "video_stage.html")


def encode_file_b64(path: str) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def encode_ico_png_b64(ico_path: str, size: int = 64) -> str:
    with Image.open(ico_path) as img:
        img = img.convert("RGBA")
        if img.size != (size, size):
            img = img.resize((size, size), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return base64.b64encode(buf.getvalue()).decode("ascii")


def prepare_inline_svg(svg_path: str) -> str:
    with open(svg_path, "r", encoding="utf-8") as f:
        raw = f.read().strip()
    if raw.startswith("<?xml"):
        idx = raw.find(">")
        if idx != -1:
            raw = raw[idx + 1 :].strip()
    raw = raw.replace(
        "<svg ",
        '<svg id="scene-svg" ',
        1,
    )
    return raw


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=1920, height=1080, initial-scale=1.0" />
  <title>Gemini 4 Neon 用 SVG 1:1 还原边缘行者动态壁纸</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    html, body {
      width: 1920px;
      height: 1080px;
      overflow: hidden;
      background: #001138;
      font-family: "Noto Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif;
      color: #f4f8ff;
      -webkit-font-smoothing: antialiased;
      user-select: none;
    }

    #viewport {
      position: relative;
      width: 1920px;
      height: 1080px;
      overflow: hidden;
      background: #001138;
    }

    /* Full-bleed crisp SVG artwork */
    #scene-svg {
      position: absolute;
      inset: 0;
      width: 1920px;
      height: 1080px;
      display: block;
      shape-rendering: geometricPrecision;
    }

    #glint-overlay {
      position: absolute;
      inset: 0;
      pointer-events: none;
      mix-blend-mode: screen;
      opacity: 1;
    }

    /* 1:1 Original photo A/B wipe layer */
    #ab-orig-wrap {
      position: absolute;
      inset: 0;
      pointer-events: none;
      opacity: 0;
      clip-path: inset(0 100% 0 0);
      will-change: clip-path;
    }
    #ab-orig-wrap img {
      width: 1920px;
      height: 1080px;
      display: block;
      object-fit: cover;
    }

    #ab-divider {
      position: absolute;
      top: 0;
      bottom: 0;
      left: 0;
      width: 2px;
      background: rgba(255, 255, 255, 0.92);
      box-shadow: 0 0 12px rgba(0, 0, 0, 0.55);
      pointer-events: none;
      opacity: 0;
      transform: translateX(-1px);
    }

    .ab-tag {
      position: absolute;
      top: 28px;
      font-size: 14px;
      font-weight: 500;
      letter-spacing: 0.04em;
      color: rgba(245, 250, 255, 0.92);
      background: rgba(6, 12, 26, 0.62);
      backdrop-filter: blur(8px);
      padding: 6px 12px;
      border-radius: 6px;
      border: 1px solid rgba(255, 255, 255, 0.14);
      pointer-events: none;
      opacity: 0;
      white-space: nowrap;
    }
    .mono {
      font-family: "Cascadia Code", "Consolas", "Noto Sans SC", monospace;
    }

    /* Quiet cinematic bottom-left scrim for opening title */
    #title-scrim {
      position: absolute;
      left: 0;
      right: 0;
      bottom: 0;
      height: 300px;
      background: linear-gradient(to top, rgba(2, 6, 18, 0.78) 0%, rgba(2, 6, 18, 0.36) 52%, rgba(2, 6, 18, 0) 100%);
      pointer-events: none;
      opacity: 0;
    }

    #opening-title {
      position: absolute;
      left: 64px;
      bottom: 60px;
      pointer-events: none;
      opacity: 0;
      transform: translateY(10px);
    }
    #opening-title h1 {
      font-size: 34px;
      font-weight: 600;
      letter-spacing: 0.015em;
      line-height: 1.32;
      color: rgba(250, 253, 255, 0.98);
      text-shadow: 0 2px 18px rgba(0, 0, 0, 0.65);
    }
    #opening-title .sub {
      margin-top: 8px;
      font-size: 14px;
      font-weight: 400;
      letter-spacing: 0.05em;
      color: rgba(200, 228, 255, 0.80);
      text-shadow: 0 1px 10px rgba(0, 0, 0, 0.7);
    }

    /* Subtle top-left layer step label for Shot 4 */
    #layer-badge {
      position: absolute;
      left: 44px;
      top: 36px;
      font-size: 14px;
      font-weight: 500;
      letter-spacing: 0.04em;
      color: rgba(232, 244, 255, 0.9);
      background: rgba(4, 10, 24, 0.56);
      padding: 6px 13px;
      border-radius: 6px;
      border: 1px solid rgba(255, 255, 255, 0.12);
      text-shadow: 0 1px 6px rgba(0, 0, 0, 0.55);
      pointer-events: none;
      opacity: 0;
    }

    /* Shot 5: Authentic Windows 11 Desktop Overlay */
    #win-desktop {
      position: absolute;
      inset: 0;
      pointer-events: none;
      opacity: 0;
    }

    #desktop-icons {
      position: absolute;
      left: 18px;
      top: 22px;
      display: flex;
      flex-direction: column;
      gap: 18px;
    }
    .d-icon {
      width: 98px;
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      gap: 6px;
      padding: 6px 4px;
      border-radius: 5px;
    }
    .d-icon.selected {
      background: rgba(255, 255, 255, 0.11);
      box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.18);
    }
    .d-icon img, .d-icon svg {
      width: 44px;
      height: 44px;
      filter: drop-shadow(0 2px 6px rgba(0, 0, 0, 0.55));
    }
    .d-icon span {
      font-size: 11.5px;
      line-height: 1.25;
      color: #ffffff;
      text-shadow: 0 1px 4px rgba(0, 0, 0, 0.95), 0 0 2px rgba(0, 0, 0, 0.95);
      overflow-wrap: break-word;
    }

    /* Clean Windows 11 dark-mode file info popover card */
    #file-card {
      position: absolute;
      right: 34px;
      bottom: 72px;
      width: 396px;
      padding: 16px 18px;
      border-radius: 10px;
      background: rgba(22, 27, 38, 0.86);
      backdrop-filter: blur(22px);
      border: 1px solid rgba(255, 255, 255, 0.12);
      box-shadow: 0 14px 36px rgba(0, 0, 0, 0.45);
      opacity: 0;
      transform: translateY(10px);
    }
    #file-card .fc-head {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    #file-card .fc-head img {
      width: 38px;
      height: 38px;
      border-radius: 6px;
    }
    #file-card .fc-name {
      font-size: 14px;
      font-weight: 600;
      color: #f4f7fc;
    }
    #file-card .fc-size {
      margin-top: 2px;
      font-size: 12.5px;
      color: #8fd4ff;
    }
    #file-card .fc-meta {
      margin-top: 11px;
      padding-top: 10px;
      border-top: 1px solid rgba(255, 255, 255, 0.09);
      font-size: 12.5px;
      color: rgba(226, 236, 248, 0.84);
      letter-spacing: 0.015em;
    }

    /* Authentic Windows 11 Taskbar */
    #win-taskbar {
      position: absolute;
      left: 0;
      right: 0;
      bottom: 0;
      height: 48px;
      background: rgba(14, 20, 34, 0.78);
      backdrop-filter: blur(24px);
      border-top: 1px solid rgba(255, 255, 255, 0.10);
      display: flex;
      align-items: center;
      justify-content: center;
      transform: translateY(52px);
    }
    .tb-center {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .tb-btn {
      width: 38px;
      height: 38px;
      border-radius: 6px;
      display: flex;
      align-items: center;
      justify-content: center;
    }
    .tb-btn.active {
      background: rgba(255, 255, 255, 0.08);
      position: relative;
    }
    .tb-btn.active::after {
      content: "";
      position: absolute;
      bottom: 2px;
      width: 14px;
      height: 2.5px;
      border-radius: 2px;
      background: #60cdff;
    }
    .tb-tray {
      position: absolute;
      right: 14px;
      top: 0;
      bottom: 0;
      display: flex;
      align-items: center;
      gap: 12px;
      font-size: 12px;
      color: rgba(244, 248, 255, 0.92);
    }
    .tb-tray img.app-tray {
      width: 18px;
      height: 18px;
      border-radius: 3px;
    }
    .tb-clock {
      display: flex;
      flex-direction: column;
      align-items: flex-end;
      line-height: 1.18;
      font-size: 11.5px;
    }

    /* Subtle vlog-style subtitles over delicate bottom vignette */
    #sub-scrim {
      position: absolute;
      left: 0;
      right: 0;
      bottom: 0;
      height: 160px;
      background: linear-gradient(to top, rgba(2, 6, 16, 0.64) 0%, rgba(2, 6, 16, 0.22) 55%, rgba(2, 6, 16, 0) 100%);
      pointer-events: none;
      opacity: 0;
    }
    #subtitle {
      position: absolute;
      left: 50%;
      bottom: 40px;
      transform: translateX(-50%);
      font-size: 24px;
      font-weight: 500;
      letter-spacing: 0.02em;
      color: rgba(246, 250, 255, 0.96);
      text-shadow: 0 2px 10px rgba(0, 0, 0, 0.90), 0 0 3px rgba(0, 0, 0, 0.85);
      white-space: nowrap;
      pointer-events: none;
      opacity: 0;
    }

    /* Minimal Outro */
    #outro {
      position: absolute;
      left: 0;
      right: 0;
      bottom: 78px;
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      pointer-events: none;
      opacity: 0;
    }
    #outro .outro-title {
      font-size: 30px;
      font-weight: 600;
      letter-spacing: 0.02em;
      color: rgba(250, 253, 255, 0.98);
      text-shadow: 0 2px 16px rgba(0, 0, 0, 0.72);
    }
    #outro .outro-sub {
      margin-top: 9px;
      font-size: 14.5px;
      letter-spacing: 0.04em;
      color: rgba(204, 230, 255, 0.84);
      text-shadow: 0 1px 10px rgba(0, 0, 0, 0.72);
    }

    /* Realistic Windows Arrow Cursor */
    #win-cursor {
      position: absolute;
      left: 0;
      top: 0;
      width: 28px;
      height: 36px;
      pointer-events: none;
      opacity: 0;
      filter: drop-shadow(0 2px 4px rgba(0, 0, 0, 0.55));
      will-change: transform, opacity;
    }

    /* Subtle fade curtain at start and end */
    #fade-curtain {
      position: absolute;
      inset: 0;
      background: #020818;
      pointer-events: none;
      opacity: 1;
    }
  </style>
</head>
<body>
  <div id="viewport">
    __INLINE_SVG__
    <div id="glint-overlay"></div>

    <!-- Shot 3: 1:1 Original Photo Overlay for A/B Wipe -->
    <div id="ab-orig-wrap">
      <img src="data:image/jpeg;base64,__ORIG_IMG_B64__" alt="Original Reference" />
    </div>
    <div id="ab-divider"></div>
    <div id="ab-tag-orig" class="ab-tag mono">原图 1024×576</div>
    <div id="ab-tag-svg" class="ab-tag mono">SVG 还原</div>

    <!-- Shot 4: Layer Build Tag -->
    <div id="layer-badge" class="mono"></div>

    <!-- Shot 5: Authentic Windows 11 Desktop UI -->
    <div id="win-desktop">
      <div id="desktop-icons">
        <div class="d-icon">
          <svg viewBox="0 0 48 48" fill="none">
            <rect x="6" y="10" width="36" height="24" rx="2.5" fill="#1e64c8" stroke="#8cd4ff" stroke-width="1.6"/>
            <rect x="9" y="13" width="30" height="18" rx="1" fill="#3da4ff"/>
            <path d="M18 34h12l2 4H16l2-4z" fill="#9fb6cc"/>
            <rect x="13" y="38" width="22" height="2.2" rx="1" fill="#c7d8e8"/>
          </svg>
          <span>此电脑</span>
        </div>
        <div class="d-icon">
          <svg viewBox="0 0 48 48" fill="none">
            <path d="M14 14h20l-2.2 24a2 2 0 0 1-2 1.8H18.2a2 2 0 0 1-2-1.8L14 14z" fill="#c4d6e8" fill-opacity="0.88" stroke="#e4f0fa" stroke-width="1.4"/>
            <path d="M12 12h24" stroke="#e4f0fa" stroke-width="2.2" stroke-linecap="round"/>
            <path d="M20 9.5h8" stroke="#e4f0fa" stroke-width="2" stroke-linecap="round"/>
            <path d="M20 19v14M24 19v14M28 19v14" stroke="#6d89a6" stroke-width="1.6" stroke-linecap="round"/>
          </svg>
          <span>回收站</span>
        </div>
        <div class="d-icon selected">
          <img src="data:image/png;base64,__APP_ICON_B64__" alt="App Icon" />
          <span>Edgerunners<br/>Wallpaper.exe</span>
        </div>
      </div>

      <div id="file-card">
        <div class="fc-head">
          <img src="data:image/png;base64,__APP_ICON_B64__" alt="App Icon" />
          <div>
            <div class="fc-name mono">EdgerunnersWallpaper.exe</div>
            <div class="fc-size mono">527 KB (0.51 MB)</div>
          </div>
        </div>
        <div class="fc-meta">纯 Win32 C++ 单文件 · 零运行库依赖 · 鼠标实时视差</div>
      </div>

      <div id="win-taskbar">
        <div class="tb-center">
          <!-- Start icon -->
          <div class="tb-btn">
            <svg width="20" height="20" viewBox="0 0 24 24">
              <rect x="2" y="2" width="9.2" height="9.2" rx="1" fill="#4cc2ff"/>
              <rect x="12.8" y="2" width="9.2" height="9.2" rx="1" fill="#4cc2ff"/>
              <rect x="2" y="12.8" width="9.2" height="9.2" rx="1" fill="#0091eb"/>
              <rect x="12.8" y="12.8" width="9.2" height="9.2" rx="1" fill="#0091eb"/>
            </svg>
          </div>
          <!-- Search icon -->
          <div class="tb-btn">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#dbe7f3" stroke-width="2" stroke-linecap="round">
              <circle cx="11" cy="11" r="6.8"/>
              <path d="M16.2 16.2L20.5 20.5"/>
            </svg>
          </div>
          <!-- Explorer icon -->
          <div class="tb-btn">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none">
              <path d="M3 6.5A1.5 1.5 0 0 1 4.5 5h4.3l1.8 2H19.5A1.5 1.5 0 0 1 21 8.5v9A1.5 1.5 0 0 1 19.5 19h-15A1.5 1.5 0 0 1 3 17.5v-11z" fill="#f7c752"/>
              <rect x="3" y="9" width="18" height="10" rx="1.4" fill="#ffd970"/>
            </svg>
          </div>
          <!-- Active app -->
          <div class="tb-btn active">
            <img src="data:image/png;base64,__APP_ICON_B64__" width="20" height="20" style="border-radius:3px" alt="" />
          </div>
        </div>
        <div class="tb-tray">
          <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="rgba(235,242,250,0.75)" stroke-width="1.8" stroke-linecap="round">
            <path d="M4 10l4-4 4 4"/>
          </svg>
          <img class="app-tray" src="data:image/png;base64,__APP_ICON_B64__" alt="" />
          <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#e4eef8" stroke-width="1.8" stroke-linecap="round">
            <path d="M3 10v4h4l5 4V6L7 10H3z"/>
            <path d="M16.5 8.5a5 5 0 0 1 0 7"/>
          </svg>
          <div class="tb-clock">
            <span>12:50</span>
            <span>2026/12/06</span>
          </div>
        </div>
      </div>
    </div>

    <!-- Scrims & Editorial Overlays -->
    <div id="title-scrim"></div>
    <div id="opening-title">
      <h1>Gemini 4 Neon 用 SVG 1:1 还原边缘行者动态壁纸</h1>
      <div class="sub mono">纯矢量分层 · 10层物理景深 · 0.51 MB 原生壁纸</div>
    </div>

    <div id="sub-scrim"></div>
    <div id="subtitle"></div>

    <div id="outro">
      <div class="outro-title">Gemini 4 Neon 用 SVG 1:1 还原边缘行者动态壁纸</div>
      <div class="outro-sub mono">scene.svg (306 KB)  ·  EdgerunnersWallpaper.exe (0.51 MB)</div>
    </div>

    <!-- Realistic Windows Arrow Cursor -->
    <svg id="win-cursor" viewBox="0 0 28 36" fill="none">
      <path d="M2.2 2.2 L2.2 27.6 L8.6 21.4 L13.4 31.8 L17.3 30.0 L12.5 19.6 L21.4 19.6 Z"
            fill="#ffffff" stroke="#0d111a" stroke-width="1.9" stroke-linejoin="round"/>
    </svg>

    <div id="fade-curtain"></div>
  </div>

  <script>
    (() => {
      const FPS = 60;
      const TOTAL_SEC = 34.5;
      const TOTAL_FRAMES = Math.round(TOTAL_SEC * FPS); // 2070

      const svg = document.getElementById('scene-svg');
      const glint = document.getElementById('glint-overlay');
      const abOrigWrap = document.getElementById('ab-orig-wrap');
      const abDivider = document.getElementById('ab-divider');
      const abTagOrig = document.getElementById('ab-tag-orig');
      const abTagSvg = document.getElementById('ab-tag-svg');
      const titleScrim = document.getElementById('title-scrim');
      const openingTitle = document.getElementById('opening-title');
      const layerBadge = document.getElementById('layer-badge');
      const winDesktop = document.getElementById('win-desktop');
      const winTaskbar = document.getElementById('win-taskbar');
      const fileCard = document.getElementById('file-card');
      const subScrim = document.getElementById('sub-scrim');
      const subtitleEl = document.getElementById('subtitle');
      const outroEl = document.getElementById('outro');
      const winCursor = document.getElementById('win-cursor');
      const fadeCurtain = document.getElementById('fade-curtain');

      // Depth parallax layers (exact match to index.html)
      const layers = Array.from(document.querySelectorAll('#scene-svg [data-dx]')).map(el => ({
        el,
        dx: parseFloat(el.dataset.dx || '0'),
        dy: parseFloat(el.dataset.dy || '0')
      }));

      // Individual layer refs for Shot 4 physical assembly (window-world sits inside layer-window-portal!)
      const gCityFar = document.getElementById('layer-city-far');
      const gCityDeepMid = document.getElementById('layer-city-deepmid');
      const gCityMid = document.getElementById('layer-city-mid');
      const gCityNear = document.getElementById('layer-city-near');
      const gGlassSheen = document.getElementById('layer-glass-sheen');
      const gWindowPortal = document.getElementById('layer-window-portal');
      const windowFrameChildren = gWindowPortal
        ? Array.from(gWindowPortal.children).filter(el => el.id !== 'window-world')
        : [];
      const gPillows = document.getElementById('layer-pillows');
      const gLucy = document.getElementById('layer-lucy');
      const gSofa = document.getElementById('layer-sofa-armrest');
      const gDavid = document.getElementById('layer-david');
      const gFgProps = document.getElementById('layer-fg-props');

      // Micro-animation path parser (exact match to index.html)
      function parsePairs(d) {
        const tokens = [];
        const re = /(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/g;
        let last = 0, m;
        while ((m = re.exec(d)) !== null) {
          tokens.push({ pre: d.slice(last, m.index), x: parseFloat(m[1]), y: parseFloat(m[2]) });
          last = re.lastIndex;
        }
        return { tokens, tail: d.slice(last) };
      }
      function renderPairs(parsed, fn) {
        let out = '';
        for (let i = 0; i < parsed.tokens.length; i++) {
          const p = parsed.tokens[i];
          const pt = fn(p.x, p.y);
          out += p.pre + pt[0].toFixed(2) + ',' + pt[1].toFixed(2);
        }
        return out + parsed.tail;
      }
      function collectPaths(ids) {
        return ids.map(id => document.getElementById(id)).filter(Boolean).map(el => ({
          el,
          parsed: parsePairs(el.getAttribute('d') || '')
        }));
      }
      const smokePaths = collectPaths(['lh_smoke_glow', 'lh_smoke_core', 'lh_smoke_branch']);
      const smokeGlowEl = document.getElementById('lh_smoke_glow');
      const hairPaths = collectPaths([
        'lh_color_lock_base',
        'lh_color_lock_ribbon',
        'lh_color_lock_hi',
        'lh_color_lock_cyan_edge',
        'lh_color_lock_shadow'
      ]);

      // Math & Easing helpers
      const clamp01 = v => Math.max(0, Math.min(1, v));
      const lerp = (a, b, t) => a + (b - a) * t;
      const smoothstep = (e0, e1, x) => {
        const t = clamp01((x - e0) / (e1 - e0));
        return t * t * (3 - 2 * t);
      };
      const easeOutCubic = t => 1 - Math.pow(1 - clamp01(t), 3);
      const easeInOutCubic = t => {
        t = clamp01(t);
        return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
      };
      function fadeWindow(t, start, end, fi = 0.25, fo = 0.25) {
        if (t < start || t > end) return 0;
        const a = fi > 0 ? smoothstep(start, start + fi, t) : 1;
        const b = fo > 0 ? 1 - smoothstep(end - fo, end, t) : 1;
        return Math.min(a, b);
      }

      // Evaluate piecewise keyframed path with cubic ease-in-out segments
      function evalPath(keys, t) {
        if (t <= keys[0][0]) return [keys[0][1], keys[0][2]];
        for (let i = 0; i < keys.length - 1; i++) {
          const [t0, x0, y0] = keys[i];
          const [t1, x1, y1] = keys[i + 1];
          if (t <= t1) {
            const p = easeInOutCubic((t - t0) / Math.max(1e-6, t1 - t0));
            return [lerp(x0, x1, p), lerp(y0, y1, p)];
          }
        }
        const last = keys[keys.length - 1];
        return [last[1], last[2]];
      }

      // Organic human cursor tracks (in 1920x1080 pixel coordinates)
      const cursorShot2 = [
        [5.40, 1480, 1020],
        [6.15, 1180, 560],
        [7.15, 430, 310],   // explore left Night City billboards
        [7.65, 455, 325],   // natural slight hover pause
        [9.00, 1510, 440],  // sweep across Lucy & cyan pillows
        [9.70, 1475, 480],  // gentle vertical tilt
        [10.85, 980, 620],  // settle toward David
        [11.45, 960, 540]
      ];
      const cursorShot4 = [
        [22.25, 1450, 920],
        [22.75, 360, 510],  // bold left swing showing David moving cleanly over Lucy
        [23.75, 1590, 500], // bold right swing
        [24.65, 970, 550],  // return near center
        [25.00, 960, 540]
      ];
      const cursorShot5 = [
        [25.00, 960, 540],
        [25.95, 220, 310],  // glance near EdgerunnersWallpaper.exe icon
        [26.75, 260, 330],
        [28.10, 1520, 420], // sweep right to trigger live desktop wallpaper parallax
        [29.30, 520, 580],  // sweep left across sofa/foreground
        [30.55, 1180, 500],
        [31.20, 980, 530]
      ];

      function getPointerAndIntensity(t) {
        // Returns { hasCursor, cx, cy, cursorOpacity, pointerActive, tx, ty, intensity }
        if (t < 5.5) {
          // Shot 1: peaceful ambient drift
          return {
            hasCursor: false, cx: 960, cy: 540, cursorOpacity: 0,
            pointerActive: false,
            tx: Math.sin(t * 0.80) * 0.36,
            ty: Math.cos(t * 0.58) * 0.16,
            intensity: 0.92
          };
        }
        if (t < 11.5) {
          // Shot 2: natural mouse parallax exploration
          const [cx, cy] = evalPath(cursorShot2, t);
          const op = smoothstep(5.50, 5.85, t) * (1 - smoothstep(11.10, 11.45, t));
          const activeMix = 1 - smoothstep(10.90, 11.45, t);
          const nx = ((cx / 1920) * 2 - 1) * activeMix;
          const ny = ((cy / 1080) * 2 - 1) * activeMix;
          return {
            hasCursor: true, cx, cy, cursorOpacity: op,
            pointerActive: true, tx: nx, ty: ny, intensity: 1.15
          };
        }
        if (t < 22.3) {
          // Shot 3 + first half of Shot 4: dead-locked 0,0 for 1:1 A/B wipe, zoom & clean assembly
          return {
            hasCursor: false, cx: 960, cy: 540, cursorOpacity: 0,
            pointerActive: true, tx: 0, ty: 0, intensity: 1.0
          };
        }
        if (t < 25.0) {
          // Second half of Shot 4: bold parallax proving occluded body integrity
          const [cx, cy] = evalPath(cursorShot4, t);
          const op = smoothstep(22.30, 22.60, t);
          const nx = (cx / 1920) * 2 - 1;
          const ny = (cy / 1080) * 2 - 1;
          return {
            hasCursor: true, cx, cy, cursorOpacity: op,
            pointerActive: true, tx: nx, ty: ny, intensity: 1.28
          };
        }
        if (t < 31.2) {
          // Shot 5: real desktop wallpaper reacting live to desktop cursor
          const [cx, cy] = evalPath(cursorShot5, t);
          const op = 1 - smoothstep(30.85, 31.20, t);
          const nx = (cx / 1920) * 2 - 1;
          const ny = (cy / 1080) * 2 - 1;
          return {
            hasCursor: true, cx, cy, cursorOpacity: op,
            pointerActive: true, tx: nx, ty: ny, intensity: 1.12
          };
        }
        // Shot 6: gentle ambient return
        return {
          hasCursor: false, cx: 960, cy: 540, cursorOpacity: 0,
          pointerActive: false,
          tx: Math.sin(t * 0.72) * 0.28,
          ty: Math.cos(t * 0.52) * 0.12,
          intensity: 0.90
        };
      }

      // Pre-simulate exact 60fps spring trajectory across all 2070 frames for zero-jitter frame random access
      const frameStates = new Array(TOTAL_FRAMES);
      {
        let curX = 0, curY = 0;
        for (let f = 0; f < TOTAL_FRAMES; f++) {
          const t = f / FPS;
          const st = getPointerAndIntensity(t);
          if (t >= 11.5 && t < 18.2) {
            // Settle swiftly to exact 1:1 alignment for A/B wipe
            curX += (0 - curX) * 0.24;
            curY += (0 - curY) * 0.24;
            if (Math.abs(curX) < 0.0008) curX = 0;
            if (Math.abs(curY) < 0.0008) curY = 0;
          } else {
            curX += (st.tx - curX) * 0.088;
            curY += (st.ty - curY) * 0.088;
          }
          frameStates[f] = {
            t,
            curX,
            curY,
            intensity: st.intensity,
            hasCursor: st.hasCursor,
            cx: st.cx,
            cy: st.cy,
            cursorOpacity: st.cursorOpacity
          };
        }
      }

      // Subtitle cue list
      const SUBTITLES = [
        { s: 5.7, e: 8.3, text: "这是一帧完全用 SVG 矢量写出来的《边缘行者》动态场景" },
        { s: 8.5, e: 11.3, text: "鼠标轻轻一晃，沙发、人物和窗外夜之城各有各的视差" },
        { s: 11.8, e: 14.7, text: "拉一条对比线看看——构图、光影和发丝基本 1:1 对齐" },
        { s: 15.1, e: 17.8, text: "放大看细节，烟雾和发丝都在动，矢量线条怎么放大都不糊" },
        { s: 18.3, e: 21.8, text: "背后拆了 10 层物理景深，连露西被大卫挡住的身体都补全了" },
        { s: 22.2, e: 24.8, text: "所以视角怎么晃，人物之间都有真实的遮挡关系，不会穿帮" },
        { s: 25.3, e: 28.2, text: "最后用纯 Win32 C++ 封成了单文件动态壁纸，只有 0.51 MB" },
        { s: 28.4, e: 31.0, text: "不用装任何运行库，双击直接嵌进桌面，跟着鼠标实时互动" }
      ];

      function setGroupReveal(el, t, start, dur = 0.45, offsetY = 12) {
        if (!el) return;
        const p = smoothstep(start, start + dur, t);
        el.style.opacity = p.toFixed(3);
        return (1 - easeOutCubic(p)) * offsetY;
      }

      function applyFrame(frameIdx) {
        const idx = Math.max(0, Math.min(TOTAL_FRAMES - 1, frameIdx | 0));
        const st = frameStates[idx];
        const t = st.t;
        const curX = st.curX;
        const curY = st.curY;
        const intensity = st.intensity;

        // 1. Ambient glint highlight
        const gx = 50 + curX * 34;
        const gy = 38 + curY * 20;
        const mx = 50 - curX * 26;
        glint.style.background =
          `radial-gradient(circle at ${gx.toFixed(1)}% ${gy.toFixed(1)}%, rgba(120, 248, 255, 0.085), transparent 52%), ` +
          `radial-gradient(circle at ${mx.toFixed(1)}% 88%, rgba(255, 76, 184, 0.045), transparent 46%)`;

        // 2. Micro animations (exact math from index.html)
        const sec = t;
        for (const sp of smokePaths) {
          sp.el.setAttribute('d', renderPairs(sp.parsed, (x, y) => {
            const u = Math.max(0, (348.0 - y) / 153.5);
            if (u <= 0.001) return [x, y];
            const env = Math.pow(u, 1.38);
            const wave = (Math.sin(u * 5.0 - sec * 1.55) * 2.55 + Math.sin(u * 8.6 - sec * 2.35 + 1.1) * 0.78) * env;
            const lift = Math.cos(u * 4.2 - sec * 1.35) * 0.75 * env;
            const breeze = -curX * 2.2 * intensity * env;
            return [x + wave + breeze, y + lift];
          }));
        }
        if (smokeGlowEl) {
          smokeGlowEl.setAttribute('opacity', (0.42 + Math.sin(sec * 1.45) * 0.045).toFixed(3));
        }
        for (const hp of hairPaths) {
          hp.el.setAttribute('d', renderPairs(hp.parsed, (x, y) => {
            const s = Math.max(0, Math.min(1, ((614.0 - x) * 0.55 + (y - 291.0) * 0.85) / 56.0));
            if (s <= 0.04) return [x, y];
            const bend = Math.pow(s, 1.95);
            const sway = (Math.sin(sec * 1.25 - s * 1.15) * 1.15 + Math.sin(sec * 2.15 - s * 1.65 + 0.7) * 0.28) * bend;
            const dy = (Math.cos(sec * 1.25 - s * 1.0) * 0.30 - Math.abs(sway) * 0.12) * bend;
            return [x + sway, y + dy];
          }));
        }

        // 3. Shot 4 Layer Reveal State & Parallax transforms
        let layerOffsetY = new Map();
        if (t >= 18.0 && t < 22.6) {
          // Fade out rapidly 18.0 -> 18.28 then build step by step
          if (t < 18.30) {
            const fadeOut = 1 - smoothstep(18.0, 18.28, t);
            for (const item of layers) {
              if (item.el.id === 'layer-window-portal') {
                item.el.style.opacity = '1';
                for (const wf of windowFrameChildren) wf.style.opacity = fadeOut.toFixed(3);
              } else {
                item.el.style.opacity = fadeOut.toFixed(3);
              }
            }
          } else {
            gWindowPortal.style.opacity = '1';
            layerOffsetY.set(gCityFar, setGroupReveal(gCityFar, t, 18.30, 0.45, 10));
            layerOffsetY.set(gCityDeepMid, setGroupReveal(gCityDeepMid, t, 18.42, 0.42, 10));

            layerOffsetY.set(gCityMid, setGroupReveal(gCityMid, t, 19.00, 0.45, 10));
            layerOffsetY.set(gCityNear, setGroupReveal(gCityNear, t, 19.12, 0.45, 10));
            layerOffsetY.set(gGlassSheen, setGroupReveal(gGlassSheen, t, 19.20, 0.40, 0));

            const winP = smoothstep(19.70, 20.15, t);
            for (const wf of windowFrameChildren) wf.style.opacity = winP.toFixed(3);
            layerOffsetY.set(gPillows, setGroupReveal(gPillows, t, 19.82, 0.45, 12));

            // Lucy standalone (hold cleanly for 1.3s so occluded torso & legs are showcased)
            layerOffsetY.set(gLucy, setGroupReveal(gLucy, t, 20.40, 0.48, 12));

            layerOffsetY.set(gSofa, setGroupReveal(gSofa, t, 21.70, 0.45, 14));
            layerOffsetY.set(gDavid, setGroupReveal(gDavid, t, 21.82, 0.45, 14));
            layerOffsetY.set(gFgProps, setGroupReveal(gFgProps, t, 21.94, 0.45, 16));
          }
        } else {
          for (const item of layers) item.el.style.opacity = '1';
          for (const wf of windowFrameChildren) wf.style.opacity = '1';
        }

        const maxShiftX = 21.0 * intensity;
        const maxShiftY = 9.0 * intensity;
        for (const item of layers) {
          const txPx = -curX * item.dx * maxShiftX;
          const extraY = layerOffsetY.get(item.el) || 0;
          const tyPx = -curY * item.dy * maxShiftY + extraY;
          item.el.setAttribute('transform', `translate(${txPx.toFixed(2)}, ${tyPx.toFixed(2)})`);
        }

        // Shot 4 corner step badge
        let badgeText = '';
        let badgeOp = 0;
        if (t >= 18.30 && t < 22.45) {
          if (t < 19.00) badgeText = '01 / 远景天际线';
          else if (t < 19.70) badgeText = '02 / 中近景霓虹与玻璃';
          else if (t < 20.40) badgeText = '03 / 窗框与抱枕';
          else if (t < 21.70) badgeText = '04 / 露西 · 完整补全遮挡身体';
          else badgeText = '05 / 沙发、大卫与前景酒瓶';
          badgeOp = fadeWindow(t, 18.30, 22.45, 0.22, 0.30);
        }
        layerBadge.textContent = badgeText;
        layerBadge.style.opacity = badgeOp.toFixed(3);

        // 4. Shot 3 SVG Zoom (15.0s -> 18.0s)
        let zoom = 1.0;
        if (t >= 15.0 && t <= 18.0) {
          if (t < 16.05) {
            zoom = lerp(1.0, 2.25, easeInOutCubic((t - 15.0) / 1.05));
          } else if (t <= 17.15) {
            zoom = 2.25;
          } else {
            zoom = lerp(2.25, 1.0, easeInOutCubic((t - 17.15) / 0.85));
          }
        }
        const vw = 1024 / zoom;
        const vh = 576 / zoom;
        // Center on David & Lucy's faces, smoke & hair (536, 292)
        const vx = (536 - vw / 2) * ((zoom - 1) / 1.25);
        const vy = (292 - vh / 2) * ((zoom - 1) / 1.25);
        svg.setAttribute('viewBox', `${vx.toFixed(3)} ${vy.toFixed(3)} ${vw.toFixed(3)} ${vh.toFixed(3)}`);

        // 5. Shot 3 1:1 A/B Wipe Comparison (12.0s -> 14.85s)
        if (t >= 11.95 && t <= 14.95) {
          let splitPct = 0; // 0 = full SVG, 100 = full orig
          if (t < 12.60) {
            splitPct = lerp(0, 62, easeInOutCubic((t - 12.00) / 0.60));
          } else if (t < 13.05) {
            splitPct = lerp(62, 52, easeInOutCubic((t - 12.60) / 0.45));
          } else if (t < 13.75) {
            splitPct = lerp(52, 82, easeInOutCubic((t - 13.05) / 0.70));
          } else if (t < 14.15) {
            splitPct = 82;
          } else {
            splitPct = lerp(82, 0, easeInOutCubic((t - 14.15) / 0.70));
          }
          const visOp = fadeWindow(t, 11.95, 14.95, 0.16, 0.16);
          const rightInset = Math.max(0, 100 - splitPct);
          abOrigWrap.style.opacity = visOp.toFixed(3);
          abOrigWrap.style.clipPath = `inset(0 ${rightInset.toFixed(2)}% 0 0)`;
          const divX = (splitPct / 100) * 1920;
          abDivider.style.opacity = (visOp * clamp01(splitPct / 4)).toFixed(3);
          abDivider.style.left = `${divX.toFixed(1)}px`;

          // Keep tags neatly placed on either side of divider with clamping
          const origLeft = Math.max(24, Math.min(divX - 148, 1920 - 300));
          const svgLeft = Math.min(1920 - 120, Math.max(divX + 16, 160));
          abTagOrig.style.left = `${origLeft.toFixed(1)}px`;
          abTagSvg.style.left = `${svgLeft.toFixed(1)}px`;
          abTagOrig.style.opacity = (visOp * smoothstep(10, 20, splitPct)).toFixed(3);
          abTagSvg.style.opacity = (visOp * smoothstep(92, 80, splitPct)).toFixed(3);
        } else {
          abOrigWrap.style.opacity = '0';
          abDivider.style.opacity = '0';
          abTagOrig.style.opacity = '0';
          abTagSvg.style.opacity = '0';
        }

        // 6. Shot 1 Editorial Opening Title (0.55s -> 4.75s)
        const titleOp = fadeWindow(t, 0.55, 4.75, 0.55, 0.65);
        const titleRise = (1 - easeOutCubic(smoothstep(0.55, 1.20, t))) * 12;
        titleScrim.style.opacity = titleOp.toFixed(3);
        openingTitle.style.opacity = titleOp.toFixed(3);
        openingTitle.style.transform = `translateY(${titleRise.toFixed(2)}px)`;

        // 7. Shot 5 Authentic Windows 11 Desktop Overlay (25.0s -> 31.2s)
        if (t >= 24.95 && t <= 31.30) {
          const deskIn = smoothstep(25.00, 25.55, t);
          const deskOut = 1 - smoothstep(30.80, 31.25, t);
          const deskOp = Math.min(deskIn, deskOut);
          winDesktop.style.opacity = deskOp.toFixed(3);

          const tbSlide = (1 - easeOutCubic(deskIn)) * 52 + (1 - deskOut) * 52;
          winTaskbar.style.transform = `translateY(${tbSlide.toFixed(2)}px)`;

          const cardOp = fadeWindow(t, 25.75, 30.85, 0.42, 0.40);
          const cardRise = (1 - easeOutCubic(smoothstep(25.75, 26.25, t))) * 10;
          fileCard.style.opacity = cardOp.toFixed(3);
          fileCard.style.transform = `translateY(${cardRise.toFixed(2)}px)`;
        } else {
          winDesktop.style.opacity = '0';
        }

        // 8. Shot 6 Quiet Outro (31.7s -> 34.1s)
        const outroOp = fadeWindow(t, 31.70, 34.25, 0.50, 0.45);
        titleScrim.style.opacity = Math.max(titleOp, outroOp * 0.92).toFixed(3);
        outroEl.style.opacity = outroOp.toFixed(3);

        // 9. Subtitles
        let activeSub = null;
        let subOp = 0;
        for (const cue of SUBTITLES) {
          if (t >= cue.s && t <= cue.e) {
            activeSub = cue.text;
            subOp = fadeWindow(t, cue.s, cue.e, 0.18, 0.22);
            break;
          }
        }
        subtitleEl.textContent = activeSub || '';
        subtitleEl.style.opacity = subOp.toFixed(3);
        subScrim.style.opacity = subOp.toFixed(3);
        // Lift slightly during Shot 5 so subtitles clear the 48px Windows taskbar cleanly
        const liftMix = smoothstep(24.95, 25.35, t) * (1 - smoothstep(31.05, 31.40, t));
        subtitleEl.style.bottom = `${lerp(40, 68, liftMix).toFixed(1)}px`;

        // 10. Windows Cursor
        if (st.hasCursor && st.cursorOpacity > 0.005) {
          winCursor.style.opacity = st.cursorOpacity.toFixed(3);
          winCursor.style.transform = `translate(${st.cx.toFixed(2)}px, ${st.cy.toFixed(2)}px)`;
        } else {
          winCursor.style.opacity = '0';
        }

        // 11. Subtle Start/End Vignette Curtain
        const inCurtain = 1 - smoothstep(0.0, 0.38, t);
        const outCurtain = smoothstep(33.90, 34.50, t);
        fadeCurtain.style.opacity = Math.max(inCurtain, outCurtain).toFixed(3);
      }

      window.TOTAL_FRAMES = TOTAL_FRAMES;
      window.FPS = FPS;
      window.renderFrame = function(frameIdx) {
        applyFrame(frameIdx);
        return new Promise(resolve => requestAnimationFrame(() => resolve(true)));
      };

      applyFrame(0);
      Promise.all([
        document.fonts ? document.fonts.ready : Promise.resolve(),
        new Promise(resolve => requestAnimationFrame(resolve))
      ]).then(() => {
        window.__stageReady = true;
      });
    })();
  </script>
</body>
</html>
"""


def main():
    if not os.path.exists(ORIG_IMG_PATH):
        raise FileNotFoundError(
            f"Original reference frame not found at {ORIG_IMG_PATH} for the 1:1 A/B wipe shot. "
            "Set EDGERUNNERS_ORIG_IMAGE or place the 1024x576 frame at reference/original.jpg."
        )
    os.makedirs(VIDEO_DIR, exist_ok=True)
    svg_markup = prepare_inline_svg(SCENE_SVG_PATH)
    orig_b64 = encode_file_b64(ORIG_IMG_PATH)
    ico_b64 = encode_ico_png_b64(APP_ICO_PATH, 64)

    html = (
        HTML_TEMPLATE.replace("__INLINE_SVG__", svg_markup)
        .replace("__ORIG_IMG_B64__", orig_b64)
        .replace("__APP_ICON_B64__", ico_b64)
    )
    with open(OUT_HTML_PATH, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Generated {OUT_HTML_PATH} ({len(html):,} chars)")


if __name__ == "__main__":
    main()
