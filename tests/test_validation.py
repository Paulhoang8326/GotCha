import unittest

from pydantic import ValidationError

from ai.schemas import Conversation, Message, RawAnalysis
from ai.validation import validate_analysis


class ConversationTests(unittest.TestCase):
    def test_rejects_empty_conversations_and_duplicate_ids(self):
        message = Message(id="m1", text="Chào bạn")
        for messages in ([], [message, message]):
            with self.subTest(messages=messages), self.assertRaises(ValidationError):
                Conversation(messages=messages)

    def test_rejects_blank_or_overlong_messages(self):
        for message in (
            {"id": " ", "text": "Chào bạn"},
            {"id": "m1", "text": "\n\t "},
            {"id": "m1", "text": "x" * 6_001},
        ):
            with self.subTest(message_id=message["id"]), self.assertRaises(ValidationError):
                Message(**message)

    def test_caps_conversation_message_count_and_total_text(self):
        oversized_conversations = (
            [Message(id=f"m{i}", text="x") for i in range(101)],
            [Message(id=f"m{i}", text="x" * 6_000) for i in range(6)],
        )
        for messages in oversized_conversations:
            with self.subTest(message_count=len(messages)), self.assertRaises(ValidationError):
                Conversation(messages=messages)


class RawAnalysisTests(unittest.TestCase):
    def test_provider_schema_requires_every_field_and_disallows_extra_keys(self):
        schema = RawAnalysis.model_json_schema()
        models = [schema, schema["$defs"]["RawTimelineEvent"], schema["$defs"]["RawSignal"]]
        for model in models:
            with self.subTest(model=model["title"]):
                self.assertFalse(model["additionalProperties"])
                self.assertEqual(set(model["required"]), set(model["properties"]))
                self.assertTrue(all("default" not in field for field in model["properties"].values()))

    def test_rejects_missing_fields_extra_fields_and_non_boolean_context(self):
        for data in (
            {"timeline": [], "signals": []},
            {"timeline": [], "signals": [], "needs_more_context": False, "score": 90},
            {"timeline": [], "signals": [], "needs_more_context": "false"},
            {
                "timeline": [
                    {
                        "phase": "contact",
                        "description": "Chào hỏi",
                        "action_status": "reported",
                        "message_ids": ["m1"],
                        "timestamp": "inferred",
                    }
                ],
                "signals": [],
                "needs_more_context": False,
            },
        ):
            with self.subTest(data=data), self.assertRaises(ValidationError):
                RawAnalysis.model_validate(data)


class EvidenceValidationTests(unittest.TestCase):
    def setUp(self):
        self.messages = [
            Message(id="m1", text="  Chào bạn!\n", timestamp="09:00"),
            Message(id="m2", text="Bạn cần phản hồi sớm.", timestamp="08:58"),
            Message(id="m3", text="Mình chưa thực hiện.", timestamp=None),
        ]

    def test_builds_verbatim_evidence_and_uses_conversation_order(self):
        raw = RawAnalysis.model_validate(
            {
                "timeline": [
                    {
                        "phase": "pressure",
                        "description": "Người gửi giục phản hồi",
                        "action_status": "requested",
                        "message_ids": ["m3", "m2", "m3"],
                    },
                    {
                        "phase": "contact",
                        "description": "Người gửi mở đầu",
                        "action_status": "reported",
                        "message_ids": ["m1"],
                    },
                ],
                "signals": [
                    {"kind": "urgency", "explanation": "Giục phản hồi", "message_ids": ["m2", "m2"]}
                ],
                "needs_more_context": False,
            }
        )

        result = validate_analysis(raw, self.messages)

        self.assertEqual(result.status, "analyzed")
        self.assertEqual([event.phase for event in result.timeline], ["contact", "pressure"])
        self.assertEqual(result.timeline[0].evidence[0].quote, "  Chào bạn!\n")
        self.assertEqual([item.message_id for item in result.timeline[1].evidence], ["m2", "m3"])
        self.assertEqual([item.message_id for item in result.signals[0].evidence], ["m2"])
        self.assertNotIn("timestamp", result.timeline[0].model_dump())

    def test_rejects_whole_findings_with_any_missing_id_or_no_evidence(self):
        raw = RawAnalysis.model_validate(
            {
                "timeline": [
                    {
                        "phase": "contact",
                        "description": "Sự kiện không có bằng chứng",
                        "action_status": "unclear",
                        "message_ids": [],
                    },
                    {
                        "phase": "contact",
                        "description": "Người gửi mở đầu",
                        "action_status": "reported",
                        "message_ids": ["m1"],
                    },
                ],
                "signals": [
                    {"kind": "secrecy", "explanation": "Chưa có bằng chứng", "message_ids": ["m1", "missing"]},
                    {"kind": "urgency", "explanation": "Giục phản hồi", "message_ids": ["m2"]},
                ],
                "needs_more_context": False,
            }
        )

        result = validate_analysis(raw, self.messages)

        self.assertEqual(result.status, "insufficient_context")
        self.assertEqual([event.description for event in result.timeline], ["Người gửi mở đầu"])
        self.assertEqual([signal.kind for signal in result.signals], ["urgency"])

    def test_preserves_valid_signals_when_model_requests_more_context(self):
        raw = RawAnalysis.model_validate(
            {
                "timeline": [],
                "signals": [{"kind": "urgency", "explanation": "Giục phản hồi", "message_ids": ["m2"]}],
                "needs_more_context": True,
            }
        )

        result = validate_analysis(raw, self.messages)

        self.assertEqual(result.status, "insufficient_context")
        self.assertEqual(result.signals[0].evidence[0].quote, self.messages[1].text)


if __name__ == "__main__":
    unittest.main()
