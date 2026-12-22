"""
Phase 3: Execute all 12 SQL queries in sql/12_questions.sql against DuckDB,
verify results, and export outputs/q12_answers.json + outputs/q12_answers.md.
"""

from pathlib import Path
import json
import re
import duckdb

DB_PATH = Path("outputs/zippto.duckdb")
SQL_PATH = Path("sql/12_questions.sql")
OUT = Path("outputs")


def df_to_md(df) -> str:
    cols = list(df.columns)
    header = "| " + " | ".join(str(c) for c in cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    rows = ["| " + " | ".join(str(v) for v in row) + " |" for row in df.itertuples(index=False, name=None)]
    return "\n".join([header, sep] + rows)


def parse_queries(sql_text: str) -> list[tuple[str, str, str]]:
    """Split sql/12_questions.sql into (qid, title, sql)."""
    blocks = re.split(r"(?=^-- Q\d+:)", sql_text, flags=re.MULTILINE)
    queries = []
    for block in blocks:
        m = re.match(r"^-- (Q\d+):\s*(.+)", block.strip())
        if not m:
            continue
        qid, title = m.group(1), m.group(2).strip()
        # Keep SQL lines (drop leading comment header lines before query body)
        sql_body = block.strip().rstrip(";")
        queries.append((qid, title, sql_body))
    return queries


def main():
    con = duckdb.connect(str(DB_PATH), read_only=True)
    sql_text = SQL_PATH.read_text(encoding="utf-8")
    queries = parse_queries(sql_text)
    assert len(queries) == 12, f"Expected 12 queries, found {len(queries)}"

    results = []
    md_lines = [
        "# Zippto Night Owl — Answers to the 12 Business Questions (M3)",
        "",
        "All queries executed directly in **DuckDB** against cleaned data (`outputs/zippto.duckdb`). Full SQL file: [`sql/12_questions.sql`](../sql/12_questions.sql).",
        "",
    ]

    for qid, title, sql in queries:
        df = con.execute(sql).df()
        print(f"\n=== {qid}: {title} ===")
        print(df.to_string(index=False))

        results.append({
            "qid": qid,
            "question": title,
            "sql": sql,
            "rows": df.to_dict(orient="records"),
        })

        md_lines.append(f"## {qid}: {title}")
        md_lines.append("")
        md_lines.append(df_to_md(df))
        md_lines.append("")
        md_lines.append("<details><summary>SQL Query</summary>")
        md_lines.append("")
        md_lines.append("```sql")
        md_lines.append(sql + ";")
        md_lines.append("```")
        md_lines.append("</details>")
        md_lines.append("")

    con.close()

    (OUT / "q12_answers.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (OUT / "q12_answers.md").write_text("\n".join(md_lines), encoding="utf-8")
    print("\nSaved outputs/q12_answers.json and outputs/q12_answers.md")


if __name__ == "__main__":
    main()
