"""Curated lexical retrieval; sources are trusted catalog entries, never model output."""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel

from .schemas import Message


class SimilarPattern(BaseModel):
    pattern_id: str
    title: str
    summary: str
    source_url: str


def normalize(text):
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


@lru_cache(maxsize=1)
def catalog():
    return json.loads(Path(__file__).with_name("scam_patterns.json").read_text(encoding="utf-8"))


def retrieve_patterns(messages, limit=3):
    text = normalize(" ".join(message.text for message in messages))
    ranked = []
    for row in catalog():
        hits = sum(bool(re.search(r"(?<!\w)" + re.escape(normalize(term)) + r"(?!\w)", text)) for term in row["keywords"])
        if hits:
            ranked.append((hits, row))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["pattern_id"]))
    return [SimilarPattern.model_validate(row) for _, row in ranked[:limit]]


def redact(text):
    # Best-effort masking; users must still anonymize names and other identifiers.
    text = re.sub(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", "[EMAIL]", text)
    text = re.sub(r"(?i)(\b(?:otp|pin|mã xác thực|mật khẩu|password)\s*[:=]\s*)[^\s,;]+", r"\1[ĐÃ CHE]", text)
    text = re.sub(r"(?i)((?:số tài khoản|stk|tài khoản|sđt|số điện thoại)\s*[:=]?\s*)[+\d][\d .-]{7,20}\d", r"\1[ĐÃ CHE]", text)
    text = re.sub(r"(?<!\d)(?:\+84|0)(?:[ .-]?\d){9}(?!\d)", "[SĐT]", text)
    return text


def minimize_messages(messages):
    return [message.model_copy(update={"text": redact(message.text), "speaker": None, "timestamp": None}) for message in messages]


def context_prompt(patterns):
    if not patterns:
        return ""
    rows = [{"title": p.title, "summary": p.summary} for p in patterns]
    return "\n\nTham khảo các mẫu rủi ro tổng quát sau, không phải bằng chứng và không được dùng để gán dấu hiệu nếu hội thoại không hỗ trợ: " + json.dumps(rows, ensure_ascii=False)
