"""Short structural verification only; this command does not train a model."""

from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import platform
import sys

import torch

from .model import ModelConfig, PeriodicMENO


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--device", choices=("cpu", "cuda", "auto"), default="cpu")
    parser.add_argument("--amp", action="store_true", help="Check CUDA mixed precision")
    parser.add_argument("--output", type=Path, default=Path("artifacts/verification"))
    args = parser.parse_args()
    if args.device == "cuda" and not torch.cuda.is_available():
        parser.error("CUDA is unavailable in this Python environment")
    device = ("cuda" if torch.cuda.is_available() else "cpu") if args.device == "auto" else args.device
    if args.amp and device != "cuda":
        parser.error("--amp requires a CUDA device")
    torch.manual_seed(20261119)
    if device == "cpu":
        torch.set_num_threads(min(torch.get_num_threads(), 4))
    config = ModelConfig.load(args.config) if args.config else ModelConfig()
    model = PeriodicMENO(config).to(device)
    n = max(128, 2 * config.tokens)
    x = torch.arange(n, device=device).float() / n
    # Three input signatures: constant transport, variable-speed transport,
    # and nonlinear flux. These are not training or validation trajectories.
    initial = (1 + 0.25 * torch.sin(2 * torch.pi * x))[None].repeat(3, 1)
    velocity = torch.ones_like(initial)
    velocity[1] += 0.4 * torch.sin(2 * torch.pi * x)
    beta = torch.tensor([0., 0., 1.], device=device)
    times = torch.tensor([0.1, 0.3, 0.5], device=device)
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    amp = torch.autocast("cuda", dtype=torch.float16) if args.amp else nullcontext()
    with amp:
        prediction = model(initial, x, velocity=velocity, beta=beta, time=times)
        # Arbitrary finite target for exercising autograd, not a PDE benchmark.
        target = initial[..., None] + 0.1 * torch.cos(2 * torch.pi * x)[None, :, None]
        loss = (prediction.float() - target).square().mean()
    loss.backward()
    gradients = [parameter.grad for parameter in model.parameters() if parameter.grad is not None]
    assert gradients and all(bool(torch.isfinite(gradient).all()) for gradient in gradients)
    assert any(bool((gradient != 0).any()) for gradient in gradients)
    assert prediction.shape == (3, n, 1) and bool(torch.isfinite(prediction).all())
    model.eval()
    with torch.no_grad():
        full = model(initial, x, velocity=velocity, beta=beta, time=times)
        chunked = model(initial, x, velocity=velocity, beta=beta, time=times, chunk_size=17)
        torch.testing.assert_close(full, chunked, atol=1e-6, rtol=1e-5)
        at_zero = model(initial, x, velocity=velocity, beta=beta, time=0.)
        torch.testing.assert_close(at_zero[..., 0], initial, atol=1e-6, rtol=1e-5)
    args.output.mkdir(parents=True, exist_ok=True)
    checkpoint = args.output / "untrained_model.pt"
    torch.save({"format_version": 1, "trained": False,
                "model_config": config.to_dict(), "state_dict": model.state_dict()}, checkpoint)
    restored_data = torch.load(checkpoint, map_location=device, weights_only=True)
    restored = PeriodicMENO(ModelConfig(**restored_data["model_config"])).to(device)
    restored.load_state_dict(restored_data["state_dict"], strict=True)
    restored.eval()
    with torch.no_grad():
        recovered = restored(initial, x, velocity=velocity, beta=beta, time=times)
        torch.testing.assert_close(full, recovered, atol=0, rtol=0)
    report = {
        "status": "PASS", "trained": False, "python_executable": sys.executable,
        "python_version": platform.python_version(), "torch_version": torch.__version__,
        "device": device, "cuda_available": torch.cuda.is_available(), "amp_checked": args.amp,
        "config": config.to_dict(), "parameters": model.parameter_count(), "tokens": config.tokens,
        "input_shape": list(initial.shape), "output_shape": list(prediction.shape),
        "checks": ["three_problem_input_signatures", "finite_forward_and_backward",
                   "chunked_inference", "initial_condition_on_input_grid", "checkpoint_roundtrip"],
        "note": "Structural verification only. No optimizer steps, PDE accuracy, or convergence measured.",
        "checkpoint": str(checkpoint.resolve()),
    }
    if device == "cuda":
        report["gpu"] = torch.cuda.get_device_name()
        report["peak_allocated_MiB"] = torch.cuda.max_memory_allocated() / 2**20
    (args.output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
