# Script Director — CV Biomechanics HUD Pipeline

## Goal

Define concise, data-driven coaching cue templates and rep summary callouts triggered by deterministic rubric deductions (`script`).

## Guidelines

- Map exact coaching strings to rubric checks (e.g., `"Dip depth in range"` when `118° <= knee <= 142°`; `"Lock the elbows out fully, 167° at the top"` when median elbow `< 172°`).
- Format phase status bar (`dip | press | lockout | lower`) and rep summary metrics (`Dip depth, knee`, `Press time`, `Peak speed`, `Avg speed up`, `Hold at top`, `Peak speed vs rep 1 %`) using Latin digits `0-9`.
