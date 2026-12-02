"""Stage 5: the nightly job as an Airflow pipeline (a Dag). The same four steps as the plain script (nightly/steps.py).

What Airflow adds here: the four extracts run side by side, each with retries; transform waits for all four;
the load takes the day's rows out first, so running it twice leaves the same rows; the check fails the run when the
warehouse and the shards disagree; every try's state is kept, and a missed day can be run afterwards (a backfill).
"""
import datetime as dt
import sys

import pendulum
from airflow.sdk import dag, get_current_context, task

sys.path.insert(0, "/pipelines/nightly")
import steps  # noqa: E402

NY = pendulum.timezone("America/New_York")


def the_day() -> str:
    """The day this run is for: the day before its logical date, in New York. (Airflow 3's cron schedule gives a
    run a data interval that starts and ends at the same moment, so the day is taken from the logical date.)"""
    logical = get_current_context()["logical_date"].in_timezone(NY)
    return str(logical.date() - dt.timedelta(days=1))


@dag(
    dag_id="nightly_orders",
    schedule="0 2 * * *",
    start_date=pendulum.datetime(2026, 11, 20, tz=NY),
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 3, "retry_delay": dt.timedelta(seconds=45)},
    tags=["stage5"],
)
def nightly_orders():
    @task
    def extract(shard: int) -> int:
        return steps.extract(the_day(), shard)

    @task(retries=0)
    def transform(rows: list[int]) -> int:
        steps.make_bucket()
        return steps.transform(the_day())

    @task(retries=0)
    def load(rows: int) -> int:
        return steps.load(the_day(), replace=True)

    @task(retries=0)
    def check(rows: int) -> None:
        if not steps.check(the_day()):
            raise ValueError(f"the warehouse does not match the shards for {the_day()}")

    extracted = [extract.override(task_id=f"extract_shard_{s}")(s) for s in range(len(steps.split.SHARDS))]
    check(load(transform(extracted)))


nightly_orders()
