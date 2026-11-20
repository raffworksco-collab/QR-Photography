from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "models" / "face_recognition_sface_2021dec.onnx"
DIGEST = "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"

def prepare():
    if MODEL.is_file() and sha256(MODEL.read_bytes()).hexdigest() == DIGEST:
        return
    url = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/" + MODEL.name
    with urlopen(url, timeout=120) as response:
        data = response.read(40_000_000)
    if sha256(data).hexdigest() != DIGEST:
        raise ValueError("Checksum model SFace tidak sepadan.")
    MODEL.parent.mkdir(exist_ok=True)
    tmp = MODEL.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(MODEL)

if __name__ == "__main__":
    prepare()
