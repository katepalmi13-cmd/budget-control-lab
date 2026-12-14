"""Проверка учебного реестра расходов. Читает CSV и печатает JSON."""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import re

DATA = Path(__file__).resolve().parents[1] / "data" / "budget.csv"
FIELDS = {"id", "period", "department", "category", "plan_rub",
          "actual_rub", "owner", "note"}


def percentage(delta, plan):
    return str(round(Decimal(delta) * 100 / plan, 2)) if plan else None


def load_rows(period, department):
    selected, ids, categories = [], set(), set()
    with DATA.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if set(reader.fieldnames or []) != FIELDS:
            raise ValueError("Проверьте заголовок реестра")
        for raw in reader:
            if (raw["period"], raw["department"]) != (period, department):
                continue
            if None in raw or any(value is None for value in raw.values()):
                raise ValueError(f"Некорректная строка CSV {reader.line_num}")
            row = {key: value.strip() for key, value in raw.items()}
            row_id = row["id"]
            category = row["category"]
            if not all((row_id, category, row["owner"])):
                raise ValueError(f"Заполните ID, статью и владельца в строке {reader.line_num}")
            if row_id in ids or category in categories:
                raise ValueError(f"Повтор ID или статьи в строке {reader.line_num}")
            ids.add(row_id)
            categories.add(category)
            try:
                plan, actual = int(row["plan_rub"]), int(row["actual_rub"])
                if min(plan, actual) < 0:
                    raise ValueError
            except ValueError:
                raise ValueError(f"{row_id}: ожидаются неотрицательные целые суммы") from None
            delta = actual - plan
            selected.append(dict(
                id=row_id, category=category, owner=row["owner"], note=row["note"],
                plan_rub=plan, actual_rub=actual, delta_rub=delta,
                delta_pct=percentage(delta, plan),
                material=delta > 0 if plan == 0 else delta >= 15000 and delta * 10 >= plan,
            ))
    if not selected:
        raise ValueError("Для выбранного месяца и подразделения нет строк")
    return sorted(selected, key=lambda row: (-row["delta_rub"], row["id"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("period", help="ГГГГ-ММ")
    parser.add_argument("department", help="Код подразделения, например OPS")
    parser.add_argument("--mode", choices=("summary", "questions"), required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", args.period):
        parser.error("Укажите месяц в формате ГГГГ-ММ")
    try:
        rows = load_rows(args.period, args.department)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))

    result = dict(period=args.period, department=args.department, mode=args.mode,
                  source="data/budget.csv", training_data=True)
    if args.mode == "summary":
        plan = sum(row["plan_rub"] for row in rows)
        actual = sum(row["actual_rub"] for row in rows)
        result["total"] = dict(plan_rub=plan, actual_rub=actual,
                               delta_rub=actual - plan, delta_pct=percentage(actual - plan, plan))
        result["items"] = rows
    else:
        result["items"] = [
            dict(row, question=f"Чем вызван перерасход по статье «{row['category']}» "
                               "и каким документом его можно подтвердить?")
            for row in rows if row["material"] and not row["note"]
        ]
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
