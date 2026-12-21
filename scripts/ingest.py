#!/usr/bin/env python3
"""W10 入库脚本（B-F03）：chunks 表 → Embedding → Qdrant。

用法（在 repos/rag-knowledge-base 下）：
  ../../.venv/bin/python scripts/ingest.py --recreate          # 全量重建集合并入库
  ../../.venv/bin/python scripts/ingest.py --doc-id <doc_id>   # 重建单个文档
  ../../.venv/bin/python scripts/ingest.py --kb-id kb-xxx      # 按知识库入库
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.db.session import close_db, get_session_factory  # noqa: E402
from app.repositories.vector_repository import close_vector_repository  # noqa: E402
from app.services.ingestion_service import index_chunks  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="chunks 表 → Embedding → Qdrant 入库脚本（B-F03）"
    )
    parser.add_argument("--doc-id", default=None, help="只入库指定文档")
    parser.add_argument("--kb-id", default=None, help="只入库指定知识库")
    parser.add_argument(
        "--recreate", action="store_true", help="先删除并重建 Qdrant 集合（全量重建）"
    )
    return parser.parse_args()


async def run(args: argparse.Namespace) -> dict:
    factory = get_session_factory()
    try:
        async with factory() as session:
            stats = await index_chunks(
                session,
                doc_id=args.doc_id,
                kb_id=args.kb_id,
                recreate=args.recreate,
            )
            return stats.as_dict()
    finally:
        await close_vector_repository()
        await close_db()


def main() -> int:
    stats = asyncio.run(run(parse_args()))
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
