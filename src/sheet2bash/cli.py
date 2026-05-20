from __future__ import annotations

import argparse
import csv
import io
import re
import shlex
import sys
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

FALSEY_GENERATE_VALUES = {"", "0", "false", "no", "n", "off"}
GOOGLE_SHEET_RE = re.compile(r"/spreadsheets/d/([^/]+)")
PLACEHOLDER_RE = re.compile(r"%([^%\s]+)%")
SET_MARKER = "%SET%"
DELIMITERS = {
    "space": " ",
    "whitespace": " ",
    "tab": "\t",
}


def google_sheet_csv_url(uri: str) -> str:
    """Convert a normal Google Sheets URL to its CSV export URL."""
    parsed = urlparse(uri)
    match = GOOGLE_SHEET_RE.search(parsed.path)
    if not match:
        return uri

    sheet_id = match.group(1)
    fragment_values = parse_qs(parsed.fragment)
    query_values = parse_qs(parsed.query)
    gid = (
        fragment_values.get("gid", [None])[0]
        or query_values.get("gid", [None])[0]
        or "0"
    )
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"


def read_rows(uri: str) -> list[list[str]]:
    """Read CSV rows from a local CSV path, CSV URL, or Google Sheets URL."""
    local_path = Path(uri).expanduser()
    if local_path.exists():
        with local_path.open(newline="", encoding="utf-8") as csv_file:
            return list(csv.reader(csv_file))

    csv_url = google_sheet_csv_url(uri)
    with urlopen(csv_url, timeout=30) as response:
        text = response.read().decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text)))


def should_generate(value: str) -> bool:
    return value.strip().lower() not in FALSEY_GENERATE_VALUES


def normalized_lookup(row_values: dict[str, str], key: str) -> str | None:
    if key in row_values:
        return row_values[key]

    for prefix in ("--", "-"):
        prefixed_key = f"{prefix}{key}"
        if prefixed_key in row_values:
            return row_values[prefixed_key]

    return None


def interpolate(value: str, row_values: dict[str, str]) -> str:
    def replace(match: re.Match[str]) -> str:
        replacement = normalized_lookup(row_values, match.group(1))
        if replacement is None or replacement == SET_MARKER:
            return ""
        return replacement

    return PLACEHOLDER_RE.sub(replace, value)


def is_quoted(value: str) -> bool:
    return (
        len(value) >= 2
        and value[0] == value[-1]
        and value[0] in {"'", '"'}
    )


def format_value(value: str) -> str:
    if is_quoted(value) or not any(char.isspace() for char in value):
        return value
    return shlex.quote(value)


def row_to_prompt(
    headers: list[str],
    values: list[str],
    command: str = "",
    delimiter: str = " ",
) -> str:
    row_values = dict(zip(headers, values))
    parts = [command.strip()] if command.strip() else []

    for key, raw_value in zip(headers, values):
        if key == "GENERATE" or raw_value.strip() == "":
            continue

        value = raw_value.strip()
        if value == SET_MARKER:
            parts.append(key)
        else:
            parts.append(f"{key} {format_value(interpolate(value, row_values))}")

    return delimiter.join(parts)


def generate_prompts(
    rows: Iterable[list[str]],
    command: str = "",
    delimiter: str = " ",
) -> list[str]:
    rows = list(rows)
    if not rows:
        return []

    headers = [header.strip() for header in rows[0]]
    if "GENERATE" not in headers:
        raise ValueError("first row must contain a GENERATE column")

    generate_index = headers.index("GENERATE")
    prompts = []
    for row in rows[1:]:
        values = [*row[: len(headers)], *[""] * max(0, len(headers) - len(row))]
        if should_generate(values[generate_index]):
            prompts.append(row_to_prompt(headers, values, command=command, delimiter=delimiter))

    return prompts


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="sheet2bash",
        description="Generate bash prompts from a Google Sheet.",
    )
    parser.add_argument("uri", help="Google Sheets URL, CSV URL, or local CSV path")
    parser.add_argument(
        "--command",
        default="",
        help="optional command prefix to prepend to every generated line",
    )
    parser.add_argument(
        "--delimiter",
        "--cmd-delimiter",
        choices=sorted(DELIMITERS),
        default="space",
        help="delimiter between generated argument chunks: space/whitespace or tab",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        rows = read_rows(args.uri)
        prompts = generate_prompts(
            rows,
            command=args.command,
            delimiter=DELIMITERS[args.delimiter],
        )
    except Exception as exc:
        print(f"sheet2bash: {exc}", file=sys.stderr)
        return 1

    for prompt in prompts:
        print(prompt)
    return 0
