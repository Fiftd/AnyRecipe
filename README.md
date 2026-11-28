# 아무거나 레시피

**요리 영상을 재료 준비부터 완성까지 따라 볼 수 있는 이미지 레시피로 바꾸는 프로젝트입니다.**

긴 영상에서 조리에 필요한 장면을 골라 사진과 설명으로 정리하고, 한 영상에 여러 요리가 나오면 요리별로 분리합니다. 최종 목표는 유튜브 링크를 입력하면 AI Agent가 자료를 분석하고 필요한 장면을 재확인하여 결과물을 만드는 것입니다.

> **현재 상태:** 영상 처리와 결과물 생성 프로토타입을 구현했습니다. 예제의 구간·재료·단계·사진 시점은 Codex와 사용자 검토를 통해 JSON으로 작성했습니다. 새 링크를 스스로 분석하는 독립 실행 AI Agent는 아직 구현하지 않았습니다.

## 1. 개발 배경과 목표

요리 영상을 따라 하다 보면 재료의 양이나 손질 방법을 확인하기 위해 영상을 반복해서 되돌리게 됩니다. 긴 영상에는 인트로·잡담·먹방이 섞여 있고, 여러 요리나 공통 양념이 함께 등장하기도 합니다.

이 프로젝트는 다음 결과물을 제공합니다.

- 재료와 분량, 손질 방법을 정리한 레시피
- 실제 영상 사진과 설명을 연결한 단계별 조리 화면
- 영상에서 확인되는 조리 상태와 원본 시점 링크
- 불필요한 구간을 제외한 조리 편집 영상
- 여러 요리의 개별 레시피와 공통 양념 안내

생성형 AI가 새로 그린 음식 이미지가 아니라 **원본 영상에서 추출한 실제 장면**을 사용합니다.

## 2. 구현 현황

| 기능 | 상태 |
|---|---|
| 영상·설명란·제공되는 자막 확보 | yt-dlp로 수행, 출처의 접근 제한에 따라 실패 가능 |
| 음성 분리·시간별 사진 추출 | 구현 |
| 자동 자막의 반복 표시 정리 | 구현, 음성 인식 오류 자동 교정은 아님 |
| 선택 구간의 편집 영상 생성 | 구현 |
| 사진·설명·원본 링크를 포함한 HTML 레시피 | 구현 |
| 재료 준비 → 조리 단계 슬라이드, 편집 영상 시점 이동 | 구현 |
| 여러 요리와 공통 양념을 각각 출력 | 검토된 JSON을 입력으로 구현 |
| AI 모델이 새 영상의 레시피 JSON 생성 | 구현 예정 |
| Agent가 불확실한 구간을 추가 조회 | 구현 예정 |
| 링크 입력부터 결과 생성까지 자동 실행 | 구현 예정 |

## 3. 시스템 처리 흐름

### 현재 프로토타입

```mermaid
flowchart TD
    A[유튜브 링크] --> B[yt-dlp: 영상·설명란·자막 확보]
    B --> C[FFmpeg: 후보 사진 추출]
    B --> D[Codex와 사용자: 자료 검토]
    C --> D
    D --> E[요리 구간·재료·단계·사진 시점 JSON]
    E --> F[Python: 구간 검증과 결과 생성]
    F --> G[이미지 레시피·텍스트·편집 영상]
```

### 최종 AI Agent 설계

고정된 처리 순서는 Workflow가 관리하고, AI Agent는 자료를 해석하고 추가로 확인할 구간을 선택합니다.

```mermaid
flowchart TD
    A[링크 입력] --> B[영상·설명란·자막 수집]
    B --> C[AI: 요리 경계와 레시피 초안 추출]
    C --> D[도구: 후보 사진 추출]
    D --> E[AI: 사진과 텍스트 근거 대조]
    E --> F{추가 확인 필요?}
    F -->|필요·재시도 한도 이내| H[Agent: 특정 구간 자막·사진 조회]
    H --> E
    F -->|충분하거나 한도 도달| I[결과 확정·미확인 정보 표시]
    I --> J[코드: 형식·시간 범위 검사]
    J --> K[요리별 결과 생성]
```

예를 들어 ‘만능 빨간 양념’ 뒤에 짬뽕 조리가 계속되는지 확인하기 위해 Agent가 주변 사진을 추가 요청할 수 있습니다. 챕터 하나를 무조건 요리 하나로 분류하지 않고, 공통 준비 단계와 실제 요리를 구분하는 것이 목표입니다.

계획한 Agent 도구는 다음과 같습니다.

| 도구 | 역할 |
|---|---|
| `get_transcript(start, end)` | 특정 시간 구간의 자막 조회 |
| `extract_frames(start, end)` | 특정 구간의 후보 사진 추출 |
| `save_recipe(recipe)` | 검증된 레시피 데이터 저장 |

재확인 횟수는 제한하고 근거가 부족한 정보는 추측으로 채우지 않습니다. MCP는 필수 구성 요소가 아니며 우선 Python 함수 도구로 연결할 계획입니다.

## 4. 레시피 추출 원칙

### 익숙한 조리 단위로 분량 표현

정확한 중량이 없는 재료도 화면에서 확인되는 개수·포장·손동작을 활용합니다.

| 근거 | 표현 예시 |
|---|---|
| 설명란·음성·화면에 계량값 명시 | 닭다리살 300g, 물 600mL |
| 이미지에서 형태·개수 확인 | 삼겹살 한 줄, 계란 한 개 |
| 실제 사용한 포장 단위 확인 | 순두부 한 팩 |
| 손이나 도구로 넣는 동작 확인 | 소금 한 꼬집, 간장 한 숟갈 |
| 소량 사용만 확인 가능 | 기름 조금, 후추 약간 |

생활 단위를 근거 없이 g·mL로 환산하지 않습니다. 포장의 일부만 넣었다면 ‘한 팩’이라고 기록하지 않습니다. 이미지에 따른 추정과 원문에 명시된 값을 구분하고, 내부 데이터에 근거 시점을 보관하는 방식으로 발전시킬 예정입니다.

### 실제 사용과 제안 구분

- 물 400mL를 사용한 뒤 ‘350mL가 나았겠다’고 말하면 실제 사용량은 400mL로 유지합니다.
- 준비했지만 나중에 생략한 재료는 실제 사용 재료와 구분합니다.
- 조리 장면이 10초라고 실제 조리 시간을 10초로 기록하지 않습니다.
- 여러 요리에 쓰는 양념을 한꺼번에 만들면 공통 준비로 분리합니다.
- 설명란과 영상이 충돌하면 차이를 기록하고 재확인합니다.

## 5. 사용 기술

| 기술 | 사용 목적 |
|---|---|
| Python | 자료 처리, 구간 검증, 결과 생성 |
| yt-dlp | 영상·설명란·자막 확보 |
| FFmpeg / imageio-ffmpeg | 영상 병합·분할, 음성·프레임 추출 |
| Pillow | 주요 장면 모음 이미지 생성 |
| JSON | 구간·재료·단계·사진 시점 저장 |
| HTML / CSS | 로컬 이미지 레시피 화면 |
| OpenAI Codex | 코드 작성, 예제 자료 분석과 장면 선별 보조 |

현재 스크립트는 별도의 AI API를 호출하지 않습니다. 멀티모달 모델과 Agent 실행부는 추후 연결할 예정이며, Whisper 기반 음성 인식도 아직 포함되어 있지 않습니다.

## 6. 실행 방법

### 환경 준비

검증 환경은 Windows, Python 3.13, Node.js입니다. 이미지 생성 코드에서 Windows의 맑은 고딕 글꼴을 사용하므로 다른 운영체제에서는 글꼴 경로 변경이 필요합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 예제 원본 다운로드

다음 Python 코드를 프로젝트 폴더에서 가상환경 Python으로 실행합니다. 예를 들어 `download_sample.py`로 저장했다면 `.\.venv\Scripts\python.exe download_sample.py`로 실행합니다. 해당 다운로드 파일은 저장소에 별도로 포함되어 있지 않습니다.

```python
import yt_dlp
import imageio_ffmpeg

video_id = 'pNtwZuhYQeg'
download_subtitles = True

with yt_dlp.YoutubeDL({
    'js_runtimes': {'node': {}},
    'noplaylist': True,
    'ffmpeg_location': imageio_ffmpeg.get_ffmpeg_exe(),
    'format': 'bv*[height<=720]+ba/b[height<=720]',
    'merge_output_format': 'mp4',
    'writeautomaticsub': download_subtitles,
    'writesubtitles': download_subtitles,
    'subtitleslangs': ['ko-orig'],
    'subtitlesformat': 'vtt',
    'writeinfojson': True,
    'outtmpl': f'output/{video_id}/source.%(ext)s',
}) as downloader:
    downloader.download([f'https://www.youtube.com/watch?v={video_id}'])
```

**현재는 아래 예제에 대해 검토된 JSON을 사용합니다. 영상 ID만 다른 값으로 바꿔도 자동 분석되는 구조는 아닙니다.**

| 예제 | `video_id` | `download_subtitles` | 결과 생성 명령 |
|---|---|---|---|
| 닭볶음탕 | `pNtwZuhYQeg` | `True` | `.\.venv\Scripts\python.exe split_long_video.py` |
| 순두부찌개 | `7fOQowKG-4k` | `True` | `.\.venv\Scripts\python.exe split_long_video.py sundubu_segments.json` |
| 여러 요리 | `QgVW-Wptr8g` | `False` | `.\.venv\Scripts\python.exe split_multi_recipe.py` |

여러 요리 예제는 자막 요청이 HTTP 429로 제한되어 설명란과 프레임을 기준으로 처리했습니다. 단일 요리 스크립트는 `source.ko-orig.vtt`를 필요로 하며, 자막을 확보하지 못하면 현재 구현에서는 그대로 실행할 수 없습니다.

실행 후 브라우저로 다음 파일을 엽니다.

- 닭볶음탕: `output/pNtwZuhYQeg/recipe.html`
- 순두부찌개: `output/7fOQowKG-4k/recipe.html`
- 여러 요리: `output/QgVW-Wptr8g/index.html`

### 슬라이드 조리 화면

편집 영상 아래에 `0. 재료·손질·양념장`부터 시작하는 슬라이드가 표시됩니다.
좌우 버튼, 슬라이드 위 마우스 휠, 키보드 방향키 또는 하단 단계 카드로 이동할 수 있습니다.
단계를 선택하면 편집 영상도 해당 시점으로 이동합니다. 원본 영상 링크는 별도로 유지합니다.
각 조각의 실제 파일 길이를 읽어 원본 시점을 편집본 타임스탬프로 변환합니다.

이미 생성한 영상·사진이 있는 경우 화면만 갱신할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe recipe_slides.py
```

공통 템플릿은 `recipe_slides.html`, 생성·시간 변환 코드는 `recipe_slides.py`입니다.
영상 생성 스크립트에서도 같은 렌더러를 사용합니다. 원본 시간과 편집 시간을 포함한
슬라이드 데이터는 결과 폴더의 `slide_timeline.json`에 저장됩니다.

시간 변환 검사는 `.\.venv\Scripts\python.exe test_recipe_slides.py`로 실행합니다.
브라우저 검증은 별도로 `pip install playwright`를 설치하고, Edge가 있는 Windows 환경에서
`.\.venv\Scripts\python.exe test_recipe_slides.py --browser`로 실행합니다.

### 초기 50초 영상 실험

`split_video.py`는 특정 영상의 트랙 파일명에 맞춰 작성한 초기 실험 코드입니다. 위의 병합 다운로드 대신 다음 명령으로 별도 트랙을 확보합니다.

```powershell
.\.venv\Scripts\python.exe -m yt_dlp --ignore-config --js-runtimes node --no-playlist -f "398+251" --write-auto-subs --sub-langs ko-orig --sub-format vtt --write-info-json -o "output/u6-IU0VtS4Q/source.%(ext)s" "https://www.youtube.com/watch?v=u6-IU0VtS4Q"
.\.venv\Scripts\python.exe split_video.py
```

이 명령은 FFmpeg가 시스템 PATH에 없는 검증 환경 기준입니다. `source.f398.mp4`와 `source.f251.webm`이 필요하며 형식 ID는 외부 서비스 변경에 따라 달라질 수 있습니다.

## 7. 프로젝트 구조

```text
.
├── README.md
├── requirements.txt
├── split_video.py               # 짧은 영상 실험·자막 정리
├── split_long_video.py          # 단일 요리 편집본·카드 생성
├── split_multi_recipe.py        # 여러 요리·공통 양념 출력
├── long_video_segments.json     # 닭볶음탕 검토 결과
├── sundubu_segments.json        # 순두부찌개 검토 결과
├── multi_recipe_segments.json   # 여러 요리 검토 결과
└── output/                     # 원본과 생성 결과, Git 제외
```

예제에 따라 다음 결과 파일이 생성됩니다.

| 파일 | 내용 |
|---|---|
| `description.txt` | 게시자의 설명란 원문, AI 요약문이 아님 |
| `transcript.txt`, `transcript.json` | 확보한 자막의 반복 표시를 정리한 텍스트 |
| `audio.wav` | 단일 요리 실험에서 추출한 음성 |
| `recipe.html`, `index.html` | 이미지 레시피 또는 여러 요리 목록 |
| `recipe.txt` | 여러 요리 실험의 요리별 레시피 텍스트 |
| `key_steps.jpg` | 주요 단계 이미지 모음 |
| `cooking_only.mp4` | 선택한 조리 구간의 편집본 |
| `segments.json`, `selection_report.md` | 선택 구간과 처리 기록 |

## 8. 실행 결과와 검증

아래는 **검토된 구간 JSON을 사용한 예제 실행 결과**이며, 자동 AI 추출의 정확도 측정 결과는 아닙니다.

| 영상 | 원본 길이 | 생성 결과 | 확인한 문제 |
|---|---:|---|---|
| 떡볶이 소스 찜닭 | 50초 | 사진 50장, 주요 장면 9장 | 자동 자막 오인식 |
| 닭볶음탕 | 11분 19초 | 편집본 약 5분 49초, 카드 12장 | 시식 이후에도 조리 정보 등장 |
| 순두부찌개 | 20분 30초 | 편집본 약 5분 13초, 카드 15장 | 실제 사용량·사후 제안·생략 재료 구분 |
| 여러 요리 모음 | 13분 03초 | 요리 6개, 편집본 합계 8분 56초, 공통 양념 30초 | 실제 요리 수, 공유 양념, 자막 제한 |

구간이 영상 길이 안에 있는지, 시간 순서가 맞는지, 선택 사진이 유지 구간 안에 있는지 검사했습니다. 생성 편집본은 FFmpeg 디코딩 오류 검사를 수행했고, 여러 요리 HTML의 로컬 링크도 확인했습니다. 사진과 설명은 샘플 장면을 기준으로 검토했습니다.

### 제출용 실행 증거

현재 `output/`은 Git에서 제외되어 있어 GitHub에 README만 올리면 실행 이미지나 영상은 보이지 않습니다. **제출 전에는 공개 가능한 실행 화면을 `docs/` 등에 추가하거나 시연 영상 링크를 넣어야 합니다.** 원본 영상·캡처의 공개 범위는 출처의 이용 조건과 허락 범위를 확인합니다.

## 9. 향후 구현 계획

1. AI 모델을 연결해 설명란·자막·프레임에서 레시피 JSON을 생성합니다.
2. 불명확한 구간을 추가 확인하는 제한된 Agent 반복을 구현합니다.
3. 링크 입력부터 결과 생성까지 하나의 실행 흐름으로 연결합니다.
4. 자막 없는 영상의 처리 방식을 추가합니다.
5. 새 영상으로 요리 누락·재료 오류·사진과 설명의 일치 여부를 검증합니다.

같은 영상을 반복 입력했을 때 결과가 얼마나 달라지는지, 원문에 없는 분량이나 시간이 추가되는지, Agent가 재확인 횟수 안에 종료하는지도 확인할 계획입니다.

## 10. 제한 사항

- 외부 서비스의 접근 제한이나 자막 부재로 자료 수집이 실패할 수 있습니다.
- 자동 자막과 이미지 해석에는 오류가 있어 근거 시점 확인이 필요합니다.
- 크기가 다른 ‘한 팩·한 숟갈’은 정확한 중량을 보장하지 않습니다.
- 사진만으로 음식의 안전한 익힘 상태를 판정하지 않습니다.
- 현재 결과는 Codex의 자료 검토를 거쳤으며 독립 실행 Agent의 성능으로 주장하지 않습니다.

## 11. 활용 도구와 출처

### 오픈소스 및 AI 활용

- [yt-dlp](https://github.com/yt-dlp/yt-dlp): 영상·메타데이터·자막 확보
- [FFmpeg](https://ffmpeg.org/): 영상·음성 처리
- [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg): Python에서 FFmpeg 실행 파일 사용
- [Pillow](https://python-pillow.github.io/): 이미지 합성
- OpenAI Codex: 기획 보조, 코드 작성, 설명란·자막·프레임 분석, 예제 구간과 카드 작성에 활용
- 사용자: 서비스 방향 설정, 결과 검토, 생활 단위 분량 표현 등 요구사항 수정

### 예제 영상

- [떡볶이 소스로 만드는 찜닭](https://www.youtube.com/watch?v=u6-IU0VtS4Q)
- [닭볶음탕 레시피](https://www.youtube.com/watch?v=pNtwZuhYQeg)
- [집에서 만드는 순두부찌개](https://www.youtube.com/watch?v=7fOQowKG-4k)
- [여러 가지 원팬 집밥 요리](https://www.youtube.com/watch?v=QgVW-Wptr8g)

영상과 레시피의 원출처는 각 게시자에게 있습니다. 다운로드한 원본과 생성 미디어는 `.gitignore`로 제외합니다. 향후 AI API를 연결할 때는 키를 환경 변수로 관리하고 저장소에 업로드하지 않습니다.
