"""Breakeven Analysis adapter interface + reference implementation.

Christian's private Streamlit app already contains a Breakeven Analysis engine in
`app/ui_trading.py`. Because that private file is not in this public repository,
this module defines a clean adapter interface (`BreakevenAdapter`) and a simple
reference implementation (`ReferenceBreakevenAdapter`).

Work-agent integration:
    from market_policy.calc.breakeven import BreakevenAdapter, register_breakeven_adapter
    from app.ui_trading import compute_breakeven_rate  # existing Streamlit engine

    class UiTradingBreakevenAdapter(BreakevenAdapter):
        engine_name = "app.ui_trading"
        def breakeven_rate(self, holding, scenario):
            return compute_breakeven_rate(holding, scenario)

    register_breakeven_adapter(UiTradingBreakevenAdapter())
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Protocol, runtime_checkable


@runtime_checkable
class BreakevenAdapter(Protocol):
    """Contract for computing the break-even overnight reinvestment rate for a holding."""

    engine_name: str

    def breakeven_rate(self, holding: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, Any]:
        """Return break-even metrics for holding vs. rolling overnight under scenario.

        Expected return keys:
            - breakeven_overnight_pct (float): overnight rate (%) after the FOMC date
              at which rolling overnight ties holding the security to maturity.
            - cushion_bps (float): holding yield minus scenario blended overnight rate (bps).
            - engine (str): identifier of the engine that produced the result.
            - note (str): short explanation of the calculation.
        """
        ...


class ReferenceBreakevenAdapter:
    """Reference Act/360 break-even implementation (replace with app/ui_trading.py in prod).

    Given a term security with yield `y` and `D` days to maturity, current overnight
    rate `r0`, and a next FOMC meeting `d1` days away where rates may move by
    `shock_bps`:
      - If D <= d1 (matures before FOMC): break-even overnight rate is simply `y`.
      - If D > d1: holding earns `y * D / 360`. Rolling overnight earns `r0 * d1 / 360`
        until the meeting and `r_be * (D - d1) / 360` after. Solving for `r_be`:
            r_be = (y * D - r0 * d1) / (D - d1)
    """

    engine_name = "reference_adapter"

    def breakeven_rate(self, holding: Dict[str, Any], scenario: Dict[str, Any]) -> Dict[str, Any]:
        y = float(holding.get("ask_yield_pct", 0.0))
        days = max(1.0, float(holding.get("days_to_maturity", 1.0)))
        r0 = float(scenario.get("current_rate_pct", 4.33))
        d1 = max(0.0, float(scenario.get("days_to_fomc", 30.0)))
        shock_bps = float(scenario.get("shock_bps", 25.0))

        if days <= d1:
            be_rate = y
            blended_on = r0
            note = "Matures before next FOMC; break-even equals ask yield."
        else:
            be_rate = (y * days - r0 * d1) / (days - d1)
            post_on = r0 + shock_bps / 100.0
            blended_on = (r0 * d1 + post_on * (days - d1)) / days
            note = (
                f"Post-FOMC overnight rate where rolling O/N ties holding {int(round(days))}d "
                f"to maturity (opportunity cost if rates exceed {be_rate:.2f}%)."
            )

        cushion_bps = round((y - blended_on) * 100.0, 1)
        return {
            "breakeven_overnight_pct": round(be_rate, 3),
            "blended_overnight_pct": round(blended_on, 3),
            "cushion_bps": cushion_bps,
            "engine": self.engine_name,
            "note": note,
        }


_ACTIVE_ADAPTER: BreakevenAdapter = ReferenceBreakevenAdapter()


def register_breakeven_adapter(adapter: BreakevenAdapter) -> None:
    """Register a production Breakeven Analysis adapter (e.g. from app/ui_trading.py)."""
    global _ACTIVE_ADAPTER
    _ACTIVE_ADAPTER = adapter


def get_breakeven_adapter() -> BreakevenAdapter:
    return _ACTIVE_ADAPTER


def breakeven_rate(
    holding: Dict[str, Any],
    scenario: Dict[str, Any],
    adapter: Optional[BreakevenAdapter] = None,
) -> Dict[str, Any]:
    """Compute break-even overnight reinvestment rate using the active or supplied adapter."""
    eng = adapter if adapter is not None else _ACTIVE_ADAPTER
    return eng.breakeven_rate(holding, scenario)
