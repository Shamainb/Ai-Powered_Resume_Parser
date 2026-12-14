import json
import logging
import re

import boto3
import pymupdf
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from pydantic import BaseModel, Field
from pydantic import ValidationError as SchemaError

logger = logging.getLogger(__name__)


def read_uploaded_file(file_object: UploadedFile, file_extension: str) -> str:
    """Extract plain text from an uploaded PDF or DOCX using PyMuPDF."""
    filetype = file_extension.lstrip(".").lower()
    with pymupdf.open(stream=file_object.read(), filetype=filetype) as document:
        text = ""
        for page in document:
            text += page.get_text()
    return text


# ---------------------------------------------------------------------------
# Output schema: the LLM's answer must match this, or it is rejected.
# ---------------------------------------------------------------------------
class Experience(BaseModel):
    employer_name: str = ""
    role: str = ""
    duration: str = ""


class ResumeData(BaseModel):
    applicant_name: str = ""
    highest_level_of_education: str = ""
    area_of_study: str = ""
    institution: str = ""
    introduction: str = ""
    skills: list[str] = Field(default_factory=list)
    english_proficiency_level: str = ""
    experiences: list[Experience] = Field(default_factory=list)


SYSTEM_PROMPT = """You are a professional resume parser. Extract the following fields from the resume the user sends and reply with ONE JSON object and nothing else:

{
  "applicant_name": "",
  "highest_level_of_education": "",
  "area_of_study": "",
  "institution": "",
  "introduction": "",
  "skills": [""],
  "english_proficiency_level": "",
  "experiences": [{"employer_name": "", "role": "", "duration": ""}]
}

Rules:
- Only use information that is present in the resume. Do not invent anything.
- If a field is not present, use an empty string (or an empty list).
- Output valid JSON only: no markdown, no commentary."""

MAX_RESUME_CHARS = 20_000


def get_bedrock_client():
    return boto3.client(
        "bedrock-runtime",
        region_name=settings.GEN_AI_REGION,
        aws_access_key_id=settings.GEN_AI_ACCESS_KEY,
        aws_secret_access_key=settings.GEN_AI_SECRET_KEY,
    )


def parse_llm_output(raw: str) -> dict:
    """Pull the JSON object out of the model's reply and validate it.

    LLMs sometimes wrap JSON in prose or ```json fences, so we take the
    outermost {...} block, json-decode it, then check it against ResumeData.
    Raises ValidationError if the output is not usable.
    """
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise ValidationError("The model did not return any JSON.")
    try:
        payload = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise ValidationError(f"The model returned malformed JSON: {exc.msg}")
    # Be lenient about one common deviation: skills as a comma-separated string.
    if isinstance(payload.get("skills"), str):
        payload["skills"] = [s.strip() for s in payload["skills"].split(",") if s.strip()]
    try:
        return ResumeData.model_validate(payload).model_dump()
    except SchemaError as exc:
        raise ValidationError(f"The model's JSON did not match the expected schema: {exc.error_count()} error(s).")


def extract_resume_info(text: str, client=None) -> dict:
    """Send resume text to a Llama model on Bedrock and return validated data."""
    if not text.strip():
        raise ValidationError("No text could be extracted from this file.")

    client = client or get_bedrock_client()
    try:
        response = client.converse(
            modelId=settings.BEDROCK_MODEL_ID,
            system=[{"text": SYSTEM_PROMPT}],
            messages=[{"role": "user", "content": [{"text": text[:MAX_RESUME_CHARS]}]}],
            inferenceConfig={"maxTokens": 1024, "temperature": 0.0, "topP": 0.9},
        )
        raw = response["output"]["message"]["content"][0]["text"]
    except Exception as exc:  # network, auth, throttling, unexpected shape
        logger.exception("Bedrock call failed")
        raise ValidationError(f"The AI service could not be reached: {exc.__class__.__name__}")

    return parse_llm_output(raw)
