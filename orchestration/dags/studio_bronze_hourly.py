"""Optional Airflow DAG for the independent synthetic portfolio stream."""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from airflow.sdk import DAG, get_current_context, task
from airflow.timetables.interval import CronDataIntervalTimetable

from pipeline.bronze import HOUR_FORMAT, archive
from pipeline.bronze_report import report


with DAG(
    dag_id="studio_bronze_hourly",
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    schedule=CronDataIntervalTimetable("0 * * * *", timezone="UTC"),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
    tags=["portfolio", "synthetic"],
):

    @task(retries=0)
    def verify_closed_hour():
        context = get_current_context()
        start = context["data_interval_start"].astimezone(timezone.utc)
        end = context["data_interval_end"].astimezone(timezone.utc)
        if start != start.replace(minute=0, second=0, microsecond=0) or end - start != timedelta(hours=1):
            raise ValueError("Expected exactly one aligned UTC hour")
        source = Path(os.environ["STUDIO_SYNTHETIC_SOURCE"])
        root = Path(os.environ["STUDIO_BRONZE_ROOT"])
        hour = start.strftime(HOUR_FORMAT)
        archived = archive(source, root, hour, now=datetime.now(timezone.utc))
        metrics = report(root, hour, end.strftime(HOUR_FORMAT))
        return {"archive_status": archived["status"], "metrics": metrics}

    verify_closed_hour()
