"""Phase 9: edit filmed episodes into captioned demo clips with ffmpeg.

Editing only adds a title card, captions and labels, changes playback
speed and places two films side by side. It never cuts frames from inside
an episode, reorders them or alters what a frame shows: a clip shows the
whole re-executed episode from its first frame to its last, sped up by a
stated factor. Where two films of different length stand side by side,
the shorter one holds its last frame (the state in which that episode
ended) until the longer one ends.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FPS = 30


def _escape(text: str) -> str:
    return (text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’")
            .replace(",", "\\,"))


def _text(text: str, size: int, y: str, font: str = FONT, x: str = "(w-text_w)/2",
          color: str = "white") -> str:
    return (f"drawtext=fontfile={font}:expansion=none:text='{_escape(text)}':"
            f"fontsize={size}:"
            f"fontcolor={color}:x={x}:y={y}")


def _ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *args], check=True)


def title(lines: list[str], out: Path, width: int, height: int,
          seconds: float = 4.0) -> None:
    """A dark card: the first line as a heading, the rest below it."""
    filters = [_text(lines[0], 44, f"{height // 2 - 90}", BOLD)]
    for i, line in enumerate(lines[1:]):
        filters.append(_text(line, 26, f"{height // 2 - 10 + 40 * i}",
                             color="0xdddddd"))
    _ffmpeg(["-f", "lavfi", "-i",
             f"color=c=0x1b1d22:s={width}x{height}:r={FPS}:d={seconds}",
             "-vf", ",".join(filters), "-c:v", "libx264", "-pix_fmt", "yuv420p",
             str(out)])


def _caption_bar(caption: list[str], height: int) -> str:
    bar = 34 * len(caption) + 24
    parts = [f"drawbox=x=0:y=ih-{bar}:w=iw:h={bar}:color=black@0.62:t=fill"]
    for i, line in enumerate(caption):
        parts.append(_text(line, 24, f"h-{bar}+14+{34 * i}"))
    return ",".join(parts)


def single(film: Path, speed: float, caption: list[str], out: Path,
           width: int = 1280, height: int = 720) -> None:
    """One film, sped up, with a caption bar and the speed shown."""
    vf = (f"setpts=PTS/{speed},fps={FPS},scale={width}:{height},"
          f"{_caption_bar(caption, height)},"
          + _text(f"{speed:g}x speed, simulated time", 20, "16",
                  x="w-text_w-20", color="0xeeeeee"))
    _ffmpeg(["-i", str(film), "-vf", vf, "-an", "-c:v", "libx264", "-crf", "26",
             "-pix_fmt", "yuv420p", str(out)])


def pair(left: Path, right: Path, labels: tuple[str, str], speed: float,
         caption: list[str], out: Path, panel: tuple[int, int] = (960, 540)
         ) -> None:
    """Two films of the same configuration side by side, each labelled."""
    w, h = panel
    # A dark box behind each label keeps it readable when the arm passes under.
    lab = [_text(t, 26, "18", BOLD, x="(w-text_w)/2")
           + ":box=1:boxcolor=0x1b1d22@0.75:boxborderw=8" for t in labels]
    graph = (
        f"[0:v]setpts=PTS/{speed},fps={FPS},scale={w}:{h},{lab[0]}[a];"
        f"[1:v]setpts=PTS/{speed},fps={FPS},scale={w}:{h},{lab[1]}[b];"
        f"[a][b]hstack=inputs=2:shortest=0,"
        f"pad=iw:ih+{34 * len(caption) + 60}:0:0:color=0x1b1d22,"
        f"{_caption_bar(caption, h)},"
        + _text(f"{speed:g}x speed, simulated time", 20,
                f"h-{34 * len(caption) + 52}", x="w-text_w-20",
                color="0xbbbbbb") + "[v]")
    _ffmpeg(["-i", str(left), "-i", str(right), "-filter_complex", graph,
             "-map", "[v]", "-an", "-c:v", "libx264", "-crf", "26",
             "-pix_fmt", "yuv420p", str(out)])


def join(parts: list[Path], out: Path) -> None:
    """Concatenate clips of the same size (title card, then the clip)."""
    listing = out.with_suffix(".txt")
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in parts))
    _ffmpeg(["-f", "concat", "-safe", "0", "-i", str(listing), "-c:v", "libx264",
             "-crf", "26", "-pix_fmt", "yuv420p", str(out)])
    listing.unlink()
