'''
INput format to use: 

medicine_name, strength, status,price

Amoxicillin,   500mg,    in_stock,350
Paracetamol,   500mg,    low,50
'''

@dataclass
class ParsedRow:
    medicine_id: str
    status: str
    price: int

@dataclass
class RowError:
    row: int
    reason: str
    

def import_rows(csv_text: str) -> tuple[list[ParsedRow], list[RowError]] :
    pass


'''
csv.DictReader(io.StringIO(csv_text)). Catch header problems: missing required columns → raise InvalidCSV (the router turns this into invalid_csv).

Required columns: medicine_name, status, price. strength optional.

For each row (enumerate from 2 because row 1 is the header):

Build the search text: f"{medicine_name} {strength}".strip().

match = match_medicine(text) (Backend 4). If None or match["confidence"] < 0.6 → append RowError(row=i, reason=f"Could not match medicine name '{original}'") and continue.

Normalise status: strip, lowercase, allow aliases in stock → in_stock, instock → in_stock, outofstock → out, out of stock → out, low stock → low. Anything else → RowError(row, "Invalid status").

Parse price: strip currency symbols and commas, int(float(...)). Negative or non-numeric → RowError(row, "Invalid price"). Enforce the same price/status rule as PUT (out may be 0, otherwise > 0).

Append ParsedRow(medicine_id=match["medicine_id"], status=..., price=...).

Duplicate medicine_id within the file: last row wins (matches how a human would fix a typo by adding a corrected row at the end). Keep the last.

Return (parsed_rows, errors).

'''