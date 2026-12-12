import sqlite3
import pandas as pd

DB_PATH = "data/support_db.sqlite"
SQL_PATH = "src/02_kpi_analysis.sql"


def run_kpi_queries():
    conn = sqlite3.connect(DB_PATH)
    with open(SQL_PATH, "r", encoding="utf-8") as f:
        sql_script = f.read()

    # Split by semicolon and run each query cleanly
    queries = sql_script.split(";")
    query_num = 0

    for raw_block in queries:
        # Extract comment title if present
        comments = [
            line.replace("--", "").strip()
            for line in raw_block.strip().splitlines()
            if line.strip().startswith("-- KPI")
        ]
        sql_lines = [
            line
            for line in raw_block.strip().splitlines()
            if not line.strip().startswith("--")
        ]
        clean_sql = "\n".join(sql_lines).strip()

        if not clean_sql:
            continue

        query_num += 1
        title = comments[0] if comments else f"Query {query_num}"
        print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")
        df_result = pd.read_sql_query(clean_sql, conn)
        print(df_result.to_string(index=False))

    conn.close()


if __name__ == "__main__":
    run_kpi_queries()