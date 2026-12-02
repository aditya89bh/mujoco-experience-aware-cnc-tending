# Photoreal rendering in Blender

These two scripts re-render a **real simulated episode** with Blender's
Cycles path tracer. MuJoCo computes the motion; Blender adds only the
appearance:
- physically based materials;
- a procedural factory: concrete floor, safety fencing, a roller
  conveyor, pallets of stock, a row of machines, columns, roof beams and
  lighting.

No external assets are used.

## 1. Export an episode (this repository's Python environment)

```bash
python tools/blender/export_episode.py --out results/blender/cycle --speed 4
```

```bash
python tools/blender/export_episode.py --scenario F02 --severity high --controller reactive --out results/blender/f02 --speed 3
```

`--speed 4` samples 4 simulated seconds per second of video, so the 120 s
cycle becomes a 30 s clip (900 frames at 30 fps).

## 2. Render (Blender 4.x)

A test still (frame 300 is the arm loading the vise):

```bash
blender --background --python tools/blender/render_cell.py -- --scene results/blender/cycle --out results/blender/cycle/render --still 300
```

The whole clip as an MP4:

```bash
blender --background --python tools/blender/render_cell.py -- --scene results/blender/cycle --out results/blender/cycle/render --samples 96 --video
```

Options:

| Option | Effect |
| --- | --- |
| `--camera hero`, `showcase`, `door` or `wide` | camera framing (default `hero`) |
| `--frames 1-300` | render part of the clip |
| `--width` / `--height` | resolution (default 1920x1080) |
| `--samples N` | Cycles samples; with denoising 64-128 is usually clean |
| `--cpu` | force CPU rendering |
| `--save` | also write `cell.blend`, to open and adjust in Blender |

The script uses the GPU automatically when one is available (OptiX, CUDA,
HIP, Metal or oneAPI).

Rough cost per 1080p frame at 96 samples:
- a recent GPU: a few seconds;
- a CPU: about one to two minutes.

A 900-frame clip is therefore a GPU job. PNG frames (the default, without
`--video`) let an interrupted render resume with `--frames`.
