#!/usr/bin/env python3
"""
Fetch City of Vancouver Capital Plan data from the Open Data Portal API.
Outputs capital_data.js for the dashboard.
"""

import json
import urllib.request
import os

BASE_URL = "https://opendata.vancouver.ca/api/explore/v2.1/catalog/datasets"
OUTPUT = os.path.join(os.path.dirname(__file__), "capital_data.js")

# All capital plan datasets on the portal
DATASETS = {
    # Capital Plan allocations (4-year plans)
    "2019-2022-capital-plan-and-2021-budget-and-funding": {
        "label": "2019-2022 Capital Plan (2021 Budget)",
        "plan_period": "2019-2022",
        "budget_year": 2021,
        "cat_fields": ["service_category_1", "category", "subcategory", "capital_plan_program_project"],
        "plan_total_field": "2019_2022_capital_plan_adjusted_current",
    },
    "2023-2026-capital-plan-and-2023-capital-budget-with-proposed-four-year-capital-p": {
        "label": "2023-2026 Capital Plan (2023 Budget)",
        "plan_period": "2023-2026",
        "budget_year": 2023,
        "cat_fields": ["service_category_1", "service_category_2", "service_category_3", "project_program_name"],
        "plan_total_field": "2023_2026_revised_capital_plan",
    },
    "2023-2026-capital-plan-and-2024-capital-budget-with-proposed-four-year-capital-0": {
        "label": "2023-2026 Capital Plan (2024 Budget)",
        "plan_period": "2023-2026",
        "budget_year": 2024,
        "cat_fields": ["service_category_1", "service_category_2", "service_category_3", "project_program_name"],
        "plan_total_field": "2023_2026_revised_capital_plan",
    },
    "2023-2026-capital-plan-and-2025-capital-budget-with-proposed-four-year-capital-0": {
        "label": "2023-2026 Capital Plan (2025 Budget)",
        "plan_period": "2023-2026",
        "budget_year": 2025,
        "cat_fields": ["service_category_1", "service_category_2", "service_category_3", "project_program_name"],
        "plan_total_field": "2023_2026_revised_capital_plan",
    },
    # Multi-year capital project budgets with expenditure forecasts
    "2021-new-multi-year-capital-budget-requests-and-2021-capital-expenditure-budget": {
        "label": "2021 Capital Budget & Expenditure",
        "plan_period": "2019-2022",
        "budget_year": 2021,
        "cat_fields": ["service_category_1", "category", "subcategory", "project_program_name"],
        "plan_total_field": None,
    },
    "2022-new-multi-year-capital-budget-requests-and-2022-capital-expenditure-budget": {
        "label": "2022 Capital Budget & Expenditure",
        "plan_period": "2019-2022",
        "budget_year": 2022,
        "cat_fields": ["service_category_1", "category", "subcategory", "project_program_name"],
        "plan_total_field": None,
    },
    "2024-multi-year-capital-project-budget-requests-and-capital-expenditure-budget": {
        "label": "2024 Capital Budget & Expenditure",
        "plan_period": "2023-2026",
        "budget_year": 2024,
        "cat_fields": ["service_category_1", "service_category_2", "service_category_3", "project_program_name"],
        "plan_total_field": None,
    },
    "2025-multi-year-capital-project-budget-requests-and-capital-expenditure-budget": {
        "label": "2025 Capital Budget & Expenditure",
        "plan_period": "2023-2026",
        "budget_year": 2025,
        "cat_fields": ["service_category_1", "service_category_2", "service_category_3", "project_program_name"],
        "plan_total_field": None,
    },
}


def fetch_all_records(dataset_id):
    """Fetch all records from a dataset using pagination."""
    records = []
    offset = 0
    limit = 100
    while True:
        url = f"{BASE_URL}/{dataset_id}/records?limit={limit}&offset={offset}"
        print(f"  Fetching offset={offset}...")
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        batch = data.get("results", [])
        if not batch:
            break
        records.extend(batch)
        if len(batch) < limit:
            break
        offset += limit
    return records


def summarize_by_service_category(records, cat_fields):
    """Aggregate dollar amounts by service_category_1 (top-level)."""
    summary = {}
    for rec in records:
        cat1 = rec.get(cat_fields[0], "Unknown")
        if cat1 not in summary:
            summary[cat1] = {}
        for key, val in rec.items():
            if key in cat_fields:
                continue
            if isinstance(val, (int, float)) and val is not None:
                summary[cat1][key] = summary[cat1].get(key, 0) + val
    return summary


def build_capital_data():
    all_data = {}

    for dataset_id, meta in DATASETS.items():
        print(f"\nFetching: {meta['label']}")
        print(f"  Dataset: {dataset_id}")
        try:
            records = fetch_all_records(dataset_id)
        except Exception as e:
            print(f"  ERROR: {e}")
            continue
        print(f"  Got {len(records)} records")

        cat_fields = meta["cat_fields"]
        summary = summarize_by_service_category(records, cat_fields)

        all_data[dataset_id] = {
            "label": meta["label"],
            "plan_period": meta["plan_period"],
            "budget_year": meta["budget_year"],
            "record_count": len(records),
            "by_service_category": summary,
            "records": records,
        }

    # Build aggregated views for the dashboard

    # 1. Capital plan totals by service category across plan periods
    plan_summaries = {}  # plan_period -> budget_year -> {cat: total}
    for ds_id, ds in all_data.items():
        meta = DATASETS[ds_id]
        plan_total_field = meta.get("plan_total_field")
        if not plan_total_field:
            continue
        period = ds["plan_period"]
        byear = ds["budget_year"]
        if period not in plan_summaries:
            plan_summaries[period] = {}
        cat_totals = {}
        for cat, vals in ds["by_service_category"].items():
            cat_totals[cat] = vals.get(plan_total_field, 0)
        plan_summaries[period][byear] = cat_totals

    # 2. Annual capital expenditure by service category (from multi-year budget datasets)
    annual_expenditure = {}  # year -> {cat: amount}
    for ds_id, ds in all_data.items():
        for cat, vals in ds["by_service_category"].items():
            for field, amount in vals.items():
                # Look for annual expenditure fields
                year = None
                if "capital_expenditure_budget" in field or "capital_expenditure_budgets" in field:
                    # Extract year from field name
                    for y in range(2019, 2030):
                        if str(y) in field:
                            year = str(y)
                            break
                elif "capital_expenditure" in field and "forecast" in field:
                    for y in range(2019, 2030):
                        if str(y) in field:
                            year = str(y)
                            break
                if year and amount:
                    if year not in annual_expenditure:
                        annual_expenditure[year] = {}
                    annual_expenditure[year][cat] = annual_expenditure[year].get(cat, 0) + amount

    # 3. Get the latest capital plan breakdown (2025 budget version)
    latest_plan_id = "2023-2026-capital-plan-and-2025-capital-budget-with-proposed-four-year-capital-0"
    latest_plan = all_data.get(latest_plan_id, {})
    latest_by_cat = {}
    if latest_plan:
        for cat, vals in latest_plan.get("by_service_category", {}).items():
            latest_by_cat[cat] = {
                "original_plan": vals.get("2023_2026_original_capital_plan", 0),
                "revised_plan": vals.get("2023_2026_revised_capital_plan", 0),
                "approved_2023": vals.get("2023_2026_capital_plan_city_led_allocations_2023_approved_budget", 0),
                "approved_2024": vals.get("2023_2026_capital_plan_city_led_allocations_2024_approved_budget", 0),
                "budget_2025": vals.get("2023_2026_capital_plan_city_led_allocations_2025_budget", 0),
                "forecast_2026": vals.get("2023_2026_capital_plan_city_led_allocations_2026_forecast", 0),
            }

    # 4. Project-level detail for the latest plan
    latest_projects = []
    if latest_plan:
        for rec in latest_plan.get("records", []):
            proj = {
                "category": rec.get("service_category_1", ""),
                "subcategory": rec.get("service_category_2", ""),
                "detail": rec.get("service_category_3", ""),
                "project": rec.get("project_program_name", ""),
                "original_plan": rec.get("2023_2026_original_capital_plan", 0) or 0,
                "revised_plan": rec.get("2023_2026_revised_capital_plan", 0) or 0,
                "approved_2023": rec.get("2023_2026_capital_plan_city_led_allocations_2023_approved_budget", 0) or 0,
                "approved_2024": rec.get("2023_2026_capital_plan_city_led_allocations_2024_approved_budget", 0) or 0,
                "budget_2025": rec.get("2023_2026_capital_plan_city_led_allocations_2025_budget", 0) or 0,
                "forecast_2026": rec.get("2023_2026_capital_plan_city_led_allocations_2026_forecast", 0) or 0,
            }
            latest_projects.append(proj)

    output = {
        "plan_summaries": plan_summaries,
        "annual_expenditure": annual_expenditure,
        "latest_plan": {
            "period": "2023-2026",
            "budget_year": 2025,
            "by_category": latest_by_cat,
        },
        "projects": latest_projects,
        "metadata": {
            "source": "City of Vancouver Open Data Portal",
            "api": "https://opendata.vancouver.ca/api/explore/v2.1",
            "datasets": {ds_id: meta["label"] for ds_id, meta in DATASETS.items()},
            "amounts_unit": "CAD dollars",
            "notes": [
                "Capital plan amounts are in actual dollars (not thousands)",
                "Data fetched from City of Vancouver Open Data API",
            ],
        },
    }

    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write("// Auto-generated from City of Vancouver Open Data Portal API\n")
        f.write("// Capital Plan data - amounts in CAD dollars\n")
        f.write(f"const CAPITAL_DATA = {json.dumps(output, indent=2)};\n")

    print(f"\nWritten to {OUTPUT}")
    print(f"Service categories in latest plan: {list(latest_by_cat.keys())}")
    print(f"Annual expenditure years: {sorted(annual_expenditure.keys())}")
    print(f"Projects: {len(latest_projects)}")


if __name__ == "__main__":
    build_capital_data()
