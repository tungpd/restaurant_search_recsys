"""
On-demand evaluation runner for OSS runtime.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger

from src.config import settings
from src.evaluation.client import (
    AggregatedMetrics,
    BUILTIN_EVALUATORS,
    EvaluationClient,
    EvaluationResult,
)


DEFAULT_EVALUATORS = BUILTIN_EVALUATORS.copy()


async def evaluate_session(
    agent_id: str,
    session_id: str,
    evaluators: Optional[list[str]] = None,
    create_custom_evaluators: bool = False,
    output_dir: Optional[str] = None,
    records: Optional[list[dict]] = None,
) -> tuple[list[EvaluationResult], AggregatedMetrics]:
    client = EvaluationClient()
    eval_list = evaluators or DEFAULT_EVALUATORS.copy()

    if create_custom_evaluators:
        custom_ids = client.create_all_custom_evaluators()
        eval_list.extend(custom_ids.values())

    output_path = None
    if output_dir:
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = str(Path(output_dir) / f"eval_{session_id}_{ts}.json")

    results = client.run_evaluation(
        agent_id=agent_id,
        session_id=session_id,
        evaluators=eval_list,
        output_path=output_path,
        records=records,
    )
    metrics = client.aggregate_results(results=results, session_id=session_id, agent_id=agent_id)
    return results, metrics


async def run_on_demand_evaluation(
    session_id: str,
    agent_id: Optional[str] = None,
    evaluators: Optional[list[str]] = None,
    include_custom: bool = True,
    output_dir: str = "evaluation_results",
    records: Optional[list[dict]] = None,
) -> dict:
    agent_id = agent_id or settings.AGENT_ID or "local-agent"
    results, metrics = await evaluate_session(
        agent_id=agent_id,
        session_id=session_id,
        evaluators=evaluators,
        create_custom_evaluators=include_custom,
        output_dir=output_dir,
        records=records,
    )
    return {
        "session_id": session_id,
        "agent_id": agent_id,
        "timestamp": datetime.now().isoformat(),
        "summary": {
            "total_evaluations": metrics.total_evaluations,
            "average_scores": metrics.average_scores,
            "pass_rates": metrics.pass_rates,
        },
        "results": [
            {
                "evaluator": r.evaluator_name,
                "value": r.value,
                "label": r.label,
                "explanation": r.explanation,
            }
            for r in results
        ],
    }


def print_evaluation_report(results: list[EvaluationResult], metrics: AggregatedMetrics) -> None:
    print("\n" + "=" * 70)
    print("RESTAURANT FINDER - LOCAL EVALUATION REPORT")
    print("=" * 70)
    print(f"Session ID: {metrics.session_id}")
    print(f"Agent ID:   {metrics.agent_id}")
    print(f"Total Evaluations: {metrics.total_evaluations}")
    print("-" * 70)
    print(f"{'Evaluator':<36} {'Avg Score':>10} {'Pass Rate':>12}")
    print("-" * 70)
    for name, avg in sorted(metrics.average_scores.items()):
        pass_rate = metrics.pass_rates.get(name, 0)
        print(f"{name:<36} {avg:>10.2f} {pass_rate:>11.1%}")

    print("\nDetails:")
    for result in results:
        print(f"- {result.evaluator_name}: {result.value:.2f} ({result.label})")
        if result.explanation:
            print(f"  {result.explanation}")


def save_results_json(
    results: list[EvaluationResult],
    metrics: AggregatedMetrics,
    output_path: str,
) -> None:
    payload = {
        "timestamp": datetime.now().isoformat(),
        "session_id": metrics.session_id,
        "agent_id": metrics.agent_id,
        "summary": {
            "total_evaluations": metrics.total_evaluations,
            "average_scores": metrics.average_scores,
            "pass_rates": metrics.pass_rates,
        },
        "results": [
            {
                "evaluator_id": r.evaluator_id,
                "evaluator_name": r.evaluator_name,
                "value": r.value,
                "label": r.label,
                "explanation": r.explanation,
                "timestamp": r.timestamp.isoformat(),
            }
            for r in results
        ],
    }
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    logger.info(f"Saved evaluation results: {output_path}")


async def main():
    parser = argparse.ArgumentParser(description="Run local on-demand evaluation")
    parser.add_argument("--session-id", required=True)
    parser.add_argument("--agent-id", default=None)
    parser.add_argument("--evaluators", nargs="+", default=None)
    parser.add_argument("--create-custom", action="store_true")
    parser.add_argument("--output-dir", default="evaluation_results")
    parser.add_argument("--records-file", default=None, help="Path to JSON records with prompt/response pairs")
    parser.add_argument("--list-evaluators", action="store_true")
    args = parser.parse_args()

    if args.list_evaluators:
        evaluators = EvaluationClient().list_evaluators()
        print(json.dumps(evaluators, indent=2))
        return

    records = None
    if args.records_file:
        records = json.loads(Path(args.records_file).read_text(encoding="utf-8"))

    results, metrics = await evaluate_session(
        agent_id=args.agent_id or "local-agent",
        session_id=args.session_id,
        evaluators=args.evaluators,
        create_custom_evaluators=args.create_custom,
        output_dir=args.output_dir,
        records=records,
    )
    print_evaluation_report(results, metrics)


if __name__ == "__main__":
    asyncio.run(main())
