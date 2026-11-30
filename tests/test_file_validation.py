from app.file_validation import FileValidationError, sniff_mime, validate_file


def test_sniff_png_by_signature():
    assert sniff_mime(b"\x89PNG\r\n\x1a\nrest") == "image/png"


def test_rejects_extension_spoofing():
    try:
        validate_file("photo.png", b"plain text", {".png"})
    except FileValidationError as error:
        assert "не соответствует расширению" in str(error)
    else:
        raise AssertionError("spoofed file was accepted")


def test_accepts_json_by_content():
    extension, mime = validate_file("settings.json", b'{"enabled": true}', {".json"})
    assert extension == ".json"
    assert mime == "application/json"
