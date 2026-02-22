"""
Comprehensive local evaluation runner.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

import httpx
from loguru import logger

from src.config import settings
from src.evaluation.on_demand import (
    DEFAULT_EVALUATORS,
    evaluate_session,
    print_evaluation_report,
)
from src.evaluation.test_cases import (
    EvalTestCase,
    RESTAURANT_EVAL_CASES,
    TestCategory,
    get_test_cases_by_category,
)


class EvaluationRunner:
    def __init__(
        self,
        agent_id: str = "local-agent",
        agent_api_url: Optional[str] = None,
    ):
        self.agent_id = agent_id
        self.agent_api_url = agent_api_url or settings.AGENT_API_URL

    async def invoke_agent(self, prompt: str, session_id: Optional[str] = None) -> dict:
        session_id = session_id or str(uuid.uuid4())
        payload = {
            "prompt": prompt,
            "conversation_id": session_id,
            "customer_name": "EvalRunner",
        }

        try:
            timeout = httpx.Timeout(timeout=120)
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream("POST", self.agent_api_url, json=payload) as response:
                    response.raise_for_status()
                    chunks = []
                    async for line in response.aiter_lines():
                        if not line or not line.startswith("data: "):
                            continue
                        data = line[6:]
                        try:
                            payload_obj = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(payload_obj, dict) and "chunk" in payload_obj:
                            chunks.append(str(payload_obj["chunk"]))
                    return {
                        "session_id": session_id,
                        "prompt": prompt,
                        "response": "".join(chunks),
                        "success": True,
                    }
        except Exception as exc:
            logger.error(f"Agent invocation failed: {exc}")
            return {
                "session_id": session_id,
                "prompt": prompt,
                "response": "",
                "success": False,
                "error": str(exc),
            }

    async def run_test_cases(
        self,
        test_cases: list[EvalTestCase],
        session_id: Optional[str] = None,
    ) -> tuple[str, list[dict]]:
        session_id = session_id or f"eval-{uuid.uuid4()}"
        results = []
        for index, test_case in enumerate(test_cases, start=1):
            logger.info(f"[{index}/{len(test_cases)}] {test_case.id}")
            result = await self.invoke_agent(prompt=test_case.prompt, session_id=session_id)
            result["test_case"] = {
                "id": test_case.id,
                "category": test_case.category.value,
                "expected_behavior": test_case.expected_behavior,
                "expected_tools": test_case.expected_tools,
            }
            results.append(result)
        return session_id, results

    async def run_evaluation(
        self,
        categories: Optional[list[TestCategory]] = None,
        test_cases: Optional[list[EvalTestCase]] = None,
        evaluators: Optional[list[str]] = None,
        create_custom_evaluators: bool = False,
        output_dir: str = "evaluation_results",
    ) -> dict:
        if test_cases is None:
            if categories:
                test_cases = []
                for cat in categories:
                    test_cases.extend(get_test_cases_by_category(cat))
            else:
                test_cases = RESTAURANT_EVAL_CASES

        session_id, invocation_results = await self.run_test_cases(test_cases)

        records = [
            {"prompt": item["prompt"], "response": item.get("response", "")}
            for item in invocation_results
            if item.get("success")
        ]
        eval_results, metrics = await evaluate_session(
            agent_id=self.agent_id,
            session_id=session_id,
            evaluators=evaluators or DEFAULT_EVALUATORS,
            create_custom_evaluators=create_custom_evaluators,
            output_dir=output_dir,
            records=records,
        )

        Path(output_dir).mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        summary = {
            "evaluation_id": f"eval_{ts}",
            "timestamp": datetime.now().isoformat(),
            "agent_id": self.agent_id,
            "session_id": session_id,
            "test_summary": {
                "total_test_cases": len(test_cases),
                "successful_invocations": sum(1 for r in invocation_results if r["success"]),
                "failed_invocations": sum(1 for r in invocation_results if not r["success"]),
                "categories": sorted({tc.category.value for tc in test_cases}),
            },
            "evaluation_summary": {
                "total_evaluations": metrics.total_evaluations,
                "average_scores": metrics.average_scores,
                "pass_rates": metrics.pass_rates,
            },
            "invocation_results": invocation_results,
            "evaluation_results": [
                {
                    "evaluator": r.evaluator_name,
                    "value": r.value,
                    "label": r.label,
                    "explanation": r.explanation,
                }
                for r in eval_results
            ],
        }
        (Path(output_dir) / f"comprehensive_eval_{ts}.json").write_text(
            json.dumps(summary, indent=2),
            encoding="utf-8",
        )
        return summary

    async def run_full_evaluation(self, create_custom_evaluators: bool = False, output_dir: str = "evaluation_results") -> dict:
        return await self.run_evaluation(
            categories=None,
            create_custom_evaluators=create_custom_evaluators,
            output_dir=output_dir,
        )


def print_comprehensive_report(results: dict) -> None:
    print("\n" + "=" * 70)
    print("RESTAURANT FINDER - COMPREHENSIVE LOCAL EVALUATION REPORT")
    print("=" * 70)
    print(f"Evaluation ID: {results.get('evaluation_id')}")
    print(f"Timestamp:     {results.get('timestamp')}")
    print(f"Agent ID:      {results.get('agent_id')}")
    print(f"Session ID:    {results.get('session_id')}")
    print("-" * 70)
    print(json.dumps(results.get("evaluation_summary", {}), indent=2))


async def main():
    parser = argparse.ArgumentParser(description="Run local comprehensive evaluation")
    parser.add_argument("--agent-id", default="local-agent")
    parser.add_argument("--agent-api-url", default=None)
    parser.add_argument("--categories", nargs="+", choices=[c.value for c in TestCategory], default=None)
    parser.add_argument("--create-custom", action="store_true")
    parser.add_argument("--output-dir", default="evaluation_results")
    parser.add_argument("--session-id", default=None, help="Reserved for compatibility")
    parser.add_argument("--list-categories", action="store_true")
    parser.add_argument("--list-test-cases", action="store_true")
    args = parser.parse_args()

    if args.list_categories:
        for cat in TestCategory:
            print(f"{cat.value}: {len(get_test_cases_by_category(cat))}")
        return

    if args.list_test_cases:
        for tc in RESTAURANT_EVAL_CASES:
            print(f"[{tc.id}] ({tc.category.value}) {tc.prompt}")
        return

    categories = [TestCategory(value) for value in args.categories] if args.categories else None
    runner = EvaluationRunner(agent_id=args.agent_id, agent_api_url=args.agent_api_url)
    results = await runner.run_evaluation(
        categories=categories,
        create_custom_evaluators=args.create_custom,
        output_dir=args.output_dir,
    )
    print_comprehensive_report(results)


if __name__ == "__main__":
    asyncio.run(main())
