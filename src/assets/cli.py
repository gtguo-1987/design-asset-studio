"""素材 CLI — 入库与试搜"""

from __future__ import annotations

import argparse
import json
import logging

from src.assets.indexer import AssetIndexer
from src.assets.retriever import AssetRetriever
from src.core.schemas import AssetType, LicenseType

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Design Asset Studio — 素材工具")
    sub = parser.add_subparsers(dest="command", required=True)

    idx = sub.add_parser("index", help="扫描 assets_library 并写入索引")
    idx.add_argument("--incremental", action="store_true", help="增量索引（骨架占位）")

    srch = sub.add_parser("search", help="试搜素材")
    srch.add_argument("query", help="检索描述")
    srch.add_argument("--type", default="image", choices=["image", "font", "theme"])
    srch.add_argument("--top-k", type=int, default=5)

    args = parser.parse_args()

    if args.command == "index":
        stats = AssetIndexer().index_all(incremental=args.incremental)
        print(json.dumps(stats, ensure_ascii=False, indent=2))
    elif args.command == "search":
        hits = AssetRetriever().search(
            args.query,
            asset_type=AssetType(args.type),
            top_k=args.top_k,
            license_filter=LicenseType.COMMERCIAL,
        )
        print(json.dumps([h.model_dump() for h in hits], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
