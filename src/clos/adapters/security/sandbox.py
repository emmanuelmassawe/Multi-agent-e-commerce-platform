"""Ephemeral, resource-bounded Python execution on the isolated Docker runner host."""

import asyncio
import contextlib
import shutil
from uuid import uuid4

IMAGE = "python@sha256:c5ba3deef00c7758561a0f03c26f44f10589263d40e732b8748e0d1f38f6dd89"
MAX_BYTES = 16384


class SandboxError(RuntimeError):
    pass


async def _command(*args: str, stdin: bytes = b"", timeout: float) -> bytes:
    executable = shutil.which("docker")
    if not executable:
        raise SandboxError("Docker runner unavailable")
    proc = await asyncio.create_subprocess_exec(
        executable, *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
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
            if await proc.wait():
                raise SandboxError("Docker command failed")
            return bytes(result)
    finally:
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            # Drain a closed CLI pipe before waiting for its transport to finish.
            await proc.communicate()


class DockerSandbox:
    async def run(self, source: str, data: bytes, *, seconds: float = 5) -> bytes:
        if not 0 < seconds <= 10 or max(len(source.encode()), len(data)) > MAX_BYTES:
            raise SandboxError("Invalid execution bounds")
        name = "clos-sandbox-" + uuid4().hex
        try:
            await _command(
                "create", "--pull=never", "--name", name, "--interactive",
                "--network", "none", "--ipc", "none", "--read-only", "--user", "65534:65534",
                "--cap-drop", "ALL", "--security-opt", "no-new-privileges=true",
                "--cpus", "0.5", "--memory", "64m", "--memory-swap", "64m",
                "--pids-limit", "32", "--log-driver", "none",
                IMAGE, "python", "-I", "-B", "-c", source, timeout=30,
            )
            return await _command("start", "--attach", "--interactive", name,
                                  stdin=data, timeout=seconds)
        except TimeoutError:
            raise SandboxError("Sandbox deadline exceeded") from None
        finally:
            # Also remove after cancellation, output overflow, or a partial Docker create.
            await _command("rm", "--force", "--volumes", name, timeout=15)
