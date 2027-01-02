import io

import httpx
import pytest
from PIL import Image
from pypdf import PdfWriter

from app.modules.ai.media import MediaLab, document_text, image_png


def test_local_pdf_image_and_media_adapter():
    writer = PdfWriter()
    writer.add_blank_page(100, 100)
    pdf = io.BytesIO()
    writer.write(pdf)
    assert document_text(pdf.getvalue(), consent=True) == ""
    with pytest.raises(ValueError):
        document_text(pdf.getvalue())
    png = io.BytesIO()
    Image.new("RGB", (10, 10)).save(png, format="PNG")
    assert image_png(png.getvalue(), consent=True).startswith(b"\x89PNG")

    def mock(request):
        if request.url.path.endswith("chat/completions"):
            return httpx.Response(200, json={"choices": [{"message": {"content": "square"}}]})
        if request.url.path.endswith("transcriptions"):
            return httpx.Response(200, json={"text": "synthetic"})
        return httpx.Response(200, content=b"RIFFxxxxWAVE")

    lab = MediaLab("synthetic", enabled=True, transport=httpx.MockTransport(mock))
    try:
        assert lab.describe(png.getvalue(), "test", consent=True) == "square"
        assert lab.transcribe(b"RIFFxxxxWAVE", "test", consent=True) == "synthetic"
        assert lab.speak("test", "test", consent=True).startswith(b"RIFF")
        with pytest.raises(ValueError):
            lab.speak("test", "test")
    finally:
        lab.close()
