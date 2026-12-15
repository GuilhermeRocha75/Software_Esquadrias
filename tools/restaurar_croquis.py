"""Instala os objetos verificados antes de ativar o manifesto da biblioteca."""
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def install(root):
    target = root / ".private/op-b1/images"
    manifest = target / "manifest.json"
    target.mkdir(parents=True, exist_ok=True)
    with ZipFile(root / "croquis_backup.zip") as archive, TemporaryDirectory(dir=target) as tmp:
        files = {name.replace("\\", "/"): name for name in archive.namelist()}
        incoming = json.loads(archive.read(files["images/manifest.json"]))
        if not incoming.get("company_id") or not incoming.get("entries"):
            raise ValueError("Manifesto de backup incompleto")
        entries = incoming["entries"]
        staged = Path(tmp)
        for entry in entries:
            path = entry["relative_path"]
            if not re.fullmatch(r"objects/[0-9a-f]{64}\.(jpg|jpeg|png)", path):
                raise ValueError(f"Caminho invalido: {path}")
            data = archive.read(files["images/" + path])
            if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                raise ValueError(f"Imagem corrompida: {path}")
            (staged / Path(path).name).write_bytes(data)
        if manifest.exists():
            current = json.loads(manifest.read_bytes())
            if current["company_id"] != incoming["company_id"]:
                raise ValueError("A biblioteca instalada pertence a outra empresa")
            def key(entry):
                return json.dumps(entry["selector"], sort_keys=True)
            merged = {key(entry): entry for entry in current["entries"]}
            merged.update((key(entry), entry) for entry in entries)
            incoming["entries"] = list(merged.values())
        objects = target / "objects"
        objects.mkdir(exist_ok=True)
        for image in staged.iterdir():
            os.replace(image, objects / image.name)
        pending = staged / "manifest.json"
        pending.write_text(json.dumps(incoming, ensure_ascii=False), encoding="utf-8")
        os.replace(pending, manifest)
        print(f"Croquis instalados: {len(incoming['entries'])} registros.")


if __name__ == "__main__":
    install(Path(__file__).resolve().parents[1])
