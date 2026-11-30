r"""AnyRecipe 웹 서버 (내 컴퓨터에서만 접속하는 로컬 데모)

실행:  .\.venv\Scripts\python.exe server.py   →  화면에 나오는 주소를 브라우저에서 열기

흐름:
  [AI Agent 탭] ① API 키 입력 → ② /api/models 로 모델 목록 받아 모델 선택
  [메인]        URL 입력 → /api/jobs 로 분석 시작 → /api/jobs/{id} 를 2초마다 조회해 진행 상황 표시
API 키는 요청 헤더(X-Api-Key)로만 받고, 서버는 파일·로그 어디에도 저장하지 않습니다.
(키를 '기억'하는 기능은 브라우저 쪽 localStorage 에서 처리합니다.)
"""
import threading
import time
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
import step4_edit as step4

HERE = Path(__file__).parent
app = FastAPI(title="AnyRecipe")
app.mount("/static", StaticFiles(directory=HERE / "web"), name="static")
(HERE / "output").mkdir(exist_ok=True)
app.mount("/media", StaticFiles(directory=HERE / "output"), name="media")   # 추출한 장면 사진 제공

jobs: dict[str, dict] = {}   # 진행 중인 작업 (메모리). 완성된 결과는 output/영상ID/job_작업번호.json 에 저장
RETENTION_DAYS = 3           # 저장된 레시피 보관 기간 (즐겨찾기는 영구 보관)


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
            # 초안·문제 목록·도구 기록은 job 파일 하나에 함께 저장 (초안과 최종 비교용)
            job.update(issues=issues, tools=tool_log, draft=draft.model_dump())
        else:           # 1단계: AI 한 번 호출
            log(f"{req.model} 이(가) 유튜브 영상을 직접 보고 있어요. (몇십 초~몇 분)")
            book, u, _ = step1.analyze_any(client, req.model, req.url, log)
            usage = {"input": u.prompt_token_count or 0,
                     "output": (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)}
        log("AI 답변을 받았어요. 시점을 검사합니다.")
        problems = step1.check_times(book)
        for p in problems:
            log("주의: " + p)

        # 3단계: 단계별 실제 장면 사진 (실패해도 레시피는 보여 줌)
        try:
            photos = step3.extract_photos(book, req.url, out_dir, job_id, log)
            job["photos"] = [[f"/media/{job['video_id']}/photos/{n}" if n else None for n in r] for r in photos]
        except Exception as exc:
            log("사진을 뽑지 못했어요. 글 레시피만 보여 드려요. (" + str(exc)[:120] + ")")

        # 4단계: 조리 구간만 이어 붙인 편집 영상 (실패하면 화면에서 유튜브 원본 재생)
        try:
            video, duration = step3.download_video(req.url, out_dir, log)   # 이미 받았으면 재사용
            edits = step4.make_edits(book, video, duration, out_dir, job_id, log)
            job["edits"] = [dict(e, url=f"/media/{job['video_id']}/{e['file']}") if e else None for e in edits]
        except Exception as exc:
            log("편집 영상을 만들지 못했어요. 유튜브 원본으로 보여 드려요. (" + str(exc)[:120] + ")")

        price = step1.PRICES.get(req.model)   # 단가를 아는 모델만 비용 추정
        usage["usd"] = round(usage["input"] / 1e6 * price[0] + usage["output"] / 1e6 * price[1], 4) if price else None
        job.update(status="done", book=book.model_dump(), problems=problems, usage=usage,
                   finished=time.strftime("%Y-%m-%d %H:%M"), created=time.time(), favorite=False)
        log("완료!")
        # 결과 전체를 job 파일 하나로 남김 (레시피·초안·Agent 기록·사진·편집 영상 정보)
        (out_dir / f"job_{job_id}.json").write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        job.update(status="error", error=str(exc)[:500])
        log("오류: " + str(exc)[:200])
    finally:
        remove_source_video(job["video_id"], job_id)


def remove_source_video(video_id: str, job_id: str):
    """사진·편집 영상을 다 만든 뒤 내려받은 원본 영상을 지워 용량을 아낍니다.
    (같은 영상을 처리 중인 다른 작업이 있으면 그 작업이 끝날 때 지움. 다시 필요하면 새로 받음)"""
    if any(j["video_id"] == video_id and j["status"] == "running" and j["id"] != job_id for j in jobs.values()):
        return
    for video in (HERE / "output" / video_id).glob("video*.*"):
        video.unlink(missing_ok=True)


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


# ---------------------------------------------------------------- 저장된 레시피
def saved_path(job_id: str) -> Path | None:
    if not job_id.isalnum():                     # 경로 조작 방지 (작업번호는 영문·숫자만)
        return None
    found = list((HERE / "output").glob(f"*/job_{job_id}.json"))
    return found[0] if found else None


def created_at(j: dict, path: Path) -> float:
    """만든 시각(초). 예전 파일에 값이 없으면 파일 수정 시각을 사용"""
    return j.get("created") or path.stat().st_mtime


def delete_saved(path: Path):
    """레시피 하나와 관련 파일(초안·Agent 기록·사진)을 지우고, 그 영상의 레시피가 다 없어지면 영상도 지웁니다."""
    folder, job_id = path.parent, path.stem.removeprefix("job_")
    for name in (f"job_{job_id}.json", f"recipe_{job_id}.json", f"draft_{job_id}.json", f"agent_log_{job_id}.json"):
        (folder / name).unlink(missing_ok=True)
    for photo in (folder / "photos").glob(f"{job_id}_*.jpg"):
        photo.unlink(missing_ok=True)
    for edit in folder.glob(f"edit_{job_id}_*.mp4"):   # 편집 영상
        edit.unlink(missing_ok=True)
    if not list(folder.glob("job_*.json")):      # 이 영상으로 만든 저장 레시피가 더 없으면
        for video in folder.glob("video*.*"):    # 내려받은 원본 영상도 정리 (필요하면 다시 받음)
            video.unlink(missing_ok=True)
        photos = folder / "photos"
        if photos.is_dir() and not any(photos.iterdir()):
            photos.rmdir()
        if not any(folder.iterdir()):
            folder.rmdir()


def owner_of(f: Path) -> str:
    """파일 이름에서 작업번호를 꺼냅니다. recipe_ID.json, draft_ID.json, agent_log_ID.json, edit_ID_0.mp4"""
    if f.name.startswith("edit_"):
        return f.stem.split("_")[1]
    return f.stem.rsplit("_", 1)[-1]


def sweep_leftovers():
    """[서버 시작 때 한 번] 저장 목록에 없는 남은 파일을 정리합니다.
    예전 버전이 따로 만든 draft_/agent_log_/recipe_ 파일은 남길 레시피의 job 파일 안으로 옮긴 뒤 지우고,
    주인 없는 사진·편집 영상, 원본 영상, 빈 폴더를 정리합니다."""
    for folder in (HERE / "output").iterdir():
        if not folder.is_dir():
            continue
        keep = {p.stem.removeprefix("job_"): p for p in folder.glob("job_*.json")}
        for job_id, path in keep.items():                      # 예전 형식 → job 파일 하나로 합치기
            try:
                j = json.loads(path.read_text(encoding="utf-8"))
                draft, alog = folder / f"draft_{job_id}.json", folder / f"agent_log_{job_id}.json"
                changed = False
                if "draft" not in j and draft.exists():
                    j["draft"], changed = json.loads(draft.read_text(encoding="utf-8")), True
                if "tools" not in j and alog.exists():
                    a = json.loads(alog.read_text(encoding="utf-8"))
                    j["issues"], j["tools"], changed = a.get("issues", []), a.get("tools", []), True
                if changed:
                    path.write_text(json.dumps(j, ensure_ascii=False, indent=2), encoding="utf-8")
            except (ValueError, OSError):
                continue
        for f in folder.iterdir():
            if f.is_file() and not f.name.startswith("job_"):
                if f.name.startswith("video") or f.suffix == ".json" or owner_of(f) not in keep:
                    f.unlink(missing_ok=True)                  # 원본 영상, 합쳐진 JSON, 주인 없는 파일
        photos = folder / "photos"
        if photos.is_dir():
            for f in photos.iterdir():
                if f.stem.split("_")[0] not in keep:
                    f.unlink(missing_ok=True)
            if not any(photos.iterdir()):
                photos.rmdir()
        if not any(folder.iterdir()):
            folder.rmdir()


def cleanup():
    """보관 기간(3일)이 지난 레시피를 삭제합니다. 즐겨찾기는 지우지 않습니다."""
    limit = time.time() - RETENTION_DAYS * 86400
    for path in (HERE / "output").glob("*/job_*.json"):
        try:
            j = json.loads(path.read_text(encoding="utf-8"))
            if not j.get("favorite") and created_at(j, path) < limit:
                delete_saved(path)
        except (ValueError, OSError):
            continue


@app.on_event("startup")
def on_startup():
    """서버가 실제로 켜질 때만 정리 (모듈을 불러오기만 할 때는 실행되지 않음)"""
    cleanup()          # 보관 기간 지난 레시피 삭제
    sweep_leftovers()  # 남은 파일 정리 (이때는 진행 중인 작업이 없음)


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    if job_id in jobs:
        return jobs[job_id]
    path = saved_path(job_id)                    # 서버를 다시 켠 뒤에도 저장 파일에서 찾기
    if path:
        return json.loads(path.read_text(encoding="utf-8"))
    raise HTTPException(404, "레시피를 찾을 수 없습니다. (보관 기간이 지나 삭제되었을 수 있어요)")


@app.get("/api/saved")
def saved_list():
    """저장된 레시피 목록 (즐겨찾기 먼저, 그다음 최신순). 볼 때마다 기간 지난 것 정리"""
    cleanup()
    items = []
    for path in (HERE / "output").glob("*/job_*.json"):
        try:
            j = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        photos = [p for r in j.get("photos") or [] for p in r if p]
        expires = created_at(j, path) + RETENTION_DAYS * 86400
        items.append({"id": j["id"], "title": " · ".join(r["title"] for r in j["book"]["recipes"]) or "레시피",
                      "finished": j.get("finished", ""), "agent": j.get("agent"), "favorite": bool(j.get("favorite")),
                      "hours_left": None if j.get("favorite") else max(0, int((expires - time.time()) / 3600)),
                      "image": photos[-1] if photos else None, "sort": created_at(j, path)})
    items.sort(key=lambda x: (not x["favorite"], -x["sort"]))
    return items


class FavoriteRequest(BaseModel):
    favorite: bool


@app.post("/api/saved/{job_id}/favorite")
def set_favorite(job_id: str, req: FavoriteRequest):
    """즐겨찾기 켜기/끄기. 켜면 영구 보관, 끄면 다시 3일 보관(만든 시각 기준)"""
    path = saved_path(job_id)
    if not path:
        raise HTTPException(404, "레시피를 찾을 수 없습니다.")
    j = json.loads(path.read_text(encoding="utf-8"))
    j["favorite"] = req.favorite
    j.setdefault("created", path.stat().st_mtime)
    path.write_text(json.dumps(j, ensure_ascii=False, indent=2), encoding="utf-8")
    if job_id in jobs:
        jobs[job_id]["favorite"] = req.favorite
    return {"favorite": req.favorite}


@app.delete("/api/saved/{job_id}")
def delete_one(job_id: str):
    path = saved_path(job_id)
    if not path:
        raise HTTPException(404, "레시피를 찾을 수 없습니다.")
    delete_saved(path)
    jobs.pop(job_id, None)
    return {"deleted": job_id}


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
