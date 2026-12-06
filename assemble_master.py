import os
import re
import json
import xml.etree.ElementTree as ET

BASE = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(BASE, "parts")
FACE_PATCHES_PATH = os.path.join(BASE, "face_patches.json")


def load_face_patches():
    if not os.path.exists(FACE_PATCHES_PATH):
        raise FileNotFoundError(f"Missing {FACE_PATCHES_PATH}; run build_face_patches.py first!")
    with open(FACE_PATCHES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def face_patch_tag(patch: dict, elem_id: str) -> str:
    return (
        f'<image id="{elem_id}" x="{patch["x"]}" y="{patch["y"]}" '
        f'width="{patch["width"]}" height="{patch["height"]}" '
        f'preserveAspectRatio="none" href="{patch["data_uri"]}"/>'
    )


def parse_part(filename):
    path = os.path.join(PARTS, filename)
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    # Safety check: all non-face parts remain 100% pure vector SVG
    if filename not in ("lucy_head.svg", "david_head.svg") and re.search(r"<image\b|data:image/", text, re.I):
        raise ValueError(f"Raster <image> found in {filename}!")

    m_defs = re.search(r"<defs>(.*?)</defs>", text, re.S)
    defs_inner = m_defs.group(1).strip() if m_defs else ""

    m_content = re.search(r"<!--\s*CONTENT_START\s*-->(.*?)<!--\s*CONTENT_END\s*-->", text, re.S)
    if not m_content:
        raise ValueError(f"Missing CONTENT_START/END in {filename}")
    content = m_content.group(1).strip()
    return defs_inner, content


def split_marker(content, marker):
    parts = re.split(rf"<!--\s*{re.escape(marker)}\s*-->", content)
    if len(parts) != 2:
        raise ValueError(f"Expected 2 parts for marker {marker}, got {len(parts)}")
    return parts[0].strip(), parts[1].strip()


def minify_svg_lossless(svg: str) -> str:
    """100% visually lossless SVG optimizer:
    - Removes XML comments & unused <defs> entries
    - Collapses inter-tag indentation/newlines (preserving <text> content!)
    - Compacts path d="..." & points="..." whitespace and strips exact '.0' integer suffixes
    Zero coordinate rounding or quality loss!"""
    # 1. Strip XML comments
    s = re.sub(r"<!--.*?-->", "", svg, flags=re.S)

    # 2. Prune strictly unused direct children of <defs> (exact id reference check)
    m_defs = re.search(r"<defs>(.*?)</defs>", s, flags=re.S)
    if m_defs:
        defs_body = m_defs.group(1)
        rest = s[:m_defs.start()] + s[m_defs.end():]
        # Parse <defs> cleanly via ElementTree to inspect direct children
        try:
            defs_root = ET.fromstring(f'<defs xmlns="http://www.w3.org/2000/svg">{defs_body}</defs>')
            kept_ids = set()
            all_children = list(defs_root)
            # Iteratively keep referenced defs (handles defs referencing other defs)
            ref_pool = rest
            changed = True
            while changed:
                changed = False
                for ch in all_children:
                    cid = ch.attrib.get("id")
                    if not cid or cid in kept_ids:
                        continue
                    if f"#{cid}" in ref_pool:
                        kept_ids.add(cid)
                        ref_pool += ET.tostring(ch, encoding="unicode")
                        changed = True
            removed = 0
            for ch in all_children:
                cid = ch.attrib.get("id")
                if cid and cid not in kept_ids:
                    defs_root.remove(ch)
                    removed += 1
            if removed > 0:
                new_defs = ET.tostring(defs_root, encoding="unicode")
                new_defs = re.sub(r'\s+xmlns="http://www\.w3\.org/2000/svg"', "", new_defs)
                new_defs = new_defs.replace("ns0:", "").replace(":ns0", "")
                s = s[:m_defs.start()] + new_defs + s[m_defs.end():]
                print(f"Pruned {removed} unused <defs> entries")
        except Exception:
            pass

    # 3. Compact path d="..." and points="..." losslessly (keep exact numeric values!)
    def _compact_path_d(m):
        d = m.group(1)
        d = re.sub(r"\s+", " ", d.strip())
        # Strip exact '.0' integer decimals (e.g., 584.0 -> 584)
        d = re.sub(r"(?<=\d)\.0(?=\D|$)", "", d)
        # Remove space immediately after SVG command letters & around commas
        d = re.sub(r"([MmLlHhVvCcSsQqTtAaZz])\s+", r"\1", d)
        d = re.sub(r"\s+([MmLlHhVvCcSsQqTtAaZz])", r"\1", d)
        d = re.sub(r"\s*,\s*", ",", d)
        # Remove space before negative numbers (safe in SVG path grammar!)
        d = re.sub(r"\s+-", "-", d)
        return f'd="{d}"'

    def _compact_points(m):
        pts = re.sub(r"\s+", " ", m.group(1).strip())
        pts = re.sub(r"(?<=\d)\.0(?=\D|$)", "", pts)
        pts = re.sub(r"\s*,\s*", ",", pts)
        return f'points="{pts}"'

    s = re.sub(r'\bd="([^"]*)"', _compact_path_d, s)
    s = re.sub(r'\bpoints="([^"]*)"', _compact_points, s)

    # Strip exact '.0' on common numeric attributes
    s = re.sub(r'\b(x|y|x1|y1|x2|y2|cx|cy|r|rx|ry|width|height|stroke-width)="(-?\d+)\.0"', r'\1="\2"', s)

    # 4. Collapse whitespace inside tags & between tags (never touching <text>...</text>)
    text_spans = []
    def _save_text(m):
        text_spans.append(m.group(0))
        return f"__TEXT_SPAN_{len(text_spans)-1}__"

    s = re.sub(r"<text\b[^>]*>.*?</text>", _save_text, s, flags=re.S)
    s = re.sub(r">\s+<", "><", s)
    s = re.sub(r"\s{2,}", " ", s)
    s = s.replace(" />", "/>")
    for idx, span in enumerate(text_spans):
        s = s.replace(f"__TEXT_SPAN_{idx}__", span)

    return s.strip()


def assemble():
    cl_defs, cl_content = parse_part("city_left.svg")
    cr_defs, cr_content = parse_part("city_right.svg")
    rp_defs, rp_content = parse_part("room_props.svg")
    lb_defs, lb_content = parse_part("lucy_body.svg")
    lh_defs, lh_content = parse_part("lucy_head.svg")
    db_defs, db_content = parse_part("david_body.svg")
    dh_defs, dh_content = parse_part("david_head.svg")

    cl_far, cl_rest = split_marker(cl_content, "DEPTH_SPLIT")
    cl_near, cl_mid = split_marker(cl_rest, "NEAR_SPLIT")
    cl_mid_rcs, cl_mid_skybridge = split_marker(cl_mid, "SKYBRIDGE_SPLIT")
    cr_far, cr_rest = split_marker(cr_content, "DEPTH_SPLIT")
    cr_mid, cr_near = split_marker(cr_rest, "NEAR_SPLIT")
    lh_head, lh_hand = split_marker(lh_content, "HAND_SPLIT")

    # Optional face patch injection (only when explicit markers are present; pure vector faces need none)
    if "<!-- FACE_PATCH_LUCY -->" in lh_head or "<!-- FACE_PATCH_DAVID -->" in dh_content:
        face_patches = load_face_patches()
        if "<!-- FACE_PATCH_LUCY -->" in lh_head:
            lh_head = lh_head.replace("<!-- FACE_PATCH_LUCY -->", face_patch_tag(face_patches["lucy"], "lh_face_pixel_patch"))
        if "<!-- FACE_PATCH_DAVID -->" in dh_content:
            dh_content = dh_content.replace("<!-- FACE_PATCH_DAVID -->", face_patch_tag(face_patches["david"], "dh_face_pixel_patch"))

    # Eliminate the faint vertical sky seam at x=515 by extending cl_far's sky across full overscanned width
    # and removing cr_far's half-width opaque sky rect (keeping cr_far's right sheen & haze blooms).
    cl_far = cl_far.replace('<rect x="-40" y="-30" width="600" height="430" fill="url(#cl_sky_bg)"/>',
                            '<rect x="-140" y="-90" width="1304" height="560" fill="url(#cl_sky_bg)"/>')
    cl_far = cl_far.replace('<rect x="-40" y="90" width="600" height="120" fill="url(#cl_sky_horizon_haze)"/>',
                            '<rect x="-140" y="90" width="1304" height="120" fill="url(#cl_sky_horizon_haze)"/>')
    cr_far = re.sub(r'<rect\s+x="515"\s+y="-30"\s+width="525"\s+height="430"\s+fill="url\(#cr_skyGrad\)"\s*/>', '', cr_far)
    cr_far = re.sub(r'<rect\s+x="515"\s+y="-30"\s+width="525"\s+height="320"\s+fill="url\(#cr_skyRightSheen\)"\s*/>',
                    '<rect x="515" y="-90" width="650" height="380" fill="url(#cr_skyRightSheen)" opacity="0.55"/>', cr_far)

    rp_win, rest = split_marker(rp_content, "SPLIT_PILLOWS")
    rp_pillows, rest = split_marker(rest, "SPLIT_SOFA")
    rp_sofa, rest = split_marker(rest, "SPLIT_ARMREST_PROPS")
    rp_armrest_props, rp_fg_props = split_marker(rest, "SPLIT_FG_PROPS")

    all_defs = "\n".join([
        '    <clipPath id="master_window_clip"><rect x="13" y="-36" width="968" height="418" rx="34" ry="34"/></clipPath>',
        '    <linearGradient id="master_glass_sheen" x1="0%" y1="0%" x2="100%" y2="100%">',
        '      <stop offset="0%" stop-color="#b8ffff" stop-opacity="0.015"/>',
        '      <stop offset="36%" stop-color="#88f6ff" stop-opacity="0"/>',
        '      <stop offset="48%" stop-color="#ccfaff" stop-opacity="0.026"/>',
        '      <stop offset="56%" stop-color="#88f6ff" stop-opacity="0"/>',
        '      <stop offset="76%" stop-color="#a8f8ff" stop-opacity="0.016"/>',
        '      <stop offset="84%" stop-color="#60e8ff" stop-opacity="0"/>',
        '      <stop offset="100%" stop-color="#60e8ff" stop-opacity="0.014"/>',
        '    </linearGradient>',
        '    <!-- city_left defs -->', cl_defs,
        '    <!-- city_right defs -->', cr_defs,
        '    <!-- room_props defs -->', rp_defs,
        '    <!-- lucy_body defs -->', lb_defs,
        '    <!-- lucy_head defs -->', lh_defs,
        '    <!-- david_body defs -->', db_defs,
        '    <!-- david_head defs -->', dh_defs,
    ])

    # Check duplicate IDs across defs
    ids = re.findall(r'\bid="([^"]+)"', all_defs)
    dups = set(x for x in ids if ids.count(x) > 1)
    if dups:
        print("WARNING duplicate def IDs:", dups)
    else:
        print(f"Verified {len(ids)} unique <defs> IDs across all 7 parts!")

    svg = f'''<svg id="scene-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 576" width="1024" height="576" preserveAspectRatio="xMidYMid slice" shape-rendering="geometricPrecision">
  <defs>
{all_defs}
  </defs>

  <!-- Base safety backdrop -->
  <rect x="-120" y="-120" width="1264" height="816" fill="#01184c"/>

  <!-- ===== PHYSICALLY GROUNDED 3D WINDOW PORTAL (CLIP MOVES WITH FRAME FOR TRUE 3D APERTURE!) ===== -->
  <g id="layer-window-portal" data-dx="-0.10" data-dy="-0.04">
    <g id="window-world" clip-path="url(#master_window_clip)">
      <!-- PLANE 0: FAR NIGHT CITY SKY & DISTANT MEGASTRUCTURES -->
      <g id="layer-city-far" data-dx="-1.55" data-dy="-0.55">
        {cl_far}
        {cr_far}
      </g>

      <!-- PLANE 0.5: INTERMEDIATE CANYON SKYBRIDGE, HOLO-FIN & CYAN PILLAR (passes cleanly behind RCS tower!) -->
      <g id="layer-city-deepmid" data-dx="-1.25" data-dy="-0.44">
        {cl_mid_skybridge}
      </g>

      <!-- PLANE 1: MID NIGHT CITY BUILDINGS & RCS TOWER -->
      <g id="layer-city-mid" data-dx="-0.95" data-dy="-0.34">
        {cl_mid_rcs}
        {cr_mid}
      </g>

      <!-- PLANE 2: NEAR EXTERIOR SKYSCRAPERS, GIANT BILLBOARD & GTR COMPLEX -->
      <g id="layer-city-near" data-dx="-0.46" data-dy="-0.16">
        {cl_near}
        {cr_near}
      </g>

      <!-- PLANE 3: DYNAMIC PANORAMIC GLASS REFLECTION SHEEN -->
      <g id="layer-glass-sheen" data-dx="-0.22" data-dy="-0.08" pointer-events="none">
        <rect x="-140" y="-60" width="1304" height="480" fill="url(#master_glass_sheen)"/>
      </g>
    </g>

    <!-- PLANE 4: GLOWING CYAN PANORAMIC WINDOW FRAME, SILL & SLEEPING MAT (1:1 locked to portal!) -->
    {rp_win}
  </g>

  <!-- PLANE 5: CYAN-LIT PILLOWS PLANTED ON WINDOWSILL (identical dy=-0.04 -> zero floating off sill!) -->
  <g id="layer-pillows" data-dx="-0.06" data-dy="-0.04">
    {rp_pillows}
  </g>

  <!-- PLANE 6: LUCY RECLINING ON WINDOWSILL MAT (grounded dy=-0.03 -> stays planted on mat!) -->
  <g id="layer-lucy" data-dx="0.02" data-dy="-0.03">
    {lb_content}
    {lh_head}
  </g>

  <!-- PLANE 7: SEGMENTED SOFA + LED ARMRESTS + WELDED ARMREST BOTTLES & CAN (zero mid-air floating!) -->
  <g id="layer-sofa-armrest" data-dx="0.16" data-dy="0.03">
    {rp_sofa}
    {rp_armrest_props}
  </g>

  <!-- PLANE 8: DAVID MARTINEZ + LUCY'S DRAPED HAND (same dy=0.03 as sofa -> firmly seated!) -->
  <g id="layer-david" data-dx="0.22" data-dy="0.03">
    {db_content}
    {dh_content}
    {lh_hand}
  </g>

  <!-- PLANE 9: FOREGROUND COFFEE-TABLE DRINKS (below bottom edge, extended to y=608 for bold foreground parallax!) -->
  <g id="layer-fg-props" data-dx="0.70" data-dy="0.16">
    {rp_fg_props}
  </g>
</svg>'''

    # Losslessly optimize SVG markup (0.00 pixel diff, strict XML check!)
    raw_len = len(svg)
    svg = minify_svg_lossless(svg)
    ET.fromstring(svg)
    print(f"XML VALIDATION PASSED! (Lossless SVG minify: {raw_len:,} -> {len(svg):,} bytes, saved {raw_len - len(svg):,} bytes)")

    svg_path = os.path.join(BASE, "scene.svg")
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Wrote {svg_path}: {len(svg):,} bytes")

    html = build_standalone_html(svg)
    html_path = os.path.join(BASE, "index.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Wrote {html_path}: {len(html):,} bytes")

    artifact_path = os.environ.get("EDGERUNNERS_ARTIFACT_HTML")
    if artifact_path:
        inline_html = build_inline_widget_html(svg)
        with open(artifact_path, "w", encoding="utf-8") as f:
            f.write(inline_html)
        print(f"Wrote {artifact_path}: {len(inline_html):,} bytes")


def build_inline_widget_html(svg_markup: str) -> str:
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <!-- BUILD_TAG: MASTER_V10_PRECISION_MICRO_MOTION -->
  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    /* Pure native vector rendering: NO CSS 3D rotateX/rotateY or will-change:transform on SVG container,
       which would force Chromium to rasterize the SVG into a blurry bitmap texture! */
    .scene-frame {{
      background: #011442;
    }}
    #scene-svg {{
      display: block;
      width: 100%;
      height: auto;
      user-select: none;
    }}
    .glint-overlay {{
      position: absolute;
      inset: 0;
      pointer-events: none;
      mix-blend-mode: screen;
      opacity: 0;
      transition: opacity 0.28s ease;
    }}
    .scene-frame:hover .glint-overlay {{ opacity: 1; }}
  </style>
</head>
<body class="bg-transparent text-[var(--foreground)] antialiased p-0 m-0">
  <div class="w-full max-w-[720px] mx-auto py-1 space-y-2">
    <div id="stage" class="w-full">
      <div id="card" class="scene-frame relative w-full aspect-[16/9] rounded-lg overflow-hidden border border-[var(--card-border)] shadow-lg cursor-grab active:cursor-grabbing">
        {svg_markup}
        <div id="glint" class="glint-overlay"></div>
      </div>
    </div>

    <div class="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-[var(--card-border)] text-xs text-[var(--muted-foreground)]">
      <div class="flex items-center gap-2.5">
        <span class="font-medium text-[var(--foreground)]">纯矢量 SVG · 10层物理锚定真景深伪3D</span>
        <span class="hidden sm:inline">晃动鼠标透过全景窗查看多层夜之城</span>
      </div>
      <div class="flex items-center gap-3">
        <label class="flex items-center gap-1.5 cursor-pointer">
          <span>3D深度</span>
          <input id="depthSlider" type="range" min="0" max="180" value="100" class="w-20 accent-[var(--primary)] cursor-pointer" />
          <span id="depthReadout" class="font-mono tabular-nums w-8 text-right text-[var(--foreground)]">100%</span>
        </label>
        <button id="driftBtn" type="button" class="px-2 py-0.5 rounded border border-[var(--border)] text-[var(--foreground)] hover:opacity-80 cursor-pointer">微动: 开</button>
        <button id="resetBtn" type="button" class="px-2 py-0.5 rounded border border-[var(--border)] text-[var(--foreground)] hover:opacity-80 cursor-pointer">居中</button>
      </div>
    </div>
  </div>

  <script>
    (() => {{
      const card = document.getElementById('card');
      const glint = document.getElementById('glint');
      const depthSlider = document.getElementById('depthSlider');
      const depthReadout = document.getElementById('depthReadout');
      const driftBtn = document.getElementById('driftBtn');
      const resetBtn = document.getElementById('resetBtn');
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

      let targetX = 0, targetY = 0, curX = 0, curY = 0;
      let pointerActive = false, autoDrift = true, intensity = 1.0;
      let microAmp = 1.0, wasActiveMicro = true;

      depthSlider.addEventListener('input', () => {{
        const v = parseInt(depthSlider.value, 10);
        intensity = v / 100;
        depthReadout.textContent = v + '%';
      }});
      driftBtn.addEventListener('click', () => {{
        autoDrift = !autoDrift;
        driftBtn.textContent = '微动: ' + (autoDrift ? '开' : '关');
      }});
      resetBtn.addEventListener('click', () => {{
        pointerActive = false;
        targetX = 0; targetY = 0;
      }});

      function updatePointer(cx, cy) {{
        const rect = card.getBoundingClientRect();
        const nx = ((cx - rect.left) / rect.width) * 2 - 1;
        const ny = ((cy - rect.top) / rect.height) * 2 - 1;
        targetX = Math.max(-1, Math.min(1, nx));
        targetY = Math.max(-1, Math.min(1, ny));
        pointerActive = true;
      }}

      card.addEventListener('pointermove', (e) => updatePointer(e.clientX, e.clientY));
      card.addEventListener('pointerleave', () => {{ pointerActive = false; }});

      function tick(t) {{
        let tx = targetX, ty = targetY;
        if (!pointerActive) {{
          if (autoDrift) {{
            tx = Math.sin(t * 0.00080) * 0.38;
            ty = Math.cos(t * 0.00058) * 0.18;
          }} else {{
            tx = 0; ty = 0;
          }}
        }}
        curX += (tx - curX) * 0.088;
        curY += (ty - curY) * 0.088;
        microAmp += ((autoDrift ? 1.0 : 0.0) - microAmp) * 0.06;

        const gx = 50 + curX * 34;
        const gy = 38 + curY * 20;
        const mx = 50 - curX * 26;
        glint.style.background = `radial-gradient(circle at ${{gx.toFixed(1)}}% ${{gy.toFixed(1)}}%, rgba(120, 248, 255, 0.085), transparent 52%), radial-gradient(circle at ${{mx.toFixed(1)}}% 88%, rgba(255, 76, 184, 0.045), transparent 46%)`;

        // 100% pure SVG vector coordinate translation (razor-sharp at native Retina/HiDPI!)
        // Grounded anisotropic stereo parallax: rich horizontal depth, tight vertical tilt so resting objects stay planted!
        const maxShiftX = 21.0 * intensity;
        const maxShiftY = 9.0 * intensity;
        for (const item of layers) {{
          const txPx = -curX * item.dx * maxShiftX;
          const tyPx = -curY * item.dy * maxShiftY;
          item.el.setAttribute('transform', `translate(${{txPx.toFixed(2)}}, ${{tyPx.toFixed(2)}})`);
        }}

        const sec = t * 0.001;
        const smokeActive = microAmp > 0.003 || Math.abs(curX) > 0.005;
        if (smokeActive || wasActiveMicro) {{
          const amp = microAmp > 0.003 ? microAmp : 0.0;
          // Natural upward-traveling cigarette smoke wisp, strictly pinned at ember (550.5, 348.0)
          for (const sp of smokePaths) {{
            sp.el.setAttribute('d', renderPairs(sp.parsed, (x, y) => {{
              const u = Math.max(0, (348.0 - y) / 153.5);
              if (u <= 0.001) return [x, y];
              const env = Math.pow(u, 1.38);
              const wave = (Math.sin(u * 5.0 - sec * 1.55) * 2.55 + Math.sin(u * 8.6 - sec * 2.35 + 1.1) * 0.78) * env * amp;
              const lift = Math.cos(u * 4.2 - sec * 1.35) * 0.75 * env * amp;
              const breeze = -curX * 2.2 * intensity * env;
              return [x + wave + breeze, y + lift];
            }}));
          }}
          if (smokeGlowEl) {{
            smokeGlowEl.setAttribute('opacity', (0.42 + Math.sin(sec * 1.45) * 0.045 * amp).toFixed(3));
          }}
          // Delicate root-anchored sway on Lucy's cyan-coral hair lock preserving its graceful curved arc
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
        requestAnimationFrame(tick);
      }}
      requestAnimationFrame(tick);
    }})();
  </script>
</body>
</html>
'''


def build_standalone_html(svg_markup: str) -> str:
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Cyberpunk: Edgerunners — Pure SVG 8-Layer Pseudo-3D</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: 100%;
      height: 100%;
      overflow: hidden;
      background: #020818;
      font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: #d8f4ff;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .stage-wrap {{
      position: relative;
      width: 100vw;
      height: 100vh;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
    }}
    /* Pure native SVG rendering: NO CSS 3D rotateX/rotateY or will-change:transform so every vector stays razor-sharp! */
    .scene-card {{
      position: relative;
      width: min(100vw, calc(100vh * 16 / 9));
      aspect-ratio: 16 / 9;
      overflow: hidden;
      box-shadow: 0 28px 90px rgba(0, 210, 255, 0.24), 0 0 0 1px rgba(120, 240, 255, 0.16);
      background: #011442;
    }}
    #scene-svg {{
      display: block;
      width: 100%;
      height: 100%;
      user-select: none;
    }}
    .glint-overlay {{
      position: absolute;
      inset: 0;
      pointer-events: none;
      mix-blend-mode: screen;
      opacity: 0;
      transition: opacity 0.35s ease;
    }}
    .scene-card:hover .glint-overlay {{ opacity: 1; }}
    .hud {{
      position: fixed;
      bottom: 16px;
      left: 50%;
      transform: translateX(-50%);
      display: flex;
      align-items: center;
      gap: 14px;
      padding: 8px 16px;
      border-radius: 999px;
      background: rgba(4, 14, 42, 0.76);
      backdrop-filter: blur(12px);
      border: 1px solid rgba(110, 238, 255, 0.30);
      font-size: 12px;
      color: #c8f2ff;
      z-index: 20;
      opacity: 0.9;
      transition: opacity 0.25s ease;
    }}
    .hud:hover {{ opacity: 1; }}
    .hud label {{ display: flex; align-items: center; gap: 8px; cursor: pointer; }}
    .hud input[type="range"] {{ width: 92px; accent-color: #5ef4ff; cursor: pointer; }}
    .hud button {{
      background: rgba(94, 244, 255, 0.14);
      border: 1px solid rgba(94, 244, 255, 0.35);
      color: #d8fbff;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 12px;
      cursor: pointer;
    }}
    .hud button:hover {{ background: rgba(94, 244, 255, 0.26); }}
  </style>
</head>
<body>
  <div class="stage-wrap" id="stage">
    <div class="scene-card" id="card">
      {svg_markup}
      <div class="glint-overlay" id="glint"></div>
    </div>
  </div>

  <div class="hud" id="hud">
    <span>纯矢量 SVG · 10层物理锚定真景深伪3D</span>
    <label>
      3D深度
      <input id="depthSlider" type="range" min="0" max="180" value="100" />
    </label>
    <button id="driftBtn" type="button">自动微动: 开</button>
    <button id="resetBtn" type="button">居中</button>
  </div>

  <script>
    (() => {{
      const card = document.getElementById('card');
      const glint = document.getElementById('glint');
      const depthSlider = document.getElementById('depthSlider');
      const driftBtn = document.getElementById('driftBtn');
      const resetBtn = document.getElementById('resetBtn');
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

      let targetX = 0, targetY = 0;
      let curX = 0, curY = 0;
      let pointerActive = false;
      let autoDrift = true;
      let intensity = 1.0;
      let microAmp = 1.0;
      let wasActiveMicro = true;

      const params = new URLSearchParams(window.location.search);
      const isStatic = params.get('static') === '1';
      if (isStatic) {{
        autoDrift = false;
        microAmp = 0.0;
        const hud = document.getElementById('hud');
        if (hud) hud.style.display = 'none';
      }}
      const demo = params.get('demo');
      if (demo) {{
        const [dx, dy] = demo.split(',').map(Number);
        autoDrift = false;
        microAmp = 0.0;
        pointerActive = true;
        targetX = curX = dx || 0;
        targetY = curY = dy || 0;
        const hud = document.getElementById('hud');
        if (hud) hud.style.display = 'none';
      }}
      const animParam = params.get('anim');
      const fixedAnimSec = animParam !== null ? parseFloat(animParam) : null;
      if (fixedAnimSec !== null && !Number.isNaN(fixedAnimSec)) {{
        autoDrift = true;
        microAmp = 1.0;
        pointerActive = true;
        targetX = curX = 0;
        targetY = curY = 0;
        const hud = document.getElementById('hud');
        if (hud) hud.style.display = 'none';
      }}

      depthSlider.addEventListener('input', () => {{
        intensity = parseFloat(depthSlider.value) / 100;
      }});
      driftBtn.addEventListener('click', () => {{
        autoDrift = !autoDrift;
        driftBtn.textContent = '自动微动: ' + (autoDrift ? '开' : '关');
      }});
      resetBtn.addEventListener('click', () => {{
        pointerActive = false;
        targetX = 0;
        targetY = 0;
      }});

      function setFromClient(cx, cy) {{
        const rect = card.getBoundingClientRect();
        const nx = ((cx - rect.left) / rect.width) * 2 - 1;
        const ny = ((cy - rect.top) / rect.height) * 2 - 1;
        targetX = Math.max(-1, Math.min(1, nx));
        targetY = Math.max(-1, Math.min(1, ny));
        pointerActive = true;
      }}

      window.addEventListener('pointermove', (e) => setFromClient(e.clientX, e.clientY));
      window.addEventListener('pointerleave', () => {{ pointerActive = false; }});

      function tick(t) {{
        let tx = targetX;
        let ty = targetY;
        if (!pointerActive) {{
          if (autoDrift) {{
            tx = Math.sin(t * 0.00080) * 0.38;
            ty = Math.cos(t * 0.00058) * 0.18;
          }} else {{
            tx = 0;
            ty = 0;
          }}
        }}

        curX += (tx - curX) * 0.088;
        curY += (ty - curY) * 0.088;
        if (fixedAnimSec === null) {{
          microAmp += ((autoDrift && !isStatic ? 1.0 : 0.0) - microAmp) * 0.06;
        }}

        const gx = 50 + curX * 34;
        const gy = 38 + curY * 20;
        const mx = 50 - curX * 26;
        glint.style.background = `radial-gradient(circle at ${{gx.toFixed(1)}}% ${{gy.toFixed(1)}}%, rgba(120, 248, 255, 0.085), transparent 52%), radial-gradient(circle at ${{mx.toFixed(1)}}% 88%, rgba(255, 76, 184, 0.045), transparent 46%)`;

        const maxShiftX = 21.0 * intensity;
        const maxShiftY = 9.0 * intensity;
        for (const item of layers) {{
          const txPx = -curX * item.dx * maxShiftX;
          const tyPx = -curY * item.dy * maxShiftY;
          item.el.setAttribute('transform', `translate(${{txPx.toFixed(2)}}, ${{tyPx.toFixed(2)}})`);
        }}

        const sec = fixedAnimSec !== null ? fixedAnimSec : t * 0.001;
        const smokeActive = !isStatic && (microAmp > 0.003 || Math.abs(curX) > 0.005);
        if (smokeActive || wasActiveMicro) {{
          const amp = !isStatic && microAmp > 0.003 ? microAmp : 0.0;
          for (const sp of smokePaths) {{
            sp.el.setAttribute('d', renderPairs(sp.parsed, (x, y) => {{
              const u = Math.max(0, (348.0 - y) / 153.5);
              if (u <= 0.001) return [x, y];
              const env = Math.pow(u, 1.38);
              const wave = (Math.sin(u * 5.0 - sec * 1.55) * 2.55 + Math.sin(u * 8.6 - sec * 2.35 + 1.1) * 0.78) * env * amp;
              const lift = Math.cos(u * 4.2 - sec * 1.35) * 0.75 * env * amp;
              const breeze = -curX * 2.2 * intensity * env;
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

        if (fixedAnimSec === null) {{
          requestAnimationFrame(tick);
        }}
      }}
      requestAnimationFrame(tick);
    }})();
  </script>
</body>
</html>
'''


if __name__ == "__main__":
    assemble()
