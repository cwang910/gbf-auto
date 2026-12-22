"""Install just the pinned English model, checking the release digest before use."""

import hashlib
import os
import tempfile
import urllib.request
from pathlib import Path

MODEL = Path(__file__).resolve().parent / "tessdata" / "eng.traineddata"
URL = "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/87416418657359cb625c412a48b6e1d6d41c29bd/eng.traineddata"
DIGEST = "7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2"


def main():
    if MODEL.is_file() and hashlib.sha256(MODEL.read_bytes()).hexdigest() == DIGEST:
        return
    print("Downloading the English OCR model from tesseract-ocr/tessdata_fast")
    with urllib.request.urlopen(URL, timeout=45) as response:
        data = response.read(5000000)
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Unexpected OCR model digest")
    MODEL.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=MODEL.parent, delete=False) as temp:
        temp.write(data)
    os.replace(temp.name, MODEL)


if __name__ == "__main__":
    main()
