"""Replay lexicon definition baselines or collect fresh candidates for editorial review."""

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path
from uuid import uuid4

from tsz_agent.config import Settings
from tsz_agent.supervisor.lexicon import Definition, Proposals, Scope, View, validate_rows
from tsz_agent.supervisor.workflow import DICTIONARIES, fetch_dictionaries, infer


async def evaluate(live: bool, case_ids: list[str]) -> None:
    suite = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))
    unknown = set(case_ids) - {case["id"] for case in suite["cases"]}
    if unknown:
        raise SystemExit(f"Unknown case IDs: {', '.join(sorted(unknown))}")
    settings = Settings() if live else None
    if settings is not None and not settings.deepseek_api_key:
        raise SystemExit("Missing DEEPSEEK_API_KEY")

    for case in suite["cases"]:
        if case_ids and case["id"] not in case_ids:
            continue
        positions = list(dict.fromkeys(sense["pos"] for sense in case["senses"]))
        scope = Scope(
            run_id=uuid4(),
            entry_id=uuid4(),
            actor_id=uuid4(),
            base_revision=1,
            snapshot_id="0" * 64,
            headword=case["headword"],
            target=case["target"],
            medium=suite["medium"],
            sections=["definitions"],
            senses=case["senses"],
            existing_pos=positions,
            examples=case["examples"],
            catalog={pos: ["base"] for pos in positions},
        )
        proposals = Proposals()
        baseline = case["baseline"]
        if settings is None:
            definitions = [
                Definition.model_validate(row).model_dump() for row in baseline["definitions"]
            ]
            sources = baseline["sources"]
            usage = None
        else:
            materials = await fetch_dictionaries(settings, scope.headword, tuple(DICTIONARIES))
            view = View(
                run_id=scope.run_id,
                base_revision=scope.base_revision,
                snapshot_id=scope.snapshot_id,
                done=False,
                steps=[],
                proposals=proposals,
                sources=materials,
            )
            raw, usage = await infer(settings, scope, "definitions", view)
            definitions = validate_rows("definitions", raw, scope, proposals, materials)
            sources = [source.source for source in materials if source.status == "found"]
        expected = Counter(case["expected_indexes"])
        actual = Counter(row["sense"] for row in definitions)
        print(
            json.dumps(
                {
                    "id": case["id"],
                    "mode": "live" if live else "baseline",
                    "sources": sources,
                    "baseline_agent_sha": baseline.get("agent_sha", suite["baseline_agent_sha"]),
                    "missing_indexes": sorted((expected - actual).elements()),
                    "unexpected_indexes": sorted((actual - expected).elements()),
                    "definitions": definitions,
                    "rubric": case["rubric"],
                    "usage": usage,
                },
                ensure_ascii=False,
            )
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="allow one DeepSeek call per selected case"
    )
    parser.add_argument("--case", action="append", default=[], help="evaluate only this case ID")
    args = parser.parse_args()
    asyncio.run(evaluate(args.live, args.case))


if __name__ == "__main__":
    main()
