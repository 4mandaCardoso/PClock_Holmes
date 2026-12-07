"""Inspeciona um ZIP oficial e importa uma amostra limitada de resultados v3."""

import argparse
import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "https://opendata.blender.org/download/"


def importar_amostra(archive, limit):
    """Lê registros em fluxo; mantém somente medições com campos identificáveis."""
    output = []
    rejected = Counter()
    inspected = 0
    with zipfile.ZipFile(archive) as z:
        members = [entry for entry in z.infolist() if entry.filename.endswith(".jsonl")]
        if len(members) != 1 or "LICENSE.txt" not in z.namelist():
            raise ValueError("Arquivo inesperado: era esperado um JSONL e LICENSE.txt.")
        snapshot = members[0].filename
        with z.open(members[0]) as stream:
            for line in stream:
                if inspected >= limit:
                    break
                inspected += 1
                try:
                    row = json.loads(line)
                    if row.get("schema_version") != "v3" or not isinstance(
                        row.get("data"), list
                    ):
                        rejected["esquema_nao_v3"] += 1
                        continue
                    for result in row["data"]:
                        info = result["device_info"]
                        devices = info["compute_devices"]
                        name = devices[0]["name"]
                        metric = result["stats"]["total_render_time"]
                        scene = result["scene"]["label"]
                        version = result["blender_version"]["version"]
                        if (
                            not all((name, scene, version, info.get("device_type")))
                            or not isinstance(metric, (int, float))
                            or metric <= 0
                        ):
                            rejected["campo_ausente_ou_invalido"] += 1
                            continue
                        output.append(
                            {
                                "source_record_id": row["id"],
                                "timestamp": result.get("timestamp"),
                                "blender_version": version,
                                "scene": scene,
                                "device_name": name,
                                "device_type": info["device_type"],
                                "metric": "total_render_time",
                                "value": metric,
                                "unit": "seconds",
                                "system": result.get("system_info", {}).get("system"),
                                "source_url": SOURCE,
                                "snapshot": snapshot,
                                "license": "CC0-1.0",
                            }
                        )
                except (
                    KeyError,
                    IndexError,
                    TypeError,
                    ValueError,
                    json.JSONDecodeError,
                ):
                    rejected["registro_nao_interpretavel"] += 1
    return output, {
        "snapshot": snapshot,
        "records_inspected": inspected,
        "measurements": len(output),
        "rejected": dict(rejected),
        "method": "Primeiras linhas do arquivo; amostra de inspeção, não aleatória e não representativa.",
        "metric": "total_render_time (segundos); sem conversão para FPS ou outro programa.",
    }


def principal():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    if args.limit < 1 or args.limit > 1000:
        parser.error("A amostra inicial deve ter entre 1 e 1000 registros.")
    records, report = importar_amostra(args.archive, args.limit)
    digest = hashlib.sha256()
    with args.archive.open("rb") as archive_file:
        for block in iter(lambda: archive_file.read(1024 * 1024), b""):
            digest.update(block)
    report["archive_sha256"] = digest.hexdigest()
    report["source_url"] = SOURCE
    report["license"] = "CC0-1.0"
    destination = ROOT / "dados" / "benchmarks"
    destination.mkdir(exist_ok=True)
    output = destination / "blender_sample.jsonl"
    metadata = destination / "blender_sample_report.json"
    if output.exists() or metadata.exists():
        raise SystemExit(
            "A amostra já existe; preserve-a ou escolha outro destino antes de importar novamente."
        )
    output.write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in records),
        encoding="utf-8",
    )
    metadata.write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    principal()
