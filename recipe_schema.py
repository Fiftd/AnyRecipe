"""AI가 반드시 지켜야 하는 '레시피 출력 형식'.

Gemini에게 이 형식(스키마)을 함께 보내면, AI는 자유로운 글이 아니라
이 구조에 딱 맞는 JSON으로만 답합니다. (구조화 출력, Structured Output)
"""
from typing import Literal
from pydantic import BaseModel, Field


class Ingredient(BaseModel):
    name: str = Field(description="재료 이름. 예: 순두부")
    amount: str = Field(description="분량. 예: 300g, 2T, 1t, 국자 1개, 소주잔 1잔, 1/2컵, 청경채 2포기, 한 꼬집")
    basis: Literal["explicit", "visual_estimate", "unknown"] = Field(
        description="explicit=말·자막·설명란에 정확히 나옴, visual_estimate=화면을 보고 추정, unknown=확인 불가")


class Step(BaseModel):
    title: str = Field(description="짧은 단계 제목. 예: 양념장 만들기")
    description: str = Field(description="따라 할 수 있는 조리 설명 1~3문장")
    start: str = Field(description="이 단계가 시작되는 영상 시점, MM:SS 형식")
    end: str = Field(description="이 단계가 끝나는 영상 시점, MM:SS 형식")
    photo_time: str = Field(description="이 단계를 가장 잘 보여주는 한 장면의 시점, MM:SS 형식")


class Recipe(BaseModel):
    title: str = Field(description="요리 이름")
    servings: str = Field(description="몇 인분인지. 모르면 '미확인'")
    ingredients: list[Ingredient]
    prep: list[str] = Field(description="0단계 재료 손질. 불 쓰기 전 미리 하는 썰기·다지기·양념장 만들기 등. 한 줄에 하나씩")
    steps: list[Step] = Field(description="불을 쓰는 실제 조리 단계. 한 단계는 한 가지 동작, 보통 1분 안팎")
    tips: str = Field(description="주의점이나 팁. 없으면 빈 문자열")


class RecipeBook(BaseModel):
    """영상 하나에 요리가 여러 개일 수 있으므로 목록으로 받습니다."""
    recipes: list[Recipe]
    warnings: list[str] = Field(description="확실하지 않은 내용이나 요리 영상이 아닌 경우의 이유")


def to_seconds(mmss: str) -> int:
    """'01:15' 또는 '1:02:03' 같은 문자열을 초 단위 숫자로 바꿉니다."""
    parts = [int(p) for p in mmss.strip().split(":")]
    seconds = 0
    for p in parts:
        seconds = seconds * 60 + p
    return seconds
