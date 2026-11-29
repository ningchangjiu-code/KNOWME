"""Verify the final KNOWME report, corpus map, status ledger, and extension suite."""

from collections import Counter
import csv
import hashlib
from html.parser import HTMLParser
import json
import posixpath
from pathlib import Path
import sys
import subprocess
import xml.etree.ElementTree as ET
from urllib.parse import unquote, urlsplit
import zipfile


ROOT = Path(__file__).resolve().parent
BASE = ROOT / "evidence"
SUITE = ROOT / "source-review"
IMPORT = ROOT / "KNOWME-Import-Only.zip"
HTML_REPORT = ROOT / "KNOWME-实测报告.html"
XLSX_REPORT = ROOT / "KNOWME-实测证据.xlsx"
REGRESSION_LOG = ROOT / "regression-test-output.txt"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class ReportIndex(HTMLParser):
    def __init__(self):
        super().__init__()
        self.case_ids = []
        self.extension_ids = []
        self.row_depth = 0
        self.links = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "details" and attributes.get("id"):
            self.case_ids.append(attributes["id"])
        if tag == "details" and attributes.get("data-status") == "未运行" and not attributes.get("id"):
            self.extension_ids.append(attributes.get("id"))
        if tag == "a" and attributes.get("href"):
            self.links.append(attributes["href"])


def main():
    suite_root = SUITE
    cases = read(suite_root / "03_功能测试集" / "cases.json")["cases"]
    reference = read(suite_root / "04_标准答案与证据" / "reference.json")["answers"]
    source_map = read(suite_root / "04_标准答案与证据" / "source-map.json")
    extensions = read(ROOT / "扩展测试集" / "扩展用例.json")
    extension_answers = read(ROOT / "扩展测试集" / "标准答案.json")["answers"]
    ledger = read(ROOT / "case-ledger.json")
    summary = read(ROOT / "summary.json")

    assert len(cases) == len(reference) == 75
    case_ids = [case["id"] for case in cases]
    ledger_ids = [case["id"] for case in ledger]
    assert len(set(case_ids)) == 75 and ledger_ids == case_ids
    referenced = {key for answer in reference.values()
                  for group in answer["source_groups"] for key in group}
    assert referenced <= set(source_map) and len(source_map) == 74

    with zipfile.ZipFile(IMPORT) as archive:
        assert archive.testzip() is None
        imported_names = {name for name in archive.namelist() if not name.endswith("/")}
        assert len(imported_names) == 74
        for key, row in source_map.items():
            content = archive.read(row["file"])
            assert hashlib.sha256(content).hexdigest() == row["sha256"]
    assert sum(name.startswith("Day-1/") for name in imported_names) == 68
    assert sum(name.startswith("Day-2/") for name in imported_names) == 3
    assert sum(name.startswith("Day-3/") for name in imported_names) == 2
    assert sum(name.startswith("Isolated/") for name in imported_names) == 1

    status_counts = Counter(item["status"] for item in ledger)
    assert sum(status_counts.values()) == summary["cases"] == 75
    assert dict(status_counts) == {
        status: count for status, count in summary["counts"].items() if count
    }
    assert summary["main_workspace_files"] == 73
    assert summary["isolated_workspace_files"] == 1
    assert summary["actual_answers"] == sum(item["actual_answer"] for item in ledger)
    assert summary["file_status_by_stage"]["Day-1"]["ready"] == 62
    assert summary["file_status_by_stage"]["Day-1"]["duplicate"] == 1
    assert summary["file_status_by_stage"]["Day-1"]["analysis-error"] == 1
    assert summary["file_status_by_stage"]["Day-1"]["unsupported"] == 4

    evidence_missing = []
    unanswered_claimed = []
    for item in ledger:
        if item["actual_answer"] and not item["evidence"]:
            unanswered_claimed.append(item["id"])
        for entry in item["evidence"]:
            if not (ROOT / entry).is_file():
                evidence_missing.append((item["id"], entry))
        assert item["score"] is None or all(
            item["score"].get(metric) is None or 0 <= item["score"][metric] <= maximum
            for metric, maximum in (("facts", 60), ("sources", 20), ("behavior", 20))
        )
    assert not evidence_missing, evidence_missing
    assert not unanswered_claimed, unanswered_claimed

    with (ROOT / "case-ledger.csv").open(encoding="utf-8-sig", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))
    assert len(csv_rows) == 75
    assert [row["id"] for row in csv_rows] == case_ids

    extension_cases = extensions["cases"]
    extension_ids = [case["id"] for case in extension_cases]
    assert len(extension_ids) == 13 and len(set(extension_ids)) == 13
    assert set(extension_ids) == set(extension_answers)
    assert not set(extension_ids) & set(case_ids)
    assert extensions["base_cases_modified"] is False
    extension_missing = [
        case["id"] for case in extension_cases
        if not all((ROOT / "扩展测试集" / file).is_file()
                   for file in ("扩展用例.json", "标准答案.json"))
        or not case["expected"]
    ]
    assert not extension_missing

    regression = subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-s", "06_回归测试", "-v"],
        cwd=suite_root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    regression_output = regression.stdout + regression.stderr
    REGRESSION_LOG.write_text(regression_output, encoding="utf-8")
    assert regression.returncode == 0, regression_output
    assert "Ran 12 tests" in regression_output and "OK" in regression_output

    with zipfile.ZipFile(XLSX_REPORT) as workbook_archive:
        assert workbook_archive.testzip() is None
        main_ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        doc_rel_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
        package_rel_ns = "{http://schemas.openxmlformats.org/package/2006/relationships}"
        workbook_xml = ET.fromstring(workbook_archive.read("xl/workbook.xml"))
        relationships_xml = ET.fromstring(workbook_archive.read("xl/_rels/workbook.xml.rels"))
        targets = {
            relationship.attrib["Id"]: relationship.attrib["Target"]
            for relationship in relationships_xml.findall(f"{package_rel_ns}Relationship")
        }
        workbook_sheets = {}
        for sheet in workbook_xml.find(f"{main_ns}sheets"):
            relation_id = sheet.attrib[f"{doc_rel_ns}id"]
            target = targets[relation_id].lstrip("/")
            worksheet_path = target if target.startswith("xl/") else posixpath.normpath(posixpath.join("xl", target))
            worksheet = ET.fromstring(workbook_archive.read(worksheet_path))
            workbook_sheets[sheet.attrib["name"]] = worksheet

        expected_sheet_names = ["Summary", "Case Ledger", "Raw Responses", "Source Audit", "Extensions"]
        assert list(workbook_sheets) == expected_sheet_names
        workbook_row_counts = {
            name: sum(
                int(row.attrib["r"]) >= 5 and row.find(f"{main_ns}c") is not None
                for row in worksheet.find(f"{main_ns}sheetData")
            )
            for name, worksheet in workbook_sheets.items()
        }
        assert workbook_row_counts["Case Ledger"] == 75
        assert workbook_row_counts["Raw Responses"] == 63
        assert workbook_row_counts["Source Audit"] == 74
        assert workbook_row_counts["Extensions"] == 13

        summary_sheet = workbook_sheets["Summary"]
        summary_cells = {
            cell.attrib["r"]: cell.find(f"{main_ns}v").text
            for row in summary_sheet.find(f"{main_ns}sheetData")
            for cell in row.findall(f"{main_ns}c")
            if cell.find(f"{main_ns}v") is not None
        }
        workbook_summary_counts = {
            "cases": int(summary_cells["B5"]),
            "actual_answers": int(summary_cells["B6"]),
            "passed": int(summary_cells["B7"]),
            "failed": int(summary_cells["B8"]),
            "blocked": int(summary_cells["B9"]),
            "not_run": int(summary_cells["B10"]),
            "incomplete_evidence": int(summary_cells["B11"]),
            "manual_review": int(summary_cells["B12"]),
        }
        assert workbook_summary_counts == {
            "cases": summary["cases"],
            "actual_answers": summary["actual_answers"],
            "passed": summary["counts"]["通过"],
            "failed": summary["counts"]["失败"],
            "blocked": summary["counts"]["阻塞"],
            "not_run": summary["counts"]["未运行"],
            "incomplete_evidence": summary["counts"]["证据不全"],
            "manual_review": summary["counts"]["待人工复核"],
        }

    parser = ReportIndex()
    parser.feed(HTML_REPORT.read_text(encoding="utf-8"))
    assert parser.case_ids == case_ids
    assert len(parser.extension_ids) == 13
    assert "75 项" in HTML_REPORT.read_text(encoding="utf-8")
    assert "60,000 毫秒" in HTML_REPORT.read_text(encoding="utf-8")
    broken_html_links = []
    for href in parser.links:
        link = urlsplit(href)
        if link.scheme or link.netloc or not link.path:
            continue
        target = (HTML_REPORT.parent / unquote(link.path)).resolve()
        if not target.is_file():
            broken_html_links.append(href)
    assert not broken_html_links, broken_html_links

    result = {
        "suite_cases": len(case_ids),
        "actual_answer_cases": summary["actual_answers"],
        "raw_import_files": len(imported_names),
        "main_workspace_files": summary["main_workspace_files"],
        "isolated_workspace_files": summary["isolated_workspace_files"],
        "ledger_rows": len(ledger),
        "csv_rows": len(csv_rows),
        "html_base_rows": len(parser.case_ids),
        "extension_rows": len(extension_ids),
        "statuses": dict(status_counts),
        "all_hashes_match": True,
        "all_recorded_evidence_files_exist": True,
        "html_links_resolve": len(parser.links),
        "scores_within_60_20_20_bounds": True,
        "xlsx_integrity": True,
        "xlsx_sheets": expected_sheet_names,
        "xlsx_data_rows": workbook_row_counts,
        "xlsx_summary_counts": workbook_summary_counts,
        "regression_tests": {"passed": 12, "failed": 0, "status": "passed"},
        "regression_log": REGRESSION_LOG.name,
        "validation": "passed",
    }
    (ROOT / "validation.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
