"""Cash Flow: Past Week and Week Ahead table for the Executive Dashboard (additive module).

Public API (importable by the Executive Dashboard landing page):
    from cashflow_table import (
        build_cashflow_table_payload, build_from_files, validate_payload,
        render_cashflow_table, render_cashflow_table_fragment,
        load_daily_master, load_forecast_daily_flows, load_sample_payload,
    )
"""
from .build_payload import (  # noqa: F401
    PLACEHOLDER,
    SCHEMA,
    TEMPLATE_PATH,
    build_cashflow_table_payload,
    build_component_html,
    build_from_files,
    load_config,
    load_sample_payload,
    render_cashflow_table,
    render_cashflow_table_fragment,
    validate_payload,
)
from .loaders.daily_master import load_daily_master, load_mapping  # noqa: F401
from .loaders.forecast import load_forecast_daily_flows  # noqa: F401
from .loaders.snapshot import load_forecast_snapshot  # noqa: F401

__all__ = [
    "PLACEHOLDER", "SCHEMA", "TEMPLATE_PATH",
    "build_cashflow_table_payload", "build_component_html", "build_from_files",
    "load_config", "load_sample_payload", "render_cashflow_table", "render_cashflow_table_fragment",
    "validate_payload", "load_daily_master", "load_mapping", "load_forecast_daily_flows", "load_forecast_snapshot",
]
