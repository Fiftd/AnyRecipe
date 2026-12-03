
# 🍳 아무거나 레시피 (AnyRecipe)

**유튜브 요리 영상 링크를 넣으면, AI Agent가 영상을 보고 재료·손질·조리 단계를 정리해 실제 장면 사진이 들어간 슬라이드 레시피 카드로 만들어 주는 웹 앱입니다.**

> 지능시스템 과제 — Workflow / AI Agent 개발

https://github.com/user-attachments/assets/ff7b1327-f489-47aa-bb1a-4a073aaf4309

---

## 1. 왜 만들었나

요리 영상을 보며 따라 하다 보면 분량이나 순서를 확인하려고 영상을 계속 되감게 됩니다. 긴 영상에는 인트로·잡담·시식 장면이 섞여 있고, "적당히", "이 정도" 같은 표현도 많습니다.
이 프로젝트는 영상을 **한눈에 보이는 단계별 카드**로 바꿔서, 손에 재료를 묻힌 채로도 쉽게 따라 할 수 있게 합니다.

## 2. 주요 기능

| 기능 | 설명 |
|---|---|
| 링크 하나로 분석 | 유튜브 주소만 넣으면 Gemini가 영상(화면+음성)을 직접 보고 레시피 작성 |
| **AI Agent 재확인** | 초안에서 애매한 부분(“약간·적당량”, 숫자 빠진 분량, 너무 긴 단계 등)을 AI가 스스로 골라 해당 구간만 고해상도로 다시 보고 수정 |
| 실제 장면 사진 | AI가 고른 시점의 **원본 영상 화면**을 추출해 카드에 사용 (AI 생성 이미지 아님) |
| 슬라이드 카드 | 0단계 재료·손질 → 1단계부터 사진+설명. 버튼 / 키보드 ← → / 마우스 휠 / 썸네일로 이동 |
| **조리 편집 영상** | 인트로·잡담·시식을 잘라 내고 조리 단계 구간만 이어 붙인 영상을 FFmpeg로 생성해 재생 (예: 20분 → 약 6분) |
| 영상 연동 | 단계·썸네일을 누르면 편집 영상의 해당 시점으로 이동 (원본 시각 → 편집본 시각 자동 변환) |
| AI Agent 설정 탭 | 오른쪽 위에서 API 키 입력·모델 선택. 설정이 없으면 안내 배너 표시 |
| 저장된 레시피 탭 | 만든 레시피를 모아 보기. **3일 후 자동 삭제**, **★ 즐겨찾기는 영구 보관**, 직접 삭제 가능 |
| 비용 표시 | 사용한 토큰과 예상 비용 표시 |

## 3. Workflow 와 AI Agent

이 프로젝트는 **정해진 순서로 진행되는 Workflow** 안에 **스스로 판단하는 AI Agent** 단계가 들어 있는 구조입니다.

```mermaid
flowchart TB
    IN(["🎬 유튜브 링크"])

    subgraph W1["Workflow · 정해진 순서"]
        direction LR
        S1["① 초안<br/>영상 전체를<br/>저해상도로 시청"] --> S2["② 문제 찾기<br/>‘약간’·긴 단계를<br/>코드로 검사"]
    end

    subgraph AG["AI Agent · 스스로 판단하는 반복 (최대 8회)"]
        direction LR
        J{"③ 더 볼 곳이<br/>있나?"} -- "구간·질문 선택" --> T["inspect_clip<br/>그 구간만<br/>고해상도로 재시청"]
        T -- "답변" --> J
    end

    subgraph W2["Workflow · 정리와 제작"]
        direction LR
        S4["④ 최종 정리<br/>시점 검사<br/>단위 통일"] --> S5["⑤ 단계 사진<br/>FFmpeg"] --> S6["⑥ 편집 영상<br/>조리 장면만"]
    end

    OUT(["📖 레시피 카드<br/>+ 편집 영상"])

    IN --> W1
    W1 --> AG
    AG -- "더 볼 곳 없음 · 8회 도달" --> W2
    W2 --> OUT

    classDef io fill:#1D2B27,stroke:#1D2B27,color:#F6F7F3
    classDef wf fill:#FFFFFF,stroke:#AEB9B2,color:#1D2B27
    classDef ag fill:#FFF1EC,stroke:#C8402A,color:#1D2B27
    class IN,OUT io
    class S1,S2,S4,S5,S6 wf
    class J,T ag
    style W1 fill:#F2F5F1,stroke:#CCD5CE
    style W2 fill:#F2F5F1,stroke:#CCD5CE
    style AG fill:#FFF8F5,stroke:#C8402A,stroke-width:2px
```

> 회색 묶음은 정해진 순서대로 실행되는 **Workflow**, 빨간 묶음은 AI가 다음 행동을 스스로 고르는 **AI Agent**입니다. 그림 파일: [docs/flow.png](docs/flow.png)

- ① 초안에서 Gemini가 유튜브 링크를 열지 못하면, 영상을 내려받아 Gemini에 올린 뒤 다시 분석합니다.
- ⑤·⑥은 내 컴퓨터의 FFmpeg로 처리해 AI 토큰을 쓰지 않습니다.

| 단계 | 담당 | 무엇을 판단하나 |
|---|---|---|
| ① 초안 | Workflow + AI 1회 호출 | 영상 → 레시피 (정해진 형식으로만 답하게 강제) |
| ② 문제 찾기 | Workflow (코드 규칙) | 사람이 따라 하기 어려운 항목 목록 |
| **③ 재확인 반복** | **AI Agent** | **어느 구간을, 무엇을 물어보며, 언제 멈출지 AI가 결정** |
| ④ 최종 정리 | Workflow + AI 1회 호출 | 재확인 결과 반영 (영상 없이 글만 보내 저렴) |
| ⑤ 사진 추출 | Workflow (FFmpeg) | AI가 고른 시점의 실제 화면 저장 |
| ⑥ 편집 영상 | Workflow (FFmpeg) | 단계 구간(앞뒤 1초 여유)을 합쳐 잘라 이어 붙이고, 원본↔편집본 시각 대응표 생성 |

### Agent 의 도구

| 도구 | 입력 | 동작 |
|---|---|---|
| `inspect_clip` | `start`, `end` (MM:SS), `question` | 원본 영상의 해당 구간(최대 90초)만 고해상도로 Gemini에게 보여 주고 질문에 대한 답을 받아 Agent에게 돌려줌 |

안전장치: 도구 호출 최대 8회(한 번에 구간 3개까지), 구간 최대 90초, AI가 쓴 시점은 코드로 다시 검사, 확인되지 않은 추측은 경고(warnings)로 분리.

### 실제 실행 결과 ① — AI Agent 재확인: 우삼겹 애호박덮밥 & 우삼겹국수 (약 1분 영상)

영상: [youtu.be/eHKd3Ec4oRY](https://youtu.be/eHKd3Ec4oRY) · 모델 `gemini-3.5-flash-lite` · 실행 기록: [docs/examples/beef_zucchini](docs/examples/beef_zucchini/)

코드가 찾은 문제는 없었지만, **Agent가 초안을 보고 스스로 의심되는 부분을 골라** 영상을 다시 봤습니다.

| 회차 | Agent가 고른 구간 | Agent가 만든 질문 | 고해상도 재확인 답변 |
|---|---|---|---|
| 1 | 00:00~00:30 | 덮밥의 인분 수나 추가 재료(마늘·다진마늘 등)가 나오는가? | 00:10~00:23에 우삼겹 200g, 애호박 절반, 고추장·굴소스·설탕 1스푼씩 확인. 인분 수와 마늘은 나오지 않음 |
| 2 | 00:30~01:00 | 국수의 인분 수가 언급되는가? | 확인 불가 |

**결과:** 재료와 분량은 초안 그대로 확정(근거 확인). 인분 수는 영상에 없다는 것을 확인해 추측하지 않고 `미확인`으로 두고, **경고를 추가**했습니다:
“두 레시피 모두 영상 내에서 정확한 인분수가 언급되지 않아 미확인으로 처리함”

| 요리 | 재료 (예) | 조리 단계 | 편집 영상 |
|---|---|---|---|
| 우삼겹애호박덮밥 | 우삼겹 200g, 애호박 절반 정도, 고추장 1스푼 | 4단계 | 21초 |
| 우삼겹국수 | 물 2컵반(약 450ml), 치킨스톡 2/3스푼, 숙주 약 200g | 5단계 | 29초 |

토큰: 입력 19,825 / 출력 3,300 ≈ $0.014 (약 21원). 재확인 2회를 포함한 금액입니다.

### 실제 실행 결과 ② — 요리 4가지가 나오는 16분 영상

영상: [youtube.com/watch?v=1IOZ4J4QsB4](https://www.youtube.com/watch?v=1IOZ4J4QsB4) · 모델 `gemini-3.5-flash-lite` · 실행 기록: [docs/examples/four_dishes](docs/examples/four_dishes/)

| 요리 | 인분 | 재료 | 손질 | 조리 단계 | 편집 영상 |
|---|---|---|---|---|---|
| 소고기 토마토파스타 | 4인분 | 8개 (예: 소고기 다짐육 290g, 스파게티면 400g) | 3개 | 6단계 | 2분 52초 (원본 2개 구간) |
| 초간단 갈비탕 & 미역국 | 4인분 | 10개 (예: 소고기 샤브용 470g, 다진마늘 2큰술) | 2개 | 6단계 | 2분 45초 |
| 알록달록 유부초밥 | 4인분 | 11개 (예: 달걀 4개, 밥 6주걱) | 2개 | 5단계 | 2분 31초 |
| 촉촉 꼬소 치즈밥 | 4인분 | 7개 (예: 비엔나 소시지 10개, 옥수수 200ml) | 2개 | 3단계 | 1분 2초 |

- **요리 분리:** 영상 하나에 섞여 있는 요리 4가지를 각각의 레시피·편집 영상으로 나눴습니다. 16분 원본에서 조리 장면만 남겨 합계 약 9분입니다.
- **Agent 판단:** 초안에서 코드가 찾은 문제가 0개였고, Agent도 영상을 다시 볼 필요가 없다고 판단해 **재확인 없이 종료**했습니다. (도구 호출 0회 → 불필요한 비용을 쓰지 않음)
- **비용:** 입력 101,255 / 출력 7,414 토큰 ≈ $0.049 (약 70원). 무료 등급 키는 0원.
- 분량은 영상에 나온 그대로(“290g”, “2큰술”) 쓰고, 정확한 양이 없으면 “약간”처럼 표시했습니다.

화면 하단의 **🤖 AI Agent 재확인 기록**에서 실제로 어떤 구간을 어떤 질문으로 다시 봤는지 확인할 수 있습니다.

### 분량 표기 규칙 (도구로 추정한 양을 하나의 형식으로)

요리 영상에서는 계량스푼·밥숟가락·국자·소주잔·양념종지로 양을 잽니다. AI는 “약간” 대신 **화면에 보이는 도구와 넣은 횟수**로 분량을 추정하고, 코드(`measure.py`)가 표기를 통일합니다.

| 단위 | 용량 | 이렇게 써도 같은 단위로 인식 |
|---|---|---|
| t | 5ml | 작은술, 티스푼, 찻숟가락 |
| T | 15ml | 큰술, 밥숟가락, 숟갈, 스푼 |
| 컵 | 200ml | 계량컵 |
| 종이컵 | 180ml | |
| 소주잔 | 50ml | |
| 양념종지 | 30ml | 종지 |
| 국자 | 100ml | 중식 국자 |
| 한 꼬집 | (그대로) | 손가락으로 집은 아주 적은 양 |

예: `한 숟갈` → `1T (15ml)`, `소금 5t` → `5t (25ml)`, `두반장 3t` → `3t (15ml)`, `고추장 2큰술` → `2T (30ml)`.
영상에서 g·ml을 직접 말하거나 보여 준 값(예: `물 2컵반(약 450ml)`)은 바꾸지 않습니다. 분량이 여전히 “약간·적당량”이면 코드가 문제로 잡아 Agent가 넣는 장면을 고해상도로 다시 보고 “무슨 도구로 몇 번 넣는가?”를 확인합니다. 단위 값은 `measure.py`의 표 한 곳만 고치면 바뀝니다.

## 4. 모델 선정

| 기준 | 결정 |
|---|---|
| 영상 입력 | **Google Gemini** — 유튜브 URL을 직접 입력받아 화면과 음성을 함께 분석 (다른 API는 영상을 직접 받지 못해 사진을 잘라 보내야 함) |
| 비용 | 기본 모델 `gemini-3.5-flash-lite` (가장 저렴). 영상은 저해상도(초당 약 100토큰)로 보고, 애매한 구간만 고해상도로 재확인 |
| 측정값 | 약 16분 영상, AI Agent 포함 1회 실행: 입력 101,255 / 출력 7,414 토큰 ≈ $0.049 (약 70원). 무료 등급 키는 0원 |

모델은 화면의 AI Agent 탭에서 키로 사용 가능한 Gemini 모델 중 바꿀 수 있습니다.

## 5. 사용 기술

| 기술 | 역할 |
|---|---|
| Python 3.13 | 전체 구현 |
| Google Gemini API (`google-genai`) | 영상 이해, 구조화 출력(JSON Schema), 함수 호출(Agent 도구) |
| Pydantic | 레시피 출력 형식 정의·검증 |
| FastAPI / Uvicorn | 로컬 웹 서버, 작업 진행 상황 API |
| yt-dlp | 유튜브 영상 다운로드 (사진 추출·편집 영상·업로드 대체 경로) |
| FFmpeg (imageio-ffmpeg) | 단계별 장면 사진 추출, 조리 구간 편집 영상 생성 (H.264/AAC) |
| HTML / CSS / JavaScript | 화면 (AI Agent 탭, 슬라이드 카드, YouTube 임베드 연동) |

## 6. 실행 방법

### 준비물
- Windows + Python 3.13, Node.js (yt-dlp가 유튜브 해석에 사용)
- Gemini API 키: [Google AI Studio](https://aistudio.google.com/apikey)에서 무료 발급

### 설치·실행 (PowerShell)
```powershell
git clone https://github.com/Fiftd/AnyRecipe.git
cd AnyRecipe
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe server.py
```
화면에 표시되는 주소(기본 `http://127.0.0.1:8000`, 사용 중이면 8001…)를 브라우저에서 엽니다.

### 사용 순서
1. 오른쪽 위 **AI Agent** 탭 → ① API 키 입력 (원하면 “이 브라우저에 키 기억하기”)
2. ② **모델 불러오기** → 모델 선택 (추천 모델 자동 선택) → 완료
3. 유튜브 요리 영상 주소 입력 → **레시피 만들기**
4. 진행 상황(초안 → 문제 찾기 → Agent 재확인 → 정리 → 사진)을 확인하고, 완성된 슬라이드 카드를 넘기며 요리
5. 완성된 레시피는 **저장된 레시피** 탭에 3일간 보관됩니다. 계속 두고 싶으면 ★ 즐겨찾기

### 명령줄로 단계별 실행 (선택)
```powershell
.\.venv\Scripts\python.exe step1_analyze.py "유튜브 주소"      # 1단계: AI 1회 호출
.\.venv\Scripts\python.exe step2_agent.py "유튜브 주소"        # 2단계: AI Agent 재확인
```
명령줄에서는 API 키를 입력하라고 물어봅니다. (화면에 표시되지 않음)

### API 키 보안
- 키는 **어떤 파일에도 저장하지 않습니다.** 서버는 요청마다 받아서 쓰기만 합니다.
- “기억하기”를 선택하면 **사용자 브라우저(localStorage)** 에만 저장되며, “저장된 키 삭제”로 지울 수 있습니다.
- `.gitignore`로 `.env`, `output/`, `.venv/`를 제외합니다.

## 7. 파일 구조

```text
server.py          웹 서버: 모델 목록, 작업 시작·진행 조회, 저장·즐겨찾기·3일 자동 삭제
step1_analyze.py   1단계: 유튜브 → Gemini → 레시피 JSON (+ 링크 실패 시 업로드 대체 경로)
step2_agent.py     2단계: AI Agent (문제 찾기 → inspect_clip 반복 → 최종 정리)
step3_photos.py    3단계: 단계별 실제 장면 사진 추출 (yt-dlp + FFmpeg)
step4_edit.py      4단계: 조리 구간만 이어 붙인 편집 영상 생성
measure.py         분량 단위 표(t·T·컵·국자 등)와 표기 통일
export_example.py  저장된 실행 결과를 docs/examples/ 예제로 내보내기
recipe_schema.py   AI가 지켜야 하는 레시피 출력 형식 (Pydantic)
web/               화면 (index.html, app.js, style.css)
docs/screenshots/  실행 결과 스크린샷
docs/demo.mp4      시연 영상 (1분)
docs/examples/     AI Agent 실제 실행 기록 (초안·재확인 기록·최종 결과 JSON)
output/            실행 결과 (Git 제외) — 레시피마다 job_작업번호.json 1개 + 단계 사진 + 편집 영상
                   내려받은 원본 영상은 사진·편집 영상을 만든 뒤 자동 삭제
```

## 8. 실행 결과

### 시연 영상 (1분)

https://github.com/user-attachments/assets/ff7b1327-f489-47aa-bb1a-4a073aaf4309

모델 선택 → 링크 입력 → Agent 재확인 진행 → 슬라이드 카드·편집 영상 → Agent 기록 → 저장된 레시피 (소리 없음)

### 화면

| 화면 | 설명 |
|---|---|
| ![AI Agent 설정](docs/screenshots/01_agent_setup.png) | AI Agent 탭: API 키 입력 → 모델 선택. 설정이 없으면 안내 배너 표시 |
| ![진행 상황](docs/screenshots/02_progress.png) | 진행 기록: 초안 → 문제 찾기 → Agent 재확인 → 정리 → 사진 추출 |
| ![슬라이드](docs/screenshots/03_result_slides.png) | 결과: 실제 장면 사진이 들어간 단계별 슬라이드 카드 |
| ![Agent 기록](docs/screenshots/04_agent_log.png) | Agent가 다시 본 구간과 질문·답변 기록 |

## 9. 한계와 개선할 점

- 공개 유튜브 영상만 지원하며, 30분 이하 영상을 권장합니다.
- 도구로 추정한 분량(2T, 국자 1개 등)은 숟가락·국자 크기에 따라 실제와 다를 수 있습니다.
- AI가 고른 사진 시점이 설명과 조금 어긋날 수 있습니다.
- 로컬 단일 사용자용 데모입니다. (공개 배포에는 인증·사용량 제한 등이 필요)

## 10. 개발 과정과 AI 도구 활용·출처

- **OpenAI Codex**: 아이디어 구상 단계의 프로토타입(영상 분할·자막 정리·슬라이드 화면 실험)에 활용. 이 저장소에는 포함하지 않았고 슬라이드 디자인 등 아이디어를 참고했습니다.
- **Claude (Anthropic)**: 현재 저장소 코드의 설계·구현·설명에 활용 (모델 선정 조사, Gemini 전환, Agent 반복 구조, 웹 화면).
- 사용자: 서비스 주제와 방향, 화면 구성(AI Agent 탭·안내 배너·슬라이드 카드) 결정, 실제 영상으로 실행·검토.

참고 문서와 오픈소스
- [Gemini API 영상 이해](https://ai.google.dev/gemini-api/docs/video-understanding) · [구조화 출력](https://ai.google.dev/gemini-api/docs/structured-output) · [함수 호출](https://ai.google.dev/gemini-api/docs/function-calling)
- [yt-dlp](https://github.com/yt-dlp/yt-dlp) · [FFmpeg](https://ffmpeg.org/) · [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) · [FastAPI](https://fastapi.tiangolo.com/) · [Pydantic](https://docs.pydantic.dev/)

분석에 사용한 요리 영상과 레시피의 저작권은 각 영상 게시자에게 있습니다. 내려받은 영상과 추출한 사진은 저장소에 포함하지 않습니다.
