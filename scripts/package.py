from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
APP_FILES = ("Start-Local.bat", "start_local.py", "guest_features.py", "photo_store.py", "qrencoder.py", "primary.py", "photographer.py",
             "Setup-AI.bat", "requirements-ai.txt", "requirements-gateway.txt", "setup_ai.py", "photo_ai.py", "SFace-LICENSE", "QR-LICENSE.txt", "BACA-DULU.txt")


def main():
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "QR-Photography-LAN.zip"
    output.parent.mkdir(parents=True, exist_ok=True)
    files = [ROOT / filename for filename in APP_FILES]
    model = ROOT / "models/face_recognition_sface_2021dec.onnx"
    if model.is_file():
        files.append(model)
    files.extend(sorted(path for path in (ROOT / "gallery").rglob("*") if path.is_file()))
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, Path("QR-Photography-LAN") / path.relative_to(ROOT))
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("ZIP gagal semakan integriti.")
    print(output)


if __name__ == "__main__":
    main()
