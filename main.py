"""CLI entrypoint for PolicyGraph Sentinel Module 1: AI-Based Policy Extraction."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

from extraction.policy_extractor import (
    ExtractorConfig,
    PolicyExtractionError,
    PolicyExtractor,
)
from schemas.policy_schema import PolicyDocumentInput, PolicyInputMetadata


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="PolicyGraph Sentinel — Module 1: AI-Based Policy Extraction"
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/sample_policy.txt"),
        help="Path to plain-text policy file (default: data/sample_policy.txt).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write the extracted JSON output.",
    )
    parser.add_argument("--policy-id", default=None, help="Optional policy ID metadata hint.")
    parser.add_argument("--payer-name", default=None, help="Optional payer name metadata hint.")
    parser.add_argument("--policy-title", default=None, help="Optional policy title hint.")
    parser.add_argument("--procedure-name", default=None, help="Optional procedure name hint.")
    parser.add_argument("--policy-version", default=None, help="Optional policy version hint.")
    parser.add_argument("--effective-date", default=None, help="Optional effective date hint.")
    parser.add_argument(
        "--source-doc",
        default=None,
        help="Optional source document name hint (defaults to input filename).",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Override GROQ_MODEL from environment.",
    )
    parser.add_argument(
        "--env-file",
        default=".env",
        help="Path to .env file (default: .env).",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)

    if not args.input.exists():
        print(f"Error: Input file not found: {args.input}", file=sys.stderr)
        return 1

    raw_text = args.input.read_text(encoding="utf-8")
    source_doc = args.source_doc or args.input.name

    input_metadata = PolicyInputMetadata(
        policy_id=args.policy_id,
        payer_name=args.payer_name,
        policy_title=args.policy_title,
        procedure_name=args.procedure_name,
        policy_version=args.policy_version,
        effective_date=args.effective_date,
        source_document_name=source_doc,
    )
    policy_input = PolicyDocumentInput(metadata=input_metadata, raw_text=raw_text)

    try:
        env_path = args.env_file if Path(args.env_file).exists() else None
        config = ExtractorConfig.from_env(env_file=env_path)
        if args.model:
            config = ExtractorConfig(
                api_key=config.api_key,
                model=args.model,
                temperature=config.temperature,
                response_format_mode=config.response_format_mode,
                max_retries=config.max_retries,
                timeout_seconds=config.timeout_seconds,
                max_tokens=config.max_tokens,
                backoff_base_seconds=config.backoff_base_seconds,
            )

        extractor = PolicyExtractor(config=config)
        extracted = extractor.extract(policy_input)
    except PolicyExtractionError as exc:
        print(f"Extraction failed: {exc}", file=sys.stderr)
        return 1

    output_json = extracted.model_dump_json(indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output_json, encoding="utf-8")
        print(f"Extracted policy JSON written to: {args.output}")
    else:
        print(output_json)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
