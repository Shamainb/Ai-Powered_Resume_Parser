from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test.client import Client
from django.urls import reverse

from .test_llm import VALID_OUTPUT


def test_home(client: Client):
    response = client.get(reverse("home_page"))
    assert response.status_code == 200
    assert b"Resume Parser" in response.content


def test_upload_requires_post(client: Client):
    response = client.get(reverse("upload_resume"))
    assert response.status_code == 405


def test_upload_without_file(client: Client):
    response = client.post(reverse("upload_resume"))
    assert response.status_code == 400
    assert response.json()["error"] == "No file uploaded."


def test_upload_rejects_wrong_extension(client: Client):
    file = SimpleUploadedFile("cv.txt", b"hello")
    response = client.post(reverse("upload_resume"), {"file": file})
    assert response.status_code == 400
    assert "Only PDF and Docx" in response.json()["error"]


def test_upload_pdf_returns_parsed_data(client: Client, generate_pdf_file):
    with open(generate_pdf_file, "rb") as fh:
        upload = SimpleUploadedFile("cv.pdf", fh.read(), content_type="application/pdf")

    with patch("parser.views.extract_resume_info", return_value=VALID_OUTPUT) as mock_extract:
        response = client.post(reverse("upload_resume"), {"file": upload})

    assert response.status_code == 200
    assert response.json() == VALID_OUTPUT
    assert "This is a simple document." in mock_extract.call_args.args[0]
