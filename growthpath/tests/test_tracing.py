from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from growthpath import tracing

_EXPORTER = InMemorySpanExporter()
_PROVIDER = TracerProvider()
_PROVIDER.add_span_processor(SimpleSpanProcessor(_EXPORTER))
trace.set_tracer_provider(_PROVIDER)


def test_stage_span_records_attributes():
    tracing.setup_tracing(enable_azure=False)
    _EXPORTER.clear()
    with tracing.stage_span("compose", gap_count=3):
        assert tracing.current_trace_id() is not None
    spans = _EXPORTER.get_finished_spans()
    assert [s.name for s in spans] == ["pdp.compose"]
    assert spans[0].attributes["growthpath.gap_count"] == 3


def test_current_trace_id_none_outside_span():
    assert tracing.current_trace_id() is None


def test_setup_tracing_idempotent():
    tracing.setup_tracing(enable_azure=False)
    tracing.setup_tracing(enable_azure=False)


def test_setup_tracing_missing_conn_string_warns_and_skips(monkeypatch, capsys):
    monkeypatch.setattr(tracing, "_configured", False)
    monkeypatch.setattr(tracing, "settings", lambda: {"APPLICATIONINSIGHTS_CONNECTION_STRING": None})
    tracing.setup_tracing()  # must not raise
    err = capsys.readouterr().err
    assert err.count("APPLICATIONINSIGHTS_CONNECTION_STRING") == 1 and err.count("\n") == 1
    assert tracing._configured is False
    _EXPORTER.clear()
    with tracing.stage_span("x"):
        assert tracing.current_trace_id() is not None  # local spans still work
