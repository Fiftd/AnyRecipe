r"""3단계: 단계별 실제 장면 사진 추출 (AI 토큰을 쓰지 않는 Workflow)

AI가 각 단계마다 골라 둔 photo_time(가장 잘 보이는 장면 시점)의 사진을
내 컴퓨터에서 직접 뽑아 슬라이드 카드에 사용합니다. AI가 그린 그림이 아닌 '원본 영상의 실제 장면'입니다.
  1) yt-dlp  : 유튜브 영상을 480p 이하 저화질로 한 번만 내려받기 (이미 있으면 재사용)
  2) FFmpeg  : photo_time 시점의 화면을 JPG로 저장

단독 실행 (2단계 결과 JSON으로 사진만 뽑기):
    .\.venv\Scripts\python.exe step3_photos.py output\영상ID\recipe_step2.json "https://www.youtube.com/watch?v=영상ID"
"""
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg
import yt_dlp

from recipe_schema import RecipeBook, to_seconds

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()   # pip 패키지(imageio-ffmpeg)에 들어 있는 ffmpeg


def download_video(url: str, folder: Path, log=print) -> tuple[Path, float]:
    """영상을 480p 이하로 내려받습니다. (화면+소리 합침) 같은 영상이 이미 있으면 다시 받지 않습니다.
    사진 추출, 편집 영상, Gemini 업로드(대체 경로)에 같은 파일을 씁니다."""
    folder.mkdir(parents=True, exist_ok=True)
    existing = [p for p in folder.glob("video_av.*") if p.suffix in (".mp4", ".webm", ".mkv")]
    options = {"quiet": True, "no_warnings": True, "noplaylist": True,
               "js_runtimes": {"node": {}},                     # 유튜브 해석에 Node.js 사용
               # 유튜브는 화면과 소리를 따로 주므로 둘을 받아 합침. H.264(avc1)를 우선해 호환성 확보
               "format": ("bv*[height<=480][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=480]+ba"
                          "/b[height<=480]/bv*[height<=480]"),
               "merge_output_format": "mp4",
               "ffmpeg_location": FFMPEG,
               "outtmpl": str(folder / "video_av.%(ext)s")}
    with yt_dlp.YoutubeDL(options) as ydl:
        if existing:
            info = ydl.extract_info(url, download=False)
            return existing[0], float(info.get("duration") or 0)
        log("사진·편집 영상용으로 원본 영상을 내려받고 있어요. (480p, 한 번만)")
        info = ydl.extract_info(url, download=True)
    video = next(p for p in folder.glob("video_av.*") if p.suffix in (".mp4", ".webm", ".mkv"))
    return video, float(info.get("duration") or 0)


def grab(video: Path, sec: float, out: Path, width: int = 720):
    """영상의 sec 초 화면을 width 픽셀 폭 JPG로 저장합니다."""
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-ss", f"{sec:.2f}", "-i", str(video),
                    "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "3", str(out)],
                   check=True, capture_output=True, timeout=60)


def extract_photos(book: RecipeBook, url: str, folder: Path, tag: str, log=print) -> list[list[str | None]]:
    """모든 레시피·단계의 사진을 뽑아 [레시피][단계] = 파일 이름 목록으로 돌려줍니다. 실패한 칸은 None."""
    video, duration = download_video(url, folder, log)
    photo_dir = folder / "photos"
    photo_dir.mkdir(exist_ok=True)
    total = sum(len(r.steps) for r in book.recipes)
    log(f"단계별 실제 장면 사진 {total}장을 뽑고 있어요.")
    result = []
    for ri, recipe in enumerate(book.recipes):
        names = []
        for si, step in enumerate(recipe.steps):
            name = f"{tag}_{ri}_{si}.jpg"
            try:
                sec = to_seconds(step.photo_time)
                if duration:
                    sec = min(sec, duration - 1)               # 영상 끝을 넘지 않게
                grab(video, max(sec, 0), photo_dir / name)
                names.append(name)
            except Exception:
                names.append(None)                             # 한 장 실패해도 나머지는 계속
        result.append(names)
    return result


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    json_path, url = Path(sys.argv[1]), sys.argv[2]
    book = RecipeBook.model_validate_json(json_path.read_text(encoding="utf-8"))
    photos = extract_photos(book, url, json_path.parent, "cli")
    print("저장:", json_path.parent / "photos", photos)
