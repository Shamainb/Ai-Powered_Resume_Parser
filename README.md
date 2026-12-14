# AI-Powered Resume Parser

[![tests](https://github.com/Shamainb/Ai-Powered_Resume_Parser/actions/workflows/tests.yml/badge.svg)](https://github.com/Shamainb/Ai-Powered_Resume_Parser/actions/workflows/tests.yml)

A Django web app that turns an uploaded CV (PDF or DOCX) into clean, structured JSON using a Llama model on AWS Bedrock. The LLM's answer is never trusted blindly: it is parsed and validated against a strict schema before it reaches the user.

![Screenshot of the resume parser](docs/screenshot.png)
<!-- Replace docs/screenshot.png with an up-to-date screenshot of an upload and its JSON result. -->

## What it does

1. **Upload**: the user drops a PDF or DOCX (max 2 MB) on the home page.
2. **Extract text**: PyMuPDF pulls the plain text out of the document.
3. **LLM extraction**: the text is sent to a Llama model on Bedrock with instructions to return one JSON object.
4. **Validate**: the reply is checked against a Pydantic schema and returned to the browser as JSON.

Fields extracted:

| Field | Type |
| --- | --- |
| `applicant_name` | string |
| `highest_level_of_education` | string |
| `area_of_study` | string |
| `institution` | string |
| `introduction` | string |
| `skills` | list of strings |
| `english_proficiency_level` | string |
| `experiences` | list of `{employer_name, role, duration}` |

## How it uses the LLM

All LLM code lives in [`ai_resume_project/parser/utils.py`](ai_resume_project/parser/utils.py).

- **API**: Bedrock's model-agnostic [Converse API](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html) via `boto3`, so the model can be swapped with one setting (`BEDROCK_MODEL_ID`, default Llama 3.3 70B Instruct).
- **Prompt**: a system prompt gives the exact JSON shape, tells the model to use only information present in the CV, to leave missing fields empty, and to output JSON only.
- **Settings**: `temperature=0` for repeatable extraction, `maxTokens=1024`, and the CV text is capped at 20,000 characters to bound cost and latency.
- **Credentials**: read from environment variables, or from boto3's default credential chain (AWS profile / IAM role) when those are blank. No secrets live in the code.

## How the output is checked

LLMs don't always follow instructions, so `parse_llm_output()` treats the reply as untrusted input:

1. **Find the JSON**: takes the outermost `{...}` block, which copes with replies wrapped in prose or Markdown code fences.
2. **Decode it**: malformed JSON is rejected with a clear error instead of crashing.
3. **Validate the schema**: the object is validated with a Pydantic `ResumeData` model. Wrong types (e.g. `experiences` as a string) are rejected; missing fields are filled with empty defaults so the response shape is always the same.
4. **Normalise small deviations**: e.g. `skills` returned as a comma-separated string is converted into a list.
5. **Fail safely**: Bedrock errors (auth, network, throttling) and empty documents become user-facing error messages with HTTP 400, and the details are logged server-side.

Input is checked too: only `.pdf` and `.docx` files up to 2 MB are accepted.

## Tech stack

Python 3.13 · Django · AWS Bedrock (Meta Llama) · boto3 · PyMuPDF · Pydantic · pytest · GitHub Actions

## Setup

You need Python 3.11+ and, to call the real model, an AWS account with Bedrock access to a Meta Llama model enabled in your region.

```bash
git clone https://github.com/Shamainb/Ai-Powered_Resume_Parser.git
cd Ai-Powered_Resume_Parser

python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # then edit .env
```

Environment variables (see [`.env.example`](.env.example)):

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django secret key. Generate one for any non-local use. |
| `DJANGO_DEBUG` | `True` locally, `False` in production. |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames. |
| `GEN_AI_ACCESS_KEY` / `GEN_AI_SECRET_KEY` | Optional AWS keys. Leave blank to use your AWS profile or IAM role. |
| `GEN_AI_REGION` | Bedrock region, e.g. `us-east-1`. |
| `BEDROCK_MODEL_ID` | Bedrock model or inference profile ID. |

## Run it

```bash
cd ai_resume_project
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000, upload a CV and the parsed JSON appears under the upload box.

## Run the tests

```bash
cd ai_resume_project
pytest
```

The tests never call AWS: the Bedrock client is replaced with a mock, so they run offline with no credentials. They cover:

- text extraction from generated PDF and DOCX files
- file type and size validation
- LLM output handling: clean JSON, JSON wrapped in prose/fences, missing fields, malformed JSON, schema violations
- the Bedrock call itself (model ID, prompt and settings sent) and error handling
- the upload endpoint end to end, with the LLM step mocked

CI runs the same suite on every push and pull request (`.github/workflows/tests.yml`).

## Project structure

```
ai_resume_project/
├── ai_resume_project/settings.py   # config, read from environment variables
└── parser/
    ├── utils.py        # text extraction, Bedrock call, output validation
    ├── validators.py   # file type and size checks
    ├── views.py        # home page + /upload-resume/ JSON endpoint
    ├── templates/index.html
    └── test/           # pytest suite
```

## Possible next steps

- Store parsed CVs and let a recruiter search them.
- Add an evaluation set of real CVs with expected output to measure extraction accuracy across models.
- Return confidence or source snippets per field.
