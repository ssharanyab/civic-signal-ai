import pytest

from civic_signal.evaluate import load, summarise

HEADER = "id,complaint,expected_category,expected_authority,your_notes\n"


def test_unlabelled_or_misspelt_rows_stop_the_run(tmp_path):
    path = tmp_path / "c.csv"
    path.write_text(HEADER + "1,a,,GBA,\n2,b,ROADS,GBAA,\n", encoding="utf-8")
    with pytest.raises(SystemExit) as caught:
        load(path)
    assert "complaint 1: expected_category is empty" in str(caught.value)
    assert "complaint 2: unknown expected_authority" in str(caught.value)


def test_labels_allow_alternatives(tmp_path):
    path = tmp_path / "c.csv"
    path.write_text(HEADER + "1,a,roads,GBA| bswml,\n", encoding="utf-8")
    assert load(path)[0]["expected_authority"] == ["BSWML", "GBA"]


def test_errors_count_as_wrong():
    base = {"expected_category": ["ROADS"], "expected_authority": ["GBA"], "total_seconds": 1.0}
    good = base | {"category": "ROADS", "authority": "GBA", "contacts": ["x"], "error": None}
    failed = base | {"category": None, "authority": None, "contacts": [], "error": "AI_TIMEOUT"}
    summary = summarise([good, failed])
    assert summary["authority_correct"] == summary["category_correct"] == 1
    assert (summary["complaints"], summary["errors"]) == (2, 1)
