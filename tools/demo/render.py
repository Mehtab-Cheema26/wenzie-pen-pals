"""Refresh the README preview and captioned MP4 from Wenzie's local demo fixture."""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets"
VIEWPORT = (1280, 800)
VIDEO = (1280, 720)
PICTURE_HEIGHT = 656

# Durations are milliseconds. The same edit drives the video and its shorter GIF preview.
WRITE = "Rowan writes a letter to a new pen pal."
DESK = (0, 0, 1280, 656)
LETTER = (32, 249, 796, 659)
OUTBOX = (787, 250, 1243, 482)
INCOMING = (35, 288, 651, 655)
ACCEPTED = (24, 86, 805, 391)
CHAT = (395, 280, 1231, 800)
SCENES = [
    ("01-desk.png", 2400, DESK, "A new introduction starts at the Letter desk."),
    *[(f"typing/{step:02d}.png", 240, LETTER, WRITE) for step in range(1, 9)],
    ("02-compose.png", 2160, LETTER, WRITE),
    ("02-delivered.png", 2080, OUTBOX, "The Outbox shows the letter is pending."),
    ("03-incoming.png", 3200, INCOMING, "Sage opens the letter and decides whether to accept."),
    ("04-accepted.png", 2320, ACCEPTED, "Accepting the introduction opens a conversation."),
    ("04-reply.png", 2640, CHAT, "Sage writes back from the Inbox."),
    ("05-chat.png", 4160, CHAT, "Both pen pals can return to their letters and replies."),
]


def captioned_frame(path, bounds, caption, progress, font):
    width, height = VIDEO
    frame = Image.new("RGB", VIDEO, "#faf6eb")
    with Image.open(path) as source:
        if source.size != VIEWPORT:
            raise ValueError(f"Unexpected viewport for {path.name}: {source.size}")
        # Paste only visible pixels; discard source metadata.
        picture = ImageOps.contain(source.convert("RGB").crop(bounds), (width, PICTURE_HEIGHT), Image.Resampling.LANCZOS)
        frame.paste(picture, ((width - picture.width) // 2, (PICTURE_HEIGHT - picture.height) // 2))
    draw = ImageDraw.Draw(frame)
    draw.rectangle((0, PICTURE_HEIGHT, width, height), fill="#272431")
    draw.rectangle((0, PICTURE_HEIGHT, round(width * progress), PICTURE_HEIGHT + 2), fill="#ecad91")
    draw.text((32, (height + PICTURE_HEIGHT) // 2), caption, fill="#fff9eb", font=font, anchor="lm")
    return frame


def render(frames, work):
    font = ImageFont.load_default(size=27)
    total = sum(duration for _, duration, _, _ in SCENES)
    elapsed = 0
    playlist = []
    preview = []
    preview_times = []
    for index, (name, duration, bounds, caption) in enumerate(SCENES):
        elapsed += duration
        frame = captioned_frame(frames / name, bounds, caption, elapsed / total, font)
        filename = f"shot-{index:02d}.png"
        frame.save(work / filename)
        playlist.extend([f"file '{filename}'", f"duration {duration / 1000:.3f}"])
        small = frame.resize((800, 450), Image.Resampling.LANCZOS)
        preview.append(small.quantize(colors=240, dither=Image.Dither.NONE))
        preview_times.append(round(duration * 0.68 / 10) * 10)

    # Repeat the final still so FFmpeg observes its duration in the concat list.
    playlist.append(f"file '{filename}'")
    (work / "edit.txt").write_text("\n".join(playlist) + "\n", encoding="ascii")
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "1",
        "-i", "edit.txt", "-map", "0:v:0", "-an", "-sn", "-dn", "-map_metadata", "-1",
        "-map_chapters", "-1", "-vf", "fps=25", "-t", f"{total / 1000:.3f}",
        "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart", "wenzie-demo.mp4",
    ], cwd=work, check=True)
    preview[0].save(
        work / "wenzie-demo.gif", save_all=True, append_images=preview[1:],
        duration=preview_times, loop=0, disposal=1,
    )
    ASSETS.mkdir(exist_ok=True)
    for name in ("wenzie-demo.mp4", "wenzie-demo.gif"):
        shutil.copyfile(work / name, ASSETS / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=("chrome", "msedge", "chromium"), help="Installed browser channel")
    args = parser.parse_args()
    if not shutil.which("ffmpeg"):
        parser.exit(1, "Install FFmpeg with libx264 and add it to PATH.\n")
    with tempfile.TemporaryDirectory(prefix="wenzie-film-") as directory:
        work = Path(directory)
        frames = work / "frames"
        cmd = [sys.executable, str(Path(__file__).with_name("capture.py")), "--output", str(frames)]
        if args.channel:
            cmd.extend(["--channel", args.channel])
        subprocess.run(cmd, check=True)
        render(frames, work)
    print("Updated assets/wenzie-demo.gif and assets/wenzie-demo.mp4.")


if __name__ == "__main__":
    main()
