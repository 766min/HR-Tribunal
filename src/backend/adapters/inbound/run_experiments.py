import argparse
import asyncio
import json

from src.backend.application.experiments import run_demo_experiments
from src.backend.adapters.outbound.fixed_model import FixedModel


async def run(args):
    model = FixedModel()
    report = await run_demo_experiments(model)
    report["model_source"] = "fixed"
    for row in report["debate"]:
        usage = row["usage"]
        if args.input_rate is not None and args.output_rate is not None:
            row["cost_usd"] = (usage.get("input_tokens", 0) * args.input_rate +
                               usage.get("output_tokens", 0) * args.output_rate) / 1_000_000
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-rate", type=float, help="USD per million input tokens")
    parser.add_argument("--output-rate", type=float, help="USD per million output tokens")
    args = parser.parse_args()
    if any(rate is not None and rate < 0 for rate in (args.input_rate, args.output_rate)):
        parser.error("Rates must be nonnegative")
    asyncio.run(run(args))
