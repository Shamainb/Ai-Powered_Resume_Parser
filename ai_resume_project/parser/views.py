from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.http import HttpRequest, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .utils import extract_resume_info, read_uploaded_file
from .validators import validate_file_extension, validate_file_size


def home(request):
    return render(request, "index.html")


@require_POST
def upload_resume(request: HttpRequest):
    file: UploadedFile | None = request.FILES.get("file")
    if file is None:
        return JsonResponse({"error": "No file uploaded."}, status=400)
    try:
        ext = validate_file_extension(file)
        validate_file_size(file)
        file_content = read_uploaded_file(file, ext)
        data = extract_resume_info(file_content)
    except ValidationError as err:
        return JsonResponse({"error": err.message}, status=400)
    return JsonResponse(data)
