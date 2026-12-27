"""Market & Policy module — Bloomberg WIRP / CME FedWatch + Rate Sensitivity + Breakeven Adapter."""

from .build_payload import build_market_policy_payload, load_sample_data, validate_payload
from .calc.breakeven import BreakevenAdapter, ReferenceBreakevenAdapter, breakeven_rate, register_breakeven_adapter

__all__ = [
    "BreakevenAdapter",
    "ReferenceBreakevenAdapter",
    "breakeven_rate",
    "register_breakeven_adapter",
    "build_market_policy_payload",
    "load_sample_data",
    "validate_payload",
]
