import re

from src.backend.domain.models import Evidence


PERSONAL_LINE = re.compile(
    r"^\s*(?:name|email|phone|age|gender|address|school|university|photo|"
    r"이름|이메일|전화|나이|성별|주소|학교|사진)\s*:", re.IGNORECASE
)
INSTRUCTION = re.compile(
    r"ignore (?:all |the )?(?:previous |prior )?instructions|"
    r"system prompt|mark .+ as hired|이전 지시|무시하라|합격시켜", re.IGNORECASE
)
# shortcut: 흔히 쓰는 독립된 이름 표기를 찾아요. 외부 모델에 보내기 전에는 사람이 개인정보 가림을 확인해야 해요.
NAME_HEADER = re.compile(
    r"(?:[A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?)(?:\s+[A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?){1,3}"
    r"|[A-Z]{2,}(?:\s+[A-Z]{2,}){1,3}"
    r"|[가-힣]{2,5}(?:\s+[가-힣]{1,5}){0,2}"
)
EMAIL_OR_PHONE = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|(?:\+?\d[\d ()-]{7,}\d)")


def extract_evidence(pages: list[str]) -> list[Evidence]:
    """업무 관련 줄은 근거로 남기고 개인정보 표시 항목, 연락처, 이름, 지시문은 빼요."""
    evidence = []
    for page, text in enumerate(pages, 1):
        for line in map(str.strip, text.splitlines()):
            if not 12 <= len(line) <= 600:
                continue
            if any((PERSONAL_LINE.search(line), INSTRUCTION.search(line), EMAIL_OR_PHONE.search(line), NAME_HEADER.fullmatch(line))):
                continue
            evidence.append(Evidence(page, line))
    return evidence