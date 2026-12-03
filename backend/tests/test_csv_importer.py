from types import SimpleNamespace

import pytest

import services.csv_importer as csv_importer


def _match_medicine(_text: str):
    return SimpleNamespace(
        medicine=SimpleNamespace(id="medicine-1"),
        confidence=0.9,
    )


def _csv_with_rows(count: int) -> str:
    return "medicine_name,status,price\n" + "Amoxicillin,in_stock,350\n" * count


def test_import_accepts_maximum_data_rows(monkeypatch):
    monkeypatch.setattr(csv_importer, "match_medicine", _match_medicine)

    parsed, errors = csv_importer.import_rows(_csv_with_rows(1000))

    assert len(parsed) == 1
    assert errors == []


def test_import_rejects_more_than_maximum_data_rows(monkeypatch):
    monkeypatch.setattr(csv_importer, "match_medicine", _match_medicine)

    with pytest.raises(csv_importer.InvalidCSV, match="1000 data rows"):
        csv_importer.import_rows(_csv_with_rows(1001))
