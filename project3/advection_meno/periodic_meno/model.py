"""Fourier-MFE global Transformer with layerwise injection into a local decoder.

This is a task-specific implementation, not the unmodified authors' model.
See UPSTREAM.md for the reference implementation and adaptation boundaries.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path

import torch
from torch import Tensor, nn


@dataclass(frozen=True)
class ModelConfig:
    modes: int = 16
    global_width: int = 128
    local_width: int = 128
    layers: int = 4
    heads: int = 8
    feedforward: int = 256
    local_frequencies: int = 8
    dropout: float = 0.0
    gradient_injection: bool = True
    enforce_initial: bool = True

    def __post_init__(self) -> None:
        for name in ("modes", "global_width", "local_width", "layers", "heads",
                     "feedforward", "local_frequencies"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if self.global_width % self.heads:
            raise ValueError("global_width must be divisible by heads")
        if not math.isfinite(self.dropout) or not 0 <= self.dropout < 1:
            raise ValueError("dropout must be finite and in [0, 1)")
        for name in ("gradient_injection", "enforce_initial"):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"{name} must be a bool")

    @property
    def tokens(self) -> int:
        return 2 * self.modes + 1

    @classmethod
    def load(cls, path: str | Path) -> ModelConfig:
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))

    def to_dict(self) -> dict:
        return asdict(self)


def fourier_basis(x: Tensor, modes: int, *, derivative: bool = False) -> Tensor:
    """Real orthonormal basis on [0,1): 1, sqrt(2) cos, sqrt(2) sin.

    Returns [..., 2*modes+1]. The derivative is analytic with respect to x,
    not a PINN loss or automatic differentiation of a PDE residual.
    """
    k = torch.arange(1, modes + 1, device=x.device, dtype=torch.float32)
    omega = 2 * math.pi * k
    angle = torch.remainder(x.float(), 1.0)[..., None] * omega
    if derivative:
        return torch.cat((torch.zeros_like(x[..., None]),
                          -math.sqrt(2) * omega * angle.sin(),
                          math.sqrt(2) * omega * angle.cos()), dim=-1)
    return torch.cat((torch.ones_like(x[..., None]),
                      math.sqrt(2) * angle.cos(),
                      math.sqrt(2) * angle.sin()), dim=-1)


def periodic_interpolate(values: Tensor, x: Tensor) -> Tensor:
    """Linear interpolation of [B,N,1] values sampled at j/N, no duplicate end."""
    n = values.shape[1]
    position = torch.remainder(x.float(), 1.0) * n
    left = position.floor().long().remainder(n)
    fraction = (position - position.floor())[..., None]
    low = values.gather(1, left[..., None])
    high = values.gather(1, ((left + 1) % n)[..., None])
    return low + fraction * (high - low)


@dataclass
class EncodedState:
    injections: tuple[Tensor, ...]
    output_coefficients: Tensor
    initial: Tensor
    velocity: Tensor
    beta: Tensor
    time: Tensor


class PeriodicMENO(nn.Module):
    """Learn (u0(x), a(x), beta, t) -> u(x,t) for periodic scalar transport.

    Candidate equation: u_t + d_x[a(x) u + beta*u^2/2] = 0.
    No solver or training labels are computed in forward(). The architecture
    does not guarantee mass conservation, entropy admissibility, or stability.
    """

    moment_channels = ("geometry", "initial", "velocity", "beta", "time")

    def __init__(self, config: ModelConfig | None = None) -> None:
        super().__init__()
        self.config = c = config or ModelConfig()
        self.global_input = nn.Linear(len(self.moment_channels), c.global_width)
        indices = torch.cat((torch.zeros(1), torch.arange(1, c.modes + 1).float(),
                             torch.arange(1, c.modes + 1).float()))
        kinds = torch.cat((torch.zeros(1), torch.ones(c.modes), -torch.ones(c.modes)))
        self.register_buffer("token_positions", torch.stack((indices / c.modes, kinds), -1))
        self.position_encoder = nn.Sequential(nn.Linear(2, c.global_width), nn.GELU(),
                                               nn.Linear(c.global_width, c.global_width))
        self.global_blocks = nn.ModuleList([
            nn.TransformerEncoderLayer(c.global_width, c.heads, c.feedforward,
                                       c.dropout, activation="gelu", batch_first=True,
                                       norm_first=True) for _ in range(c.layers)
        ])
        self.injection_norms = nn.ModuleList([nn.LayerNorm(c.global_width) for _ in range(c.layers)])
        self.injection_heads = nn.ModuleList([
            nn.Linear(c.global_width, c.local_width) for _ in range(c.layers)
        ])
        self.global_output_norm = nn.LayerNorm(c.global_width)
        self.global_output = nn.Linear(c.global_width, 1)
        # Raw x is deliberately absent: every coordinate feature is periodic.
        self.local_input = nn.Linear(2 * c.local_frequencies + 4, c.local_width)
        self.local_layers = nn.ModuleList([nn.Linear(c.local_width, c.local_width) for _ in range(c.layers)])
        self.local_norms = nn.ModuleList([nn.LayerNorm(c.local_width) for _ in range(c.layers)])
        self.local_output_norm = nn.LayerNorm(c.local_width)
        self.local_output = nn.Linear(c.local_width, 1)
        self.gradient_mixer = (nn.Linear(c.local_width, c.local_width, bias=False)
                               if c.gradient_injection else None)
        self.activation = nn.GELU()
        self.dropout = nn.Dropout(c.dropout)
        if self.gradient_mixer is not None:
            nn.init.zeros_(self.gradient_mixer.weight)
        for head in (self.global_output, self.local_output):
            nn.init.zeros_(head.weight)
            nn.init.zeros_(head.bias)

    @staticmethod
    def _finite(value: Tensor, name: str) -> None:
        if not bool(torch.isfinite(value).all()):
            raise ValueError(f"{name} must contain only finite values")

    def _scalar(self, value: float | Tensor, batch: int, name: str) -> Tensor:
        value = torch.as_tensor(value, device=self.token_positions.device, dtype=torch.float32)
        if value.numel() == 1:
            value = value.reshape(1).expand(batch)
        elif tuple(value.shape) in ((batch,), (batch, 1)):
            value = value.reshape(batch)
        else:
            raise ValueError(f"{name} must be scalar or have shape [B] or [B,1]")
        self._finite(value, name)
        return value

    def encode(self, initial: Tensor, velocity: float | Tensor = 1.0,
               beta: float | Tensor = 0.0, time: float | Tensor = 0.1) -> EncodedState:
        """Encode one time per sample. Input samples are uniform at x=j/N."""
        if initial.ndim == 2:
            initial = initial[..., None]
        if initial.ndim != 3 or initial.shape[-1] != 1 or initial.shape[0] < 1:
            raise ValueError("initial must have shape [B,N] or [B,N,1]")
        if initial.device != self.token_positions.device:
            raise ValueError("initial and model must be on the same device")
        initial = initial.float()
        self._finite(initial, "initial")
        batch, n, _ = initial.shape
        if n < self.config.tokens:
            raise ValueError(f"N must be >= {self.config.tokens} for the configured Fourier modes")
        velocity = torch.as_tensor(velocity, device=initial.device, dtype=torch.float32)
        if velocity.ndim == 2 and tuple(velocity.shape) == (batch, n):
            velocity = velocity[..., None]
        if tuple(velocity.shape) != (batch, n, 1):
            velocity = self._scalar(velocity, batch, "velocity")[:, None, None].expand(-1, n, -1)
        self._finite(velocity, "velocity")
        beta = self._scalar(beta, batch, "beta")
        time = self._scalar(time, batch, "time")
        if bool((time < 0).any()):
            raise ValueError("time must be nonnegative")
        grid = torch.arange(n, device=initial.device, dtype=torch.float32) / n
        basis = fourier_basis(grid, self.config.modes)
        channels = torch.cat((torch.ones_like(initial), initial, velocity,
                              beta[:, None, None].expand(-1, n, -1),
                              time[:, None, None].expand(-1, n, -1)), dim=-1)
        # Periodic trapezoidal quadrature: weights are exactly 1/N.
        moments = torch.einsum("nk,bnc->bkc", basis, channels) / n
        hidden = self.global_input(moments) + self.position_encoder(self.token_positions)[None]
        scale = 1 / math.sqrt(self.config.tokens)
        injections = []
        for block, norm, head in zip(self.global_blocks, self.injection_norms, self.injection_heads):
            hidden = block(hidden)
            injections.append(scale * head(norm(hidden)))
        coefficients = scale * self.global_output(self.global_output_norm(hidden))
        return EncodedState(tuple(injections), coefficients, initial, velocity, beta, time)

    def _queries(self, x: Tensor, state: EncodedState) -> Tensor:
        x = torch.as_tensor(x, device=state.initial.device, dtype=torch.float32)
        if x.ndim == 1:
            x = x[None].expand(state.initial.shape[0], -1)
        elif x.ndim == 3 and x.shape[-1] == 1:
            x = x[..., 0]
        if x.ndim != 2 or x.shape[0] != state.initial.shape[0] or x.shape[1] < 1:
            raise ValueError("query_x must have shape [Q], [B,Q], or [B,Q,1]")
        self._finite(x, "query_x")
        return x.remainder(1.0)

    def _decode(self, state: EncodedState, x: Tensor) -> Tensor:
        c = self.config
        basis = fourier_basis(x, c.modes)
        derivative = fourier_basis(x, c.modes, derivative=True) if c.gradient_injection else None
        initial_at_x = periodic_interpolate(state.initial, x)
        velocity_at_x = periodic_interpolate(state.velocity, x)
        beta = state.beta[:, None, None].expand(-1, x.shape[1], -1)
        time = state.time[:, None, None].expand_as(beta)
        local_basis = fourier_basis(x, c.local_frequencies)[..., 1:]
        local = self.local_input(torch.cat((local_basis, initial_at_x, velocity_at_x, beta, time), -1))
        for layer, norm, coefficients in zip(self.local_layers, self.local_norms, state.injections):
            injection = torch.bmm(basis, coefficients.float())
            if self.gradient_mixer is not None:
                injection = injection + self.gradient_mixer(torch.bmm(derivative, coefficients.float()))
            local = self.dropout(self.activation(layer(norm(local)) + injection))
        correction = (torch.bmm(basis, state.output_coefficients.float())
                      + self.local_output(self.local_output_norm(local)))
        return initial_at_x + time * correction if c.enforce_initial else correction

    def decode(self, state: EncodedState, query_x: Tensor, *, chunk_size: int | None = None) -> Tensor:
        """Decode arbitrary periodic queries. Chunking primarily saves inference memory.

        A concatenated forward retains all training graphs; true bounded-memory
        training requires sampling queries or separately scheduling backward.
        """
        x = self._queries(query_x, state)
        if chunk_size is None:
            return self._decode(state, x)
        if type(chunk_size) is not int or chunk_size < 1:
            raise ValueError("chunk_size must be a positive integer")
        return torch.cat([self._decode(state, x[:, start:start + chunk_size])
                          for start in range(0, x.shape[1], chunk_size)], dim=1)

    def forward(self, initial: Tensor, query_x: Tensor, *, velocity: float | Tensor = 1.0,
                beta: float | Tensor = 0.0, time: float | Tensor = 0.1,
                chunk_size: int | None = None) -> Tensor:
        return self.decode(self.encode(initial, velocity, beta, time), query_x, chunk_size=chunk_size)

    def parameter_count(self) -> int:
        return sum(parameter.numel() for parameter in self.parameters())
