import csv
import io
import re
from dataclasses import dataclass

from services.medicine_matcher import match_medicine

REQUIRED_COLUMNS = {"medicine_name", "status", "price"}
MAX_DATA_ROWS = 1000
STATUS_ALIASES = {
    "in stock": "in_stock",
    "in_stock": "in_stock",
    "instock": "in_stock",
    "low": "low",
    "low stock": "low",
    "out": "out",
    "out of stock": "out",
    "outofstock": "out",
}


class InvalidCSV(ValueError):
    """The uploaded CSV is structurally invalid."""


@dataclass(frozen=True)
class ParsedRow:
    medicine_id: str
    status: str
    price: int


@dataclass(frozen=True)
class RowError:
    row: int
    reason: str


def _parse_price(value: str) -> int | None:
    cleaned = re.sub(r"KES", "", value, flags=re.IGNORECASE).replace(",", "").replace(" ", "")
    try:
        price = int(float(cleaned))
    except (ValueError, OverflowError):
        return None
    return price if price >= 0 else None


def import_rows(csv_text: str) -> tuple[list[ParsedRow], list[RowError]]:
    if not csv_text.strip():
        return [], []

    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff"), newline=""))
    if not reader.fieldnames:
        return [], []

    reader.fieldnames = [name.strip().lower() if name else "" for name in reader.fieldnames]
    missing_columns = REQUIRED_COLUMNS.difference(reader.fieldnames)
    if missing_columns:
        missing = ", ".join(sorted(missing_columns))
        raise InvalidCSV(f"CSV is missing required columns: {missing}.")

    parsed_by_medicine: dict[str, ParsedRow] = {}
    errors: list[RowError] = []

    try:
        data_row_count = 0
        for row in reader:
            data_row_count += 1
            if data_row_count > MAX_DATA_ROWS:
                raise InvalidCSV("CSV may contain at most 1000 data rows.")

            row_number = reader.line_num
            medicine_name = (row.get("medicine_name") or "").strip()
            strength = (row.get("strength") or "").strip()
            original = " ".join(part for part in (medicine_name, strength) if part)

            match = match_medicine(f"{medicine_name} {strength}".strip())
            if match is None or match.confidence < 0.6:
                errors.append(
                    RowError(
                        row=row_number,
                        reason=f"Could not match medicine name '{original}'",
                    )
                )
                continue

            status_input = (row.get("status") or "").strip().lower()
            status = STATUS_ALIASES.get(status_input)
            if status is None:
                errors.append(RowError(row=row_number, reason="Invalid status"))
                continue

            price = _parse_price(row.get("price") or "")
            if price is None or (status != "out" and price == 0):
                errors.append(RowError(row=row_number, reason="Invalid price"))
                continue

            medicine_id = str(match.medicine.id)
            parsed_by_medicine[medicine_id] = ParsedRow(
                medicine_id=medicine_id,
                status=status,
                price=price,
            )
    except csv.Error as exc:
        raise InvalidCSV("CSV could not be parsed.") from exc

    return list(parsed_by_medicine.values()), errors
