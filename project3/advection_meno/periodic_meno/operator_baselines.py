"""One-dimensional, time-conditioned adaptations of MFE-MIONet and FNO."""
from __future__ import annotations

from dataclasses import dataclass
import math

import torch
from torch import Tensor, nn
from torch.nn import functional as F

from .model import ModelConfig, PeriodicMENO, fourier_basis, periodic_interpolate


@dataclass(frozen=True)
class BaselineConfig:
    architecture: str
    modes: int
    width: int
    layers: int
    trunk_frequencies: int = 16

    def __post_init__(self):
        if self.architecture not in ("mfe-mionet", "fno"):
            raise ValueError(f"Unknown architecture: {self.architecture}")
        for name in ("modes", "width", "layers", "trunk_frequencies"):
            if type(getattr(self, name)) is not int or getattr(self, name) < 1:
                raise ValueError(f"{name} must be a positive integer")

    @property
    def tokens(self):
        return 2 * self.modes + 1 if self.architecture == "mfe-mionet" else None

    @property
    def min_grid(self):
        return self.tokens if self.tokens is not None else max(2, 2 * (self.modes - 1))


def read_model_config(settings: dict) -> ModelConfig | BaselineConfig:
    if settings.get("architecture", "meno") == "meno":
        return ModelConfig(**{key: value for key, value in settings.items() if key != "architecture"})
    return BaselineConfig(**settings)


def build_model(settings: dict) -> nn.Module:
    config = read_model_config(settings)
    if isinstance(config, ModelConfig):
        return PeriodicMENO(config)
    if config.architecture == "mfe-mionet":
        return PeriodicMFEMIONet(config)
    return PeriodicFNO(config)


def _mlp(in_features: int, width: int, layers: int) -> nn.Sequential:
    modules = [nn.Linear(in_features, width), nn.GELU()]
    for _ in range(layers - 1):
        modules.extend((nn.Linear(width, width), nn.GELU()))
    modules.append(nn.Linear(width, width))
    return nn.Sequential(*modules)


class PeriodicBaseline(nn.Module):
    def __init__(self, config: BaselineConfig):
        super().__init__()
        self.config = config

    def parameter_count(self) -> int:
        return sum(parameter.numel() for parameter in self.parameters())

    def _inputs(self, initial, query, velocity, beta, time):
        initial = initial[..., None] if initial.ndim == 2 else initial
        if initial.ndim != 3 or initial.shape[-1] != 1 or initial.shape[0] < 1:
            raise ValueError("initial must have shape [B,N] or [B,N,1]")
        initial = initial.float()
        batch, n, _ = initial.shape
        if n < self.config.min_grid:
            raise ValueError(f"grid must have at least {self.config.min_grid} samples")

        def scalar(value, name):
            value = torch.as_tensor(value, device=initial.device, dtype=initial.dtype)
            if value.numel() == 1:
                return value.reshape(1).expand(batch)
            if value.shape in ((batch,), (batch, 1)):
                return value.reshape(batch)
            raise ValueError(f"{name} must be scalar or have shape [B] or [B,1]")

        velocity = torch.as_tensor(velocity, device=initial.device, dtype=initial.dtype)
        if velocity.shape == (batch, n):
            velocity = velocity[..., None]
        if velocity.shape != initial.shape:
            velocity = scalar(velocity, "velocity")[:, None, None].expand_as(initial)
        beta, time = scalar(beta, "beta"), scalar(time, "time")
        query = torch.as_tensor(query, device=initial.device, dtype=initial.dtype)
        if query.ndim == 1:
            query = query[None, :].expand(batch, -1)
        elif query.ndim == 3 and query.shape[-1] == 1:
            query = query[..., 0]
        if query.ndim != 2 or query.shape[0] != batch or query.shape[1] < 1:
            raise ValueError("query must have shape [Q], [B,Q], or [B,Q,1]")
        return initial, velocity, beta, time, query


class PeriodicMFEMIONet(PeriodicBaseline):
    """Fourier moments with multiplicative input branches and a coordinate trunk."""

    def __init__(self, config: BaselineConfig):
        super().__init__(config)
        self.initial_branch = _mlp(config.tokens, config.width, config.layers)
        self.velocity_branch = _mlp(config.tokens, config.width, config.layers)
        self.coefficient_branch = _mlp(1, config.width, config.layers)
        self.trunk = _mlp(2 * config.trunk_frequencies + 1, config.width, config.layers)
        self.bias = nn.Parameter(torch.zeros(()))

    def _decode(self, initial, query, time, encoding):
        periodic = fourier_basis(query, self.config.trunk_frequencies)[..., 1:]
        trunk_input = torch.cat((periodic, time[:, None, None].expand(-1, query.shape[1], 1)), dim=-1)
        correction = (self.trunk(trunk_input) * encoding[:, None, :]).sum(dim=-1, keepdim=True)
        correction = correction / math.sqrt(self.config.width) + self.bias
        return periodic_interpolate(initial, query) + time[:, None, None] * correction

    def forward(self, initial, query, *, velocity=1.0, beta=0.0, time=0.1, chunk_size=None):
        initial, velocity, beta, time, query = self._inputs(initial, query, velocity, beta, time)
        n = initial.shape[1]
        grid = torch.arange(n, device=initial.device, dtype=initial.dtype) / n
        basis = fourier_basis(grid, self.config.modes)
        initial_moments = initial[..., 0] @ basis / n
        velocity_moments = velocity[..., 0] @ basis / n
        encoding = (self.initial_branch(initial_moments) * self.velocity_branch(velocity_moments)
                    * self.coefficient_branch(beta[:, None]))
        if chunk_size is None:
            return self._decode(initial, query, time, encoding)
        return torch.cat([self._decode(initial, part, time, encoding)
                          for part in query.split(chunk_size, dim=1)], dim=1)


class FourierBlock(nn.Module):
    def __init__(self, width: int, modes: int):
        super().__init__()
        self.modes = modes
        self.weights = nn.Parameter(torch.empty(width, width, modes, 2))
        nn.init.uniform_(self.weights, -1 / math.sqrt(width), 1 / math.sqrt(width))
        self.pointwise = nn.Conv1d(width, width, kernel_size=1)

    def forward(self, field: Tensor) -> Tensor:
        with torch.autocast(device_type=field.device.type, enabled=False):
            spectrum = torch.fft.rfft(field.float())
            retained = torch.einsum("bik,iok->bok", spectrum[..., :self.modes],
                                    torch.view_as_complex(self.weights))
            filtered = F.pad(retained, (0, spectrum.shape[-1] - self.modes))
            spectral_update = torch.fft.irfft(filtered, n=field.shape[-1])
        return spectral_update + self.pointwise(field)


class PeriodicFNO(PeriodicBaseline):
    """PDEBench-style Fourier blocks with direct conditioning on target time."""

    def __init__(self, config: BaselineConfig):
        super().__init__(config)
        self.lift = nn.Linear(6, config.width)
        self.blocks = nn.ModuleList(FourierBlock(config.width, config.modes) for _ in range(config.layers))
        self.project = nn.Sequential(nn.Linear(config.width, 128), nn.GELU(), nn.Linear(128, 1))

    def forward(self, initial, query, *, velocity=1.0, beta=0.0, time=0.1, chunk_size=None):
        initial, velocity, beta, time, query = self._inputs(initial, query, velocity, beta, time)
        batch, n, _ = initial.shape
        grid = torch.arange(n, device=initial.device, dtype=initial.dtype) / n
        coords = fourier_basis(grid, 1)[None, :, 1:].expand(batch, -1, -1)
        fields = torch.cat((initial, velocity, coords,
                            beta[:, None, None].expand_as(initial),
                            time[:, None, None].expand_as(initial)), dim=-1)
        hidden = self.lift(fields).transpose(1, 2)
        for block in self.blocks[:-1]:
            hidden = F.gelu(block(hidden))
        hidden = self.blocks[-1](hidden)
        predicted_grid = initial + time[:, None, None] * self.project(hidden.transpose(1, 2))
        return periodic_interpolate(predicted_grid, query)
