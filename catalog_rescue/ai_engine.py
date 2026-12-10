import json
import os

import httpx

from .ai_prompts import SYSTEM_PROMPT
from .ai_schemas import prepare_records, validate_result


API_URL = "https://api.openai.com/v1/responses"

OUTPUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "summary": {"type": "string"},
        "needs_human_review": {"type": "boolean"},
        "issues": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "record_index": {"type": "integer"},
                    "field": {
                        "type": "string",
                        "enum": [
                            "product_name",
                            "brand",
                            "category",
                            "description",
                            "unit"
                        ]
                    },
                    "issue": {"type": "string"},
                    "suggested_value": {
                        "type": ["string", "null"]
                    },
                    "confidence": {
                        "type": "string",
                        "enum": ["low", "medium", "high"]
                    },
                    "reason": {"type": "string"}
                },
                "required": [
                    "record_index",
                    "field",
                    "issue",
                    "suggested_value",
                    "confidence",
                    "reason"
                ]
            }
        }
    },
    "required": ["summary", "needs_human_review", "issues"]
}


def _extract_output_text(payload):
    chunks = []

    for item in payload.get("output", []):
        if not isinstance(item, dict):
            continue

        if item.get("type") != "message":
            continue

        for content in item.get("content", []):
            if (
                isinstance(content, dict)
                and content.get("type") == "output_text"
                and isinstance(content.get("text"), str)
            ):
                chunks.append(content["text"])

    if not chunks:
        raise RuntimeError("API response contains no output text")

    return "".join(chunks)


def analyze_records(records, *, consent=False):
    if consent is not True:
        raise PermissionError("Explicit data-sharing consent required")

    clean = prepare_records(records)

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured")

    model = os.environ.get("OPENAI_MODEL", "gpt-6.2-sol")

    request_data = {
        "model": model,
        "instructions": SYSTEM_PROMPT,
        "input": json.dumps(clean, ensure_ascii=False),
        "max_output_tokens": 1500,
        "store": False,
        "text": {
            "format": {
                "type": "json_schema",
                "name": "catalog_rescue_result",
                "strict": True,
                "schema": OUTPUT_SCHEMA
            }
        }
    }

    try:
        response = httpx.post(
            API_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            json=request_data,
            timeout=httpx.Timeout(30.0, connect=10.0)
        )
    except httpx.TimeoutException as exc:
        raise RuntimeError("OpenAI API request timed out") from exc
    except httpx.HTTPError as exc:
        raise RuntimeError("OpenAI API connection failed") from exc

    if response.status_code < 200 or response.status_code >= 300:
        raise RuntimeError(
            f"OpenAI API returned HTTP {response.status_code}"
        )

    try:
        payload = response.json()
    except (ValueError, TypeError) as exc:
        raise RuntimeError("OpenAI API returned invalid response JSON") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("Invalid OpenAI API response")

    if payload.get("status") == "incomplete":
        raise RuntimeError("OpenAI response was incomplete")

    try:
        output_text = _extract_output_text(payload)
        result = json.loads(output_text)
    except (ValueError, TypeError) as exc:
        raise RuntimeError("AI returned invalid result JSON") from exc

    return validate_result(result, len(clean))
