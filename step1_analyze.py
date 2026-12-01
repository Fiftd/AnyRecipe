r"""1단계: 유튜브 요리 영상 → (Gemini) → 레시피 JSON

사용법 (Windows PowerShell, Claude 폴더에서):
    .\.venv\Scripts\python.exe step1_analyze.py --list-models
    .\.venv\Scripts\python.exe step1_analyze.py "https://www.youtube.com/watch?v=영상ID"
    .\.venv\Scripts\python.exe step1_analyze.py "URL" --model gemini-3.6-flash

API 키는 파일에 저장하지 않습니다. 실행하면 키를 물어보며, 입력한 글자는 화면에 보이지 않습니다.
(매번 입력하기 싫다면 환경변수 GEMINI_API_KEY 를 설정해 두면 그것을 사용합니다.)

이 단계는 아직 Agent가 아닙니다. AI를 '한 번' 호출하는 가장 단순한 Workflow입니다.
  [유튜브 URL] → [Gemini가 영상을 직접 시청] → [정해진 형식의 레시피 JSON] → [파일 저장]
2단계에서 여기에 'AI가 스스로 구간을 다시 확인하는 반복(Agent)'을 붙입니다.
"""
import argparse
import getpass
import json
import os
import re
import sys
import time
from pathlib import Path

from google import genai
from google.genai import types

from measure import GUIDE, normalize_book
from recipe_schema import RecipeBook, to_seconds

HERE = Path(__file__).parent
sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔에서 한글이 깨지지 않게

# 2026년 11월 기준 공개 단가 (USD / 1M 토큰). 가격은 바뀔 수 있으니 참고용 추정치입니다.
PRICES = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.6-flash": (0.75, 3.75),
}

# AI에게 주는 역할 설명 (시스템 지시문)
SYSTEM_PROMPT = """너는 요리 영상을 보고 한국어 레시피를 만드는 도우미다.
- 영상의 화면, 음성, 화면 자막을 모두 근거로 사용한다.
- 영상에 요리가 여러 개면 각각 별도의 recipe로 나눈다.
- 인트로, 광고, 시식(먹방), 잡담 구간은 조리 단계에서 제외한다.
- 분량은 영상에서 말하거나 보여준 그대로 쓴다. 정확한 양이 없으면 아래 분량 표기 규칙에 따라
  화면에 보이는 도구로 추정한다. 근거 없이 g 숫자를 만들어내지 않는다.
- 썰기·다지기·양념장 만들기 같은 사전 준비는 prep(0단계)에 쓰고, steps 에는 불을 쓰는 조리만 쓴다.
- steps 는 한 단계에 한 가지 동작만 담아 잘게 나눈다. (예: '고기 굽기'와 '채소 넣기'는 별도 단계)
- 영상에서 실제로 넣는 장면이나 말이 없는 재료를 추측해서 넣지 않는다.
- 실제로 사용한 양과 '다음엔 이렇게 하라'는 사후 제안을 구분한다. 사후 제안은 tips 에 쓴다.
- 모든 시점은 MM:SS 형식으로 쓴다. 영상 길이를 넘는 시점은 쓰지 않는다.
- 요리 영상이 아니면 recipes 를 빈 목록으로 두고 warnings 에 이유를 적는다.
""" + GUIDE


def get_api_key() -> str:
    """API 키를 가져옵니다. 1) 환경변수 → 2) 직접 입력. 어디에도 저장하지 않습니다."""
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        key = getpass.getpass("Gemini API 키를 붙여넣고 Enter (화면에 표시되지 않음): ").strip()
    if not key:
        raise SystemExit("API 키가 입력되지 않았습니다.")
    return key


def youtube_id(url: str) -> str:
    """유튜브 주소에서 11자리 영상 ID를 꺼냅니다. (결과 폴더 이름으로 사용)"""
    match = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})", url)
    if not match:
        raise SystemExit("유튜브 영상 주소가 아닙니다: " + url)
    return match.group(1)


RETRY_WAITS = (5, 15, 30)   # 서버 혼잡(503)·잠깐의 요청 한도(429) 때 기다렸다 다시 시도하는 간격(초)


def generate(client, log=print, **kwargs):
    """Gemini 호출. 서버가 붐비거나(503) 잠깐 한도에 걸리면(429) 조금 기다렸다가 자동으로 다시 시도합니다.
    3번 다시 해도 안 되면 알기 쉬운 한국어 오류로 알려 줍니다."""
    from google.genai import errors
    for attempt in range(len(RETRY_WAITS) + 1):
        try:
            return client.models.generate_content(**kwargs)
        except errors.APIError as exc:
            code = getattr(exc, "code", None)
            if code not in (429, 500, 503) or attempt == len(RETRY_WAITS):
                if code == 503:
                    raise ValueError("Gemini 서버에 요청이 몰려 있어요(503). 몇 분 뒤 다시 시도하거나 "
                                     "AI Agent 탭에서 다른 모델을 골라 주세요.") from exc
                if code == 429:
                    raise ValueError("Gemini 사용 한도에 도달했어요(429). 잠시 뒤 다시 시도하거나, "
                                     "무료 등급의 하루 한도라면 내일 다시 시도해 주세요.") from exc
                raise
            wait = RETRY_WAITS[attempt]
            reason = "서버에 요청이 몰려" if code != 429 else "요청 한도에 걸려"
            log(f"Gemini {reason} 잠시 기다렸다 다시 시도해요. ({wait}초 후, {attempt + 1}/{len(RETRY_WAITS)})")
            time.sleep(wait)


def canonical_url(url: str) -> str:
    """youtu.be/…, &t=…, &si=… 가 붙은 주소를 Gemini가 읽는 표준 형식으로 바꿉니다."""
    return f"https://www.youtube.com/watch?v={youtube_id(url)}"


def upload_video(client, url: str, log=print) -> types.FileData:
    """[대체 경로] Gemini가 유튜브 링크를 직접 못 열 때: 영상을 내려받아 Gemini 파일 저장소에 올립니다.
    (올린 파일은 Google 쪽에서 48시간 뒤 자동 삭제)"""
    import step3_photos                                   # 3단계의 다운로드 기능을 재사용
    folder = HERE / "output" / youtube_id(url)
    video, _ = step3_photos.download_video(url, folder, log)
    log("영상을 Gemini에 업로드하고 있어요.")
    f = client.files.upload(file=str(video))
    while f.state and f.state.name == "PROCESSING":       # Gemini가 영상을 처리할 때까지 대기
        time.sleep(3)
        f = client.files.get(name=f.name)
    if f.state and f.state.name == "FAILED":
        raise ValueError("Gemini가 업로드한 영상을 처리하지 못했습니다.")
    return types.FileData(file_uri=f.uri, mime_type=f.mime_type)


def is_url_problem(exc: Exception) -> bool:
    """Gemini가 유튜브 링크를 열지 못해 생긴 오류인지 (400 INVALID_ARGUMENT)"""
    return getattr(exc, "code", None) == 400 or "Unsupported MIME" in str(exc)


def analyze_any(client, model: str, url: str, log=print):
    """유튜브 링크로 먼저 분석하고, 링크를 못 열면 업로드 방식으로 다시 시도합니다.
    (레시피, 사용량, 이후 재확인에 쓸 영상 정보) 를 돌려줍니다."""
    from google.genai import errors
    video = types.FileData(file_uri=canonical_url(url))
    try:
        book, usage = analyze(client, model, url, video, log)
    except errors.ClientError as exc:
        if not is_url_problem(exc):
            raise
        log("Gemini가 이 유튜브 링크를 직접 열지 못해, 영상을 내려받아 올리는 방식으로 다시 시도해요.")
        video = upload_video(client, url, log)
        book, usage = analyze(client, model, url, video, log)
    return book, usage, video


def list_models(client):
    """내 키로 쓸 수 있는 Gemini 모델 이름을 출력합니다."""
    for m in client.models.list():
        if "generateContent" in (m.supported_actions or []):
            print(m.name.replace("models/", ""))


def analyze(client, model: str, url: str, video: types.FileData | None = None, log=print) -> tuple[RecipeBook, types.GenerateContentResponseUsageMetadata]:
    # 1) 영상 부분: 유튜브 URL을 그대로 넘깁니다. (video 가 주어지면 업로드한 파일 사용)
    video_part = types.Part(file_data=video or types.FileData(file_uri=canonical_url(url)))

    # 2) 요청 부분: 무엇을 해 달라는지 적습니다.
    request_part = types.Part(text="이 요리 영상을 단계별 레시피 카드로 정리해 줘.")

    # 3) 설정: 저해상도(토큰 절약) + 정해진 JSON 형식으로만 답하기
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW,  # 프레임당 토큰을 최소화
        response_mime_type="application/json",
        response_schema=RecipeBook,                                     # recipe_schema.py 의 형식
    )

    response = generate(
        client, log,
        model=model,
        contents=[types.Content(role="user", parts=[video_part, request_part])],
        config=config,
    )

    # 4) AI 답변(JSON 글자)을 파이썬 객체로 검증하며 변환. 형식이 틀리면 여기서 오류가 납니다.
    book = RecipeBook.model_validate_json(response.text)
    return normalize_book(book), response.usage_metadata      # '한 숟갈' → '1T (15ml)' 처럼 단위 통일


def check_times(book: RecipeBook) -> list[str]:
    """AI가 쓴 시점이 앞뒤가 맞는지 코드로 검사합니다. (AI를 그대로 믿지 않기)"""
    problems = []
    for recipe in book.recipes:
        for i, step in enumerate(recipe.steps, 1):
            try:
                s, e, p = to_seconds(step.start), to_seconds(step.end), to_seconds(step.photo_time)
            except ValueError:
                problems.append(f"{recipe.title} {i}단계: 시점 형식이 MM:SS가 아님")
                continue
            if not (s <= p <= e):
                problems.append(f"{recipe.title} {i}단계: 사진 시점({step.photo_time})이 단계 구간 밖")
            if s > e:
                problems.append(f"{recipe.title} {i}단계: 시작이 끝보다 늦음")
    return problems


def print_cost(model: str, usage):
    """이번 호출에 쓴 토큰과 예상 비용을 보여줍니다."""
    inp = usage.prompt_token_count or 0
    out = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
    print(f"\n[토큰] 입력 {inp:,} / 출력(생각 포함) {out:,}")
    if model in PRICES:
        pin, pout = PRICES[model]
        usd = inp / 1e6 * pin + out / 1e6 * pout
        print(f"[예상 비용] 약 ${usd:.4f} (약 {usd * 1450:.0f}원, 무료 등급이면 0원)")


def main():
    parser = argparse.ArgumentParser(description="유튜브 요리 영상을 레시피 JSON으로 변환")
    parser.add_argument("url", nargs="?", help="유튜브 영상 주소")
    parser.add_argument("--list-models", action="store_true", help="사용 가능한 모델 목록 출력")
    parser.add_argument("--model", default="gemini-3.5-flash-lite", help="사용할 Gemini 모델 이름")
    args = parser.parse_args()
    if not args.list_models and not args.url:
        parser.error("유튜브 주소를 입력하세요.")

    client = genai.Client(api_key=get_api_key())   # 키는 이 변수(메모리)에만 존재
    model = args.model

    if args.list_models:
        list_models(client)
        return

    video_id = youtube_id(args.url)
    print(f"[1/3] {model} 모델이 영상을 보고 있어요... (몇십 초~몇 분 걸려요)")
    book, usage, _ = analyze_any(client, model, args.url)

    print("[2/3] 시점 검사")
    problems = check_times(book)
    for p in problems:
        print("  - 주의:", p)
    if not problems:
        print("  - 문제 없음")

    out_dir = HERE / "output" / video_id
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "recipe_step1.json"
    out_file.write_text(book.model_dump_json(indent=2), encoding="utf-8")
    print(f"[3/3] 저장: {out_file}")

    # 결과 미리보기
    for r in book.recipes:
        print(f"\n■ {r.title} ({r.servings})")
        print("  재료:", ", ".join(f"{x.name} {x.amount}" for x in r.ingredients))
        for i, s in enumerate(r.steps, 1):
            print(f"  {i}. [{s.start}~{s.end}] {s.title} - {s.description}")
        for p in r.prep:
            print("  손질:", p)
    for w in book.warnings:
        print("  ⚠", w)
    print_cost(model, usage)


if __name__ == "__main__":
    main()
