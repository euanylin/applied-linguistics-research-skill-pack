"""Locate reported p-values and confidence intervals in Markdown without reanalysis."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import re

from run_workspace import markdown_prose_lines, section_span

MANTISSA = r"[+−-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)"
DECIMAL_MANTISSA = r"[+−-]?(?:[0-9]+(?:[.,][0-9]+)?|[.,][0-9]+)"
EXPONENT = r"[+−-]?[0-9]+"
NUMBER = rf"{MANTISSA}(?:[eE]{EXPONENT})?"
DECIMAL_NUMBER = rf"{DECIMAL_MANTISSA}(?:[eE]{EXPONENT})?"
SUPERSCRIPT = str.maketrans("⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹", "+-0123456789")
PERCENT = r"\s*(?:\\,\s*)?\\?[%％]"
P_VALUE = re.compile(rf"""
    (?:(?<!\w)|(?<=[\u3400-\u9fff]))
    (?P<marker>\*{{1,3}}|_{{1,3}}|\$|)p(?P=marker)\s*(?:值\s*)?
    (?P<op><=|>=|[=<>≤≥＝＜＞]|\\(?:leq?|geq?)(?![a-z]))\s*(?P<value>{DECIMAL_MANTISSA})
    (?:
        e(?P<exponent>{EXPONENT})
        | \s*(?:[×·x]|\\times|\\cdot)\s*10
          (?:\s*\^\s*(?P<power>{EXPONENT}|\{{{EXPONENT}\}})
            | (?P<superscript>[⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+))
    )?
    (?P<percent>{PERCENT})?
    # Do not report just the coefficient of an incomplete or unsupported expression.
    (?![a-z0-9_⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹]|[.,]\d|{PERCENT}|\s*(?:[×·÷/^]|[x*]\s*\d|\\(?:times|cdot)))
    """, re.I | re.X)
INTERVAL = re.compile(rf"(?:(?:\bCI\b|(?<![a-z0-9_])confidence\s+interval)(?:\s+(?:was|is)\b)?"
                      rf"|(?:置信区间|置信區間|信赖区间|信賴區間)(?:\s*[为為是])?)"
                      rf"\s*[:：=]?\s*[\[(（【]\s*"
                      rf"(?:(?P<lower>{NUMBER})\s*[,，]\s*(?P<upper>{NUMBER})"
                      rf"|(?P<semi_lower>{DECIMAL_NUMBER})\s*[;；]\s*(?P<semi_upper>{DECIMAL_NUMBER}))"
                      rf"\s*[\])）】]", re.I)


def decimal(value):
    return Decimal(value.replace("−", "-").replace(",", "."))


def screen(text, section=None):
    start, end = section_span(text, section)
    records = []
    prose = markdown_prose_lines(text, mask_comments=True, mask_code=True, skip_metadata=True,
                                skip_html_literals=True)
    for line_number, offset, visible in prose:
        line = text[offset:offset + len(visible)]
        if not start <= offset < end:
            continue
        for kind, pattern in (("p_value", P_VALUE), ("interval", INTERVAL)):
            for match in pattern.finditer(visible):
                if match[0] != line[match.start():match.end()]:
                    continue
                issue = None
                if kind == "p_value":
                    number = match["value"]
                    exponent = match["exponent"] or match["power"] or match["superscript"]
                    if exponent:
                        number += "e" + exponent.strip("{}").translate(SUPERSCRIPT)
                    value = decimal(number)
                    upper_bound = 100 if match["percent"] else 1
                    op = match["op"].translate(str.maketrans("＝＜＞", "=<>"))
                    if not 0 <= value <= upper_bound or (op == "<" and value == 0) or (op == ">" and value == upper_bound):
                        issue = "check_probability_bound"
                    elif op == "=" and value == 0:
                        issue = "check_rounding_or_reporting_precision"
                elif decimal(match["lower"] or match["semi_lower"]) > decimal(match["upper"] or match["semi_upper"]):
                    issue = "check_interval_endpoint_order"
                records.append({"kind": kind, "line": line_number, "column": match.start() + 1,
                                "text": line[match.start():match.end()], "issue": issue})
    return {"scope": section, "observations": records,
            "issues": sum(row["issue"] is not None for row in records),
            "coverage": "Explicit p-values and paired interval endpoints in inspected Markdown prose",
            "reanalysis": "not_run"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--section")
    args = parser.parse_args()
    try:
        result = screen(args.input.read_bytes().decode("utf-8"), args.section)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Screening failed: {error}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
