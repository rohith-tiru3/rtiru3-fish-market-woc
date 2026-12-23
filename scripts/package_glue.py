"""Create a self-contained Glue job script with the local SQL and Python modules."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def package():
    sources = {}
    for name in (
        "quality/gold.py",
        "transformation/silver_sales.py",
        "transformation/silver_sales.sql",
        "transformation/gold.py",
        "transformation/gold.sql",
        "transformation/gold_reports.sql",
    ):
        path = Path("src") / name
        sources[path.as_posix()] = (ROOT / path).read_text()
    entry = (ROOT / "src/orchestration/glue_job.py").read_text()
    return entry.replace("SOURCES = {}", f"SOURCES = {sources!r}")


if __name__ == "__main__":
    target = ROOT / ".aws-sam/glue_job.py"
    target.parent.mkdir(exist_ok=True)
    target.write_text(package())
    print(target)
