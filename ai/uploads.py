"""Validate uploaded conversation files and prepare text for user review."""

import base64
import csv
import io
import json
import re
from collections.abc import Callable, Sequence
from pathlib import PurePath
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .gemini import MediaPart
from .schemas import MAX_CONVERSATION_CHARS, Conversation


MAX_UPLOAD_FILE_BYTES = 4 * 1024 * 1024
MAX_UPLOAD_TOTAL_BYTES = 10 * 1024 * 1024
MAX_UPLOAD_FILES = 4
_MAX_BASE64_FILE_CHARS = ((MAX_UPLOAD_FILE_BYTES + 2) // 3) * 4
_MEDIA_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}
_TEXT_EXTENSIONS = {".txt", ".csv", ".json"}
_TEXT_COLUMNS = ("text", "content", "message")
_SPEAKER_COLUMNS = ("speaker", "sender", "author", "role")
_NON_TEXT_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]")


class UploadedFile(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    name: str = Field(min_length=1, max_length=255, repr=False)
    data: str = Field(min_length=1, max_length=_MAX_BASE64_FILE_CHARS, repr=False)


class UploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    files: list[UploadedFile] = Field(min_length=1, max_length=MAX_UPLOAD_FILES)


class UploadInputError(ValueError):
    """An invalid upload that can be described to the user without file data."""


class TranscriptionProvider(Protocol):
    def transcribe(self, parts: Sequence[MediaPart]) -> str: ...


def transcribe_upload(upload: UploadRequest, provider_factory: Callable[[], TranscriptionProvider]) -> str:
    extensions = [_extension(file.name) for file in upload.files]
    if len(extensions) > 1 and any(not _MEDIA_TYPES.get(extension, "").startswith("image/") for extension in extensions):
        raise UploadInputError("Chọn tối đa bốn ảnh hoặc một tệp PDF, TXT, CSV hay JSON.")

    parts = []
    total_bytes = 0
    for file, extension in zip(upload.files, extensions, strict=True):
        decoded = _decode(file.data)
        total_bytes += len(decoded)
        if total_bytes > MAX_UPLOAD_TOTAL_BYTES:
            raise UploadInputError("Tổng dung lượng các tệp vượt quá 10 MiB.")
        if extension in _TEXT_EXTENSIONS:
            return _validate_transcript(_read_text(decoded, extension))

        if not _matches_signature(decoded, extension):
            raise UploadInputError("Nội dung tệp không khớp định dạng đã chọn.")
        parts.append(MediaPart(mime_type=_MEDIA_TYPES[extension], data=file.data))

    return _validate_transcript(provider_factory().transcribe(parts))


def _extension(name: str) -> str:
    extension = PurePath(name).suffix.lower()
    if "/" in name or "\\" in name or (extension not in _MEDIA_TYPES and extension not in _TEXT_EXTENSIONS):
        raise UploadInputError("Định dạng tệp chưa được hỗ trợ. Chọn PNG, JPG, JPEG, WebP, PDF, TXT, CSV hoặc JSON.")
    return extension


def _decode(data: str) -> bytes:
    try:
        decoded = base64.b64decode(data, validate=True)
    except ValueError:
        raise UploadInputError("Dữ liệu tệp không hợp lệ. Vui lòng chọn lại tệp.") from None
    if not decoded:
        raise UploadInputError("Tệp đang trống.")
    if len(decoded) > MAX_UPLOAD_FILE_BYTES:
        raise UploadInputError("Mỗi tệp chỉ được tối đa 4 MiB.")
    return decoded


def _matches_signature(data: bytes, extension: str) -> bool:
    match extension:
        case ".png":
            return data.startswith(b"\x89PNG\r\n\x1a\n") and data[12:16] == b"IHDR"
        case ".jpg" | ".jpeg":
            return data.startswith(b"\xff\xd8\xff")
        case ".webp":
            return data.startswith(b"RIFF") and data[8:16] in {b"WEBPVP8 ", b"WEBPVP8L", b"WEBPVP8X"}
        case ".pdf":
            return re.match(rb"%PDF-[0-9]\.[0-9]", data) is not None
    return False


def _read_text(data: bytes, extension: str) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError:
        raise UploadInputError("Tệp văn bản phải được lưu ở định dạng UTF-8.") from None
    if _NON_TEXT_CHARS.search(text) or text.startswith("%PDF-"):
        raise UploadInputError("Nội dung tệp không phải văn bản UTF-8 hợp lệ.")
    if extension == ".json":
        return _parse_json(text)
    if extension == ".csv":
        return _parse_csv(text)
    return text


def _message_line(text: str, speaker: str | None) -> str:
    return f"{speaker}: {text}" if speaker and speaker.strip() else text


def _parse_json(text: str) -> str:
    try:
        rows = json.loads(text)
    except (ValueError, RecursionError):
        raise UploadInputError("Tệp JSON phải chứa danh sách tin nhắn hợp lệ.") from None
    if isinstance(rows, dict):
        rows = rows.get("messages")
    if not isinstance(rows, list):
        raise UploadInputError("Tệp JSON phải chứa danh sách tin nhắn.")

    lines = []
    for row in rows:
        if isinstance(row, str):
            lines.append(row)
            continue
        if not isinstance(row, dict):
            raise UploadInputError("Mỗi tin nhắn JSON phải có văn bản trong trường text hoặc content.")
        content = next((row[key] for key in _TEXT_COLUMNS if isinstance(row.get(key), str) and row[key].strip()), None)
        if content is None:
            raise UploadInputError("Mỗi tin nhắn JSON phải có văn bản trong trường text hoặc content.")
        speaker = next((row[key] for key in _SPEAKER_COLUMNS if isinstance(row.get(key), str) and row[key].strip()), None)
        lines.append(_message_line(content, speaker))
    return "\n".join(lines)


def _parse_csv(text: str) -> str:
    try:
        rows = csv.reader(io.StringIO(text, newline=""), strict=True)
        header = [value.strip().lower() for value in next(rows, [])]
        text_col = next((header.index(key) for key in _TEXT_COLUMNS if key in header), None)
        if text_col is None:
            for _ in rows:
                pass
            return text
        speaker_col = next((header.index(key) for key in _SPEAKER_COLUMNS if key in header), None)
        lines = []
        for row in rows:
            if not any(value.strip() for value in row):
                continue
            if len(row) != len(header):
                raise UploadInputError("Bảng CSV có dòng không khớp với tiêu đề cột.")
            if row[text_col].strip():
                lines.append(_message_line(row[text_col], row[speaker_col] if speaker_col is not None else None))
        return "\n".join(lines)
    except csv.Error:
        raise UploadInputError("Tệp CSV chưa đúng định dạng.") from None


def _validate_transcript(transcript: str) -> str:
    if len(transcript) > MAX_CONVERSATION_CHARS:
        raise UploadInputError("Văn bản vượt quá 30.000 ký tự. Hãy chọn phần hội thoại cần phân tích.")
    if _NON_TEXT_CHARS.search(transcript):
        raise UploadInputError("Văn bản chứa ký tự không hợp lệ.")
    lines = [line for line in transcript.splitlines() if line.strip()]
    if not lines or all(line.strip().casefold() == "[không đọc được]" for line in lines):
        raise UploadInputError("Chưa đọc được hội thoại. Hãy chọn ảnh rõ hơn hoặc dán nội dung trực tiếp.")
    try:
        Conversation.model_validate({"messages": [
            {"id": f"m{index}", "text": line} for index, line in enumerate(lines, start=1)
        ]})
    except ValidationError:
        raise UploadInputError("Hội thoại chỉ hỗ trợ tối đa 100 dòng và 6.000 ký tự mỗi dòng.") from None
    return transcript
