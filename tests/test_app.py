import ast
from pathlib import Path


def test_application_file_exists():
    assert Path("webapp/app.py").is_file()


def test_application_python_syntax():
    source = Path("webapp/app.py").read_text(encoding="utf-8")
    ast.parse(source)


def test_application_has_fastapi():
    source = Path("webapp/app.py").read_text(encoding="utf-8")
    assert "FastAPI" in source


def test_application_has_registration():
    source = Path("webapp/app.py").read_text(encoding="utf-8")
    assert "/api/register" in source


def test_application_has_login():
    source = Path("webapp/app.py").read_text(encoding="utf-8")
    assert "/api/login" in source


def test_application_has_websocket():
    source = Path("webapp/app.py").read_text(encoding="utf-8")
    assert '@app.websocket("/ws")' in source