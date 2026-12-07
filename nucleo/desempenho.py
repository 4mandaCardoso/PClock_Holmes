"""Agrega medições somente quando cenário e condições são comparáveis."""

from collections import defaultdict
from statistics import median


def agregar_resultados(records):
    """Agrupa pela versão, cena, tipo de dispositivo, sistema e métrica."""
    groups = defaultdict(list)
    for row in records:
        fields = (
            "device_name",
            "device_type",
            "blender_version",
            "scene",
            "system",
            "metric",
            "unit",
        )
        if any(row.get(field) is None for field in fields):
            continue
        value = row.get("value")
        if (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and value > 0
        ):
            groups[tuple(row[field] for field in fields)].append(value)
    return [
        dict(
            zip(
                (
                    "device_name",
                    "device_type",
                    "blender_version",
                    "scene",
                    "system",
                    "metric",
                    "unit",
                ),
                key,
            )
        )
        | {"sample_size": len(values), "median": median(values)}
        for key, values in sorted(groups.items())
    ]


def comparar_resultados(first, second):
    """Compara duas medianas de tempo em condições idênticas; retorna diferença percentual."""
    fields = ("device_type", "blender_version", "scene", "system", "metric", "unit")
    if any(
        first.get(field) is None or first.get(field) != second.get(field)
        for field in fields
    ):
        return {
            "status": "insufficient",
            "reason": "As condições do benchmark diferem ou estão ausentes.",
        }
    if first["metric"] != "total_render_time" or first["unit"] != "seconds":
        return {
            "status": "insufficient",
            "reason": "Métrica não suportada para comparação de tempo.",
        }
    if (
        first.get("sample_size", 0) < 1
        or second.get("sample_size", 0) < 1
        or first.get("median", 0) <= 0
        or second.get("median", 0) <= 0
    ):
        return {"status": "insufficient", "reason": "Medições insuficientes."}
    return {
        "status": "comparable",
        "time_change_percent": (second["median"] - first["median"])
        / first["median"]
        * 100,
        "baseline": first["median"],
        "comparison": second["median"],
        "sample_sizes": [first["sample_size"], second["sample_size"]],
        "unit": "seconds",
    }
