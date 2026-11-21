
from sample_data.load_mock_data import load_reports


def test_four_reports_are_loaded():
    # Arrange + Act
    reports = load_reports()

    # Assert
    assert len(reports) == 4


def test_report_ids_are_unique():
    # Arrange + Act
    reports = load_reports()

    report_ids = [report.report_id for report in reports]

    # Assert
    assert len(report_ids) == len(set(report_ids))


def test_kannada_text_is_preserved():
    # Arrange + Act
    reports = load_reports()

    kannada_report = next(
        report for report in reports
        if report.language == "Kannada"
    )

    # Assert
    assert "ಗುಂಡಿ" in kannada_report.original_text
