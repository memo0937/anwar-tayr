import json

ALLOWED_FIELDS = {
    "product_name",
    "brand",
    "category",
    "description",
    "unit",
}

def prepare_records(records):
    if not isinstance(records, list) or not 1 <= len(records) <= 50:
        raise ValueError("Expected between 1 and 50 records")

    clean = []

    for record in records:
        if not isinstance(record, dict):
            raise ValueError("Invalid record")

        item = {}
        for key in ALLOWED_FIELDS:
            value = record.get(key)
            if value is not None:
                if not isinstance(value, str) or len(value) > 500:
                    raise ValueError("Invalid field value")
                item[key] = value

        clean.append(item)

    return clean


def validate_result(data, record_count):
    if not isinstance(data, dict):
        raise ValueError("Invalid AI result")

    if not isinstance(data.get("summary"), str):
        raise ValueError("Missing summary")

    if not isinstance(data.get("needs_human_review"), bool):
        raise ValueError("Missing review status")

    issues = data.get("issues")
    if not isinstance(issues, list) or len(issues) > 200:
        raise ValueError("Invalid issues list")

    for issue in issues:
        if not isinstance(issue, dict):
            raise ValueError("Invalid issue")

        index = issue.get("record_index")
        if type(index) is not int or not 0 <= index < record_count:
            raise ValueError("Invalid record index")

        if issue.get("field") not in ALLOWED_FIELDS:
            raise ValueError("Invalid field")

        if issue.get("confidence") not in {"low", "medium", "high"}:
            raise ValueError("Invalid confidence")

        if not isinstance(issue.get("issue"), str):
            raise ValueError("Invalid issue description")

        suggestion = issue.get("suggested_value")
        if suggestion is not None and (
            not isinstance(suggestion, str) or len(suggestion) > 500
        ):
            raise ValueError("Invalid suggestion")

        if not isinstance(issue.get("reason"), str):
            raise ValueError("Invalid reason")

    return data
