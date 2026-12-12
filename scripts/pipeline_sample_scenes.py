"""Deterministic local HTML/Canvas/SVG scene templates for all 20 animated Monebod pipeline samples.

Each scene exposes ``window.setProgress(t)`` for ``t in [0, 1)`` so Playwright renders
72 deterministic frames (3.0s @ 24fps, 640x360) with zero external network/font requests
and Latin numerals (0-9) only.
"""

from __future__ import annotations

import json
from pathlib import Path

FONTS_CSS = (
    Path(__file__).resolve().parent.parent / "print-studio" / "fonts" / "fonts.css"
).as_uri()


def _wrap_html(body: str, script_fn: str, extra_css: str = "") -> str:
    return f"""<!doctype html>
<html lang="en" dir="ltr">
<head>
<meta charset="utf-8" />
<link rel="stylesheet" href="{FONTS_CSS}" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 640px; height: 360px; overflow: hidden;
    background: #0b0c10; color: #f3efe6;
    font-family: "Hanken Grotesk", "IBM Plex Sans Arabic", system-ui, sans-serif;
  }}
  .mono {{ font-family: "IBM Plex Mono", ui-monospace, monospace; font-variant-numeric: tabular-nums; }}
  .ar {{ font-family: "Cairo", "IBM Plex Sans Arabic", sans-serif; font-variant-numeric: tabular-nums; }}
  {extra_css}
</style>
</head>
<body>
{body}
<script>
const TAU = Math.PI * 2;
window.setProgress = function(t) {{
{script_fn}
}};
window.setProgress(0.38);
</script>
</body>
</html>"""


def build_scene_html(pipeline_id: str) -> str:
    """Return standalone 640x360 animated HTML for *pipeline_id*."""
    builders = {
        "animated-explainer": _scene_animated_explainer,
        "animation": _scene_motion_animation,
        "motion-canvas-explainer": _scene_motion_canvas,
        "character-animation": _scene_character_animation,
        "beat-synced-mv": _scene_beat_synced_mv,
        "cv-biomechanics-hud": _scene_cv_biomechanics,
        "dynamic-relighting": _scene_dynamic_relighting,
        "geospatial-strategy-map": _scene_geospatial_map,
        "parallax-scrollytelling": _scene_parallax_scrollytelling,
        "sprite-and-2d-game": _scene_sprite_game,
        "website-builder": _scene_website_builder,
        "mobile-app-builder": _scene_mobile_app,
        "screen-demo": _scene_screen_demo,
        "talking-head": _scene_talking_head,
        "avatar-spokesperson": _scene_avatar_spokesperson,
        "clip-factory": _scene_clip_factory,
        "podcast-repurpose": _scene_podcast_repurpose,
        "localization-dub": _scene_localization_dub,
        "kli-daily-reel": _scene_kli_daily_reel,
        "framework-smoke": _scene_framework_smoke,
    }
    if pipeline_id not in builders:
        raise KeyError(f"Unknown scene pipeline: {pipeline_id}")
    return builders[pipeline_id]()


def _scene_animated_explainer() -> str:
    body = """
    <div style="width:100%;height:100%;padding:24px 28px;background:radial-gradient(circle at 20% 20%,#1c2333,#0b0c10 70%);display:flex;flex-direction:column;justify-content:space-between;">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <span class="mono" style="font-size:11px;color:#f0a83c;letter-spacing:2px;">REMOTION EXPLAINER · SCENE 02</span>
        <span class="mono" style="font-size:11px;color:#7ee081;border:1px solid #2a4731;padding:2px 8px;border-radius:4px;">24 FPS · -14 LUFS</span>
      </div>
      <div style="position:relative;height:180px;">
        <svg viewBox="0 0 584 180" width="584" height="180">
          <defs>
            <linearGradient id="g1" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stop-color="#f0a83c"/><stop offset="100%" stop-color="#60a5fa"/>
            </linearGradient>
          </defs>
          <path d="M96 90 C175 90, 175 45, 250 45" stroke="#2c3446" stroke-width="3" fill="none"/>
          <path d="M96 90 C175 90, 175 135, 250 135" stroke="#2c3446" stroke-width="3" fill="none"/>
          <path d="M350 45 C420 45, 420 90, 488 90" stroke="#2c3446" stroke-width="3" fill="none"/>
          <path d="M350 135 C420 135, 420 90, 488 90" stroke="#2c3446" stroke-width="3" fill="none"/>
          <path id="p1" d="M96 90 C175 90, 175 45, 250 45 C360 45, 415 90, 488 90" stroke="url(#g1)" stroke-width="3.5" stroke-dasharray="18 280" fill="none"/>
          <path id="p2" d="M96 90 C175 90, 175 135, 250 135 C360 135, 415 90, 488 90" stroke="#7ee081" stroke-width="3.5" stroke-dasharray="18 280" fill="none"/>
          <rect x="14" y="58" width="90" height="64" rx="10" fill="#151822" stroke="#f0a83c" stroke-width="1.8"/>
          <text x="59" y="88" text-anchor="middle" fill="#f3efe6" font-size="12" font-weight="700">SCRIPT</text>
          <text x="59" y="106" text-anchor="middle" fill="#9ca3af" font-size="10" class="mono">VOICE TTS</text>
          <rect x="242" y="18" width="114" height="52" rx="10" fill="#151822" stroke="#60a5fa" stroke-width="1.8"/>
          <text x="299" y="42" text-anchor="middle" fill="#f3efe6" font-size="12" font-weight="700">JSX SCENE</text>
          <text x="299" y="58" text-anchor="middle" fill="#93c5fd" font-size="10" class="mono">SPRING GRAPH</text>
          <rect x="242" y="108" width="114" height="52" rx="10" fill="#151822" stroke="#7ee081" stroke-width="1.8"/>
          <text x="299" y="132" text-anchor="middle" fill="#f3efe6" font-size="12" font-weight="700">DUCKED BGM</text>
          <text x="299" y="148" text-anchor="middle" fill="#86efac" font-size="10" class="mono">SIDECHAIN</text>
          <rect x="480" y="56" width="94" height="68" rx="10" fill="#1b1510" stroke="#f0a83c" stroke-width="2"/>
          <text x="527" y="86" text-anchor="middle" fill="#f0a83c" font-size="12" font-weight="700">MASTER</text>
          <text x="527" y="104" text-anchor="middle" fill="#f3efe6" font-size="10" class="mono">1080p MP4</text>
        </svg>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:flex-end;">
        <div>
          <div style="font-size:20px;font-weight:700;">How Multi-Agent Renders Stay Deterministic</div>
          <div class="mono" style="font-size:11px;color:#9ca3af;margin-top:4px;">Remotion Composition · Word-Synced Narration & Diagram Callouts</div>
        </div>
        <div id="bar" style="width:120px;height:6px;background:#222;border-radius:3px;overflow:hidden;"><div id="fill" style="height:100%;background:#f0a83c;"></div></div>
      </div>
    </div>"""
    js = """
    const d = (-t * 320).toFixed(1);
    document.getElementById('p1').style.strokeDashoffset = d;
    document.getElementById('p2').style.strokeDashoffset = (Number(d) - 140).toFixed(1);
    document.getElementById('fill').style.width = ((t * 100) % 100).toFixed(1) + '%';
    """
    return _wrap_html(body, js)


def _scene_motion_animation() -> str:
    body = """
    <div style="width:100%;height:100%;background:#0e0e11;position:relative;display:flex;align-items:center;justify-content:center;">
      <div id="grid" style="position:absolute;inset:0;background-image:linear-gradient(#1f2027 1px,transparent 1px),linear-gradient(90deg,#1f2027 1px,transparent 1px);background-size:40px 40px;"></div>
      <div id="ring" style="position:absolute;width:240px;height:240px;border:3px dashed #f0a83c;border-radius:50%;opacity:0.65;"></div>
      <div id="card" style="position:relative;background:#f3efe6;color:#111;padding:24px 36px;border-radius:6px;box-shadow:10px 10px 0 #f0a83c;">
        <div class="mono" style="font-size:11px;letter-spacing:2px;color:#8a4f00;">KINETIC TYPOGRAPHY · 60 FPS</div>
        <div style="font-family:'Bodoni Moda Display',serif;font-size:40px;font-weight:700;line-height:1.05;margin-top:4px;">SHAPE. TIMING.</div>
        <div style="font-size:14px;font-weight:600;margin-top:6px;color:#333;">Procedural Ease + SVG Stagger + ProRes Overlay</div>
      </div>
    </div>"""
    js = """
    const ang = t * 360;
    const bob = Math.sin(t * TAU) * 10;
    const sc = 0.96 + 0.06 * Math.sin(t * TAU);
    document.getElementById('ring').style.transform = `rotate(${ang}deg) scale(${sc})`;
    document.getElementById('card').style.transform = `translateY(${bob}px) rotate(${Math.sin(t*TAU)*1.8}deg)`;
    """
    return _wrap_html(body, js)


def _scene_motion_canvas() -> str:
    body = """
    <div style="width:100%;height:100%;background:#111319;padding:22px;display:flex;flex-direction:column;justify-content:space-between;">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <span class="mono" style="font-size:11px;color:#60a5fa;">@motion-canvas/2d · yield* tween(1.2)</span>
        <span id="clock" class="mono" style="font-size:11px;color:#f0a83c;">t = 0.00s</span>
      </div>
      <svg viewBox="0 0 596 220" width="596" height="220">
        <line x1="20" y1="180" x2="576" y2="180" stroke="#2c3344" stroke-width="2"/>
        <line x1="40" y1="20" x2="40" y2="195" stroke="#2c3344" stroke-width="2"/>
        <path d="M40 160 C160 160, 210 40, 340 65 C430 82, 480 35, 560 35" stroke="#60a5fa" stroke-width="4" fill="none"/>
        <path d="M40 170 C150 130, 240 155, 360 105 C450 68, 510 115, 560 90" stroke="#f0a83c" stroke-width="3" fill="none" stroke-dasharray="6 5"/>
        <line id="playhead" x1="220" y1="20" x2="220" y2="190" stroke="#f3efe6" stroke-width="1.5" stroke-dasharray="3 3"/>
        <circle id="dot1" cx="220" cy="100" r="8" fill="#60a5fa" stroke="#0b0c10" stroke-width="3"/>
        <circle id="dot2" cx="220" cy="130" r="7" fill="#f0a83c" stroke="#0b0c10" stroke-width="3"/>
        <rect x="415" y="132" width="150" height="44" rx="6" fill="#181c26" stroke="#2f374a"/>
        <text x="427" y="151" fill="#93c5fd" font-size="11" class="mono">easeOutCubic(t)</text>
        <text id="val" x="427" y="168" fill="#f3efe6" font-size="11" class="mono">delta: +42.0%</text>
      </svg>
      <div class="mono" style="font-size:11px;color:#9ca3af;">RGBA Frame Pipe -> FFmpeg H.264 + Ducking</div>
    </div>"""
    js = """
    const x = 40 + t * 520;
    const y1 = 160 - 125 * Math.pow(Math.sin(t * Math.PI * 0.5), 1.4);
    const y2 = 140 - 45 * Math.sin(t * TAU);
    document.getElementById('playhead').setAttribute('x1', x);
    document.getElementById('playhead').setAttribute('x2', x);
    document.getElementById('dot1').setAttribute('cx', x);
    document.getElementById('dot1').setAttribute('cy', y1);
    document.getElementById('dot2').setAttribute('cx', x);
    document.getElementById('dot2').setAttribute('cy', y2);
    document.getElementById('clock').textContent = 't = ' + (t * 3.0).toFixed(2) + 's';
    document.getElementById('val').textContent = 'signal: ' + (50 + 48 * Math.sin(t * TAU)).toFixed(1) + ' dB';
    """
    return _wrap_html(body, js)


def _scene_character_animation() -> str:
    body = """
    <div style="width:100%;height:100%;background:linear-gradient(135deg,#1d192c,#11141c);display:flex;padding:22px;gap:20px;align-items:center;">
      <svg viewBox="0 0 300 300" width="280" height="280" style="background:#151826;border:1px solid #2b3147;border-radius:14px;">
        <circle cx="150" cy="260" rx="60" r="18" fill="#090a0f" opacity="0.5"/>
        <g id="char">
          <rect x="115" y="152" width="70" height="90" rx="22" fill="#f0a83c"/>
          <circle cx="150" cy="96" r="46" fill="#ffd4b2"/>
          <path d="M104 92 C104 48, 196 48, 196 92 C182 70, 118 70, 104 92 Z" fill="#2a2342"/>
          <circle cx="134" cy="96" r="5" fill="#181820"/>
          <circle cx="166" cy="96" r="5" fill="#181820"/>
          <ellipse id="mouth" cx="150" cy="116" rx="10" ry="6" fill="#9c3333"/>
          <g id="arm" style="transform-origin:182px 170px;">
            <path d="M182 170 Q222 140 236 105" stroke="#ffd4b2" stroke-width="14" stroke-linecap="round" fill="none"/>
            <circle cx="236" cy="102" r="9" fill="#ffd4b2"/>
          </g>
        </g>
        <g stroke="#60a5fa" stroke-width="1.2" opacity="0.85">
          <circle cx="150" cy="96" r="3" fill="#60a5fa"/>
          <circle cx="150" cy="152" r="3" fill="#60a5fa"/>
          <circle cx="182" cy="170" r="3" fill="#60a5fa"/>
          <line x1="150" y1="96" x2="150" y2="152"/>
          <line x1="150" y1="152" x2="182" y2="170"/>
        </g>
      </svg>
      <div style="flex:1;display:flex;flex-direction:column;gap:12px;">
        <span class="mono" style="font-size:11px;color:#f0a83c;">CHARACTER RIG · 12 JOINTS</span>
        <div style="font-size:24px;font-weight:700;line-height:1.15;">Reusable Cartoon Character Series</div>
        <div class="mono" style="font-size:11px;color:#9ca3af;">State: HAPPY_WAVE · Viseme Blend + HyperFrames Capture</div>
        <div style="background:#181c28;border:1px solid #2b3245;border-radius:8px;padding:10px;font-size:11px;" class="mono">
          <div>lip_sync: <span id="vis" style="color:#7ee081;">OH</span></div>
          <div>head_bob: <span id="hb" style="color:#60a5fa;">+2.4px</span></div>
          <div>bg_plate: clean archival</div>
        </div>
      </div>
    </div>"""
    js = """
    const wave = Math.sin(t * TAU * 2) * 18;
    const bob = Math.sin(t * TAU) * 4;
    const open = 2 + Math.abs(Math.sin(t * TAU * 3)) * 7;
    document.getElementById('arm').style.transform = `rotate(${wave}deg)`;
    document.getElementById('char').setAttribute('transform', `translate(0, ${bob})`);
    document.getElementById('mouth').setAttribute('ry', open.toFixed(1));
    const vis = ['AA', 'OH', 'EE', 'MM'][Math.floor(t * 8) % 4];
    document.getElementById('vis').textContent = vis;
    document.getElementById('hb').textContent = (bob >= 0 ? '+' : '') + bob.toFixed(1) + 'px';
    """
    return _wrap_html(body, js)


def _scene_beat_synced_mv() -> str:
    body = """
    <div style="width:100%;height:100%;background:linear-gradient(180deg,#19092b,#090a14);padding:20px;display:flex;flex-direction:column;justify-content:space-between;position:relative;">
      <div style="display:flex;justify-content:space-between;align-items:center;z-index:2;">
        <span class="mono" style="font-size:11px;color:#f472b6;">BEAT-SYNCED ANIME MV · HPSS</span>
        <span id="beat" class="mono" style="font-size:12px;color:#f0a83c;background:#1d1226;border:1px solid #f0a83c;padding:2px 8px;border-radius:4px;">BPM 128 · BEAT 1/8</span>
      </div>
      <div id="sky" style="position:relative;height:190px;display:flex;align-items:flex-end;gap:6px;padding:0 10px;">
        <div id="sun" style="position:absolute;left:50%;top:18px;width:110px;height:110px;margin-left:-55px;border-radius:50%;background:radial-gradient(circle,#fde047,#f43f5e 70%,transparent);"></div>
      </div>
      <div class="mono" style="font-size:11px;color:#c4b5fd;z-index:2;">Whisper Lyrics + Librosa Onset Shots · 24 fps BT.709 QA Pass</div>
    </div>
    <script>
      const sky = document.getElementById('sky');
      for (let i = 0; i < 24; i++) {
        const b = document.createElement('div');
        b.id = 'bar_' + i;
        b.style.cssText = 'flex:1;background:linear-gradient(180deg,#f0a83c,#ec4899);border-radius:3px 3px 0 0;z-index:2;';
        sky.appendChild(b);
      }
    </script>"""
    js = """
    const beat = (Math.floor(t * 8) % 8) + 1;
    const pulse = 1 + 0.14 * Math.pow(Math.abs(Math.sin(t * TAU * 4)), 4);
    document.getElementById('beat').textContent = `BPM 128 · BEAT ${beat}/8`;
    document.getElementById('sun').style.transform = `scale(${pulse})`;
    for (let i = 0; i < 24; i++) {
      const h = 28 + 120 * Math.abs(Math.sin(t * TAU * 2 + i * 0.45));
      document.getElementById('bar_' + i).style.height = h.toFixed(0) + 'px';
    }
    """
    return _wrap_html(body, js)


def _scene_cv_biomechanics() -> str:
    body = """
    <div style="width:100%;height:100%;background:#0a0d12;display:flex;padding:16px;gap:14px;">
      <div style="flex:1;position:relative;background:#121720;border:1px solid #242e3f;border-radius:10px;overflow:hidden;">
        <svg viewBox="0 0 360 328" width="360" height="328">
          <rect x="20" y="290" width="320" height="6" fill="#2c3547"/>
          <g id="barbell">
            <line x1="60" y1="115" x2="300" y2="115" stroke="#cbd5e1" stroke-width="5"/>
            <rect x="44" y="88" width="14" height="54" rx="3" fill="#f0a83c"/>
            <rect x="302" y="88" width="14" height="54" rx="3" fill="#f0a83c"/>
          </g>
          <g stroke="#22c55e" stroke-width="3" fill="#22c55e">
            <circle cx="180" cy="96" r="11" fill="none" stroke-width="2.5"/>
            <line x1="180" y1="110" x2="180" y2="195"/>
            <line id="larm" x1="180" y1="130" x2="132" y2="115"/>
            <line id="rarm" x1="180" y1="130" x2="228" y2="115"/>
            <line x1="180" y1="195" x2="152" y2="286"/>
            <line x1="180" y1="195" x2="208" y2="286"/>
            <circle cx="132" cy="115" r="4"/><circle cx="228" cy="115" r="4"/>
            <circle cx="180" cy="195" r="4"/>
          </g>
          <text x="16" y="28" fill="#7ee081" font-size="11" class="mono">POSE_LANDMARKER_HEAVY · 33 KP</text>
          <text x="16" y="46" fill="#f0a83c" font-size="11" class="mono">0.45m PLATE CAL · LK FLOW</text>
        </svg>
      </div>
      <div style="width:225px;background:#12161f;border:1px solid #263042;border-radius:10px;padding:14px;display:flex;flex-direction:column;justify-content:space-between;">
        <div>
          <div class="mono" style="font-size:10px;color:#f0a83c;">410px BIOMECHANICS HUD</div>
          <div style="font-size:17px;font-weight:700;margin-top:4px;">Overhead Push Press</div>
        </div>
        <div class="mono" style="font-size:12px;display:flex;flex-direction:column;gap:8px;">
          <div style="display:flex;justify-content:space-between;"><span style="color:#9ca3af;">ELBOW LOCK</span><span id="ang" style="color:#7ee081;">176.2 deg</span></div>
          <div style="display:flex;justify-content:space-between;"><span style="color:#9ca3af;">BAR VEL</span><span id="vel" style="color:#60a5fa;">1.42 m/s</span></div>
          <div style="display:flex;justify-content:space-between;"><span style="color:#9ca3af;">REPS VALID</span><span>3 / 3</span></div>
        </div>
        <div style="background:#0f2419;border:1px solid #22c55e;border-radius:8px;padding:10px;text-align:center;">
          <div class="mono" style="font-size:10px;color:#86efac;">9-CHECK RUBRIC</div>
          <div class="mono" style="font-size:24px;font-weight:700;color:#7ee081;">96 / 100</div>
        </div>
      </div>
    </div>"""
    js = """
    const lift = Math.sin(t * TAU) * 28;
    const y = 115 - lift;
    document.getElementById('barbell').setAttribute('transform', `translate(0, ${-lift})`);
    document.getElementById('larm').setAttribute('y2', y);
    document.getElementById('rarm').setAttribute('y2', y);
    document.getElementById('ang').textContent = (158 + 18 * (0.5 + 0.5 * Math.sin(t * TAU))).toFixed(1) + ' deg';
    document.getElementById('vel').textContent = (0.6 + 1.1 * Math.abs(Math.cos(t * TAU))).toFixed(2) + ' m/s';
    """
    return _wrap_html(body, js)


def _scene_dynamic_relighting() -> str:
    body = """
    <div style="width:100%;height:100%;background:#090b10;position:relative;display:flex;align-items:center;justify-content:center;overflow:hidden;">
      <div id="amb" style="position:absolute;width:460px;height:460px;border-radius:50%;background:radial-gradient(circle,rgba(240,168,60,0.45),transparent 65%);"></div>
      <div id="cyn" style="position:absolute;width:420px;height:420px;border-radius:50%;background:radial-gradient(circle,rgba(56,189,248,0.35),transparent 65%);"></div>
      <div style="position:relative;width:190px;height:190px;border-radius:50%;background:radial-gradient(circle at 35% 32%,#e5e7eb,#4b5563 55%,#111827 92%);box-shadow:0 24px 60px rgba(0,0,0,0.8);"></div>
      <div style="position:absolute;top:18px;left:22px;right:22px;display:flex;justify-content:space-between;">
        <span class="mono" style="font-size:11px;color:#f0a83c;">G-BUFFER NORMAL + DEPTH PBR</span>
        <span id="hud" class="mono" style="font-size:11px;color:#93c5fd;">AZ 135 deg · EL 28 deg</span>
      </div>
      <div style="position:absolute;bottom:18px;left:22px;right:22px;display:flex;justify-content:space-between;align-items:center;">
        <span style="font-size:16px;font-weight:700;">Single-Photo Three.js Deferred Relight</span>
        <span class="mono" style="font-size:11px;color:#9ca3af;">ACESFilmic GLSL</span>
      </div>
    </div>"""
    js = """
    const ax = Math.cos(t * TAU) * 180;
    const ay = Math.sin(t * TAU) * 90;
    document.getElementById('amb').style.transform = `translate(${ax}px, ${ay}px)`;
    document.getElementById('cyn').style.transform = `translate(${-ax*0.8}px, ${-ay*0.8}px)`;
    document.getElementById('hud').textContent = `AZ ${(t * 360).toFixed(0)} deg · KEY 3200K / RIM 6500K`;
    """
    return _wrap_html(body, js)


def _scene_geospatial_map() -> str:
    body = """
    <div style="width:100%;height:100%;background:#0a1018;position:relative;padding:20px;display:flex;flex-direction:column;justify-content:space-between;">
      <div style="display:flex;justify-content:space-between;z-index:2;">
        <span class="mono" style="font-size:11px;color:#f0a83c;">H3 RES-6 [LON, LAT] + DEM EXTRUSION</span>
        <span class="mono" style="font-size:11px;color:#7ee081;">MAPLIBRE GL JS 4.7 · 60 FPS</span>
      </div>
      <svg id="hexgrid" viewBox="0 0 600 230" width="600" height="230" style="z-index:2;"></svg>
      <div style="display:flex;justify-content:space-between;z-index:2;">
        <span style="font-size:15px;font-weight:700;">9 Civ Biomes · USGS 3DEP Slope & Trade Corridor</span>
        <span id="cam" class="mono" style="font-size:11px;color:#93c5fd;">BEARING 24 deg · PITCH 48 deg</span>
      </div>
    </div>
    <script>
      const svg = document.getElementById('hexgrid');
      const cols = ['#164e63','#0f766e','#3f6212','#854d0e','#9a3412','#1e3a8a'];
      let idx = 0;
      for (let r = 0; r < 5; r++) {
        for (let c = 0; c < 11; c++) {
          const cx = 55 + c * 48 + (r % 2) * 24;
          const cy = 50 + r * 34;
          const h = 10 + ((r * 7 + c * 11) % 5) * 6;
          const pts = [];
          for (let k = 0; k < 6; k++) {
            const a = (Math.PI / 3) * k + Math.PI / 6;
            pts.push(`${(cx + 21 * Math.cos(a)).toFixed(1)},${(cy - h * 0.4 + 13 * Math.sin(a)).toFixed(1)}`);
          }
          const poly = document.createElementNS('http://www.w3.org/2000/svg', 'polygon');
          poly.setAttribute('points', pts.join(' '));
          poly.setAttribute('fill', cols[(r + c) % cols.length]);
          poly.setAttribute('stroke', '#f0a83c');
          poly.setAttribute('stroke-width', (r===2 && c>=3 && c<=7) ? '2' : '0.7');
          poly.id = 'hx_' + (idx++);
          svg.appendChild(poly);
        }
      }
      const route = document.createElementNS('http://www.w3.org/2000/svg', 'polyline');
      route.setAttribute('points', '165,115 260,92 355,112 450,86');
      route.setAttribute('fill', 'none');
      route.setAttribute('stroke', '#f0a83c');
      route.setAttribute('stroke-width', '3.5');
      route.setAttribute('stroke-dasharray', '10 6');
      route.id = 'route';
      svg.appendChild(route);
    </script>"""
    js = """
    document.getElementById('route').style.strokeDashoffset = (-t * 120).toFixed(1);
    document.getElementById('cam').textContent = `BEARING ${(18 + Math.sin(t*TAU)*14).toFixed(0)} deg · ELEV ${(1420 + Math.cos(t*TAU)*80).toFixed(0)}m`;
    """
    return _wrap_html(body, js)


def _scene_parallax_scrollytelling() -> str:
    body = """
    <div style="width:100%;height:100%;background:linear-gradient(180deg,#1e293b,#0f172a);position:relative;overflow:hidden;">
      <div id="far" style="position:absolute;bottom:90px;left:-60px;right:-60px;height:140px;background:linear-gradient(120deg,#334155,#1e293b);clip-path:polygon(0 100%,15% 40%,38% 72%,62% 28%,85% 60%,100% 25%,100% 100%);"></div>
      <div id="mid" style="position:absolute;bottom:40px;left:-60px;right:-60px;height:120px;background:linear-gradient(120deg,#475569,#0f172a);clip-path:polygon(0 100%,22% 55%,48% 20%,76% 62%,100% 35%,100% 100%);"></div>
      <div id="fg" style="position:absolute;bottom:-10px;left:-60px;right:-60px;height:75px;background:#090b10;"></div>
      <div id="hero" style="position:relative;z-index:3;padding:28px 34px;display:flex;justify-content:space-between;align-items:center;height:100%;">
        <div style="max-width:340px;">
          <span class="mono" style="font-size:11px;color:#f0a83c;">MULTI-PLANE RGBA PARALLAX</span>
          <div style="font-size:30px;font-weight:700;line-height:1.1;margin-top:6px;">Scroll-Scrubbed Storytelling</div>
          <div class="mono" style="font-size:11px;color:#cbd5e1;margin-top:8px;">4 Alpha Planes · Motion Spring + GPU Blur</div>
        </div>
        <div style="width:110px;height:170px;border-radius:16px;background:linear-gradient(160deg,#f0a83c,#b45309);border:2px solid #fde68a;display:flex;align-items:center;justify-content:center;font-weight:700;color:#111;box-shadow:0 20px 50px rgba(0,0,0,0.6);">RGBA HERO</div>
      </div>
    </div>"""
    js = """
    const p = Math.sin(t * TAU) * 18;
    document.getElementById('far').style.transform = `translateX(${p * 0.4}px)`;
    document.getElementById('mid').style.transform = `translateX(${-p * 0.9}px)`;
    document.getElementById('fg').style.transform = `translateX(${p * 1.4}px)`;
    """
    return _wrap_html(body, js)


def _scene_sprite_game() -> str:
    body = """
    <div style="width:100%;height:100%;background:#132a1c;position:relative;padding:18px;display:flex;flex-direction:column;justify-content:space-between;">
      <div style="display:flex;justify-content:space-between;z-index:2;">
        <span class="mono" style="font-size:11px;color:#fde047;background:#0b1912;padding:3px 8px;border-radius:4px;">PHASER 3 · SceneFromImage.ts</span>
        <span class="mono" style="font-size:11px;color:#7ee081;background:#0b1912;padding:3px 8px;border-radius:4px;">ySortLayer · 0..1000 box2d</span>
      </div>
      <div style="position:relative;height:220px;border:2px solid #2b4d37;border-radius:10px;background:linear-gradient(180deg,#204830,#183524);overflow:hidden;">
        <div style="position:absolute;top:0;bottom:0;left:265px;width:90px;background:linear-gradient(90deg,#0369a1,#0284c7,#0369a1);"></div>
        <div style="position:absolute;top:92px;left:255px;width:110px;height:46px;background:#92400e;border-top:4px solid #d97706;border-bottom:4px solid #78350f;"></div>
        <div id="hero" style="position:absolute;top:94px;width:28px;height:36px;background:#f0a83c;border:2px solid #fff;border-radius:6px;"></div>
        <div style="position:absolute;top:86px;left:430px;width:44px;height:48px;background:#475569;border:2px solid #94a3b8;border-radius:6px;"></div>
        <div style="position:absolute;bottom:14px;left:18px;background:rgba(9,13,11,0.88);border:1px solid #f0a83c;border-radius:6px;padding:6px 10px;" class="mono">
          <span style="font-size:11px;color:#fde047;">[E] Inspect Shrine · Bridge Collider Active</span>
        </div>
      </div>
      <div class="mono" style="font-size:11px;color:#a7f3d0;">NanoBanana 3 RGBA Sprite Sheet (4 Frames) -> Arcade Physics</div>
    </div>"""
    js = """
    const x = 140 + 250 * (0.5 - 0.5 * Math.cos(t * TAU));
    const bob = Math.abs(Math.sin(t * TAU * 4)) * 5;
    document.getElementById('hero').style.left = x.toFixed(1) + 'px';
    document.getElementById('hero').style.transform = `translateY(${-bob}px)`;
    """
    return _wrap_html(body, js)


def _scene_website_builder() -> str:
    body = """
    <div style="width:100%;height:100%;background:#0c0d12;padding:18px;display:flex;gap:14px;">
      <div style="flex:1;background:#151822;border:1px solid #2b3145;border-radius:10px;overflow:hidden;display:flex;flex-direction:column;">
        <div style="background:#1c202c;padding:7px 12px;display:flex;align-items:center;gap:6px;border-bottom:1px solid #2a3142;">
          <span style="width:8px;height:8px;border-radius:50%;background:#ef4444;"></span>
          <span style="width:8px;height:8px;border-radius:50%;background:#f59e0b;"></span>
          <span style="width:8px;height:8px;border-radius:50%;background:#22c55e;"></span>
          <span class="mono" style="font-size:10px;color:#9ca3af;margin-left:8px;">https://studio.selfhosted.local/</span>
        </div>
        <div id="web" style="padding:18px;position:relative;flex:1;">
          <div class="mono" style="font-size:10px;color:#60a5fa;">VITE + REACT · NGINX TAR.GZ</div>
          <div style="font-size:24px;font-weight:700;margin-top:6px;">Self-Hosted Web Studio</div>
          <div style="margin-top:12px;display:grid;grid-template-columns:1fr 1fr;gap:8px;">
            <div style="background:#1d2333;padding:10px;border-radius:6px;border:1px solid #2f384f;font-size:11px;">OFL Local Fonts</div>
            <div style="background:#1d2333;padding:10px;border-radius:6px;border:1px solid #2f384f;font-size:11px;">Zero Cloud Lock-In</div>
          </div>
        </div>
      </div>
      <div dir="rtl" style="width:165px;background:#151822;border:2px solid #f0a83c;border-radius:20px;padding:14px;display:flex;flex-direction:column;justify-content:space-between;">
        <div>
          <div class="mono" style="font-size:9px;color:#f0a83c;direction:ltr;">ar-KW-u-nu-latn</div>
          <div class="ar" style="font-size:15px;font-weight:700;margin-top:8px;">منصة النشر الذاتي</div>
          <div class="ar" style="font-size:11px;color:#cbd5e1;margin-top:6px;">2026 · 0-9 أرقام لاتينية</div>
        </div>
        <div style="background:#f0a83c;color:#111;text-align:center;padding:6px;border-radius:8px;font-size:11px;font-weight:700;" class="ar">معاينة 100%</div>
      </div>
    </div>"""
    js = """
    const y = Math.sin(t * TAU) * 6;
    document.getElementById('web').style.transform = `translateY(${y}px)`;
    """
    return _wrap_html(body, js)


def _scene_mobile_app() -> str:
    body = """
    <div style="width:100%;height:100%;background:radial-gradient(circle at 30% 25%,#162421,#0a0c10 70%);padding:18px 26px;display:flex;align-items:center;gap:24px;">
      <div style="width:170px;height:316px;border-radius:28px;border:3px solid #3f4656;background:#10141c;padding:14px;display:flex;flex-direction:column;justify-content:space-between;box-shadow:0 20px 50px rgba(0,0,0,0.7);">
        <div style="width:52px;height:8px;background:#262b36;border-radius:4px;margin:0 auto;"></div>
        <div id="screen" style="background:linear-gradient(150deg,#1b2434,#121824);border:1px solid #2b364d;border-radius:14px;padding:12px;">
          <div class="mono" style="font-size:9px;color:#7ee081;">FLUTTER IMPELLER</div>
          <div style="font-size:15px;font-weight:700;margin-top:4px;">Wallet & Booking</div>
          <div class="mono" style="font-size:18px;font-weight:700;color:#f0a83c;margin-top:8px;" id="amt">128.50 KWD</div>
        </div>
        <div style="display:flex;justify-content:space-around;">
          <span style="width:28px;height:6px;border-radius:3px;background:#f0a83c;"></span>
          <span style="width:28px;height:6px;border-radius:3px;background:#334155;"></span>
        </div>
      </div>
      <div style="flex:1;display:flex;flex-direction:column;gap:12px;">
        <span class="mono" style="font-size:11px;color:#7ee081;">MOBILE APP BUILDER · iOS + ANDROID</span>
        <div style="font-size:24px;font-weight:700;line-height:1.15;">Signed .apk / .aab + Xcode Archive</div>
        <div class="mono" style="font-size:11px;color:#9ca3af;">TEAM: CHZPP8J8LH · RTL ar-KW-u-nu-latn · ADB QA Gate</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;" class="mono">
          <span style="font-size:10px;background:#17221d;border:1px solid #2d5a42;color:#7ee081;padding:4px 8px;border-radius:5px;">app-release.apk</span>
          <span style="font-size:10px;background:#171d29;border:1px solid #304569;color:#93c5fd;padding:4px 8px;border-radius:5px;">Runner.xcarchive</span>
        </div>
      </div>
    </div>"""
    js = """
    const sc = 0.97 + 0.03 * Math.sin(t * TAU);
    document.getElementById('screen').style.transform = `scale(${sc})`;
    document.getElementById('amt').textContent = (120 + 16 * Math.sin(t * TAU)).toFixed(2) + ' KWD';
    """
    return _wrap_html(body, js)


def _scene_screen_demo() -> str:
    body = """
    <div style="width:100%;height:100%;background:#0e1015;padding:20px;position:relative;overflow:hidden;">
      <div style="width:100%;height:100%;background:#151821;border:1px solid #2b3142;border-radius:10px;padding:16px;display:flex;flex-direction:column;justify-content:space-between;">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <span class="mono" style="font-size:11px;color:#f0a83c;">SCREEN DEMO & PRODUCT TOUR</span>
          <span class="mono" style="font-size:11px;background:#222838;padding:3px 9px;border-radius:4px;border:1px solid #3c465e;">Cmd + K Palette</span>
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;">
          <div style="background:#1c212e;border:1px solid #2d3448;border-radius:8px;padding:14px;"><div class="mono" style="font-size:10px;color:#9ca3af;">UPLOAD</div><div style="font-size:15px;font-weight:700;margin-top:4px;">01. Brief</div></div>
          <div id="focus" style="background:#232018;border:2px solid #f0a83c;border-radius:8px;padding:14px;"><div class="mono" style="font-size:10px;color:#f0a83c;">SPOTLIGHT ZOOM</div><div style="font-size:15px;font-weight:700;margin-top:4px;">02. Render</div></div>
          <div style="background:#1c212e;border:1px solid #2d3448;border-radius:8px;padding:14px;"><div class="mono" style="font-size:10px;color:#9ca3af;">PUBLISH</div><div style="font-size:15px;font-weight:700;margin-top:4px;">03. Export</div></div>
        </div>
        <div class="mono" style="font-size:11px;color:#93c5fd;">Playwright Capture + Animated Cursor + Callout Rings</div>
      </div>
      <svg id="cursor" viewBox="0 0 28 28" width="28" height="28" style="position:absolute;top:150px;left:280px;filter:drop-shadow(0 4px 8px rgba(0,0,0,0.8));">
        <polygon points="4,2 24,14 14,17 11,26" fill="#f3efe6" stroke="#111" stroke-width="1.5"/>
      </svg>
    </div>"""
    js = """
    const cx = 180 + 170 * (0.5 - 0.5 * Math.cos(t * TAU));
    const cy = 145 + 32 * Math.sin(t * TAU * 2);
    document.getElementById('cursor').style.left = cx.toFixed(1) + 'px';
    document.getElementById('cursor').style.top = cy.toFixed(1) + 'px';
    """
    return _wrap_html(body, js)


def _scene_talking_head() -> str:
    body = """
    <div style="width:100%;height:100%;background:linear-gradient(135deg,#181c24,#0d0f14);padding:20px;display:flex;gap:16px;align-items:center;">
      <div style="width:270px;height:280px;border-radius:12px;background:#1f2430;border:1px solid #333b4f;position:relative;display:flex;align-items:center;justify-content:center;">
        <div style="width:92px;height:92px;border-radius:50%;background:#eab38f;position:relative;top:-22px;"></div>
        <div style="width:160px;height:85px;border-radius:70px 70px 0 0;background:#334155;position:absolute;bottom:0;"></div>
        <div style="position:absolute;bottom:14px;left:12px;right:12px;background:rgba(12,13,18,0.9);border-left:3px solid #f0a83c;padding:6px 10px;">
          <div style="font-size:12px;font-weight:700;">Dr. Tariq Al-Salem</div>
          <div class="mono" style="font-size:10px;color:#f0a83c;">MANAGING PARTNER · KLI</div>
        </div>
      </div>
      <div style="flex:1;display:flex;flex-direction:column;gap:12px;">
        <span class="mono" style="font-size:11px;color:#7ee081;">TRANSCRIPT CUT + B-ROLL · -14 LUFS</span>
        <div style="background:#161922;border:1px solid #2b3244;border-radius:8px;padding:12px;">
          <div class="mono" style="font-size:10px;color:#9ca3af;">HIGHLIGHTED CAPTION</div>
          <div style="font-size:17px;font-weight:700;margin-top:4px;">"Silence trimmed &amp; <span style="background:#f0a83c;color:#111;padding:0 5px;border-radius:3px;">B-roll synced</span> automatically."</div>
        </div>
        <div id="wave" style="height:44px;display:flex;align-items:center;gap:4px;"></div>
      </div>
    </div>
    <script>
      const w = document.getElementById('wave');
      for (let i = 0; i < 28; i++) {
        const d = document.createElement('div');
        d.id = 'tw_' + i;
        d.style.cssText = 'flex:1;background:#60a5fa;border-radius:2px;';
        w.appendChild(d);
      }
    </script>"""
    js = """
    for (let i = 0; i < 28; i++) {
      const h = 8 + 30 * Math.abs(Math.sin(t * TAU * 3 + i * 0.5));
      document.getElementById('tw_' + i).style.height = h.toFixed(0) + 'px';
    }
    """
    return _wrap_html(body, js)


def _scene_avatar_spokesperson() -> str:
    body = """
    <div style="width:100%;height:100%;background:radial-gradient(circle at 75% 30%,#271d14,#0b0c10 70%);padding:22px;display:flex;gap:18px;align-items:center;">
      <div style="flex:1;background:#141720;border:1px solid #2e3446;border-radius:10px;padding:16px;height:250px;display:flex;flex-direction:column;justify-content:space-between;">
        <span class="mono" style="font-size:10px;color:#f0a83c;">RUNWAY ALEPH SPOKESPERSON</span>
        <div style="font-size:22px;font-weight:700;line-height:1.2;">Q4 Product Onboarding &amp; Executive Brief</div>
        <div style="display:flex;flex-direction:column;gap:6px;" class="mono">
          <div style="font-size:11px;color:#7ee081;">01 · Election Signed Before Render</div>
          <div style="font-size:11px;color:#93c5fd;">02 · Studio Voice + Keynote Lower-Third</div>
        </div>
      </div>
      <div id="pip" style="width:210px;height:250px;border-radius:12px;border:2px solid #f0a83c;background:linear-gradient(180deg,#232938,#141720);display:flex;flex-direction:column;align-items:center;justify-content:flex-end;position:relative;overflow:hidden;">
        <div style="width:74px;height:74px;border-radius:50%;background:#f1c2a0;position:absolute;top:52px;"></div>
        <div style="width:136px;height:96px;border-radius:64px 64px 0 0;background:#1e293b;border-top:3px solid #f0a83c;"></div>
        <span class="mono" style="position:absolute;top:10px;left:10px;font-size:10px;color:#7ee081;background:#0c0f14;padding:2px 6px;border-radius:4px;">LIVE AVATAR</span>
      </div>
    </div>"""
    js = """
    const dy = Math.sin(t * TAU) * 3;
    document.getElementById('pip').style.transform = `translateY(${dy}px)`;
    """
    return _wrap_html(body, js)


def _scene_clip_factory() -> str:
    body = """
    <div style="width:100%;height:100%;background:#0b0c10;padding:18px;display:flex;flex-direction:column;justify-content:space-between;">
      <div style="display:flex;justify-content:space-between;align-items:center;">
        <span class="mono" style="font-size:11px;color:#f0a83c;">CLIP FACTORY · 16:9 WEBINAR -> 3 REELS</span>
        <span class="mono" style="font-size:11px;color:#7ee081;">WHISPERX + HOOK SCORER</span>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:14px;height:230px;">
        <div id="c1" style="background:linear-gradient(160deg,#1f2937,#0f172a);border:2px solid #f0a83c;border-radius:12px;padding:12px;display:flex;flex-direction:column;justify-content:space-between;">
          <span class="mono" style="font-size:10px;color:#7ee081;">CLIP 01 · SCORE 94</span>
          <div style="font-size:15px;font-weight:700;text-align:center;color:#fde047;">"Why Local Pipelines Win"</div>
          <span class="mono" style="font-size:10px;color:#9ca3af;text-align:center;">00:42 · 9:16 REEL</span>
        </div>
        <div id="c2" style="background:linear-gradient(160deg,#1f2937,#0f172a);border:1px solid #334155;border-radius:12px;padding:12px;display:flex;flex-direction:column;justify-content:space-between;">
          <span class="mono" style="font-size:10px;color:#93c5fd;">CLIP 02 · SCORE 89</span>
          <div style="font-size:15px;font-weight:700;text-align:center;">"3-Gate QA Lock"</div>
          <span class="mono" style="font-size:10px;color:#9ca3af;text-align:center;">02:15 · 9:16 REEL</span>
        </div>
        <div id="c3" style="background:linear-gradient(160deg,#1f2937,#0f172a);border:1px solid #334155;border-radius:12px;padding:12px;display:flex;flex-direction:column;justify-content:space-between;">
          <span class="mono" style="font-size:10px;color:#c4b5fd;">CLIP 03 · SCORE 86</span>
          <div style="font-size:15px;font-weight:700;text-align:center;">"Export Once, Run Everywhere"</div>
          <span class="mono" style="font-size:10px;color:#9ca3af;text-align:center;">05:08 · 9:16 REEL</span>
        </div>
      </div>
      <div class="mono" style="font-size:11px;color:#9ca3af;">ASS Karaoke Subtitles + EBU R128 -14 LUFS</div>
    </div>"""
    js = """
    const d1 = Math.sin(t * TAU) * 5;
    document.getElementById('c1').style.transform = `translateY(${d1}px)`;
    document.getElementById('c2').style.transform = `translateY(${-d1}px)`;
    document.getElementById('c3').style.transform = `translateY(${d1}px)`;
    """
    return _wrap_html(body, js)


def _scene_podcast_repurpose() -> str:
    body = """
    <div style="width:100%;height:100%;background:linear-gradient(145deg,#191624,#0b0c10);padding:22px;display:flex;flex-direction:column;justify-content:space-between;">
      <div style="display:flex;justify-content:space-between;">
        <span class="mono" style="font-size:11px;color:#f0a83c;">PODCAST REPURPOSE · DIARIZATION</span>
        <span class="mono" style="font-size:11px;color:#60a5fa;">EP 42 · 01:12 -> 00:45 REEL</span>
      </div>
      <div style="display:flex;gap:14px;align-items:center;">
        <div style="flex:1;background:#181b26;border:2px solid #f0a83c;border-radius:10px;padding:14px;">
          <span class="mono" style="font-size:10px;color:#f0a83c;">SPEAKER A · HOST</span>
          <div style="font-size:16px;font-weight:700;margin-top:6px;">"Every render checks luminance before ship."</div>
        </div>
        <div style="flex:1;background:#151822;border:1px solid #2b3244;border-radius:10px;padding:14px;">
          <span class="mono" style="font-size:10px;color:#93c5fd;">SPEAKER B · GUEST</span>
          <div style="font-size:16px;font-weight:700;margin-top:6px;">"Zero cloud lock-in across all 30 workflows."</div>
        </div>
      </div>
      <div id="pwave" style="height:56px;display:flex;align-items:center;gap:4px;background:#12151e;border-radius:8px;padding:8px 12px;border:1px solid #262c3d;"></div>
    </div>
    <script>
      const pw = document.getElementById('pwave');
      for (let i = 0; i < 36; i++) {
        const b = document.createElement('div');
        b.id = 'pw_' + i;
        b.style.cssText = 'flex:1;background:#f0a83c;border-radius:2px;';
        pw.appendChild(b);
      }
    </script>"""
    js = """
    for (let i = 0; i < 36; i++) {
      const h = 8 + 34 * Math.abs(Math.sin(t * TAU * 4 + i * 0.35));
      document.getElementById('pw_' + i).style.height = h.toFixed(0) + 'px';
    }
    """
    return _wrap_html(body, js)


def _scene_localization_dub() -> str:
    body = """
    <div style="width:100%;height:100%;background:#0c0e14;padding:20px;display:flex;flex-direction:column;justify-content:space-between;">
      <div style="display:flex;justify-content:space-between;">
        <span class="mono" style="font-size:11px;color:#f0a83c;">LOCALIZATION &amp; RTL DUB · EN -> ar-KW</span>
        <span class="mono" style="font-size:11px;color:#7ee081;">LATIN DIGITS 0-9 LOCKED</span>
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:14px;height:215px;">
        <div style="background:#141822;border:1px solid #2b3347;border-radius:10px;padding:16px;display:flex;flex-direction:column;justify-content:space-between;">
          <span class="mono" style="font-size:10px;color:#93c5fd;">SOURCE · LTR EN</span>
          <div style="font-size:18px;font-weight:700;line-height:1.3;">"Release 2026 cuts latency by 45%."</div>
          <div class="mono" style="font-size:10px;color:#9ca3af;">TC 00:01:12 -> DUB TRACK</div>
        </div>
        <div dir="rtl" style="background:#1a1610;border:2px solid #f0a83c;border-radius:10px;padding:16px;display:flex;flex-direction:column;justify-content:space-between;">
          <span class="mono" style="font-size:10px;color:#f0a83c;direction:ltr;">TARGET · RTL ar-KW-u-nu-latn</span>
          <div class="ar" style="font-size:19px;font-weight:700;line-height:1.4;">"إصدار 2026 يقلل زمن المعالجة بنسبة 45%."</div>
          <div id="prog" class="mono" style="font-size:10px;color:#7ee081;direction:ltr;">TTS LIP-MATCH: 98.4%</div>
        </div>
      </div>
      <div class="mono" style="font-size:11px;color:#9ca3af;">ASS RTL Subtitles + Sidechain Ducking + Arabic QA</div>
    </div>"""
    js = """
    document.getElementById('prog').textContent = 'DUB SYNC: ' + (96 + 3.8 * Math.sin(t * TAU)).toFixed(1) + '%';
    """
    return _wrap_html(body, js)


def _scene_kli_daily_reel() -> str:
    body = """
    <div style="width:100%;height:100%;background:#090a0d;padding:16px 24px;display:flex;gap:24px;align-items:center;">
      <div dir="rtl" style="width:185px;height:324px;border-radius:16px;border:2px solid #f0a83c;background:linear-gradient(180deg,#191611,#0e0f12);padding:16px;display:flex;flex-direction:column;justify-content:space-between;box-shadow:0 18px 40px rgba(0,0,0,0.75);">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <span class="mono" style="font-size:9px;color:#f0a83c;direction:ltr;">9:16 REEL</span>
          <span class="mono" style="font-size:9px;color:#7ee081;direction:ltr;">2026</span>
        </div>
        <div>
          <div class="ar" style="font-size:12px;color:#f0a83c;font-weight:700;">مكتب الكويت للمعلومات القانونية</div>
          <div class="ar" style="font-size:21px;font-weight:700;line-height:1.35;margin-top:8px;">المادة 14 من قانون العمل الكويتي</div>
          <div class="ar" style="font-size:12px;color:#cbd5e1;margin-top:8px;">أوقات العمل الرسمية 8 ساعات يوميا بحد أقصى 48 ساعة.</div>
        </div>
        <div id="stamp" class="mono" style="font-size:10px;background:#0f2419;border:1px solid #22c55e;color:#7ee081;padding:5px 8px;border-radius:6px;text-align:center;direction:ltr;">KLI JUDGE · PASS</div>
      </div>
      <div style="flex:1;display:flex;flex-direction:column;gap:12px;">
        <span class="mono" style="font-size:11px;color:#f0a83c;">KLI DAILY ARABIC REEL · 9:16</span>
        <div style="font-size:23px;font-weight:700;line-height:1.15;">Unattended Daily Kuwaiti Legal Brief Reel</div>
        <div class="mono" style="font-size:11px;color:#9ca3af;">OFL Arabic Type (Cairo) + Latin 0-9 Digits + Automated Visual Judge</div>
      </div>
    </div>"""
    js = """
    const sc = 0.98 + 0.03 * Math.sin(t * TAU);
    document.getElementById('stamp').style.transform = `scale(${sc})`;
    """
    return _wrap_html(body, js)


def _scene_framework_smoke() -> str:
    body = """
    <div style="width:100%;height:100%;background:#0a0c10;padding:24px;display:flex;flex-direction:column;justify-content:space-between;">
      <div style="display:flex;justify-content:space-between;">
        <span class="mono" style="font-size:11px;color:#f0a83c;">FRAMEWORK CONTRACT SMOKE</span>
        <span class="mono" style="font-size:11px;color:#7ee081;">EXIT 0 · VERIFIED</span>
      </div>
      <div style="background:#12151d;border:1px solid #2b3244;border-radius:10px;padding:16px;font-size:12px;display:flex;flex-direction:column;gap:8px;" class="mono">
        <div style="color:#7ee081;">[PASS] schema: decision_log.json matches contract</div>
        <div style="color:#7ee081;">[PASS] stage_1: research -> checkpoint_research.json</div>
        <div style="color:#7ee081;">[PASS] stage_2: script -> events.jsonl synced</div>
        <div id="tick" style="color:#f0a83c;">[LIVE] sse heartbeat #12 · 0 errors</div>
      </div>
      <div class="mono" style="font-size:11px;color:#9ca3af;">2-Stage Determinism &amp; Checkpoint Parity Gate</div>
    </div>"""
    js = """
    document.getElementById('tick').textContent = `[LIVE] sse heartbeat #${10 + Math.floor(t * 20)} · 0 schema errors`;
    """
    return _wrap_html(body, js)
