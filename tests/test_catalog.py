from backend.catalog import checklist


def test_reference_scope():
    context = dict(
        package="Retail",
        category="Food",
        online=False,
        origin="domestic",
        region="Maharashtra",
    )
    rows = checklist(context)
    items = {i["id"]: i for i in rows}
    assert len(items) == len(rows) >= 45
    assert all(i["url"].startswith("https://") and i["clause"] for i in rows)
    for key in ["PC-03", "PC-14", "EC-02", "KL-01"]:
        assert items[key]["status"] == "Excluded"
    for key in ["FS-01", "AC-01", "PC-06", "BIS-01", "LM-03"]:
        assert items[key]["status"] == "Reference only"


def test_uncertain_or_missing_evidence():
    fields = [
        {"key": "mrp", "value": "0", "confidence": 0.849, "region_ids": ["r", "r"]}
    ]
    rows = checklist({"package": "Retail", "perspective": "Consumer"}, fields)
    items = {i["id"]: i for i in rows}
    assert items["PC-08"]["status"] == "Review reading"
    assert items["PC-08"]["region_ids"] == ["r"]
    assert items["PC-06"]["status"] == "Evidence needed"
    assert items["PC-03"]["status"] == "Context needed"
    assert all(i["status"] not in {"Pass", "Fail", "Warning"} for i in rows)


def test_stakeholder_advice_and_import():
    context = {
        "package": "Retail",
        "category": "Beverages",
        "origin": "imported",
        "online": True,
        "region": "Kerala",
    }
    rows = checklist(context | {"perspective": "Importer"})
    for key in ["KL-01", "FS-10", "EC-03", "PC-04"]:
        assert next(i for i in rows if i["id"] == key)["status"] == "Reference only"
    assert (
        rows[0]["action"]
        != checklist(context | {"perspective": "Consumer"})[0]["action"]
    )
