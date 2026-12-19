import os
import subprocess
from pathlib import Path
import requests

MOVIE_PATH = Path("assets/movie.mp4")
OUT_PATH = Path("reel_30s.mp4")
HISTORY_PATH = Path("used_clips.txt")
CLIP_LEN = 30

FB_PAGE_ID = os.environ["FB_PAGE_ID"]
FB_PAGE_TOKEN = os.environ["FB_PAGE_TOKEN"]
GRAPH_BASE = "https://graph.facebook.com/v26.0"


def get_duration(path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    return float(subprocess.check_output(cmd).decode().strip())


def load_used_starts() -> set[int]:
    if not HISTORY_PATH.exists():
        return set()
    return {
        int(line.strip())
        for line in HISTORY_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip().isdigit()
    }


def pick_start(duration: float, used: set[int]) -> int:
    max_start = max(0, int(duration) - CLIP_LEN - 60)
    for start in range(60, max_start, CLIP_LEN):
        if start not in used:
            return start
    return 60


def cut_vertical_clip(start_sec: int) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        str(start_sec),
        "-t",
        str(CLIP_LEN),
        "-i",
        str(MOVIE_PATH),
        "-vf",
        "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,setsar=1",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        str(OUT_PATH),
    ]
    subprocess.run(cmd, check=True)


def upload_facebook_reel(caption: str) -> None:
    init_url = f"{GRAPH_BASE}/{FB_PAGE_ID}/video_reels"
    init_res = requests.post(
        init_url,
        params={"upload_phase": "start", "access_token": FB_PAGE_TOKEN},
        timeout=30,
    ).json()
    print("Init response:", init_res)
    if "error" in init_res:
        raise RuntimeError(f"Facebook init failed: {init_res}")

    video_id = init_res["video_id"]
    upload_url = init_res["upload_url"]

    with open(OUT_PATH, "rb") as f:
        up_res = requests.post(
            upload_url,
            headers={
                "Authorization": f"OAuth {FB_PAGE_TOKEN}",
                "offset": "0",
                "file_size": str(OUT_PATH.stat().st_size),
            },
            data=f,
            timeout=300,
        )
        up_res.raise_for_status()
        print("Upload response:", up_res.text)

    pub_res = requests.post(
        init_url,
        params={
            "upload_phase": "finish",
            "video_id": video_id,
            "video_state": "PUBLISHED",
            "description": caption,
            "access_token": FB_PAGE_TOKEN,
        },
        timeout=30,
    ).json()
    print("Published response:", pub_res)
    if "error" in pub_res:
        raise RuntimeError(f"Facebook publish failed: {pub_res}")


def main() -> None:
    if not MOVIE_PATH.exists():
        raise FileNotFoundError(f"Missing joined movie at {MOVIE_PATH}")

    duration = get_duration(MOVIE_PATH)
    used = load_used_starts()
    start_sec = pick_start(duration, used)

    cut_vertical_clip(start_sec)
    upload_facebook_reel(
        f"Movie Scene ({start_sec}s - {start_sec + CLIP_LEN}s) #shorts #reels"
    )

    used.add(start_sec)
    HISTORY_PATH.write_text(
        "\n".join(str(x) for x in sorted(used)) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
