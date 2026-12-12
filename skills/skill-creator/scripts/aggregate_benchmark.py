#!/usr/bin/env python3
"""
Aggregate individual run results into benchmark summary statistics.

Reads grading.json files from run directories and produces:
- run_summary with mean, stddev, min, max for each metric
- delta between with_skill and without_skill configurations

Usage:
    python aggregate_benchmark.py <benchmark_dir>

Example:
    python aggregate_benchmark.py benchmarks/2026-01-15T10-30-00/

The script supports two directory layouts:

    Workspace layout (from skill-creator iterations):
    <benchmark_dir>/
    └── eval-N/
        ├── with_skill/
        │   ├── run-1/grading.json
        │   └── run-2/grading.json
        └── without_skill/
            ├── run-1/grading.json
            └── run-2/grading.json

    Legacy layout (with runs/ subdirectory):
    <benchmark_dir>/
    └── runs/
        └── eval-N/
            ├── with_skill/
            │   └── run-1/grading.json
            └── without_skill/
                └── run-1/grading.json
"""

import argparse
import json
import math
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


MISMATCH_MESSAGE = "Delta unavailable: the compared configurations ran different evaluations."


def calculate_stats(values: list[float]) -> dict:
    """Calculate mean, stddev, min, max for a list of values."""
    if not values:
        return {"mean": 0.0, "stddev": 0.0, "min": 0.0, "max": 0.0}

    n = len(values)
    mean = sum(values) / n

    if n > 1:
        variance = sum((x - mean) ** 2 for x in values) / (n - 1)
        stddev = math.sqrt(variance)
    else:
        stddev = 0.0

    return {
        "mean": round(mean, 4),
        "stddev": round(stddev, 4),
        "min": round(min(values), 4),
        "max": round(max(values), 4)
    }


def load_run_results(benchmark_dir: Path) -> dict:
    """
    Load all run results from a benchmark directory.

    Returns dict keyed by config name (e.g. "with_skill"/"without_skill",
    or "new_skill"/"old_skill"), each containing a list of run results.
    """
    # Support both layouts: eval dirs directly under benchmark_dir, or under runs/
    runs_dir = benchmark_dir / "runs"
    if runs_dir.exists():
        search_dir = runs_dir
    elif list(benchmark_dir.glob("eval-*")):
        search_dir = benchmark_dir
    else:
        print(f"No eval directories found in {benchmark_dir} or {benchmark_dir / 'runs'}")
        return {}

    results: dict[str, list] = {}

    for eval_idx, eval_dir in enumerate(sorted(search_dir.glob("eval-*"))):
        metadata_path = eval_dir / "eval_metadata.json"
        eval_name = None
        if metadata_path.exists():
            try:
                with open(metadata_path) as mf:
                    metadata = json.load(mf)
                    eval_id = metadata.get("eval_id", eval_idx)
                    eval_name = metadata.get("eval_name")
            except (json.JSONDecodeError, OSError):
                eval_id = eval_idx
        else:
            try:
                eval_id = int(eval_dir.name.split("-")[1])
            except ValueError:
                eval_id = eval_idx

        # Discover config directories dynamically rather than hardcoding names
        for config_dir in sorted(eval_dir.iterdir()):
            if not config_dir.is_dir():
                continue
            # Skip non-config directories (inputs, outputs, etc.)
            if not list(config_dir.glob("run-*")):
                continue
            config = config_dir.name
            if config not in results:
                results[config] = []

            for run_dir in sorted(config_dir.glob("run-*")):
                run_number = int(run_dir.name.split("-")[1])
                grading_file = run_dir / "grading.json"

                if not grading_file.exists():
                    print(f"Warning: grading.json not found in {run_dir}")
                    continue

                try:
                    with open(grading_file) as f:
                        grading = json.load(f)
                except json.JSONDecodeError as e:
                    print(f"Warning: Invalid JSON in {grading_file}: {e}")
                    continue

                # Extract metrics
                result = {
                    "eval_id": eval_id,
                    "run_number": run_number,
                    "pass_rate": grading.get("summary", {}).get("pass_rate", 0.0),
                    "passed": grading.get("summary", {}).get("passed", 0),
                    "failed": grading.get("summary", {}).get("failed", 0),
                    "total": grading.get("summary", {}).get("total", 0),
                }

                if isinstance(eval_name, str) and eval_name.strip():
                    result["eval_name"] = eval_name

                # Read each metric independently; a reported zero is still a value.
                timing = grading.get("timing")
                if not isinstance(timing, dict):
                    timing = {}
                duration = timing.get("total_duration_seconds")
                tokens = timing.get("total_tokens")
                timing_file = run_dir / "timing.json"
                if (duration is None or tokens is None) and timing_file.exists():
                    try:
                        with open(timing_file) as tf:
                            timing_data = json.load(tf)
                        if isinstance(timing_data, dict):
                            if duration is None:
                                duration = timing_data.get("total_duration_seconds")
                            if tokens is None:
                                tokens = timing_data.get("total_tokens")
                    except json.JSONDecodeError:
                        pass

                metrics = grading.get("execution_metrics", {})
                result["time_seconds"] = 0.0 if duration is None else duration
                result["tokens"] = metrics.get("output_chars", 0) if tokens is None else tokens
                result["tool_calls"] = metrics.get("total_tool_calls", 0)
                result["errors"] = metrics.get("errors_encountered", 0)

                # Extract expectations — viewer requires fields: text, passed, evidence
                raw_expectations = grading.get("expectations", [])
                for exp in raw_expectations:
                    if "text" not in exp or "passed" not in exp:
                        print(f"Warning: expectation in {grading_file} missing required fields (text, passed, evidence): {exp}")
                result["expectations"] = raw_expectations

                # Extract notes from user_notes_summary
                notes_summary = grading.get("user_notes_summary", {})
                notes = []
                notes.extend(notes_summary.get("uncertainties", []))
                notes.extend(notes_summary.get("needs_review", []))
                notes.extend(notes_summary.get("workarounds", []))
                result["notes"] = notes

                results[config].append(result)

    return results


def aggregate_results(results: dict) -> tuple[dict, str | None]:
    """
    Aggregate run results into summary statistics.

    Return the run summary and an optional reason why delta is unavailable.
    """
    run_summary = {}
    configs = list(results)
    for comparison in (("with_skill", "without_skill"), ("new_skill", "old_skill")):
        if all(config in results for config in comparison) or (
            len(configs) == 1 and configs[0] in comparison
        ):
            configs = [*comparison, *(config for config in configs if config not in comparison)]
            break

    for config in configs:
        runs = results.get(config, [])

        if not runs:
            run_summary[config] = {}
            continue

        pass_rates = [r["pass_rate"] for r in runs]
        times = [r["time_seconds"] for r in runs]
        tokens = [r.get("tokens", 0) for r in runs]

        run_summary[config] = {
            "pass_rate": calculate_stats(pass_rates),
            "time_seconds": calculate_stats(times),
            "tokens": calculate_stats(tokens)
        }

    if len(configs) < 2:
        return run_summary, None

    primary = run_summary[configs[0]]
    baseline = run_summary[configs[1]]
    if not primary or not baseline:
        return run_summary, None

    primary_evals = {run["eval_id"] for run in results[configs[0]]}
    baseline_evals = {run["eval_id"] for run in results[configs[1]]}
    if primary_evals != baseline_evals:
        return run_summary, "different_evaluation_ids"

    delta_pass_rate = primary.get("pass_rate", {}).get("mean", 0) - baseline.get("pass_rate", {}).get("mean", 0)
    delta_time = primary.get("time_seconds", {}).get("mean", 0) - baseline.get("time_seconds", {}).get("mean", 0)
    delta_tokens = primary.get("tokens", {}).get("mean", 0) - baseline.get("tokens", {}).get("mean", 0)

    run_summary["delta"] = {
        "pass_rate": f"{delta_pass_rate:+.2f}",
        "time_seconds": f"{delta_time:+.1f}",
        "tokens": f"{delta_tokens:+.0f}"
    }

    return run_summary, None


def generate_benchmark(benchmark_dir: Path, skill_name: str = "", skill_path: str = "") -> dict:
    """
    Generate complete benchmark.json from run results.
    """
    results = load_run_results(benchmark_dir)
    run_summary, delta_unavailable_reason = aggregate_results(results)

    # Preserve configuration groups, with evaluations and attempts in numeric order.
    runs = []
    for config, config_runs in results.items():
        for result in sorted(config_runs, key=lambda run: (run["eval_id"], run["run_number"])):
            run = {
                "eval_id": result["eval_id"],
                "configuration": config,
                "run_number": result["run_number"],
                "result": {
                    "pass_rate": result["pass_rate"],
                    "passed": result["passed"],
                    "failed": result["failed"],
                    "total": result["total"],
                    "time_seconds": result["time_seconds"],
                    "tokens": result.get("tokens", 0),
                    "tool_calls": result.get("tool_calls", 0),
                    "errors": result.get("errors", 0)
                },
                "expectations": result["expectations"],
                "notes": result["notes"]
            }
            if "eval_name" in result:
                run["eval_name"] = result["eval_name"]
            runs.append(run)

    eval_ids = sorted({run["eval_id"] for run in runs})
    run_counts = Counter((run["eval_id"], run["configuration"]) for run in runs)
    counts = set(run_counts.values())
    if not runs:
        runs_per_configuration = 0
    elif len(counts) == 1 and len(run_counts) == len(eval_ids) * len(results):
        runs_per_configuration = counts.pop()
    else:
        runs_per_configuration = None

    benchmark = {
        "metadata": {
            "skill_name": skill_name or "<skill-name>",
            "skill_path": skill_path or "<path/to/skill>",
            "executor_model": "<model-name>",
            "analyzer_model": "<model-name>",
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "evals_run": eval_ids,
            "runs_per_configuration": runs_per_configuration
        },
        "runs": runs,
        "run_summary": run_summary,
        "notes": []  # To be filled by analyzer
    }

    if delta_unavailable_reason is not None:
        benchmark["metadata"]["delta_unavailable_reason"] = delta_unavailable_reason

    return benchmark


def generate_markdown(benchmark: dict) -> str:
    """Generate human-readable benchmark.md from benchmark data."""
    metadata = benchmark["metadata"]
    run_summary = benchmark["run_summary"]

    # Determine config names (excluding "delta")
    configs = [k for k in run_summary if k != "delta"]
    config_a = configs[0] if len(configs) >= 1 else "config_a"
    config_b = configs[1] if len(configs) >= 2 else "config_b"
    label_a = config_a.replace("_", " ").title()
    label_b = config_b.replace("_", " ").title()
    count = metadata["runs_per_configuration"]
    if count is None:
        run_count_label = "run counts vary by evaluation and configuration"
    else:
        unit = "run" if count == 1 else "runs"
        run_count_label = f"{count} {unit} each per configuration"

    lines = [
        f"# Skill Benchmark: {metadata['skill_name']}",
        "",
        f"**Model**: {metadata['executor_model']}",
        f"**Date**: {metadata['timestamp']}",
        f"**Evals**: {', '.join(map(str, metadata['evals_run'])) or 'none'} ({run_count_label})",
        "",
        "## Summary",
        "",
        f"| Metric | {label_a} | {label_b} | Delta |",
        "|--------|------------|---------------|-------|",
    ]

    a_summary = run_summary.get(config_a, {})
    b_summary = run_summary.get(config_b, {})
    delta = run_summary.get("delta", {})

    def format_stat(summary: dict, key: str, scale: int, precision: int, suffix: str) -> str:
        stat = summary.get(key)
        if stat is None:
            return "—"
        return f"{stat['mean'] * scale:.{precision}f}{suffix} ± {stat['stddev'] * scale:.{precision}f}{suffix}"

    for label, key, scale, precision, suffix in (
        ("Pass Rate", "pass_rate", 100, 0, "%"),
        ("Time", "time_seconds", 1, 1, "s"),
        ("Tokens", "tokens", 1, 0, ""),
    ):
        a = format_stat(a_summary, key, scale, precision, suffix)
        b = format_stat(b_summary, key, scale, precision, suffix)
        difference = delta.get(key)
        formatted_delta = ("—" if difference is None else difference + ("s" if suffix == "s" else ""))
        lines.append(f"| {label} | {a} | {b} | {formatted_delta} |")

    if metadata.get("delta_unavailable_reason") == "different_evaluation_ids":
        lines.extend(["", MISMATCH_MESSAGE])

    # Notes section
    if benchmark.get("notes"):
        lines.extend([
            "",
            "## Notes",
            ""
        ])
        for note in benchmark["notes"]:
            lines.append(f"- {note}")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Aggregate benchmark run results into summary statistics"
    )
    parser.add_argument(
        "benchmark_dir",
        type=Path,
        help="Path to the benchmark directory"
    )
    parser.add_argument(
        "--skill-name",
        default="",
        help="Name of the skill being benchmarked"
    )
    parser.add_argument(
        "--skill-path",
        default="",
        help="Path to the skill being benchmarked"
    )
    parser.add_argument(
        "--output", "-o",
        type=Path,
        help="Output path for benchmark.json (default: <benchmark_dir>/benchmark.json)"
    )

    args = parser.parse_args()

    if not args.benchmark_dir.exists():
        print(f"Directory not found: {args.benchmark_dir}")
        sys.exit(1)

    # Generate benchmark
    benchmark = generate_benchmark(args.benchmark_dir, args.skill_name, args.skill_path)

    # Determine output paths
    output_json = args.output or (args.benchmark_dir / "benchmark.json")
    output_md = output_json.with_suffix(".md")

    # Write benchmark.json
    with open(output_json, "w") as f:
        json.dump(benchmark, f, indent=2)
    print(f"Generated: {output_json}")

    # Write benchmark.md
    markdown = generate_markdown(benchmark)
    with open(output_md, "w") as f:
        f.write(markdown)
    print(f"Generated: {output_md}")

    # Print summary
    run_summary = benchmark["run_summary"]
    configs = [k for k in run_summary if k != "delta"]
    delta = run_summary.get("delta", {})

    print(f"\nSummary:")
    for config in configs:
        pass_rate = run_summary[config].get("pass_rate")
        label = config.replace("_", " ").title()
        value = f"{pass_rate['mean'] * 100:.1f}% pass rate" if pass_rate else "unavailable"
        print(f"  {label}: {value}")
    print(f"  Delta:         {delta.get('pass_rate', '—')}")
    if benchmark["metadata"].get("delta_unavailable_reason") == "different_evaluation_ids":
        print(f"  {MISMATCH_MESSAGE}")


if __name__ == "__main__":
    main()
