r"""4단계: 레시피에 필요한 구간만 남긴 '조리 편집 영상' 만들기 (AI 토큰을 쓰지 않는 Workflow)

인트로·잡담·광고·시식 장면을 잘라 내고, AI가 정한 조리 단계 구간만 이어 붙입니다.
  1) 단계별 [시작, 끝] 구간에 앞뒤 1초 여유를 두고, 겹치거나 붙어 있는 구간은 하나로 합침
  2) FFmpeg 한 번의 작업으로 구간들을 잘라 화면·소리를 함께 이어 붙이고 H.264/AAC 로 인코딩
     → edit_작업번호_레시피번호.mp4 (브라우저에서 소리가 어긋나지 않도록 시각 정보를 0부터 다시 매김)
  4) '원본 시각 → 편집본 시각' 대응표(map)를 함께 돌려줌 → 화면에서 단계를 누르면 편집본의 그 시점으로 이동
"""
import subprocess
from pathlib import Path

from recipe_schema import RecipeBook, to_seconds
from step3_photos import FFMPEG

PAD = 2.0          # 구간 앞뒤 여유(초). AI 시점은 몇 초 오차가 있을 수 있어 넉넉히
GAP_MERGE = 3.0    # 이 정도 이하로 떨어진 구간은 하나로 합침 (짧게 끊기는 것 방지)


def merge_ranges(steps, duration: float) -> list[tuple[float, float]]:
    """단계 구간들을 시간순으로 정렬하고 겹치거나 가까운 구간을 합칩니다."""
    ranges = []
    for s in steps:
        try:
            a, b = to_seconds(s.start) - PAD, to_seconds(s.end) + PAD
        except ValueError:
            continue
        a, b = max(0.0, a), min(duration, b) if duration else b
        if b - a >= 1:
            ranges.append((a, b))
    ranges.sort()
    merged = []
    for a, b in ranges:
        if merged and a <= merged[-1][1] + GAP_MERGE:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def ffmpeg(*args, timeout=900):
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", *map(str, args)], check=True, capture_output=True, timeout=timeout)


def has_audio(video: Path) -> bool:
    info = subprocess.run([FFMPEG, "-hide_banner", "-i", str(video)], capture_output=True, text=True, errors="ignore").stderr
    return "Audio:" in info


def build_edit(video: Path, ranges, out: Path) -> None:
    """ranges 구간들을 '한 번의 FFmpeg 작업'으로 잘라 이어 붙입니다.

    조각을 따로 만든 뒤 붙이면(-c copy) 조각마다 화면·소리의 시작 시각 정보가 조금씩 남아
    브라우저에서 소리가 어긋날 수 있습니다. 그래서
      - 구간마다 같은 원본을 입력으로 열고(-ss/-t: 정확한 위치로 이동)
      - setpts / asetpts 로 각 구간의 시각을 0부터 다시 매긴 뒤
      - concat 필터로 화면과 소리를 '함께' 이어 붙여 한 번에 인코딩합니다.
    """
    audio = has_audio(video)
    inputs, chains, labels = [], [], []
    for i, (a, b) in enumerate(ranges):
        inputs += ["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(video)]
        chains.append(f"[{i}:v:0]setpts=PTS-STARTPTS,fps=30,format=yuv420p[v{i}]")
        labels.append(f"[v{i}]")
        if audio:
            # aresample async: 소리 샘플이 비거나 겹치는 곳을 메워 화면과 길이를 맞춤
            chains.append(f"[{i}:a:0]asetpts=PTS-STARTPTS,aresample=44100:async=1:first_pts=0[a{i}]")
            labels.append(f"[a{i}]")
    graph = ";".join(chains) + ";" + "".join(labels) + f"concat=n={len(ranges)}:v=1:a={1 if audio else 0}[v]" + ("[a]" if audio else "")
    # 용량 설정 (같은 영상으로 비교해 화질 점수 SSIM 0.986~0.987 로 거의 같으면서 약 13% 작게)
    #  - preset medium: veryfast 보다 압축을 더 꼼꼼히 (인코딩 시간은 약 2배)
    #  - crf 28 + 키프레임 간격 10초(-g 300): 눈에 띄는 차이 없이 비트 절약
    #  - 소리 64kbps: 말소리·조리 소리에 충분
    maps = ["-map", "[v]"] + (["-map", "[a]", "-c:a", "aac", "-b:a", "64k", "-ac", "2"] if audio else [])
    ffmpeg(*inputs, "-filter_complex", graph, *maps,
           "-c:v", "libx264", "-preset", "medium", "-crf", "28", "-g", "300",
           "-movflags", "+faststart", out)


def make_edits(book: RecipeBook, video: Path, duration: float, folder: Path, tag: str, log=print) -> list[dict | None]:
    """레시피마다 편집 영상을 만들고 {file, duration, map} 을 돌려줍니다. 실패한 레시피는 None."""
    results = []
    for ri, recipe in enumerate(book.recipes):
        ranges = merge_ranges(recipe.steps, duration)
        if not ranges:
            results.append(None)
            continue
        total = sum(b - a for a, b in ranges)
        log(f"'{recipe.title}' 조리 장면만 이어 붙인 편집 영상을 만들고 있어요. "
            f"(원본 {int(duration)//60}분 → 편집본 약 {int(total)//60}분 {int(total)%60}초)")
        out = folder / f"edit_{tag}_{ri}.mp4"
        try:
            build_edit(video, ranges, out)
        except Exception as exc:
            log(f"편집 영상을 만들지 못했어요. 원본 영상으로 보여 드려요. ({str(exc)[:100]})")
            results.append(None)
            continue
        # 원본 시각 → 편집본 시각 대응표: 각 조각이 편집본에서 몇 초부터 시작하는지
        mapping, pos = [], 0.0
        for a, b in ranges:
            mapping.append({"src_start": round(a, 2), "src_end": round(b, 2), "edit_start": round(pos, 2)})
            pos += b - a
        results.append({"file": out.name, "duration": round(pos, 2), "map": mapping})
    return results
