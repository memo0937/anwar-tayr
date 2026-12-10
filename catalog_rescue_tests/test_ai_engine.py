import unittest
from unittest.mock import patch, Mock

from catalog_rescue.ai_engine import analyze_records
from catalog_rescue.ai_schemas import prepare_records, validate_result


VALID_RESULT = {
    "summary": "Review completed",
    "needs_human_review": True,
    "issues": [{
        "record_index": 0,
        "field": "product_name",
        "issue": "Inconsistent name",
        "suggested_value": None,
        "confidence": "medium",
        "reason": "Needs review"
    }]
}

API_RESPONSE = {
    "status": "completed",
    "output": [{
        "type": "message",
        "content": [{
            "type": "output_text",
            "text": __import__("json").dumps(VALID_RESULT)
        }]
    }]
}


class AIEngineTests(unittest.TestCase):

    def test_consent_required(self):
        with self.assertRaises(PermissionError):
            analyze_records([{"product_name": "Test"}])

    def test_prices_are_not_forwarded(self):
        result = prepare_records([{
            "product_name": "Phone",
            "price": "999",
            "quantity": "10"
        }])
        self.assertNotIn("price", result[0])
        self.assertNotIn("quantity", result[0])

    def test_invalid_record_rejected(self):
        with self.assertRaises(ValueError):
            prepare_records([{"product_name": 123}])

    def test_valid_result(self):
        self.assertEqual(validate_result(VALID_RESULT, 1), VALID_RESULT)

    def test_invalid_index_rejected(self):
        invalid = {
            "summary": "Test",
            "needs_human_review": True,
            "issues": [{
                "record_index": 5,
                "field": "product_name",
                "issue": "Test",
                "suggested_value": None,
                "confidence": "low",
                "reason": "Test"
            }]
        }
        with self.assertRaises(ValueError):
            validate_result(invalid, 1)

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    @patch("catalog_rescue.ai_engine.httpx.post")
    def test_httpx_request_uses_structured_output(self, mocked_post):
        mocked_response = Mock()
        mocked_response.status_code = 200
        mocked_response.json.return_value = API_RESPONSE
        mocked_post.return_value = mocked_response

        result = analyze_records(
            [{"product_name": "Phone"}],
            consent=True
        )

        self.assertEqual(result, VALID_RESULT)
        args = mocked_post.call_args
        self.assertEqual(args.args[0],
                         "https://api.openai.com/v1/responses")
        self.assertEqual(
            args.kwargs["json"]["text"]["format"]["type"],
            "json_schema"
        )
        self.assertFalse(args.kwargs["json"]["store"])

    @patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"})
    @patch("catalog_rescue.ai_engine.httpx.post")
    def test_http_error_is_reported(self, mocked_post):
        mocked_response = Mock()
        mocked_response.status_code = 401
        mocked_post.return_value = mocked_response

        with self.assertRaisesRegex(RuntimeError, "HTTP 401"):
            analyze_records(
                [{"product_name": "Phone"}],
                consent=True
            )

    @patch.dict("os.environ", {"OPENAI_API_KEY": ""})
    def test_missing_api_key_rejected(self):
        with self.assertRaisesRegex(RuntimeError, "not configured"):
            analyze_records(
                [{"product_name": "Phone"}],
                consent=True
            )


if __name__ == "__main__":
    unittest.main()
