"""Tracing helpers: Azure Monitor export plus per-stage spans."""

import sys
from contextlib import contextmanager

from opentelemetry import trace

from growthpath.config import settings

_configured = False


def setup_tracing(enable_azure: bool = True) -> None:
    """Instrument the Foundry SDK and export to Application Insights (idempotent).

    With enable_azure=False nothing is configured and no network or env is needed.
    """
    global _configured
    if _configured or not enable_azure:
        return
    conn = settings()["APPLICATIONINSIGHTS_CONNECTION_STRING"]
    if not conn:
        print("WARNING: APPLICATIONINSIGHTS_CONNECTION_STRING is not set (see growthpath/.env). "
              "Azure Monitor export is off; local spans still work.", file=sys.stderr)
        return
    from azure.ai.projects.telemetry import AIProjectInstrumentor

    AIProjectInstrumentor().instrument()
    from azure.monitor.opentelemetry import configure_azure_monitor

    configure_azure_monitor(connection_string=conn, enable_live_metrics=True)
    _configured = True


@contextmanager
def stage_span(name: str, **attrs):
    """Open span `pdp.<name>` with attributes prefixed `growthpath.`."""
    tracer = trace.get_tracer("growthpath")
    with tracer.start_as_current_span(f"pdp.{name}") as span:
        for key, value in attrs.items():
            span.set_attribute(f"growthpath.{key}", value)
        yield span


def current_trace_id() -> str | None:
    """Hex trace id of the active span, or None when there is none."""
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else None
