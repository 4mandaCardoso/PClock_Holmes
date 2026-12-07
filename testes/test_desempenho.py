from nucleo.desempenho import agregar_resultados, comparar_resultados


def test_comparison_respects_scene_and_reports_sample_size():
    common = {
        "device_type": "OPTIX",
        "blender_version": "4.2",
        "scene": "monster",
        "system": "Windows",
        "metric": "total_render_time",
        "unit": "seconds",
    }
    records = [
        common | {"device_name": "A", "value": 100},
        common | {"device_name": "A", "value": 120},
        common | {"device_name": "B", "value": 80},
    ]
    first, second = agregar_resultados(records)
    result = comparar_resultados(first, second)
    assert result["status"] == "comparable"
    assert result["sample_sizes"] == [2, 1]
    assert comparar_resultados(first, second | {"scene": "junkshop"})["status"] == "insufficient"
