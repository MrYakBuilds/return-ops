"""Return Ops. Keep offline examples local, even on machines running other tools."""

import os

for name in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING", "LANGSMITH_TRACING_V2"):
    os.environ[name] = "false"
