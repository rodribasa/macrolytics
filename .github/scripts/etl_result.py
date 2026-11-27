"""Expose failed ETL names for the GitHub notification job."""

import json
import os

ETLS = {
    "etl_fx_uva": "FX and UVA",
    "etl_ipc": "IPC",
    "etl_wages": "Wages",
    "etl_basic_baskets": "Basic baskets",
    "etl_poverty": "Poverty",
    "etl_emae": "EMAE",
    "etl_pbi": "Quarterly GDP",
    "etl_trade": "Trade",
    "etl_fiscal": "Fiscal",
    "etl_confidence": "Consumer confidence",
    "etl_financial": "Financial sector",
}


def main():
    steps = json.loads(os.environ["ETL_STEPS"])
    failed = ", ".join(
        name for step, name in ETLS.items()
        if steps.get(step, {}).get("outcome") == "failure"
    )
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        output.write(f"failed_etls={failed}\n")
    if failed:
        print(f"::error title=Failed ETLs::{failed}")


if __name__ == "__main__":
    main()
