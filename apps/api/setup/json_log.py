"""One JSON object per line, in the shape Cloud Logging understands.

`severity` makes errors filterable, `stack_trace` feeds Error Reporting, and the trace
field nests these lines under the Cloud Run request that produced them.

Never log emails, tokens, file contents or questions typed by users.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import UTC, datetime


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = dict(getattr(record, "fields", None) or {})
        entry.update(
            severity=record.levelname,
            message=record.getMessage(),
            time=datetime.fromtimestamp(record.created, UTC).isoformat(),
            logger=record.name,
        )
        correlation_id = getattr(record, "correlation_id", "-")
        if correlation_id != "-":
            entry["correlation_id"] = correlation_id
        trace_id = getattr(record, "trace_id", "")
        project = os.getenv("GCP_PROJECT", "")
        if trace_id and project:
            entry["logging.googleapis.com/trace"] = f"projects/{project}/traces/{trace_id}"
        if record.exc_info:
            entry["stack_trace"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)
