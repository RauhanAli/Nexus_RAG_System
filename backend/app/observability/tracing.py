"""OpenTelemetry tracing.

Spans are produced with the standard OTel SDK. Two exporters can be attached:

* ``DatabaseSpanExporter`` (always on) persists spans to ``trace_spans`` so the NEXUS
  Observability UI can render real traces without an external collector.
* OTLP/HTTP (when ``OTEL_EXPORTER_OTLP_ENDPOINT`` is set) ships the same spans to Jaeger,
  Tempo, Honeycomb, etc.
"""
from __future__ import annotations

import logging
import time
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor, SpanExporter, SpanExportResult
from opentelemetry.trace import Status, StatusCode

from app.config import get_settings

log = logging.getLogger("nexus.tracing")
WS_ATTR = "nexus.workspace_id"
_configured = False


def _ts(ns: int) -> datetime:
    return datetime.fromtimestamp(ns / 1e9, tz=UTC)


def _jsonable(v: Any) -> Any:
    if isinstance(v, (str, int, float, bool)) or v is None:
        return v
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    return str(v)


class DatabaseSpanExporter(SpanExporter):
    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        from app.db import SessionLocal
        from app.models import TraceSpan

        db = SessionLocal()
        try:
            for s in spans:
                attrs = {k: _jsonable(v) for k, v in (s.attributes or {}).items()}
                ws = attrs.get(WS_ATTR)
                db.add(
                    TraceSpan(
                        trace_id=format(s.context.trace_id, "032x"),
                        span_id=format(s.context.span_id, "016x"),
                        parent_span_id=format(s.parent.span_id, "016x") if s.parent else None,
                        workspace_id=uuid.UUID(ws) if ws else None,
                        name=s.name,
                        kind=s.kind.name.lower(),
                        status="error" if s.status.status_code == StatusCode.ERROR else "ok",
                        status_message=s.status.description,
                        start_time=_ts(s.start_time),
                        end_time=_ts(s.end_time),
                        duration_ms=(s.end_time - s.start_time) / 1e6,
                        attributes=attrs,
                        events=[
                            {"name": e.name, "time": _ts(e.timestamp).isoformat(), "attributes": {k: _jsonable(v) for k, v in (e.attributes or {}).items()}}
                            for e in s.events
                        ],
                    )
                )
            db.commit()
            return SpanExportResult.SUCCESS
        except Exception:  # never let telemetry break a request
            log.exception("failed to persist spans")
            db.rollback()
            return SpanExportResult.FAILURE
        finally:
            db.close()


def configure_tracing() -> None:
    global _configured
    if _configured:
        return
    s = get_settings()
    provider = TracerProvider(resource=Resource.create({"service.name": s.otel_service_name}))
    provider.add_span_processor(SimpleSpanProcessor(DatabaseSpanExporter()))
    if s.otel_exporter_otlp_endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=s.otel_exporter_otlp_endpoint.rstrip("/") + "/v1/traces")))
    trace.set_tracer_provider(provider)
    _configured = True


def tracer() -> trace.Tracer:
    configure_tracing()
    return trace.get_tracer("nexus")


def current_trace_id() -> str | None:
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else None


class StageTimer:
    """Records per-stage wall time alongside an OTel span for each stage."""

    def __init__(self, workspace_id: uuid.UUID | None):
        self.workspace_id = str(workspace_id) if workspace_id else None
        self.timings: dict[str, float] = {}

    @contextmanager
    def stage(self, name: str, **attributes: Any) -> Iterator[trace.Span]:
        attrs = {k: v for k, v in attributes.items() if v is not None}
        if self.workspace_id:
            attrs[WS_ATTR] = self.workspace_id
        start = time.perf_counter()
        with tracer().start_as_current_span(name, attributes=attrs) as span:
            try:
                yield span
            except Exception as e:
                span.set_status(Status(StatusCode.ERROR, str(e)[:500]))
                span.record_exception(e)
                raise
            finally:
                self.timings[name] = round((time.perf_counter() - start) * 1000, 2)


@contextmanager
def root_span(name: str, workspace_id: uuid.UUID | None, **attributes: Any) -> Iterator[trace.Span]:
    attrs = {k: v for k, v in attributes.items() if v is not None}
    if workspace_id:
        attrs[WS_ATTR] = str(workspace_id)
    # Start a new trace even if called inside another span (e.g. evaluation runs).
    with tracer().start_as_current_span(name, attributes=attrs, context=trace.set_span_in_context(trace.INVALID_SPAN)) as span:
        try:
            yield span
        except Exception as e:
            span.set_status(Status(StatusCode.ERROR, str(e)[:500]))
            span.record_exception(e)
            raise
