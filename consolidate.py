#!/usr/bin/env python3
"""
Consolidate all City of Vancouver AFR JSON extracts into a single dataset
for the interactive dashboard. Merges overlapping 5-year review windows
and statement of operations data, preferring the most recent report's values.
"""

import json
import glob
import os

DATA_DIR = os.path.expanduser("~/OneDrive - Greater Vancouver Board of Trade/Economic Data/City of Vancouver")
OUTPUT = os.path.join(os.path.dirname(__file__), "data.js")

def count_tiny_values(data):
    """Count suspiciously tiny values (<100) in five_year_review sections
    where values should be in the thousands or more."""
    count = 0
    fyr = data.get("five_year_review", {})
    for section_name in ['revenues_5yr', 'expenses_by_dept', 'expenses_by_object',
                         'financial_assets', 'liabilities', 'net_position',
                         'long_term_debt', 'population', 'capital_additions']:
        section = fyr.get(section_name, {})
        for key, vals in section.items():
            for y, v in vals.items():
                if v is not None and 0 < abs(v) < 100:
                    count += 1
    return count


def load_all_jsons():
    """Load all JSON files, sorted by report year ascending.
    Skips files with excessive parsing artifacts (>20 tiny values)."""
    files = glob.glob(os.path.join(DATA_DIR, "*.json"))
    reports = []
    for f in files:
        with open(f, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        year = data.get("metadata", {}).get("report_year")
        if not year:
            continue
        bad = count_tiny_values(data)
        if bad > 20:
            print(f"  SKIPPING {os.path.basename(f)} (report_year={year}): {bad} suspicious tiny values")
            continue
        reports.append((year, data))
    reports.sort(key=lambda x: x[0])
    return reports


def merge_year_dicts(target, source, report_year, provenance):
    """Merge {year: value} dicts. Later reports are preferred (restated figures),
    but reject tiny values (<100) replacing large ones (>1000) as parse artifacts."""
    for year, val in source.items():
        if val is None:
            continue
        existing = target.get(year)
        # Reject tiny values when existing is large (obvious parse error)
        if existing is not None and abs(existing) > 1000 and abs(val) < 100:
            continue
        target[year] = val
        provenance[year] = report_year


def build_consolidated():
    reports = load_all_jsons()
    print(f"Loaded {len(reports)} reports")

    # Containers for merged data keyed by metric -> {year: value}
    # Each also has a parallel provenance dict tracking which report_year provided each value
    revenues = {}
    revenues_prov = {}
    expenses_by_dept = {}
    expenses_by_dept_prov = {}
    expenses_by_object = {}
    expenses_by_object_prov = {}
    financial_assets = {}
    financial_assets_prov = {}
    liabilities = {}
    liabilities_prov = {}
    net_position = {}
    net_position_prov = {}
    long_term_debt = {}
    long_term_debt_prov = {}
    reserves = {}
    reserves_prov = {}
    capital_additions = {}
    capital_additions_prov = {}
    population = {}
    population_prov = {}
    taxation = {}
    taxation_prov = {}
    cash_flow = {}

    # Budget vs actual from statement of operations
    budget_vs_actual = {}  # year -> {revenues: {cat: {budget, actual}}, expenses: {...}}

    def do_merge(target, target_prov, section_data, report_year):
        for key, vals in section_data.items():
            if key not in target:
                target[key] = {}
                target_prov[key] = {}
            merge_year_dicts(target[key], vals, report_year, target_prov[key])

    for report_year, data in reports:
        fyr = data.get("five_year_review", {})

        do_merge(revenues, revenues_prov, fyr.get("revenues_5yr", {}), report_year)
        do_merge(expenses_by_dept, expenses_by_dept_prov, fyr.get("expenses_by_dept", {}), report_year)
        do_merge(expenses_by_object, expenses_by_object_prov, fyr.get("expenses_by_object", {}), report_year)
        do_merge(financial_assets, financial_assets_prov, fyr.get("financial_assets", {}), report_year)
        do_merge(liabilities, liabilities_prov, fyr.get("liabilities", {}), report_year)
        do_merge(net_position, net_position_prov, fyr.get("net_position", {}), report_year)
        do_merge(long_term_debt, long_term_debt_prov, fyr.get("long_term_debt", {}), report_year)
        do_merge(reserves, reserves_prov, fyr.get("reserves", {}), report_year)
        do_merge(capital_additions, capital_additions_prov, fyr.get("capital_additions", {}), report_year)
        do_merge(population, population_prov, fyr.get("population", {}), report_year)
        do_merge(taxation, taxation_prov, fyr.get("taxation", {}), report_year)

        # Statement of operations (budget vs actual)
        ops = data.get("statement_of_operations", {})
        cur_year = ops.get("current_year")
        if cur_year and ops.get("revenues"):
            # Only use if values look reasonable (not truncated)
            rev = ops["revenues"]
            pt = rev.get("property_taxes", {}).get("actual", 0)
            if pt and pt > 100000:  # Sanity check - property taxes should be >$100M
                budget_vs_actual[str(cur_year)] = {
                    "revenues": ops.get("revenues", {}),
                    "expenses": ops.get("expenses", {}),
                }

        # Cash flow
        cf = data.get("cash_flow", {})
        if cf.get("annual_surplus") and cf["annual_surplus"] > 1000:
            cash_flow[str(report_year)] = cf

    # ─── Budget forecast data ───
    # 2026: From 2026 Budget document, page 9 (Operating Budget, $ millions)
    #        and page 19 (Consolidated Budget on financial statement basis)
    # 2027: From Proposed 2027 Budget document, pages 56-63 (Operating Budget tables)
    # All amounts already in $000s as reported in the budget tables
    # These are BUDGET figures (forecasts), not actuals
    # NOTE: 2025 actuals are now sourced from the 2025 AFR (audited by KPMG, signed March 20, 2026)
    # and are injected by the AFR JSON extracts, not from these budget hardcodes.

    # Revenue line items ($000s)
    budget_revenues = {
        "property_taxes":            {"2026": 1333300, "2027": 1447098},
        "utility_fees":              {"2026": 502100,  "2027": 546031},
        "program_fees":              {"2026": 101100,  "2027": 94494},
        "license_development_fees":  {"2026": 143000,  "2027": 145551},
        "parking":                   {"2026": 92100,   "2027": 102380},
        "cost_recoveries_donations": {"2026": 57500,   "2027": 59653},
        "government_transfers":      {"2026": 41100,   "2027": 42749},
        "investment_income":         {"2026": 40500,   "2027": 51222},
        "rental_lease_other":        {"2026": 44900,   "2027": 48357},
        "bylaw_fines":               {"2026": 36900,   "2027": 33080},
    }

    # Expense line items ($000s)
    # Map budget categories to AFR department categories
    budget_expenses = {
        "utilities":              {"2026": 572200,  "2027": 617908},
        # 2026 Engineering: Public Works only (restated); 2027: Total Engineering incl. Public Works
        "engineering":            {"2026": 141800,  "2027": 772277},
        "police_protection":      {"2026": 525300,  "2027": 550481},
        "fire_protection":        {"2026": 215000,  "2027": 233154},
        "parks_recreation":       {"2026": 192000,  "2027": 202882},
        "library":                {"2026": 69800,   "2027": 72013},
        # Arts, Culture & Community:
        # 2026 sum: Britannia (6.5) + Civic Theatres (16.4) + ACCS (44.4) + Grants (32.7)
        # 2027 sum: Britannia (6,669) + Civic Theatres (17,211) + Community Services (46,005) + Grants (32,622)
        "arts_culture_community": {"2026": 100000,  "2027": 102507},
        # Planning & Development:
        # 2026: Planning (34.9) + Dev/Buildings/Licensing (52.5)
        # 2027: Planning Urban Design & Sustainability (36,198) + Dev Buildings Licensing (54,655)
        "planning_development":   {"2026": 87400,   "2027": 90853},
        # General Government: Mayor/Council + Auditor + Corporate Support + General Government
        "general_government":     {"2026": 284300,  "2027": 129041},
    }

    # Annual surplus on financial statement basis
    # 2026: from Consolidated Budget page 19 of 2026 Budget document ($000s)
    # 2027: Proposed 2027 Operating Budget is balanced (Net Operating Budget = 0)
    #       No PSAS-basis consolidated surplus figure available from operating budget tables
    budget_surplus = {"2026": 314000}

    # Inject budget forecasts into revenues
    for key, yr_vals in budget_revenues.items():
        if key not in revenues:
            revenues[key] = {}
            revenues_prov[key] = {}
        for yr, val in yr_vals.items():
            revenues[key][yr] = val
            revenues_prov[key][yr] = f"{yr}-budget"
    # Add annual surplus from budget
    if "annual_surplus" not in revenues:
        revenues["annual_surplus"] = {}
        revenues_prov["annual_surplus"] = {}
    for yr, val in budget_surplus.items():
        revenues["annual_surplus"][yr] = val
        revenues_prov["annual_surplus"][yr] = f"{yr}-budget"

    # Inject budget forecasts into expenses
    for key, yr_vals in budget_expenses.items():
        if key not in expenses_by_dept:
            expenses_by_dept[key] = {}
            expenses_by_dept_prov[key] = {}
        for yr, val in yr_vals.items():
            expenses_by_dept[key][yr] = val
            expenses_by_dept_prov[key][yr] = f"{yr}-budget"

    # Mark which years are budget/forecast (2025 is now actuals from AFR)
    forecast_years = ["2026", "2027"]

    # Get all years across all data
    all_years = set()
    for section in [revenues, expenses_by_dept, expenses_by_object, financial_assets,
                    liabilities, net_position, long_term_debt, population]:
        for metric, vals in section.items():
            all_years.update(vals.keys())
    all_years = sorted(all_years)

    # Clean up reserves - remove obviously bad extracts (single-digit values that should be millions)
    for key in list(reserves.keys()):
        vals = reserves[key]
        # Remove values that are suspiciously small (< 100) when other years for same metric are > 1000
        max_val = max((v for v in vals.values() if v is not None), default=0)
        if max_val > 1000:
            reserves[key] = {y: v for y, v in vals.items() if v is not None and v > 100}

    consolidated = {
        "years": all_years,
        "revenues": revenues,
        "expenses_by_dept": expenses_by_dept,
        "expenses_by_object": expenses_by_object,
        "financial_assets": financial_assets,
        "liabilities": liabilities,
        "net_position": net_position,
        "long_term_debt": long_term_debt,
        "reserves": reserves,
        "capital_additions": capital_additions,
        "population": population,
        "taxation": taxation,
        "budget_vs_actual": budget_vs_actual,
        "cash_flow": cash_flow,
        "forecast_years": forecast_years,
        "metadata": {
            "unit": "CAD thousands ($000s)",
            "source": "City of Vancouver Annual Financial Reports, 2026 Budget & Proposed 2027 Budget",
            "years_covered": f"{all_years[0]}-{all_years[-1]}" if all_years else "N/A",
            "notes": [
                "Five-year review data is unaudited",
                "Values in CAD $000s unless otherwise noted",
                "Tax rates are per $1,000 of assessed value",
                "Population figures are estimates",
                "2025 revenue/expense figures are audited actuals from the 2025 AFR (KPMG, signed March 20, 2026)",
                "2026 revenue/expense figures are from the 2026 Budget (forecast/budget, not actuals)",
                "2027 revenue/expense figures are from the Proposed 2027 Budget (forecast/budget, not actuals)"
            ]
        }
    }

    # Print summary
    print(f"Years covered: {all_years}")
    print(f"Revenue categories: {list(revenues.keys())}")
    print(f"Expense departments: {list(expenses_by_dept.keys())}")
    print(f"Budget vs actual years: {sorted(budget_vs_actual.keys())}")

    # Write as JS module
    with open(OUTPUT, "w", encoding="utf-8") as f:
        f.write("// Auto-generated from City of Vancouver Annual Financial Reports\n")
        f.write("// All dollar amounts in CAD thousands ($000s) unless noted\n")
        f.write(f"const DATA = {json.dumps(consolidated, indent=2)};\n")

    print(f"\nWritten to {OUTPUT}")
    return consolidated


if __name__ == "__main__":
    build_consolidated()
