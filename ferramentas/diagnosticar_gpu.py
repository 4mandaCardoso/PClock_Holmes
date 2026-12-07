import json, subprocess, torch

data = {
    "torch_version": torch.__version__,
    "cuda_available": torch.cuda.is_available(),
    "cuda_version": torch.version.cuda,
    "device_count": torch.cuda.device_count(),
}
if data["cuda_available"]:
    p = torch.cuda.get_device_properties(0)
    data |= {"device": p.name, "vram_gib": round(p.total_memory / 1024**3, 2)}
try:
    data["nvidia_smi"] = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=name,driver_version,memory.total",
            "--format=csv,noheader",
        ],
        text=True,
    ).strip()
except Exception as e:
    data["nvidia_smi_error"] = str(e)
print(json.dumps(data, indent=2))
