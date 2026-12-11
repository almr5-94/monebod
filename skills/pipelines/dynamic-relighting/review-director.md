# Review Director — Dynamic Relighting Pipeline

## Goal

Audit G-buffer alignment, PBR material realism, shadow fidelity, and shader stability before handoff (`print_review` / `final_review`).

## QA Rubric

1. **G-Buffer Health**: All 4 PNGs exist, match source dimensions, and satisfy `std > 1.0`.
2. **Material Separation**: Matte brick/fabric remains diffuse (no plastic sheen); glossy surfaces produce sharp Cook-Torrance speculars.
3. **Shadow Fidelity**: Thin objects cast solid raymarched shadows (`delta < 0.06`) without light leaks or banding.
4. **Tone Mapping & Digits**: `acesFilm()` prevents highlight blowout; HUD telemetry uses Latin digits `0-9`.
5. **Keep-Media**: Prior G-buffers/renders archived under `components/`.
