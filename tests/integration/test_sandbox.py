"""Check the configured sandbox inside a real Linux container using benign observations."""

import asyncio
import json
import os
from uuid import uuid4

import pytest

from clos.adapters.security.sandbox import DockerSandbox, SandboxError
from clos.agents.analysis_tool import NumericSeries, summary_tool
from clos.agents.tools import ToolContext

pytestmark = pytest.mark.skipif(
    os.getenv("TEST_DOCKER_SANDBOX") != "1", reason="Docker test opt-in"
)

_PROBE = """
import json, os, socket
from pathlib import Path
root = Path("/sys/fs/cgroup")
print(json.dumps({
    "interfaces": sorted(name for _, name in socket.if_nameindex()),
    "readonly": bool(os.statvfs("/").f_flag & os.ST_RDONLY),
    "uid": os.getuid(), "cpu": (root/"cpu.max").read_text().split(),
    "memory": int((root/"memory.max").read_text()), "pids": int((root/"pids.max").read_text()),
    "privileges": next(s.split()[-1] for s in Path("/proc/self/status").read_text().splitlines()
                       if s.startswith("NoNewPrivs:")),
}))
"""


def test_isolation_and_typed_analysis() -> None:
    async def scenario() -> None:
        runner = DockerSandbox()
        result = json.loads(await runner.run(_PROBE, b""))
        assert result["interfaces"] == ["lo"]
        assert result["readonly"] and result["uid"] == 65534
        assert result["privileges"] == "1"
        quota, period = map(int, result["cpu"])
        assert quota / period == 0.5
        assert result["memory"] == 64 * 1024 * 1024 and result["pids"] == 32
        spec = summary_tool(runner)
        assert await spec.handler(
            NumericSeries(values=[2, 5, 3]), ToolContext(uuid4(), uuid4(), "sample")
        ) == {"count": 3, "minimum": 2, "maximum": 5}

    asyncio.run(scenario())


def test_execution_deadline_and_output_limit() -> None:
    async def scenario() -> None:
        runner = DockerSandbox()
        with pytest.raises(SandboxError, match="deadline"):
            await runner.run("import time; time.sleep(15)", b"", seconds=1)
        with pytest.raises(SandboxError, match="output"):
            await runner.run("print('x' * 17000)", b"")

    asyncio.run(scenario())
