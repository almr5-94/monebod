# Brief Director — Dynamic Relighting Pipeline

## Goal

Collect the source photograph, target lighting behavior (interactive pointer spotlight, automated 360° azimuth sweep, or dramatic key/rim presets), and output target (WebGL interactive canvas and/or MP4 video) into `brief` / `print_brief`.

## Checklist

1. Source photograph path (`user_assets`) and resolution/aspect ratio.
2. Material highlights vs matte regions (e.g., glossy guitar lacquer `[0.12, 0.24]` vs matte brick/fabric `[0.80, 0.96]`).
3. Delivery target: interactive WebGL2 canvas (`DeferredRelightEngine.ts`) and/or FFmpeg azimuth sweep MP4.
4. Confirm `GEMINI_API_KEY` availability vs `offline_fallback=True` (Sobel-gradient G-buffer estimation).
