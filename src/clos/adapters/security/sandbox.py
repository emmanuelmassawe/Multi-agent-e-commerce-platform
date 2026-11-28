"""Ephemeral, resource-bounded Python execution on the isolated Docker runner host."""

import asyncio
import contextlib
import shutil
from uuid import uuid4

IMAGE = "python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89"
MAX_BYTES = 16384
WATCHDOG = """
import subprocess
import sys

try:
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", sys.argv[2]],
        input=sys.stdin.buffer.read(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=int(sys.argv[1]),
        check=False,
    )
except subprocess.TimeoutExpired:
    raise SystemExit(124) from None
sys.stdout.buffer.write(result.stdout)
raise SystemExit(result.returncode)
"""


class SandboxError(RuntimeError):
    pass


class _DockerExit(SandboxError):
    def __init__(self, code: int) -> None:
        super().__init__("Docker command failed")
        self.code = code


async def _command(*args: str, stdin: bytes = b"", timeout: float) -> bytes:
    executable = shutil.which("docker")
    if not executable:
        raise SandboxError("Docker runner unavailable")
    proc = await asyncio.create_subprocess_exec(
        executable,
        *args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )
    assert proc.stdin and proc.stdout
    try:
        async with asyncio.timeout(timeout):
            proc.stdin.write(stdin)
            proc.stdin.close()
            result = bytearray()
            while block := await proc.stdout.read(4096):
                result.extend(block)
                if len(result) > MAX_BYTES:
                    raise SandboxError("Sandbox output exceeds limit")
            code = await proc.wait()
            if code:
                raise _DockerExit(code)
            return bytes(result)
    finally:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            # Drain a closed CLI pipe before waiting for its transport to finish.
            await proc.communicate()


class DockerSandbox:
    async def run(self, source: str, data: bytes, *, seconds: int = 5) -> bytes:
        if not isinstance(seconds, int) or not 1 <= seconds <= 10:
            raise SandboxError("Invalid execution deadline")
        if max(len(source.encode()), len(data)) > MAX_BYTES:
            raise SandboxError("Invalid execution bounds")
        name = "clos-sandbox-" + uuid4().hex
        try:
            await _command(
                "create",
                "--pull=never",
                "--name",
                name,
                "--interactive",
                "--network",
                "none",
                "--ipc",
                "none",
                "--read-only",
                "--user",
                "65534:65534",
                "--cap-drop",
                "ALL",
                "--security-opt",
                "no-new-privileges=true",
                "--cpus",
                "0.5",
                "--memory",
                "64m",
                "--memory-swap",
                "64m",
                "--pids-limit",
                "32",
                "--log-driver",
                "none",
                IMAGE,
                "python",
                "-I",
                "-B",
                "-c",
                WATCHDOG,
                str(seconds),
                source,
                timeout=30,
            )
            # The guest watchdog starts with Python. Allow a separate, bounded interval for
            # Docker Desktop to start and attach, without extending the program's deadline.
            try:
                output = await _command(
                    "start", "--attach", "--interactive", name, stdin=data, timeout=15 + seconds
                )
            except _DockerExit as exc:
                if exc.code == 124:
                    raise SandboxError("Sandbox deadline exceeded") from None
                if exc.code != 137:
                    raise
                output = b""
            state = await _command(
                "inspect", "--format", "{{.State.ExitCode}} {{.State.OOMKilled}}", name, timeout=10
            )
            if state.strip() == b"137 true":
                raise SandboxError("Sandbox memory limit exceeded")
            if state.strip() == b"137 false":
                raise SandboxError("Sandbox deadline exceeded or process killed")
            if state.strip() != b"0 false":
                raise SandboxError("Sandbox program failed")
            return output
        except TimeoutError:
            raise SandboxError("Sandbox deadline exceeded") from None
        finally:
            # Also remove after cancellation, output overflow, or a partial Docker create.
            await _command("rm", "--force", "--volumes", name, timeout=15)
