import { spawn } from 'node:child_process';
import { once } from 'node:events';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const VIDEO_DIR = path.dirname(fileURLToPath(import.meta.url));
const ROOT_DIR = path.dirname(VIDEO_DIR);
const STAGE_HTML = path.join(VIDEO_DIR, 'video_stage.html');
const AUDIO_WAV = path.join(VIDEO_DIR, 'soundtrack.wav');
const OUT_MP4 = path.join(ROOT_DIR, 'Gemini 4 Neon 用 SVG 1比1还原边缘行者动态壁纸.mp4');

const CHROME_PATHS = [
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
];
const FFMPEG_EXE = 'ffmpeg';
const CDP_PORT = 9229;

function findBrowser() {
  for (const p of CHROME_PATHS) {
    if (fs.existsSync(p)) return p;
  }
  throw new Error('No Chrome/Edge binary found');
}

function sleep(ms) {
  return new Promise(r => setTimeout(r, ms));
}

async function fetchJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function connectCdp(port) {
  let target = null;
  for (let i = 0; i < 60; i++) {
    try {
      const list = await fetchJson(`http://127.0.0.1:${port}/json`);
      target = list.find(t => t.type === 'page' && t.webSocketDebuggerUrl);
      if (target) break;
    } catch {}
    await sleep(150);
  }
  if (!target) throw new Error('Timed out waiting for CDP page target');

  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true });
    ws.addEventListener('error', reject, { once: true });
  });

  let nextId = 1;
  const pending = new Map();
  ws.addEventListener('message', ev => {
    const msg = JSON.parse(ev.data.toString());
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(`CDP ${msg.error.code}: ${msg.error.message}`));
      else resolve(msg.result);
    }
  });

  function send(method, params = {}) {
    const id = nextId++;
    return new Promise((resolve, reject) => {
      pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
  }

  return { ws, send };
}

async function main() {
  const browserExe = findBrowser();
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'edgerunners-cdp-'));
  console.log('Browser:', browserExe);
  console.log('Profile:', userDataDir);

  const browserProc = spawn(
    browserExe,
    [
      '--headless=new',
      `--remote-debugging-port=${CDP_PORT}`,
      `--user-data-dir=${userDataDir}`,
      '--window-size=1920,1080',
      '--force-device-scale-factor=1',
      '--hide-scrollbars',
      '--disable-background-timer-throttling',
      '--disable-renderer-backgrounding',
      '--no-first-run',
      '--no-default-browser-check',
      'about:blank',
    ],
    { stdio: 'ignore' }
  );

  let ff = null;
  let cdp = null;

  try {
    cdp = await connectCdp(CDP_PORT);
    const { send } = cdp;

    await send('Page.enable');
    await send('Emulation.setDeviceMetricsOverride', {
      width: 1920,
      height: 1080,
      deviceScaleFactor: 1,
      mobile: false,
    });

    const stageUrl = pathToFileURL(STAGE_HTML).href;
    await send('Page.navigate', { url: stageUrl });

    // Wait for window.__stageReady === true
    let ready = false;
    for (let i = 0; i < 120; i++) {
      const r = await send('Runtime.evaluate', {
        expression: 'Boolean(window.__stageReady)',
        returnByValue: true,
      });
      if (r?.result?.value === true) {
        ready = true;
        break;
      }
      await sleep(100);
    }
    if (!ready) throw new Error('Stage failed to become ready');

    const totalRes = await send('Runtime.evaluate', {
      expression: 'window.TOTAL_FRAMES',
      returnByValue: true,
    });
    const totalFrames = totalRes.result.value;
    console.log(`Stage ready. Total frames: ${totalFrames}`);

    ff = spawn(
      FFMPEG_EXE,
      [
        '-y',
        '-f', 'image2pipe',
        '-vcodec', 'png',
        '-r', '60',
        '-i', '-',
        '-i', AUDIO_WAV,
        '-map', '0:v:0',
        '-map', '1:a:0',
        '-c:v', 'libx264',
        '-preset', 'medium',
        '-crf', '17',
        '-pix_fmt', 'yuv420p',
        '-c:a', 'aac',
        '-b:a', '192k',
        '-metadata', 'title=Gemini 4 Neon 用 SVG 1:1 还原边缘行者动态壁纸',
        '-movflags', '+faststart',
        '-shortest',
        OUT_MP4,
      ],
      { stdio: ['pipe', 'inherit', 'pipe'] }
    );

    let ffErr = '';
    ff.stderr.on('data', d => {
      ffErr += d.toString();
    });

    const ffDone = new Promise((resolve, reject) => {
      ff.on('close', code => {
        if (code === 0) resolve();
        else reject(new Error(`ffmpeg exited with ${code}\n${ffErr.slice(-1500)}`));
      });
      ff.on('error', reject);
    });

    const tStart = Date.now();
    for (let f = 0; f < totalFrames; f++) {
      await send('Runtime.evaluate', {
        expression: `window.renderFrame(${f})`,
        awaitPromise: true,
        returnByValue: true,
      });

      const shot = await send('Page.captureScreenshot', {
        format: 'png',
        optimizeForSpeed: true,
      });

      const buf = Buffer.from(shot.data, 'base64');
      if (!ff.stdin.write(buf)) {
        await once(ff.stdin, 'drain');
      }

      if (f === 29) {
        const elapsed30 = Date.now() - tStart;
        const avgMs = elapsed30 / 30;
        const estMin = ((avgMs * totalFrames) / 60000).toFixed(1);
        console.log(`First 30 frames avg: ${avgMs.toFixed(1)} ms/frame (est total ${estMin} min)`);
      } else if ((f + 1) % 120 === 0 || f === totalFrames - 1) {
        const elapsed = ((Date.now() - tStart) / 1000).toFixed(1);
        console.log(`Rendered ${f + 1}/${totalFrames} frames (${elapsed}s elapsed)`);
      }
    }

    ff.stdin.end();
    await ffDone;
    const totalSec = ((Date.now() - tStart) / 1000).toFixed(1);
    console.log(`SUCCESS: Exported ${OUT_MP4} in ${totalSec}s`);
  } finally {
    try { cdp?.ws?.close(); } catch {}
    try { browserProc.kill(); } catch {}
    await sleep(300);
    try { fs.rmSync(userDataDir, { recursive: true, force: true }); } catch {}
  }
}

main().catch(err => {
  console.error(err);
  process.exit(1);
});
