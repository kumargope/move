import math
import os
import subprocess
from pathlib import Path
import requests

MOVIE_PATH = Path("assets/movie.mp4")
OUT_PATH = Path("part_clip.mp4")
HISTORY_PATH = Path("used_parts.txt")
PART_LEN = 7 * 60  # 420 seconds
MOVIE_NAME = "Movie"

FB_PAGE_ID = os.environ["FB_PAGE_ID"]
FB_PAGE_TOKEN = os.environ["FB_PAGE_TOKEN"]
GRAPH_VIDEO_BASE = "https://graph-video.facebook.com/v26.0"


def get_duration(path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    return float(subprocess.check_output(cmd).decode().strip())


def load_done_parts() -> set[int]:
    if not HISTORY_PATH.exists():
        return set()
    return {
        int(line.strip())
        for line in HISTORY_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip().isdigit()
    }


def pick_part(total_parts: int, done: set[int]) -> int | None:
    for part in range(1, total_parts + 1):
        if part not in done:
            return part
    return None  # saare parts ho gaye


def cut_part(part_no: int, total_parts: int) -> tuple[int, int]:
    start_sec = (part_no - 1) * PART_LEN
    cmd = [
        "ffmpeg", "-y",
        "-ss", str(start_sec),
        "-i", str(MOVIE_PATH),
    ]
    # Aakhri part me -t nahi lagate, taaki movie ka end tak sab aa jaye
    if part_no < total_parts:
        cmd += ["-t", str(PART_LEN)]
    cmd += [
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        str(OUT_PATH),
    ]
    subprocess.run(cmd, check=True)
    return start_sec, start_sec + PART_LEN


def fmt_time(sec: int) -> str:
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def upload_facebook_video(title: str, description: str) -> None:
    url = f"{GRAPH_VIDEO_BASE}/{FB_PAGE_ID}/videos"
    with open(OUT_PATH, "rb") as f:
        res = requests.post(
            url,
            data={
                "access_token": FB_PAGE_TOKEN,
                "title": title,
                "description": description,
                "published": "true",
            },
            files={"source": f},
            timeout=1800,
        )
    print("Upload response:", res.text)
    data = res.json()
    if "error" in data or "id" not in data:
        raise RuntimeError(f"Facebook upload failed: {data}")


def main() -> None:
    if not MOVIE_PATH.exists():
        raise FileNotFoundError(f"Missing movie at {MOVIE_PATH}")

    duration = get_duration(MOVIE_PATH)
    total_parts = math.ceil(duration / PART_LEN)
    done = load_done_parts()
    part_no = pick_part(total_parts, done)

    if part_no is None:
        print(f"Saare {total_parts} parts upload ho chuke hain.")
        return

    start_sec, end_sec = cut_part(part_no, total_parts)
    end_sec = min(end_sec, int(duration))

    title = f"{MOVIE_NAME} - Part {part_no}/{total_parts}"
    description = (
        f"{MOVIE_NAME} Part {part_no} of {total_parts} "
        f"({fmt_time(start_sec)} - {fmt_time(end_sec)})\n"
        f"#movie #fullmovie #part{part_no}"
    )
    upload_facebook_video(title, description)

    done.add(part_no)
    HISTORY_PATH.write_text(
        "\n".join(str(x) for x in sorted(done)) + "\n",
        encoding="utf-8",
    )
    print(f"Part {part_no}/{total_parts} uploaded.")


if __name__ == "__main__":
    main()
