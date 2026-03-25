# Zorro - SQL Masker

A two-way SQL obfuscation tool that replaces proprietary identifiers (table names, column names, aliases) with generic business-plausible names using an LLM-generated mapping. Useful for sharing SQL queries externally without exposing sensitive schema names.

## Features

- **AST-based masking** — uses [sqlglot](https://github.com/tobymao/sqlglot) to parse SQL into an AST, ensuring only actual identifiers are replaced (not string literals or comments)
- **Two-way** — mask proprietary SQL to generic, then unmask back to the original
- **LLM-assisted mapping generation** — automatically suggests replacements using a local or remote LLM
- **Multi-dialect support** — postgres, snowflake, bigquery, mysql, oracle, sqlite, tsql
- **Misc text masking** — word-boundary string replacement for error messages, logs, and other non-SQL text
- **GUI** — dark-mode side-by-side editor with live sync, syntax highlighting, and an inline mapping editor

## Requirements

```
pip install sqlglot requests pygments
```

For local LLM inference (optional):
```
pip install llama-cpp-python huggingface-hub
```

## CLI Usage

### 1. Generate a mapping file

Scrapes all identifiers from the SQL and uses an LLM to suggest anonymized names:

```bash
# Remote LLM via Ollama (default)
python sql_masker.py query.sql --map

# Remote LLM via OpenAI-compatible API
python sql_masker.py query.sql --map --llm-url http://localhost:11434/api/generate --model qwen3.5:9b

# Local llama-cpp inference (downloads model if missing)
python sql_masker.py query.sql --map --local

# Save to a specific file
python sql_masker.py query.sql --map --output my_mapping.json
```

The output is a `mapping.json` file like:
```json
{
    "user_id": "ref_customer_entity",
    "order_date": "ts_transaction_point",
    "revenue": "val_gross_amount"
}
```

You can edit this file manually before masking.

### 2. Mask SQL (proprietary -> generic)

```bash
python sql_masker.py query.sql mapping.json --mask
# Output: masked_query.sql

python sql_masker.py query.sql mapping.json --mask --output output.sql --dialect snowflake
```

### 3. Unmask SQL (generic -> proprietary)

```bash
python sql_masker.py masked_query.sql mapping.json --unmask
# Output: unmasked_masked_query.sql
```

### CLI Options

| Flag | Description |
|------|-------------|
| `--mask` | Forward pass: proprietary -> generic |
| `--unmask` | Reverse pass: generic -> proprietary |
| `--map` | Generate a mapping file with LLM suggestions |
| `--dialect` | SQL dialect (postgres, snowflake, bigquery, etc.) |
| `--output` | Output file path |
| `--model` | Remote LLM model name (default: `qwen3.5:9b`) |
| `--llm-url` | Remote LLM API endpoint (default: Ollama on localhost) |
| `--local` | Use embedded llama-cpp instead of remote API |

## GUI Usage

```bash
python sql_masker_gui.py
```

The GUI provides a four-panel layout:

- **Top row** — Unmasked SQL (left) and Masked SQL (right), live-synced as you type
- **Bottom row** — Unmasked misc text (left) and Masked misc text (right), for error messages and logs
- **Edit mappings** — inline JSON editor for the loaded mapping file, with live preview

**Toolbar controls:**
- `Load mapping.json` — load a mapping file to activate masking
- `Edit mappings` — toggle the inline mapping editor
- `Dialect` — select the SQL dialect for parsing and formatting
- `Format Current SQL` — pretty-print the active SQL panel

Scroll positions are synchronized between left and right panels. Changes to the mapping editor are auto-saved (debounced) and immediately reflected in the SQL views.

## How It Works

1. `--map`: sqlglot parses the SQL and walks the AST to collect all `Identifier` nodes. These are fed as a JSON array to an LLM with a prompt that instructs it to return a mapping object with business-plausible, semantically unrelated replacements.

2. `--mask` / `--unmask`: sqlglot parses the SQL into an AST, then `transform()` walks every node and substitutes `Identifier` values using the loaded mapping. The transformed AST is serialized back to SQL.

3. The misc text panels use a regex-based word-boundary replacement (sorted by key length to avoid partial matches).
