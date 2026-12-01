"""분량 단위 통일 — 영상 속 조리도구로 추정한 양을 정해진 단위와 mL로 표기합니다.

요리 영상에서는 계량스푼, 밥숟가락, 국자, 소주잔, 양념종지처럼 손에 잡히는 도구로 양을 잽니다.
도구마다 '1번 = 몇 mL'를 한 곳(UNITS)에 정해 두고, AI가 '한 숟갈', '두 스푼', '1/2컵'처럼
제각각 쓴 분량을 코드가 같은 형식으로 바꿉니다.  예)  고추장 2T (30ml),  소금 5t (25ml)

값을 바꾸고 싶으면 아래 UNITS 표만 고치면 됩니다. (AI 지시문과 변환에 함께 쓰임)
"""
import re
from fractions import Fraction

# (표기, 1번의 mL, 이렇게 써도 같은 단위로 인식)
UNITS = [
    ("t",      5,   ["t", "ts", "tsp", "티스푼", "작은술", "찻숟가락", "찻숟갈"]),
    ("T",      15,  ["T", "Tbsp", "tbsp", "큰술", "테이블스푼", "밥숟가락", "밥숟갈", "숟가락", "숟갈", "스푼", "수저"]),
    ("컵",     200, ["계량컵", "컵"]),
    ("종이컵", 180, ["종이컵"]),
    ("소주잔", 50,  ["소주잔"]),
    ("양념종지", 30, ["양념종지", "종지"]),
    ("국자",   100, ["중식국자", "중식 국자", "국자"]),
]
PINCH = "꼬집"   # 한 꼬집은 mL로 바꾸지 않고 그대로 둠

KOREAN_NUM = {"한": 1, "하나": 1, "두": 2, "둘": 2, "세": 3, "셋": 3, "네": 4, "넷": 4, "다섯": 5,
              "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10, "반": 0.5}

# AI 지시문에 넣는 설명 (표에서 자동으로 만듦)
GUIDE = (
    "분량 표기 규칙:\n"
    "- 양념·액체·가루는 '약간', '조금', '적당량'으로 쓰지 말고, 화면에 보이는 도구와 넣은 횟수로 추정해 쓴다.\n"
    "  계량스푼·밥숟가락·국자·소주잔·양념종지·계량컵 같은 도구를 단서로 쓴다. 숫자 + 단위로 쓴다. 예: 2T, 1t, 1/2컵, 국자 1개\n"
    "- 단위: " + ", ".join(f"{u} = {ml}ml" for u, ml, _ in UNITS) + " (밥숟가락·스푼은 T로 본다)\n"
    "- 손가락으로 집은 아주 적은 양만 '한 꼬집'으로 쓴다. 도구도 손도 보이지 않을 때만 '약간'을 쓴다.\n"
    "- 채소·고기는 개수, 포기, 줌, 덩이, g 처럼 셀 수 있는 단위로 쓴다. 예: 청경채 2포기, 무 1/4개\n"
    "- 영상에서 g, ml 등 정확한 양을 말하거나 보여 주면 그 값을 그대로 쓴다 (basis=explicit). 도구로 추정한 양은 basis=visual_estimate."
)

_ALIASES = sorted(((a, u, ml) for u, ml, names in UNITS for a in names), key=lambda x: -len(x[0]))
_NUM = r"(\d+(?:\.\d+)?(?:\s*/\s*\d+)?(?:\s*과\s*\d+\s*/\s*\d+)?)"


def _number(text: str) -> float | None:
    """'2', '1.5', '1/2', '1과 1/2', '두', '반' 같은 글자를 숫자로."""
    text = text.strip()
    m = re.fullmatch(r"(\d+)\s*과\s*(\d+)\s*/\s*(\d+)", text)
    if m:
        return int(m[1]) + int(m[2]) / int(m[3])
    m = re.fullmatch(r"(\d+)\s*/\s*(\d+)", text)
    if m:
        return int(m[1]) / int(m[2])
    try:
        return float(text)
    except ValueError:
        return KOREAN_NUM.get(text)


def _fmt(n: float) -> str:
    if abs(n - round(n)) < 1e-9:
        return str(int(round(n)))
    f = Fraction(n).limit_denominator(4)
    if abs(float(f) - n) < 1e-6 and f.numerator < f.denominator:
        return f"{f.numerator}/{f.denominator}"
    return f"{n:g}"


def _display(unit: str, n: float) -> str:
    if unit in ("t", "T", "컵"):
        return f"{_fmt(n)}{unit}"
    counter = {"종이컵": "컵", "소주잔": "잔"}.get(unit, "개")
    return f"{unit} {_fmt(n)}{counter}"


def normalize_amount(amount: str) -> str:
    """분량 글자를 통일된 형식으로. 바꿀 수 없으면 원래 글자를 그대로 돌려줍니다."""
    raw = amount.strip()
    given = re.search(r"\(\s*약?\s*([\d.]+)\s*m[lL]\s*\)", raw)              # 이미 붙어 있던 (OOml)
    core = re.sub(r"\(\s*약?\s*[\d.]+\s*m[lL]\s*\)", "", raw).strip()
    if re.search(r"\d\s*(m[lL]|ML|g|kg|L|리터|cc)\b", core) or PINCH in core:
        return raw                                                          # 정확한 g·ml, 꼬집은 그대로
    for alias, unit, ml in _ALIASES:
        pos = core.find(alias)
        if pos < 0:
            continue
        if alias in ("t", "T", "ts") and not re.search(rf"(\d|반|/|\s){re.escape(alias)}(\b|$|\s)", " " + core):
            continue                                                        # 영어 낱글자는 숫자 뒤에 올 때만 단위
        before, after = core[:pos].strip(), core[pos + len(alias):].strip()
        n = None
        m = re.search(_NUM + r"\s*$", before)
        if m:
            n = _number(m[1])
        else:
            m = re.search(r"(한|하나|두|둘|세|셋|네|넷|다섯|여섯|일곱|여덟|아홉|열|반)\s*$", before)
            if m:
                n = _number(m[1])
        if n is None:                                                       # '국자 1개', '소주잔 2잔' 처럼 뒤에 숫자
            m = re.match(_NUM + r"\s*(개|잔|컵|번|스푼)?", after)
            if m:
                n = _number(m[1])
                after = after[m.end():].strip()
            else:
                m = re.match(r"(한|하나|두|둘|세|셋|네|넷|다섯|반)\s*(개|잔|컵|번)?", after)
                if m:
                    n = _number(m[1])
                    after = after[m.end():].strip()
        if n is None:
            n = 1.0                                                         # '숟가락으로 떠서' → 1번
        if after.startswith("반"):                                          # '한 숟갈 반' = 1.5
            n += 0.5
        approx = "약 " if re.search(r"약|정도|쯤", raw) else ""
        total = n * ml
        if given and abs(float(given[1]) - total) > total * 0.05:
            return raw                                                      # 영상에 나온 실제 mL이 다르면 그 값을 존중
        ml_txt = str(int(round(total))) if abs(total - round(total)) < 0.05 else f"{total:.1f}"
        return f"{approx}{_display(unit, n)} ({ml_txt}ml)"
    return raw


def normalize_book(book):
    """레시피 묶음의 모든 재료 분량을 통일 (같은 객체를 고쳐서 돌려줌)."""
    for r in book.recipes:
        for x in r.ingredients:
            x.amount = normalize_amount(x.amount)
    return book
