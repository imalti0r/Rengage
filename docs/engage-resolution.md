# Engage resolution controls

Engage 2.0.0 draws at the window's size: the window is the game resolution (there
is no separate game-resolution row). Two more controls say how that resolution is
produced, in F1 → Screen → Picture, and a change takes effect at once — no restart.

- 3D render scale: Game, 50%, 75%, 100% or 150%. Game preserves Engage's own
  scene-dependent scale. A percentage overrides the render-pipeline camera scale;
  150% supersamples the scene and costs more GPU time and memory.
- Sharpness (0–100 %): applies to both upscalers. FSR 1 sharpens with RCAS; DLSS
  sharpens its output with a contrast-adaptive unsharp mask. DLSS reconstructs
  detail from sub-pixel jitter across frames, and this port cannot supply the
  game's projection matrix, so it feeds DLSS a zero jitter: the raw result is a
  little soft and the mask gives the crispness back. 0 turns it off.
- Upscaler (Scaling to the window): AMD FSR 1, Bilinear or NVIDIA DLSS. With
  DLSS, the mode (DLAA / Quality / Balanced / Performance / Ultra performance)
  divides the resolution the game draws at: Quality draws 1.5× smaller,
  Performance 2×, Ultra performance 3×, and DLSS upscales the picture back to
  the window's size. DLAA draws at the window's size and only anti-aliases.
  With DLSS on, the 3D render scale is pinned at 100 %: the mode already sets the
  render ratio and a second factor would compound with it (1080p Performance at
  50 % would draw 480p) and break the exact ratio DLSS requires.

The same settings can be written in `engage.ini` next to `engage.exe`:

```ini
[display]
window_size = 1920x1080
render_scale = game
```

`TOTK_WINDOW_SIZE` and `TOTK_RENDER_SCALE` environment variables override the file.
A window size that is not one of the sizes Engage draws — the six 16:9 sizes
(1280×720 … 3840×2160) and the 21:9 and 32:9 monitor sizes (2560×1080,
3440×1440, 3840×1600, 5120×2160, 3840×1080, 5120×1440) — makes the game use
the largest listed size that fits inside it. An unreadable scale falls back to
Game; a typed percentage is clamped to 25–200.
Window scaling, FSR presentation and color adjustment remain separate settings.

## Ultrawide interface

Engage's canvases scale with the screen width (Unity's CanvasScaler
MatchWidthOrHeight), so on a screen wider than 16:9 the interface grows past
the screen height and menus are cropped at the top and bottom. On those sizes
the port switches every canvas to Expand, the smaller of the width and height
ratios: the 1080-high layout stays whole and the extra width goes to the sides.
At 16:9 every mode gives the same scale, so the original code runs.

The game's menu cursor and screen-space helpers convert canvas units with
`Screen.width / 1920`. The same patch set (`engage_ui`, switched on only while
the output is wider than 16:9) points them at `Screen.height / 1080` to match
the canvas scale, so cursors stay on their rows and cursor stepping keeps the
row spacing.

## Guest memory

The game's render textures live in guest memory it maps itself, and a scene
change allocates the next scene's targets while the previous ones are still
mapped, so what has to fit the pool is the peak, not the average. Switch's
retail application pool (3.2 GiB) covers a 1080p session; a 4K window with the
scene supersampled past 100 % does not — the pool allocation fails and the game
crashes at the scene change (`texture view levels -1/1` in the log, with the
failed `MapPhysicalMemory` lines above it).

So the port raises the pool cap for the window size and the 3D scale: 20
bytes per window pixel above 1920×1080 — the display images and the UI are
window-sized even when DLSS makes the game draw smaller — and 32 bytes per
scene pixel the game draws above 1080p. The pool is a cap, not an
allocation — nothing is committed until the game maps it — and a session at
1080p with the game's own scale keeps Switch's exact retail value. The 3D
scale can change while the game runs, so a scale change raises the cap again
before the game rebuilds its buffers; scaling back down keeps the headroom,
and an explicit `TOTK_APP_POOL` stays the session's cap.

The guarded Engage patch table changes Unity's screen manager, NVN display-buffer
storage sizing, device extent and default depth-buffer dimensions together. Changing
only the screen manager leaves a 1080p buffer and clips the scene/UI at smaller
sizes. The scene patch supplies the final camera render scale in
`UniversalRenderPipeline.InitializeStackedCameraData`. It does not resize textures
in the host Vulkan renderer or apply TotK's resolution/HeapDef patches.

## Verification

On Windows with an RTX 4060, isolated runs of Engage 2.0.0 exercised the title,
opening sequence and prologue map/dialogue for about 70 game-clock seconds each.
Read-only instrumentation observed the buffers actually bound for rendering and
the image passed to presentation:

| Selected output | Scale | Measured output color/depth | Measured scene color/depth |
| --- | --- | --- | --- |
| 1280×720 | 50% | 1280×720 | 640×360 |
| 1600×900 | 75% | 1600×900 | 1200×675 |
| 1920×1080 | 100% | 1920×1080 | 1920×1080 |
| 2560×1440 | 150% | 2560×1440 | 3840×2160 |
| 1920×1080 | Game | 1920×1080 | 1920×1080 at title; 1728×972 in tested map scene |

Game is not a fixed 83%. The title/map measurements were the same before these
patches and with the candidate set to Game. Other scenes may choose other scales;
these observations do not establish a performance-driven dynamic-resolution policy.

Prologue screenshots at all four fixed combinations retain the full scene,
dialogue and portrait layout. All six F1 tabs were captured and the Screen tab
was inspected. Presentation remained RGBA8 sRGB, and the synthetic RGBA/BGRA sRGB
and color-adjustment readback probe passed. Validation layers were not enabled.
The menu's settings hook saved 1280×720/50% to the isolated candidate's INI; a new
process loaded those values and bound 1280×720 output and 640×360 scene buffers.
Other GPUs, handheld mode, combat effects, later chapters and long sessions remain
unverified. These runs are rendering checks, not performance benchmarks.
