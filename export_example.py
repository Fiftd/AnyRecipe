r"""저장된 실행 결과(job 파일)를 GitHub에 올릴 예제로 내보냅니다.

사용법 (Claude 폴더에서):
    .\.venv\Scripts\python.exe export_example.py --list                  # 저장된 실행 목록 보기
    .\.venv\Scripts\python.exe export_example.py 이름 작업번호 [작업번호 ...]

예)  export_example.py kimchi_stew 0de1df299b08 1843adfd4553
→ docs/examples/kimchi_stew/ 에 실행마다
     run_A_1_draft.json      ① 초안 (AI가 영상을 한 번 보고 만든 레시피)
     run_A_2_agent_log.json  ②③ 코드가 찾은 문제 + Agent가 고른 재확인 구간·질문·답변
     run_A_3_final.json      ④ 최종 레시피
   와 요약 README.md 를 만듭니다. (사진·영상은 저작권 때문에 넣지 않음)
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent


def load_jobs() -> dict[str, dict]:
    jobs = {}
    for p in (HERE / "output").glob("*/job_*.json"):
        try:
            j = json.loads(p.read_text(encoding="utf-8"))
            jobs[j["id"]] = j
        except (ValueError, KeyError):
            continue
    return jobs


def changes(draft: dict, final: dict, rechecked: bool) -> list[str]:
    """초안과 최종 레시피의 차이를 사람이 읽을 수 있는 문장으로."""
    out = []
    for d, f in zip(draft.get("recipes", []), final.get("recipes", [])):
        da = {x["name"]: x["amount"] for x in d["ingredients"]}
        fa = {x["name"]: x["amount"] for x in f["ingredients"]}
        for name in da.keys() & fa.keys():
            if da[name] != fa[name]:
                out.append(f"{f['title']}: `{name} {da[name]}` → `{name} {fa[name]}`")
        for name in fa.keys() - da.keys():
            out.append(f"{f['title']}: 재료 추가 `{name} {fa[name]}`")
        for name in da.keys() - fa.keys():
            out.append(f"{f['title']}: 재료 삭제 `{name} {da[name]}`")
        if len(d["steps"]) != len(f["steps"]):
            out.append(f"{f['title']}: 조리 단계 {len(d['steps'])}개 → {len(f['steps'])}개")
    for w in set(final.get("warnings", [])) - set(draft.get("warnings", [])):
        out.append(f"경고 추가: {w}")
    if out:
        return out
    return ["변화 없음 (재확인으로 초안 내용 확인)"] if rechecked else ["변화 없음 (재확인 없이 초안 확정)"]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    jobs = load_jobs()
    if len(sys.argv) < 2 or sys.argv[1] == "--list":
        for j in sorted(jobs.values(), key=lambda j: j.get("finished", "")):
            titles = " · ".join(r["title"] for r in j["book"]["recipes"]) or "(레시피 없음)"
            print(f"{j['id']}  {j.get('finished','')}  {'Agent' if j.get('draft') else '1회'}  {j['video_id']}  {titles}")
        return
    name, ids = sys.argv[1], sys.argv[2:]
    missing = [i for i in ids if i not in jobs]
    if not ids or missing:
        raise SystemExit(f"작업번호를 확인해 주세요: {missing or '(없음)'}  (--list 로 목록 확인)")

    folder = HERE / "docs" / "examples" / name
    folder.mkdir(parents=True, exist_ok=True)
    first = jobs[ids[0]]
    lines = [f"# 예제: {' · '.join(r['title'] for r in first['book']['recipes'])}", "",
             f"영상: https://www.youtube.com/watch?v={first['video_id']} · 모델: `{first.get('model')}`", "",
             "| 파일 | 내용 |", "|---|---|",
             "| `run_X_1_draft.json` | ① 초안: AI가 영상 전체를 한 번 보고 만든 레시피 |",
             "| `run_X_2_agent_log.json` | ②③ 코드가 찾은 문제(`issues`)와 Agent가 스스로 고른 재확인 구간·질문·답변(`tools`) |",
             "| `run_X_3_final.json` | ④ 재확인 결과를 반영한 최종 레시피 |", "",
             "| 실행 | 코드가 찾은 문제 | Agent가 고른 구간·질문 | 초안 → 최종 변화 | 토큰 (입력/출력) |", "|---|---|---|---|---|"]
    for k, job_id in enumerate(ids):
        j, tag = jobs[job_id], chr(ord("A") + k)
        final = j["book"]
        draft = j.get("draft") or final
        dump = lambda obj: json.dumps(obj, ensure_ascii=False, indent=2)
        (folder / f"run_{tag}_1_draft.json").write_text(dump(draft), encoding="utf-8")
        (folder / f"run_{tag}_2_agent_log.json").write_text(dump({"issues": j.get("issues", []), "tools": j.get("tools", [])}), encoding="utf-8")
        (folder / f"run_{tag}_3_final.json").write_text(dump(final), encoding="utf-8")
        issues = "<br>".join(j.get("issues") or ["없음"])
        tools = "<br>".join(f"{t.get('range') or t.get('start')} “{t.get('question')}”" for t in j.get("tools") or []) or "재확인 없음"
        u = j.get("usage") or {}
        tok = f"{u.get('input', 0):,} / {u.get('output', 0):,}" if u else "-"
        lines.append(f"| {tag} | {issues} | {tools} | {'<br>'.join(changes(draft, final, bool(j.get('tools'))))} | {tok} |")
    (folder / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"저장: {folder}")
    print("\n".join(lines[-len(ids):]))


if __name__ == "__main__":
    main()
