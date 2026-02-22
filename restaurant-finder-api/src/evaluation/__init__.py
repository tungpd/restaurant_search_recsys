"""
Local evaluation module for OSS runtime.
"""

from src.evaluation.client import EvaluationClient
from src.evaluation.on_demand import evaluate_session, run_on_demand_evaluation
from src.evaluation.online import OnlineEvaluationManager, setup_online_evaluation
from src.evaluation.runner import EvaluationRunner
from src.evaluation.test_cases import EvalTestCase, TestCategory, RESTAURANT_EVAL_CASES

__all__ = [
    "EvaluationClient",
    "EvaluationRunner",
    "evaluate_session",
    "run_on_demand_evaluation",
    "OnlineEvaluationManager",
    "setup_online_evaluation",
    "EvalTestCase",
    "TestCategory",
    "RESTAURANT_EVAL_CASES",
]
