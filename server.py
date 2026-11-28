r"""AnyRecipe 웹 서버 (내 컴퓨터에서만 접속하는 로컬 데모)

실행:  .\.venv\Scripts\python.exe server.py   →  브라우저에서 http://127.0.0.1:8000

흐름:
  [브라우저] API 키 입력 → /api/models 로 모델 목록 받기 → 모델 선택
           → URL 입력 → /api/jobs 로 분석 시작 → /api/jobs/{id} 를 반복 조회해 진행 상황 표시
API 키는 요청 헤더(X-Api-Key)로만 받고, 서버는 파일·로그 어디에도 저장하지 않습니다.
(키를 '기억'하는 기능은 브라우저 쪽 localStorage 에서 처리합니다.)
"""
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from pydantic import BaseModel

import step1_analyze as step1

HERE = Path(__file__).parent
app = FastAPI(title="AnyRecipe")
app.mount("/static", StaticFiles(directory=HERE / "web"), name="static")

# 진행 중·완료된 작업을 메모리에 보관 (서버를 끄면 사라짐)
jobs: dict[str, dict] = {}

# 레시피 분석에 쓸 수 없는 모델(음성 합성, 이미지 생성 등)은 목록에서 숨김
SKIP_WORDS = ("tts", "image", "banana", "transcribe", "robotics", "computer-use", "customtools",
              "lyria", "deep-research", "antigravity", "embedding", "live", "gemma", "omni")
RECOMMENDED = "gemini-3.5-flash-lite"


def make_client(api_key: str | None) -> genai.Client:
    if not api_key or not api_key.strip():
        raise HTTPException(400, "API 키를 입력해 주세요.")
    return genai.Client(api_key=api_key.strip())


@app.get("/")
def home():
    return FileResponse(HERE / "web" / "index.html")


@app.get("/api/models")
def list_models(x_api_key: str | None = Header(None)):
    """입력한 키로 사용 가능한 모델 목록을 돌려줍니다. (키가 맞는지 확인하는 역할도 겸함)"""
    client = make_client(x_api_key)
    try:
        names = [m.name.replace("models/", "") for m in client.models.list()
                 if "generateContent" in (m.supported_actions or [])]
    except Exception as exc:
        raise HTTPException(401, "API 키를 확인해 주세요. (" + str(exc)[:120] + ")")
    names = [n for n in names if n.startswith("gemini") and not any(w in n for w in SKIP_WORDS)]
    names.sort(key=lambda n: (n != RECOMMENDED, n))       # 추천 모델을 맨 위로
    return {"models": names, "recommended": RECOMMENDED if RECOMMENDED in names else (names[0] if names else None)}


class JobRequest(BaseModel):
    url: str
    model: str


def run_job(job_id: str, client: genai.Client, model: str, url: str):
    """별도 스레드에서 분석을 실행하고, 진행 상황을 jobs[job_id] 에 기록합니다."""
    job = jobs[job_id]
    try:
        job["log"].append(f"{model} 모델이 영상을 보고 있어요. (몇십 초~몇 분)")
        book, usage = step1.analyze(client, model, url)
        job["log"].append("AI 답변을 받았어요. 시점을 검사합니다.")
        problems = step1.check_times(book)
        job["log"].extend("주의: " + p for p in problems)

        out_dir = HERE / "output" / job["video_id"]
        out_dir.mkdir(parents=True, exist_ok=True)
        # 작업마다 다른 파일명으로 저장 → 이전 결과를 덮어쓰지 않아 단계별 비교가 가능
        (out_dir / f"recipe_{job_id}.json").write_text(book.model_dump_json(indent=2), encoding="utf-8")

        inp = usage.prompt_token_count or 0
        out = (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)
        price = step1.PRICES.get(model)
        job.update(status="done", book=book.model_dump(), problems=problems,
                   usage={"input": inp, "output": out,
                          "usd": round(inp / 1e6 * price[0] + out / 1e6 * price[1], 4) if price else None})
        job["log"].append("완료!")
    except Exception as exc:
        job.update(status="error", error=str(exc)[:500])
        job["log"].append("오류: " + str(exc)[:200])


@app.post("/api/jobs")
def start_job(req: JobRequest, x_api_key: str | None = Header(None)):
    client = make_client(x_api_key)
    try:
        video_id = step1.youtube_id(req.url)
    except SystemExit as exc:
        raise HTTPException(400, str(exc))
    job_id = uuid.uuid4().hex[:12]
    jobs[job_id] = {"id": job_id, "status": "running", "video_id": video_id, "url": req.url,
                    "model": req.model, "log": []}
    # 분석은 오래 걸리므로 스레드로 돌리고 바로 작업 번호를 돌려줌
    threading.Thread(target=run_job, args=(job_id, client, req.model, req.url), daemon=True).start()
    return {"id": job_id}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "작업을 찾을 수 없습니다.")
    return jobs[job_id]


def free_port(start: int = 8000) -> int:
    """start 번부터 차례로 비어 있는 포트를 찾습니다. (다른 프로그램이 8000을 쓰고 있을 때 대비)"""
    import socket
    for port in range(start, start + 20):
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) != 0:   # 연결이 안 되면 = 비어 있음
                return port
    raise SystemExit("비어 있는 포트를 찾지 못했습니다.")


if __name__ == "__main__":
    import uvicorn
    port = free_port()
    print(f"브라우저에서 http://127.0.0.1:{port} 을 여세요. 종료: Ctrl+C")
    uvicorn.run(app, host="127.0.0.1", port=port)   # 127.0.0.1 = 내 컴퓨터에서만 접속 가능
