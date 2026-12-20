"""Inside the notebook container, prepare a single disposable Spark session."""

import os
import sys
from pathlib import Path


def main():
    language = sys.argv[1]
    code = sys.stdin.read()
    if language == "scala":
        import pyspark

        jars = Path(pyspark.__file__).parent / "jars"
        script = Path("/tmp/NotebookCell.scala")
        script.write_text(
            """
import org.apache.spark.sql.SparkSession

val spark = SparkSession.builder.master("local[2]").appName("Notebook cell")
  .config("spark.ui.enabled", "false")
  .config("spark.driver.bindAddress", "127.0.0.1")
  .config("spark.driver.host", "127.0.0.1")
  .config("spark.sql.shuffle.partitions", "2")
  .getOrCreate()
spark.sparkContext.setLogLevel("ERROR")
import spark.implicits._
try {
""" + code + """
} finally spark.stop()
""",
            encoding="utf-8",
        )
        options = [
            "--add-opens=java.base/java.lang=ALL-UNNAMED",
            "--add-opens=java.base/java.lang.invoke=ALL-UNNAMED",
            "--add-opens=java.base/java.lang.reflect=ALL-UNNAMED",
            "--add-opens=java.base/java.io=ALL-UNNAMED",
            "--add-opens=java.base/java.nio=ALL-UNNAMED",
            "--add-opens=java.base/java.util=ALL-UNNAMED",
            "--add-opens=java.base/java.util.concurrent=ALL-UNNAMED",
            "--add-opens=java.base/sun.nio.ch=ALL-UNNAMED",
            "--add-opens=java.base/sun.nio.cs=ALL-UNNAMED",
            "--add-opens=java.base/sun.security.action=ALL-UNNAMED",
            "--add-opens=java.base/sun.util.calendar=ALL-UNNAMED",
        ]
        os.execvp("java", [
            "java", "-Xmx512m", *options, "-cp", str(jars / "*"),
            "scala.tools.nsc.MainGenericRunner", "-usejavacp", "-nc", str(script),
        ])

    from pyspark.sql import SparkSession

    spark = (
        SparkSession.builder.master("local[2]").appName("Notebook cell")
        .config("spark.ui.enabled", "false")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.memory", "512m")
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    try:
        if language == "sql":
            spark.sql(code).show(40, truncate=False)
        else:
            exec(compile(code, "<notebook cell>", "exec"), {"spark": spark})
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
