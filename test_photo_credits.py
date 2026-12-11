import hashlib
import json
from pathlib import Path
from fastapi.testclient import TestClient
from server import app
from platform_preview import ReadOnlyPreview

ROOT = Path(__file__).resolve().parent

def test_photo_manifest_integrity():
    manifest = json.loads(
        (ROOT / "design-assets/photo-credits/manifest.json").read_text()
    )

    assert len(manifest["images"]) == 5
    names = set()

    for image in manifest["images"]:
        assert image["source"].startswith("https://")
        assert image["author"]
        assert image["license"]

        for record in image["files"]:
            name = record["file"]
            assert Path(name).name == name
            assert name not in names
            names.add(name)

            path = ROOT / "design-assets/kurdistan-photos" / name
            assert path.is_file() and not path.is_symlink()

            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            assert digest == record["sha256"]

    assert names == {
        f"{region}-{size}.webp"
        for region in ("qendil", "bakur", "basur", "rojhilat", "rojava")
        for size in (480, 960)
    }

def test_photo_credits_page():
    with TestClient(
        ReadOnlyPreview(app),
        base_url="http://localhost"
    ) as client:
        response = client.get("/photo-credits")
        assert response.status_code == 200
        assert "Photo Credits" in response.text
        assert "KURDSHOP" in response.text
        assert "noindex" in response.headers["x-robots-tag"]
        assert client.post("/photo-credits").status_code == 403
        assert client.get("/admin").status_code == 403
        assert 'href="/photo-credits"' in client.get("/").text
