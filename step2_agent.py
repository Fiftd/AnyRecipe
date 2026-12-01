r"""2단계: AI Agent — 초안을 만든 뒤, 애매한 부분을 AI가 '스스로 골라' 다시 보고 고친다.

사용법 (Windows PowerShell, Claude 폴더에서):
    .\.venv\Scripts\python.exe step2_agent.py "https://www.youtube.com/watch?v=영상ID"

[Workflow 와 Agent 의 경계]
  ① 초안 작성        : 1단계와 같음. 저해상도로 영상 전체를 한 번 봄            (Workflow, 정해진 순서)
  ② 문제 찾기        : 코드가 '적당량', 숫자 빠진 분량, 긴 단계 등을 찾음          (Workflow, 규칙)
  ③ 재확인 반복      : AI가 문제 목록을 보고 어느 구간을 볼지 '직접 판단'해
                       inspect_clip 도구를 호출 → 코드가 그 구간만 고해상도로 보여 줌
                       → AI가 더 볼지, 끝낼지 결정 (최대 MAX_TURNS 회)             (★ Agent)
  ④ 최종 정리        : 초안 + 재확인 결과로 최종 레시피 작성 (글만 보내 저렴)      (Workflow)
"""
import argparse
import json
import re
import sys

from google import genai
from google.genai import types

import step1_analyze as step1
from measure import GUIDE, normalize_book
from recipe_schema import RecipeBook, to_seconds

MAX_TURNS = 8          # Agent 가 도구를 부를 수 있는 최대 횟수 (비용·무한 반복 방지)
MAX_CLIP = 90          # 한 번에 다시 볼 수 있는 최대 구간(초)

# ---------------------------------------------------------------- ② 문제 찾기 (규칙)
VAGUE = ("적당", "적량", "알맞게", "취향", "?", "약간", "조금", "살짝", "소량")


def find_issues(book: RecipeBook) -> list[str]:
    """초안에서 사람이 따라 하기 어려운 부분을 규칙으로 찾습니다."""
    issues = []
    for r in book.recipes:
        vague = [x.name for x in r.ingredients if not x.amount.strip() or any(w in x.amount for w in VAGUE)]
        if vague:   # 재료마다 한 줄씩이면 너무 많아서 요리별로 묶음
            issues.append(f"[{r.title}] 분량이 '약간·적당량' 등으로 모호한 재료 {len(vague)}개: {', '.join(vague)} "
                          "→ 넣는 장면에서 사용한 도구(계량스푼·밥숟가락·국자·소주잔·종지 등)와 횟수로 추정 필요")
        for x in r.ingredients:
            amount = x.amount.strip()
            if re.match(r"^(개|줄|팩|숟갈|스푼|컵|장|알|봉)", amount):
                issues.append(f"[{r.title}] 재료 '{x.name}'의 분량에 숫자가 빠짐: '{amount}'")
            if x.basis == "unknown":
                issues.append(f"[{r.title}] 재료 '{x.name}'의 근거를 확인하지 못함")
        if not r.prep:
            issues.append(f"[{r.title}] 0단계 재료 손질이 비어 있음")
        for i, s in enumerate(r.steps, 1):
            try:
                length = to_seconds(s.end) - to_seconds(s.start)
            except ValueError:
                continue
            if length > 120:
                issues.append(f"[{r.title}] {i}단계 '{s.title}'({s.start}~{s.end})가 {length}초로 너무 김 → 여러 동작이 섞였는지 확인")
    return issues


# ---------------------------------------------------------------- ③ Agent 의 도구
INSPECT_TOOL = types.FunctionDeclaration(
    name="inspect_clip",
    description=("원본 영상의 특정 구간만 고해상도로 다시 보고 질문에 대한 답을 받는다. "
                 f"구간은 최대 {MAX_CLIP}초. 분량·투입 여부·동작 구분처럼 초안이 불확실한 부분을 확인할 때 사용."),
    parameters_json_schema={
        "type": "object",
        "properties": {
            "start": {"type": "string", "description": "시작 시점 MM:SS"},
            "end": {"type": "string", "description": "끝 시점 MM:SS"},
            "question": {"type": "string", "description": "그 구간에서 확인할 구체적인 질문"},
        },
        "required": ["start", "end", "question"],
    },
)

AGENT_PROMPT = """너는 요리 레시피 검수 Agent다. 레시피 초안과 문제 목록을 받는다.
inspect_clip 도구로 원본 영상의 특정 구간을 고해상도로 다시 볼 수 있다.
- 문제 목록 중 따라 하는 사람에게 중요한 것부터 골라 확인한다. 한 번에 한 구간씩.
- 질문은 구체적으로 쓴다. (예: '계란을 몇 개 넣는가?', '마늘을 냄비에 넣는 장면이 있는가?')
- 초안의 시점을 참고해 구간을 정하되, 모르면 앞뒤로 넉넉하게 잡는다.
- 분량이 모호한 재료는 그 재료를 넣는 장면 구간을 골라 '무슨 도구로 몇 번 넣는가?'를 묻는다.
  가까운 시점에 넣는 양념은 한 구간에서 함께 묻는다. (예: '05:10~06:20 에 넣는 굴소스·노두유·두반장은 각각 무슨 도구로 몇 번?')
- 한 번에 최대 3개 구간까지 동시에 요청할 수 있다.
- 충분히 확인했으면 도구를 더 부르지 말고, 확인한 사실을 한국어로 짧게 정리해 답한다.
""" + GUIDE


def inspect_clip(client, model, video, start, end, question, log=print) -> dict:
    """Agent 가 요청한 구간만 잘라 Gemini 에게 고해상도로 보여 주고 답을 받습니다."""
    s, e = to_seconds(start), to_seconds(end)
    if not 0 <= s < e:
        return {"error": "시작이 끝보다 앞서야 합니다."}
    e = min(e, s + MAX_CLIP)                                   # 너무 긴 구간은 잘라서 비용 제한
    clip = types.Part(file_data=video,                        # 초안 때 쓴 영상(링크 또는 업로드 파일)
                      video_metadata=types.VideoMetadata(start_offset=f"{s}s", end_offset=f"{e}s"))
    ask = types.Part(text=(f"이 클립은 원본 영상의 {start}~{step1_mmss(e)} 구간이다. "
                           f"질문: {question}\n화면과 음성에서 확인되는 사실만 답하고, 시점은 원본 영상 기준 MM:SS 로 쓴다. "
                           "확인할 수 없으면 '확인 불가'라고 답한다. 분량을 물으면 사용한 도구(계량스푼 t/T, 밥숟가락=T, 국자, 소주잔, "
                           "양념종지, 계량컵, 손으로 한 꼬집)와 횟수로 답하고, 도구가 애매하면 가장 가까운 것으로 '약 2T'처럼 추정한다."))
    resp = step1.generate(
        client, log, model=model, contents=[types.Content(role="user", parts=[clip, ask])],
        config=types.GenerateContentConfig(media_resolution=types.MediaResolution.MEDIA_RESOLUTION_HIGH))
    return {"answer": resp.text or "확인 불가", "range": f"{start}~{step1_mmss(e)}", "_usage": resp.usage_metadata}


def step1_mmss(sec: int) -> str:
    return f"{sec // 60:02d}:{sec % 60:02d}"


# ---------------------------------------------------------------- 전체 실행
def run_agent(client, model: str, url: str, log=print):
    """Agent 전체 실행. (최종 RecipeBook, 초안, 문제 목록, 도구 사용 기록, 토큰 합계) 를 돌려줍니다."""
    tokens = {"input": 0, "output": 0}

    def add(u):
        if u:
            tokens["input"] += u.prompt_token_count or 0
            tokens["output"] += (u.candidates_token_count or 0) + (u.thoughts_token_count or 0)

    # ① 초안
    log(f"① 초안: {model} 이(가) 영상 전체를 저해상도로 보고 있어요. (몇십 초~몇 분)")
    draft, u, video = step1.analyze_any(client, model, url, log)
    add(u)

    # ② 문제 찾기
    issues = find_issues(draft)
    log(f"② 초안에서 확인이 필요한 항목 {len(issues)}개를 찾았어요.")
    for x in issues:
        log("   · " + x)

    # ③ Agent 반복
    history = [types.Content(role="user", parts=[types.Part(text=(
        "레시피 초안:\n" + draft.model_dump_json(indent=1) +
        "\n\n코드가 찾은 문제 목록:\n" + ("\n".join(issues) or "(없음)") +
        "\n\n초안에 근거 없이 추측한 내용(예: 넣는 장면이 없는 재료)이 의심되면 그것도 확인하라."))])]
    config = types.GenerateContentConfig(system_instruction=AGENT_PROMPT,
                                         tools=[types.Tool(function_declarations=[INSPECT_TOOL])])
    tool_log, summary = [], ""
    for turn in range(1, MAX_TURNS + 2):
        resp = step1.generate(client, log, model=model, contents=history, config=config)
        add(resp.usage_metadata)
        history.append(resp.candidates[0].content)          # AI의 응답(도구 호출 포함)을 대화에 기록
        calls = resp.function_calls or []
        if not calls:                                        # 도구를 안 부르면 = 확인 끝
            summary = resp.text or ""
            log(f"③ Agent가 확인을 마쳤어요. (도구 사용 {len(tool_log)}회)")
            break
        if turn > MAX_TURNS:                                 # 한도 초과 → 강제 종료
            log("③ 재확인 한도에 도달해 여기까지 확인한 내용으로 정리해요.")
            break
        responses = []
        for k, call in enumerate(calls):
            a = call.args or {}
            if k >= 3:                                       # 한 번에 3개 구간까지만 (비용 제한)
                responses.append(types.Part.from_function_response(
                    name=call.name, response={"error": "한 번에 최대 3개 구간까지만 볼 수 있어요. 다음 차례에 요청하세요."}))
                continue
            log(f"③ Agent 재확인 {turn}/{MAX_TURNS}: {a.get('start')}~{a.get('end')} — {a.get('question')}")
            try:
                result = inspect_clip(client, model, video, a["start"], a["end"], a["question"], log)
            except (KeyError, ValueError) as exc:
                result = {"error": f"잘못된 요청: {exc}"}
            add(result.pop("_usage", None))
            log("   → " + (result.get("answer") or result.get("error", ""))[:200].replace("\n", " "))
            tool_log.append({"turn": turn, **a, **result})
            responses.append(types.Part.from_function_response(name=call.name, response=result))
        history.append(types.Content(role="user", parts=responses))   # 도구 결과를 AI에게 돌려줌

    # ④ 최종 정리 (영상 없이 글만 보내므로 저렴)
    log("④ 재확인 결과를 반영해 최종 레시피를 정리해요.")
    findings = "\n".join(f"- [{t.get('range', t.get('start'))}] Q: {t.get('question')}\n  A: {t.get('answer') or t.get('error')}"
                         for t in tool_log) or "(재확인 없음)"
    final = step1.generate(
        client, log,
        model=model,
        contents=("레시피 초안:\n" + draft.model_dump_json(indent=1) +
                  "\n\n영상 재확인 결과:\n" + findings + "\n\nAgent 요약:\n" + summary +
                  "\n\n재확인 결과를 반영해 초안을 고친 최종 레시피를 작성하라. 재확인에서 도구와 횟수가 확인된 분량은 '2T', '국자 1개'처럼 고친다. 확인되지 않은 추측은 빼거나 warnings 에 적는다."),
        config=types.GenerateContentConfig(system_instruction=step1.SYSTEM_PROMPT,
                                           response_mime_type="application/json", response_schema=RecipeBook))
    add(final.usage_metadata)
    book = normalize_book(RecipeBook.model_validate_json(final.text))   # 단위 통일: 2T (30ml)
    return book, draft, issues, tool_log, tokens


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="AI Agent로 유튜브 요리 영상을 레시피로 변환")
    parser.add_argument("url")
    parser.add_argument("--model", default="gemini-3.5-flash-lite")
    args = parser.parse_args()
    client = genai.Client(api_key=step1.get_api_key())
    book, draft, issues, tool_log, tokens = run_agent(client, args.model, args.url)

    out = step1.HERE / "output" / step1.youtube_id(args.url)
    out.mkdir(parents=True, exist_ok=True)
    (out / "recipe_step2_draft.json").write_text(draft.model_dump_json(indent=2), encoding="utf-8")
    (out / "recipe_step2.json").write_text(book.model_dump_json(indent=2), encoding="utf-8")
    (out / "agent_log.json").write_text(json.dumps({"issues": issues, "tools": tool_log}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n저장: {out}")
    for r in book.recipes:
        print(f"\n■ {r.title} ({r.servings})")
        print("  재료:", ", ".join(f"{x.name} {x.amount}" for x in r.ingredients))
        for p in r.prep:
            print("  손질:", p)
        for i, s in enumerate(r.steps, 1):
            print(f"  {i}. [{s.start}~{s.end}] {s.title} - {s.description}")
    for w in book.warnings:
        print("  ⚠", w)
    price = step1.PRICES.get(args.model)
    usd = tokens["input"] / 1e6 * price[0] + tokens["output"] / 1e6 * price[1] if price else None
    print(f"\n[토큰 합계] 입력 {tokens['input']:,} / 출력 {tokens['output']:,}"
          + (f" · 예상 ${usd:.4f} (약 {usd * 1450:.0f}원)" if usd is not None else ""))


if __name__ == "__main__":
    main()
