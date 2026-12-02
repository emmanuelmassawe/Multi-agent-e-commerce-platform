"""Round-trip a synthetic Qdrant collection snapshot into an isolated collection."""

import asyncio
import json
import os
import platform
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from urllib.parse import quote
from uuid import uuid4

import httpx

from clos.adapters.qdrant import QdrantVectorStore
from clos.application.memory import Point


async def drill() -> dict[str, object]:
    source = "clos_restore_source_" + uuid4().hex
    target = "clos_restore_target_" + uuid4().hex
    tenant, foreign, customer = uuid4(), uuid4(), uuid4()
    relevant = Point(uuid4(), tenant, customer, "Synthetic SKU-ALPHA delivery policy")
    other = Point(uuid4(), foreign, customer, "Synthetic SKU-BETA delivery policy")
    started = perf_counter()
    snapshot_name: str | None = None
    async with httpx.AsyncClient(base_url="http://127.0.0.1:6333", timeout=60) as client:
        store = QdrantVectorStore(client, source)
        restore = QdrantVectorStore(client, target)
        qdrant_version = (await client.get("/")).raise_for_status().json()["version"]
        try:
            await store.upsert([relevant, other])
            created = (await client.post(store.path + "/snapshots")).raise_for_status().json()
            snapshot_name = created["result"]["name"]
            snapshot_path = store.path + "/snapshots/" + quote(snapshot_name, safe="")
            snapshot = (await client.get(snapshot_path)).raise_for_status().content
            if not snapshot:
                raise RuntimeError("Qdrant snapshot is empty")
            uploaded = await client.post(
                restore.path + "/snapshots/upload?wait=true&priority=snapshot",
                files={"snapshot": (snapshot_name, snapshot, "application/octet-stream")},
            )
            uploaded.raise_for_status()
            source_count = (
                (await client.post(store.path + "/points/count", json={"exact": True}))
                .raise_for_status()
                .json()["result"]["count"]
            )
            restored_count = (
                (await client.post(restore.path + "/points/count", json={"exact": True}))
                .raise_for_status()
                .json()["result"]["count"]
            )
            matches = await restore.query(tenant, customer, "SKU-ALPHA delivery policy", 5)
            if source_count != 2 or restored_count != source_count:
                raise RuntimeError("Restored Qdrant point count differs from the source")
            if relevant.id not in matches or other.id in matches:
                raise RuntimeError("Restored collection did not preserve tenant-scoped retrieval")
            return {
                "qdrant": qdrant_version,
                "source_points": source_count,
                "restored_points": restored_count,
                "tenant_filter_preserved": True,
                "snapshot_bytes": len(snapshot),
                "drill_seconds": round(perf_counter() - started, 3),
            }
        finally:
            if snapshot_name is not None:
                await client.delete(store.path + "/snapshots/" + quote(snapshot_name, safe=""))
            await client.delete(restore.path)
            await client.delete(store.path)


def main() -> None:
    result = asyncio.run(drill())
    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    report = {
        "date": datetime.now(UTC).isoformat(),
        "git_sha": git_sha,
        "environment": platform.platform(),
        "processor": platform.processor(),
        "logical_cpus": os.cpu_count(),
        "python": platform.python_version(),
        "httpx": httpx.__version__,
        "command": subprocess.list2cmdline([sys.executable, str(Path(__file__))]),
        "dataset": "Two synthetic points from different tenants in a disposable collection.",
        "scope": "Collection snapshot round-trip, exact point count and tenant-filtered retrieval.",
        **result,
    }
    output = Path("benchmarks/results") / (
        f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{git_sha[:8]}-qdrant-snapshot.json"
    )
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    print(output)


if __name__ == "__main__":
    main()
