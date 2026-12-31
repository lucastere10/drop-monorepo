from __future__ import annotations

import logging
import re
import uuid
from contextvars import ContextVar

from django.utils.deprecation import MiddlewareMixin

correlation_local: ContextVar[str] = ContextVar("correlation_id", default="-")
trace_local: ContextVar[str] = ContextVar("trace_id", default="")

_CORRELATION_ID = re.compile(r"[\w-]{8,64}")
_CLOUD_TRACE = re.compile(r"([0-9a-f]{32})(?:/|$)")


class CorrelationIdMiddleware(MiddlewareMixin):
    def process_request(self, request):
        # Cloud Run sets this header on every request.
        trace = _CLOUD_TRACE.match(request.headers.get("X-Cloud-Trace-Context", ""))
        trace_id = trace.group(1) if trace else ""
        sent = request.headers.get("X-Correlation-Id", "")
        cid = sent if _CORRELATION_ID.fullmatch(sent) else trace_id or str(uuid.uuid4())
        correlation_local.set(cid)
        trace_local.set(trace_id)
        request.correlation_id = cid

    def process_response(self, request, response):
        cid = getattr(request, "correlation_id", None) or correlation_local.get()
        response["X-Correlation-Id"] = cid
        return response


class CorrelationIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_local.get()
        record.trace_id = trace_local.get()
        return True
