# Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved.
# SPDX-License-Identifier: MIT-0

"""Analyze token usage, cost, and time metrics from evaluation results.

This script reads existing evaluation results and generates a detailed analysis
of token usage, cost, and response time metrics across models and test cases.

Usage:
    cd packages/virtual-assistant
    uv run python eval/analyze_metrics.py [results_dir]

    # Analyze latest results
    uv run python eval/analyze_metrics.py

    # Analyze specific results
    uv run python eval/analyze_metrics.py eval/results/20260224_185245
"""

import json
import sys
from pathlib import Path
from typing import Any

from model_set import logged_model_id

EVALUATORS = ["OutputEvaluator", "TrajectoryEvaluator", "GoalSuccessRate", "ConversationOutcome"]


def analyze_results(results_dir: Path) -> dict[str, Any]:
    """Analyze evaluation results and calculate metrics.

    Args:
        results_dir: Directory containing evaluation results

    Returns:
        Dictionary with analysis results
    """
    analysis: dict[str, Any] = {}

    # Find all result files
    result_files = list(results_dir.glob("*.json"))
    conversation_files = [f for f in result_files if "_conversations" in f.name]

    if not conversation_files:
        print(f"No conversation log files found in {results_dir}")
        return analysis

    for conv_file in conversation_files:
        model_id = logged_model_id(conv_file)

        with open(conv_file) as f:
            logs = json.load(f)

        # Analyze each test case
        cases: list[dict] = []
        total_input_tokens = 0
        total_output_tokens = 0
        total_time = 0.0
        total_turns = 0

        for case_name, case_data in logs.items():
            case_analysis: dict[str, Any] = {
                "name": case_name,
                "type": "multi_turn" if "turn_metrics" in case_data else "single_turn",
            }

            if "turn_metrics" in case_data:
                # Multi-turn case - aggregate turn metrics
                turn_metrics = case_data["turn_metrics"]
                case_input = sum(t["token_usage"]["input_tokens"] for t in turn_metrics)
                case_output = sum(t["token_usage"]["output_tokens"] for t in turn_metrics)
                case_time = sum(t["elapsed_seconds"] for t in turn_metrics)
                case_turns = len(turn_metrics)

                case_analysis.update(
                    {
                        "turns": case_turns,
                        "total_time_seconds": round(case_time, 2),
                        "avg_time_per_turn": round(case_time / case_turns, 2),
                        "input_tokens": case_input,
                        "output_tokens": case_output,
                        "total_tokens": case_input + case_output,
                        "avg_tokens_per_turn": round((case_input + case_output) / case_turns, 1),
                        "cost_usd": round(sum(t["cost_usd"] for t in turn_metrics), 6),
                        "turn_details": turn_metrics,
                    }
                )

                total_turns += case_turns
            else:
                # Single-turn case
                usage = case_data.get("token_usage", {})
                case_input = usage.get("input_tokens", 0)
                case_output = usage.get("output_tokens", 0)
                case_time = case_data.get("elapsed_seconds", 0)

                case_analysis.update(
                    {
                        "turns": 1,
                        "total_time_seconds": case_time,
                        "input_tokens": case_input,
                        "output_tokens": case_output,
                        "total_tokens": case_input + case_output,
                        "cost_usd": case_data.get("cost_usd", 0.0),
                    }
                )

                total_turns += 1

            total_input_tokens += case_analysis["input_tokens"]
            total_output_tokens += case_analysis["output_tokens"]
            total_time += case_analysis["total_time_seconds"]
            cases.append(case_analysis)

        # Calculate model-level aggregates
        total_cost = sum(case["cost_usd"] for case in cases)

        analysis[model_id] = {
            "total_cases": len(cases),
            "total_turns": total_turns,
            "total_time_seconds": round(total_time, 2),
            "avg_time_per_turn": round(total_time / total_turns, 3) if total_turns > 0 else 0,
            "total_input_tokens": total_input_tokens,
            "total_output_tokens": total_output_tokens,
            "total_tokens": total_input_tokens + total_output_tokens,
            "avg_tokens_per_turn": round((total_input_tokens + total_output_tokens) / total_turns, 1)
            if total_turns > 0
            else 0,
            "total_cost_usd": round(total_cost, 6),
            "avg_cost_per_turn": round(total_cost / total_turns, 6) if total_turns > 0 else 0,
            "cases": cases,
        }

    return analysis


def print_scores(summary: dict[str, Any]) -> None:
    """Print each evaluator's score per model: the judges' average, then each judge."""
    print("\n" + "=" * 120)
    print("SCORES (average of the judges, then per judge)")
    print("=" * 120)
    print(f"\n{'Model / judge':<50} " + " ".join(f"{name:>20}" for name in EVALUATORS))
    print("-" * 120)

    def row(label: str, scores: list[float | None]) -> None:
        print(f"{label:<50} " + " ".join(f"{'N/A' if s is None else f'{s:.2f}':>20}" for s in scores))

    for model_id, evaluators in sorted(summary.items()):
        row(model_id, [evaluators.get(name, {}).get("overall_score") for name in EVALUATORS])
        judges = sorted({judge for name in EVALUATORS for judge in evaluators.get(name, {}).get("judges", {})})
        for judge in judges:
            row(
                f"  {judge}",
                [evaluators.get(name, {}).get("judges", {}).get(judge, {}).get("overall_score") for name in EVALUATORS],
            )

    for model_id, evaluators in sorted(summary.items()):
        for error in evaluators.get("errors", []):
            print(f"\nERROR {model_id}: {error}")


def print_analysis(analysis: dict[str, Any]) -> None:
    """Print formatted analysis results."""

    print("\n" + "=" * 120)
    print("TOKEN USAGE, COST & PERFORMANCE ANALYSIS")
    print("=" * 120)

    # Summary table
    print(f"\n{'Model':<50} {'Turns':>7} {'Avg Time':>10} {'Avg Tokens':>12} {'Total Cost':>12}")
    print("-" * 120)

    for model_id, metrics in sorted(analysis.items()):
        print(
            f"{model_id:<50} "
            f"{metrics['total_turns']:>7} "
            f"{metrics['avg_time_per_turn']:>9.2f}s "
            f"{metrics['avg_tokens_per_turn']:>11.1f} "
            f"${metrics['total_cost_usd']:>10.6f}"
        )

    print("=" * 120)

    # Detailed per-case breakdown
    print("\n" + "=" * 120)
    print("PER-CASE BREAKDOWN")
    print("=" * 120)

    for model_id, metrics in sorted(analysis.items()):
        print(f"\n{model_id}")
        print("-" * 120)
        print(f"{'Case':<30} {'Type':>12} {'Turns':>7} {'Time':>10} {'Tokens':>10} {'Cost':>12}")
        print("-" * 120)

        for case in metrics["cases"]:
            print(
                f"{case['name']:<30} "
                f"{case['type']:>12} "
                f"{case['turns']:>7} "
                f"{case['total_time_seconds']:>9.2f}s "
                f"{case['total_tokens']:>10} "
                f"${case['cost_usd']:>10.6f}"
            )

        print("-" * 120)
        print(
            f"{'TOTAL':<30} "
            f"{'':<12} "
            f"{metrics['total_turns']:>7} "
            f"{metrics['total_time_seconds']:>9.2f}s "
            f"{metrics['total_tokens']:>10} "
            f"${metrics['total_cost_usd']:>10.6f}"
        )

    print("\n" + "=" * 120)


def main():
    """Main entry point."""
    eval_dir = Path(__file__).parent

    # Determine results directory
    if len(sys.argv) > 1:
        results_dir = Path(sys.argv[1])
    else:
        # Use latest results
        results_dirs = sorted((eval_dir / "results").glob("*"), reverse=True)
        if not results_dirs:
            print("No results found in eval/results/")
            sys.exit(1)
        results_dir = results_dirs[0]

    if not results_dir.exists():
        print(f"Results directory not found: {results_dir}")
        sys.exit(1)

    print(f"Analyzing results from: {results_dir}")

    # Analyze results
    analysis = analyze_results(results_dir)

    summary_file = results_dir / "summary.json"
    summary = json.loads(summary_file.read_text()) if summary_file.exists() else {}

    if not analysis and not summary:
        print("No data to analyze")
        sys.exit(1)

    # Print analysis
    if analysis:
        print_analysis(analysis)
    if summary:
        print_scores(summary)

    # Save detailed analysis
    output_file = results_dir / "metrics_analysis.json"
    with open(output_file, "w") as f:
        json.dump(analysis, f, indent=2)

    print(f"\nDetailed analysis saved to: {output_file}")


if __name__ == "__main__":
    main()
