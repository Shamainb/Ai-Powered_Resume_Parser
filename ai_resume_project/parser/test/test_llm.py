"""Tests for the LLM step. Bedrock is always mocked, so no AWS credentials are needed."""
import json
from unittest.mock import MagicMock

import pytest
from django.core.exceptions import ValidationError

from parser.utils import extract_resume_info, parse_llm_output

VALID_OUTPUT = {
    "applicant_name": "Jane Doe",
    "highest_level_of_education": "BSc",
    "area_of_study": "Computer Science",
    "institution": "University of Cape Town",
    "introduction": "Backend engineer.",
    "skills": ["Python", "Django"],
    "english_proficiency_level": "Fluent",
    "experiences": [{"employer_name": "Acme", "role": "Developer", "duration": "2 years"}],
}


def fake_bedrock(reply_text: str) -> MagicMock:
    client = MagicMock()
    client.converse.return_value = {
        "output": {"message": {"role": "assistant", "content": [{"text": reply_text}]}}
    }
    return client


def test_parse_plain_json():
    assert parse_llm_output(json.dumps(VALID_OUTPUT)) == VALID_OUTPUT


def test_parse_json_wrapped_in_prose_and_fences():
    raw = "Sure! Here is the data:\n```json\n" + json.dumps(VALID_OUTPUT) + "\n```"
    assert parse_llm_output(raw)["applicant_name"] == "Jane Doe"


def test_missing_fields_are_filled_with_defaults():
    result = parse_llm_output('{"applicant_name": "Jane"}')
    assert result["skills"] == []
    assert result["experiences"] == []
    assert result["institution"] == ""


def test_skills_as_comma_string_are_normalised():
    result = parse_llm_output('{"skills": "Python, SQL , AWS"}')
    assert result["skills"] == ["Python", "SQL", "AWS"]


@pytest.mark.parametrize("raw, message", [
    ("I could not find a resume.", "did not return any JSON"),
    ('{"applicant_name": "Jane",}', "malformed JSON"),
    ('{"experiences": "lots"}', "did not match the expected schema"),
])
def test_bad_model_output_is_rejected(raw, message):
    with pytest.raises(ValidationError, match=message):
        parse_llm_output(raw)


def test_extract_resume_info_calls_bedrock_and_validates(settings):
    settings.BEDROCK_MODEL_ID = "test-model"
    client = fake_bedrock(json.dumps(VALID_OUTPUT))

    result = extract_resume_info("Jane Doe, Python developer", client=client)

    assert result == VALID_OUTPUT
    kwargs = client.converse.call_args.kwargs
    assert kwargs["modelId"] == "test-model"
    assert kwargs["messages"][0]["content"][0]["text"] == "Jane Doe, Python developer"
    assert kwargs["inferenceConfig"]["temperature"] == 0.0


def test_extract_resume_info_rejects_empty_text():
    client = fake_bedrock("{}")
    with pytest.raises(ValidationError, match="No text could be extracted"):
        extract_resume_info("   ", client=client)
    client.converse.assert_not_called()


def test_bedrock_errors_become_validation_errors():
    client = MagicMock()
    client.converse.side_effect = RuntimeError("boom")
    with pytest.raises(ValidationError, match="could not be reached"):
        extract_resume_info("some resume text", client=client)
