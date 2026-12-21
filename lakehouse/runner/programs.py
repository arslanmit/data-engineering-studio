"""Build disposable notebook sessions and check Spark challenge results."""

import json
import secrets

LANGUAGES = {"sql", "pyspark", "scala"}
MAX_CODE_BYTES = 12_288
MAX_CELLS = 6


def validate_source(code):
    if not isinstance(code, str) or not code.strip():
        raise ValueError("Enter a cell to run.")
    body = code.encode("utf-8")
    if len(body) > MAX_CODE_BYTES:
        raise ValueError(f"Enter at most {MAX_CODE_BYTES} bytes of code per cell.")
    return body


def session_program(cells):
    """Combine compatible cells into a script for the existing Spark image."""
    if not isinstance(cells, list) or not 1 <= len(cells) <= MAX_CELLS:
        raise ValueError(f"Send between 1 and {MAX_CELLS} cells.")
    for cell in cells:
        if not isinstance(cell, dict) or set(cell) != {"language", "code"}:
            raise ValueError("Each cell requires a language and code.")
        language = cell["language"]
        if not isinstance(language, str) or language not in LANGUAGES:
            raise ValueError("Choose sql, pyspark or scala.")
        validate_source(cell["code"])
    languages = {cell["language"] for cell in cells}
    if "scala" in languages:
        if len(languages) != 1:
            raise ValueError("Run Scala cells as a separate Scala session.")
        lines = [
            f'println("\\n--- Cell {index} · Scala ---")\n{cell["code"]}'
            for index, cell in enumerate(cells, 1)
        ]
        return "scala", "\n\n".join(lines).encode("utf-8")

    # User definitions live in a namespace shared by the Python cells.
    lines = ['_studio_scope = {"spark": spark, "__name__": "__main__"}']
    for index, cell in enumerate(cells, 1):
        language, code = cell["language"], cell["code"]
        lines.append(f"print('\\n--- Cell {index} · {language.upper()} ---', flush=True)")
        if language == "sql":
            lines.append(f"spark.sql({code!r}).show(40, truncate=False)")
        else:
            lines.append(f"exec(compile({code!r}, '<cell {index}>', 'exec'), _studio_scope)")
    return "pyspark", "\n".join(lines).encode("utf-8")


def grade_program(language, code):
    """Generate input cases and keep expected answers in the HTTP process."""
    validate_source(code)
    points = secrets.randbelow(90) + 10
    player = secrets.randbelow(9000) + 1000
    cases = [
        [(player + 7, points), (player, 2), (player + 7, points), (player + 1, 0), (player, -4)],
        [(player, -2), (player + 5, 0), (player + 6, None)],
        [(player + 4, points + 1), (player + 1, 12), (player + 4, 3), (player + 4, None)],
    ]
    secrets.SystemRandom().shuffle(cases[0])
    secrets.SystemRandom().shuffle(cases[2])
    expected = []
    queries = []
    for rows in cases:
        totals = {}
        values = []
        for key, value in rows:
            if value is not None and value > 0:
                totals[key] = totals.get(key, 0) + value
            point_sql = str(value) if value is not None else "NULL"
            values.append(f"({key},{point_sql})")
        expected.append([list(pair) for pair in sorted(totals.items())])
        queries.append("SELECT * FROM VALUES " + ",".join(values) + " AS fixture(player,points)")

    marker = "STUDIO_GRADE_" + secrets.token_hex(16) + "="
    if language == "pyspark":
        program = f"""
import json
{code}

for _studio_query in {queries!r}:
    _studio_result = awards(spark.sql(_studio_query))
    if _studio_result.columns != ["player", "total"]:
        raise ValueError("Use exactly player and total.")
    _studio_rows = [list(row) for row in _studio_result.take(20)]
    print({marker!r} + json.dumps(_studio_rows), flush=True)
"""
    elif language == "scala":
        statements = "\n".join(f"printResult(spark.sql({json.dumps(query)}))" for query in queries)
        program = f"""
{code}

def printResult(input: org.apache.spark.sql.DataFrame): Unit = {{
  val output = awards(input)
  require(output.columns.toSeq == Seq("player", "total"))
  val rows = output.take(20).map(row => {{
    require(row.get(0).isInstanceOf[java.lang.Number] && row.get(1).isInstanceOf[java.lang.Number])
    "[" + row.get(0).toString + "," + row.get(1).toString + "]"
  }})
  println("{marker}" + rows.mkString("[", ",", "]"))
}}
{statements}
"""
    else:
        raise ValueError("Choose pyspark or scala.")
    return program.encode("utf-8"), marker, expected


def check_grade(result, marker, expected):
    if result.get("error") or result.get("exitCode") != 0:
        return False
    try:
        rows = [json.loads(line[len(marker):]) for line in result["output"].splitlines()
                if line.startswith(marker)]
    except (ValueError, RecursionError):
        return False
    return rows == expected
