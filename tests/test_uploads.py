import base64
import json
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from ai import uploads
from ai.gemini import MediaPart
from ai.provider import ProviderError
from ai.uploads import UploadInputError, UploadRequest, transcribe_upload


PNG = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDRsample"
JPEG = b"\xff\xd8\xff\xe0sample"
WEBP = b"RIFF\x20\0\0\0WEBPVP8 sample"
PDF = b"%PDF-1.7\nsynthetic example"


def encode(data):
    return base64.b64encode(data).decode("ascii")


def request(*entries):
    return UploadRequest(files=[{"name": name, "data": encode(data)} for name, data in entries])


@pytest.mark.parametrize(("name", "raw", "expected"), [
    ("chat.TXT", "\ufeffBạn: Để mình xem.\r\nMình: Ừ nhé.\r\n".encode(), "Bạn: Để mình xem.\r\nMình: Ừ nhé.\r\n"),
    ("chat.csv", 'sender,content,extra\r\nBạn,"Chào, mình tới.",meta\r\nMình,Ừ nhé.,meta\r\n'.encode(),
     "Bạn: Chào, mình tới.\nMình: Ừ nhé."),
    ("chat.csv", "Dòng mẫu, để mình xem\nDòng khác, mình đồng ý".encode(), "Dòng mẫu, để mình xem\nDòng khác, mình đồng ý"),
    ("chat.json", json.dumps([{"speaker": "Bạn", "text": "Mình tới rồi."}, {"content": "Ừ nhé."}, "Đợi mình."]).encode(),
     "Bạn: Mình tới rồi.\nỪ nhé.\nĐợi mình."),
    ("chat.json", json.dumps({"messages": [{"role": "Bạn", "content": "Mình kiểm tra rồi."}]}).encode(),
     "Bạn: Mình kiểm tra rồi."),
])
def test_local_text_is_parsed_without_initializing_model(name, raw, expected):
    factory = Mock(side_effect=AssertionError("Local text must not reach Gemini"))

    assert transcribe_upload(request((name, raw)), factory) == expected
    factory.assert_not_called()


def test_all_supported_image_formats_keep_client_order_and_omit_names():
    transcript = "Mình: Để mình xác nhận.\nBạn: Được rồi.\n"
    provider = Mock()
    provider.transcribe.return_value = transcript
    factory = Mock(return_value=provider)
    upload = request(("first.webp", WEBP), ("second.JPG", JPEG), ("third.png", PNG), ("fourth.jpeg", JPEG))

    assert transcribe_upload(upload, factory) == transcript
    factory.assert_called_once_with()
    provider.transcribe.assert_called_once_with([
        MediaPart("image/webp", encode(WEBP)), MediaPart("image/jpeg", encode(JPEG)),
        MediaPart("image/png", encode(PNG)), MediaPart("image/jpeg", encode(JPEG)),
    ])


def test_pdf_is_sent_as_a_single_part():
    provider = Mock()
    provider.transcribe.return_value = "Bạn: Mình đã xem.\n[không đọc được]"

    assert transcribe_upload(request(("history.pdf", PDF)), lambda: provider) == provider.transcribe.return_value
    provider.transcribe.assert_called_once_with([MediaPart("application/pdf", encode(PDF))])


@pytest.mark.parametrize("entries", [
    [("fake.jpg", PNG)],
    [("fake.png", b"\x89PNG\r\n\x1a\nwrong")],
    [("fake.webp", b"RIFF\x20\0\0\0WAVEVP8 sample")],
    [("fake.pdf", JPEG)],
    [("fake.txt", PDF)],
    [("nested/file.txt", b"text")],
    [("nested\\file.txt", b"text")],
    [("raw.bin", b"text")],
    [("one.pdf", PDF), ("two.png", PNG)],
    [("one.txt", b"text"), ("two.txt", b"text")],
    [("chat.txt", b"\xff\xfebad")],
    [("chat.txt", b"abc\0binary")],
    [("chat.json", b'[{"wrong": "field"}]')],
    [("chat.json", b'[{"text": "\\ud800"}]')],
    [("chat.csv", b'text,extra\n"broken quote')],
    [("chat.csv", b"text,extra\nrow missing a column")],
])
def test_invalid_data_is_rejected_before_model_use(entries):
    factory = Mock()

    with pytest.raises(UploadInputError) as caught:
        transcribe_upload(request(*entries), factory)

    factory.assert_not_called()
    assert entries[0][0] not in str(caught.value)


@pytest.mark.parametrize("bad_data", ["ñññ", "???", "data:image/png;base64,AAA="])
def test_invalid_base64_is_rejected(bad_data):
    upload = UploadRequest(files=[{"name": "chat.png", "data": bad_data}])

    with pytest.raises(UploadInputError, match="Dữ liệu tệp không hợp lệ"):
        transcribe_upload(upload, Mock())


def test_request_rejects_more_than_four_files_and_unknown_fields():
    with pytest.raises(ValidationError):
        request(*[("chat.png", PNG)] * 5)
    with pytest.raises(ValidationError) as caught:
        UploadRequest(files=[{"name": "chat.png", "data": encode(PNG), "extra": "private input"}])
    assert "private input" not in str(caught.value)


def test_decoded_size_limits_are_checked_before_provider(monkeypatch):
    factory = Mock()
    monkeypatch.setattr(uploads, "MAX_UPLOAD_FILE_BYTES", len(PNG) - 1)
    with pytest.raises(UploadInputError, match="Mỗi tệp"):
        transcribe_upload(request(("chat.png", PNG)), factory)
    monkeypatch.setattr(uploads, "MAX_UPLOAD_FILE_BYTES", len(PNG))
    monkeypatch.setattr(uploads, "MAX_UPLOAD_TOTAL_BYTES", 2 * len(PNG) - 1)
    with pytest.raises(UploadInputError, match="Tổng dung lượng"):
        transcribe_upload(request(("one.png", PNG), ("two.png", PNG)), factory)
    factory.assert_not_called()


@pytest.mark.parametrize("transcript", [
    "", "  \n", "[không đọc được]\n[KHÔNG ĐỌC ĐƯỢC]", "a" * 6001, "a\n" * 101, ("a" * 6000 + "\n") * 5,
])
def test_empty_or_oversized_transcription_returns_an_input_error(transcript):
    provider = Mock()
    provider.transcribe.return_value = transcript

    with pytest.raises(UploadInputError):
        transcribe_upload(request(("chat.png", PNG)), lambda: provider)


def test_provider_error_remains_distinct_from_upload_input_error():
    provider = Mock()
    provider.transcribe.side_effect = ProviderError("Gemini unavailable")

    with pytest.raises(ProviderError):
        transcribe_upload(request(("chat.png", PNG)), lambda: provider)
