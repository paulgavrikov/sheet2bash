# sheet2bash

Generate bash prompts from a Google Sheet.

The first row is treated as parameter keys. A `GENERATE` column controls whether a row is emitted. All other non-empty cells become key/value arguments:

- `%SET%` emits only the key, for example `--force`
- empty cells are skipped
- `%name%` inside a value is replaced with the current row's `name` value
- values are quoted only when they contain whitespace and are not already quoted

## Install

```bash
pip install .
```

## Use

```bash
sheet2bash "https://docs.google.com/spreadsheets/d/<sheet-id>/edit#gid=0"
```

Add a command prefix if you want full command lines:

```bash
sheet2bash "https://docs.google.com/spreadsheets/d/<sheet-id>/edit#gid=0" --command ./run.sh
```

Use tab-delimited argument chunks instead of spaces. The delimiter is placed
between arguments, while key/value pairs keep their normal single space:

```bash
sheet2bash "https://docs.google.com/spreadsheets/d/<sheet-id>/edit#gid=0" --delimiter tab
```

The sheet must be publicly readable or published in a way that allows CSV export.
