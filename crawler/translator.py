import os
import anthropic
from deep_translator import GoogleTranslator


def translate_to_korean(text):
    """중국어 텍스트를 한국어로 번역 (Google Translate)"""
    if not text:
        return ""
    try:
        return GoogleTranslator(source="zh-CN", target="ko").translate(text)
    except Exception:
        return text


def generate_seo_title(chinese_title):
    """Claude API로 SEO 최적화 상품명 생성"""
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key or api_key == "여기에_API_키_입력":
        return ""

    client = anthropic.Anthropic(api_key=api_key)

    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=100,
        messages=[
            {
                "role": "user",
                "content": (
                    "당신은 한국 스마트스토어 상품명 전문가입니다.\n"
                    "중국어 상품명을 보고 이 상품이 무엇인지 파악한 후,\n"
                    "한국 소비자가 네이버쇼핑에서 실제로 검색하는 키워드로\n"
                    "자연스러운 상품명을 만드세요.\n\n"
                    "규칙:\n"
                    "- 직역 금지, 의역으로 자연스럽게\n"
                    "- 가장 많이 검색되는 핵심 키워드를 앞에 배치\n"
                    "- 30자 이내\n"
                    "- 조사/접속사 포함해서 읽기 자연스럽게\n\n"
                    "중국어: 八爪鱼手机支架自拍多功能神器手机直播拍照支架迷你智能三脚架\n"
                    "좋은 예시: 문어발 스마트폰 삼각대 셀카 라이브방송 거치대\n"
                    "나쁜 예시: 문어 휴대 전화 홀더 셀카 다기능\n\n"
                    f"중국어 상품명: {chinese_title}\n"
                    "상품명만 출력"
                ),
            }
        ],
    )

    return message.content[0].text.strip()


def process_title(chinese_title):
    """중국어 상품명 → 한국어 번역 + Claude SEO 최적화 상품명 반환"""
    translated = translate_to_korean(chinese_title)

    try:
        seo_title = generate_seo_title(chinese_title)
    except Exception:
        seo_title = ""

    # Claude API 실패 시 번역 결과를 30자로 자르기
    if not seo_title:
        seo_title = translated[:30] if translated else ""

    return {
        "original": chinese_title,
        "translated": translated,
        "seo_title": seo_title,
    }
