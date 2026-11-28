r"""AnyRecipe 웹 서버 (내 컴퓨터에서만 접속하는 로컬 데모)

실행:  .\.venv\Scripts\python.exe server.py   →  화면에 나오는 주소를 브라우저에서 열기

흐름:
  [AI Agent 탭] ① API 키 입력 → ② /api/models 로 모델 목록 받아 모델 선택
  [메인]        URL 입력 → /api/jobs 로 분석 시작 → /api/jobs/{id} 를 2초마다 조회해 진행 상황 표시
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

import json

import step1_analyze as step1
import step2_agent as step2
import step3_photos as step3

HERE = Path(__file__).parent
app = FastAPI(title="AnyRecipe")
app.mount("/static", StaticFiles(directory=HERE / "web"), name="static")
(HERE / "output").mkdir(exist_ok=True)
app.mount("/media", StaticFiles(directory=HERE / "output"), name="media")   # 추출한 장면 사진 제공

jobs: dict[str, dict] = {}   # 진행 중·완료된 작업 (메모리에만 보관, 서버를 끄면 사라짐)


def need_key(key: str | None) -> str:
    if not key or not key.strip():
        raise HTTPException(400, "AI Agent API 키를 입력해 주세요.")
    return key.strip()


# 레시피 분석에 쓸 수 없는 모델(음성 합성, 이미지 생성 등)은 목록에서 숨김
SKIP_WORDS = ("tts", "image", "banana", "transcribe", "robotics", "computer-use", "customtools",
              "lyria", "deep-research", "antigravity", "embedding", "live", "gemma", "omni")
RECOMMENDED = "gemini-3.5-flash-lite"   # 가장 저렴하면서 영상 분석이 잘 되는 모델


@app.get("/")
def home():
    return FileResponse(HERE / "web" / "index.html")


@app.get("/api/models")
def list_models(x_api_key: str | None = Header(None)):
    """이 키로 쓸 수 있는 Gemini 모델 목록. (키가 맞는지 확인하는 역할도 겸함)"""
    client = genai.Client(api_key=need_key(x_api_key))
    try:
        names = [m.name.replace("models/", "") for m in client.models.list()
                 if "generateContent" in (m.supported_actions or [])]
    except Exception as exc:
        raise HTTPException(401, "API 키를 확인해 주세요. (" + str(exc)[:150] + ")")
    names = sorted((n for n in names if n.startswith("gemini") and not any(w in n for w in SKIP_WORDS)), reverse=True)
    if RECOMMENDED in names:                      # 추천 모델을 맨 위로
        names.remove(RECOMMENDED)
        names.insert(0, RECOMMENDED)
    return {"models": names, "recommended": names[0] if names else None}


class JobRequest(BaseModel):
    model: str
    url: str
    agent: bool = True    # True = 2단계 Agent 재확인 사용, False = 1단계(한 번 호출)만


def run_job(job_id: str, req: JobRequest, key: str):
    """별도 스레드에서 분석을 실행하고, 진행 상황을 jobs[job_id] 에 기록합니다."""
    job = jobs[job_id]
    log = job["log"].append
    try:
        client = genai.Client(api_key=key)
        out_dir = HERE / "output" / job["video_id"]
        out_dir.mkdir(parents=True, exist_ok=True)
        if req.agent:   # 2단계: 초안 → 문제 찾기 → Agent 재확인 반복 → 최종
            book, draft, issues, tool_log, usage = step2.run_agent(client, req.model, req.url, log)
            job.update(issues=issues, tools=[{k: v for k, v in t.items()} for t in tool_log])
            (out_dir / f"draft_{job_id}.json").write_text(draft.model_dump_json(indent=2), encoding="utf-8")
            (out_dir / f"agent_log_{job_id}.json").write_text(
                json.dumps({"issues": issues, "tools": tool_log}, ensure_ascii=False, indent=2), encoding="utf-8")
        else:           # 1단계: AI 한 번 호출
            log(f"{req.model} 이(가) 유튜브 영상을 직접 보고 있어요. (몇십 초~몇 분)")
            book, u, _ = step1.analyze_any(client, req.model, req.url, log)
            usage = {"input": u.prompt_token_count or 0,
                     "output": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)}
        log("AI 답변을 받았어요. 시점을 검사합니다.")
        problems = step1.check_times(book)
        for p in problems:
            log("주의: " + p)

        # 작업마다 다른 파일명으로 저장 → 이전 결과를 덮어쓰지 않아 단계별 비교가 가능
        (out_dir / f"recipe_{job_id}.json").write_text(book.model_dump_json(indent=2), encoding="utf-8")

        # 3단계: 단계별 실제 장면 사진 (실패해도 레시피는 보여 줌)
        try:
            photos = step3.extract_photos(book, req.url, out_dir, job_id, log)
            job["photos"] = [[f"/media/{job['video_id']}/photos/{n}" if n else None for n in r] for r in photos]
        except Exception as exc:
            log("사진을 뽑지 못했어요. 글 레시피만 보여 드려요. (" + str(exc)[:120] + ")")

        price = step1.PRICES.get(req.model)   # 단가를 아는 모델만 비용 추정
        usage["usd"] = round(usage["input"] / 1e6 * price[0] + usage["output"] / 1e6 * price[1], 4) if price else None
        job.update(status="done", book=book.model_dump(), problems=problems, usage=usage)
        log("완료!")
    except Exception as exc:
        job.update(status="error", error=str(exc)[:500])
        log("오류: " + str(exc)[:200])


@app.post("/api/jobs")
def start_job(req: JobRequest, x_api_key: str | None = Header(None)):
    key = need_key(x_api_key)
    if not req.model:
        raise HTTPException(400, "AI Agent 탭에서 모델을 선택해 주세요.")
    try:
        video_id = step1.youtube_id(req.url)
    except SystemExit as exc:
        raise HTTPException(400, str(exc))
    job_id = uuid.uuid4().hex[:12]
    jobs[job_id] = {"id": job_id, "status": "running", "video_id": video_id, "url": req.url,
                    "model": req.model, "agent": req.agent, "log": []}
    threading.Thread(target=run_job, args=(job_id, req, key), daemon=True).start()   # 오래 걸리므로 백그라운드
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
