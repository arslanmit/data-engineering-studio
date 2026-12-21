#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

python3 - <<'PY'
import ast
from pathlib import Path

for name, header in (
    ("bronze.py", "# Databricks notebook source"),
    ("debugging.py", "# Databricks notebook source"),
    ("performance.scala", "// Databricks notebook source"),
    ("silver.scala", "// Databricks notebook source"),
    ("gold.sql", "-- Databricks notebook source"),
    ("inspection.sql", "-- Databricks notebook source"),
):
    path = Path("notebooks") / name
    assert path.read_text().startswith(header + "\n"), path
ast.parse(Path("notebooks/bronze.py").read_text())
ast.parse(Path("notebooks/debugging.py").read_text())
print("Notebook source headers and Python syntax checked.")
PY

data_dir=$(mktemp -d)
trap 'rm -rf "$data_dir"' EXIT
export TF_DATA_DIR="$data_dir"
terraform fmt -check
terraform init -backend=false -input=false
terraform validate -no-color
terraform test -no-color
