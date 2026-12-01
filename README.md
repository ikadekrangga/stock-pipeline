# Stock Pipeline

A small data pipeline that collects daily stock prices from the Indonesia Stock
Exchange (IDX), loads them into PostgreSQL, and transforms them with SQL.

I'm building this project to learn data engineering from the ground up:
Linux, Docker, Python, SQL, and scheduling a pipeline that runs on its own.

## Status

Work in progress. The development server and tooling are set up.
Next step: extracting daily price data with Python.

## Planned pipeline

```
Stock price API  ->  Python (extract)  ->  raw files
                                              |
                                              v
                                 PostgreSQL in Docker (load)
                                              |
                                              v
                              SQL transforms (clean tables, metrics)
                                              |
                                              v
                               scheduled to run every trading day
```

## Tech stack

- Ubuntu Server 26.04 LTS (running in a VM)
- Python 3.14, managed with [uv](https://docs.astral.sh/uv/)
- Docker
- PostgreSQL (planned)
- ruff and pre-commit for code quality
- Git and GitHub, with a branch + pull request workflow

## Project structure

```
.
├── config/      # pipeline settings (e.g. list of tickers)
├── docs/        # notes and documentation
├── src
|   |-stock_pipeline/    # Python code
├── scripts/     # bash scripts to run the pipeline
├── sql/
│   ├── schema/      # table and role definitions
│   ├── transform/   # SQL transformations
│   └── quality/     # data quality checks
└── tests/       # unit tests
```

## Setup

Requirements: Linux, [uv](https://docs.astral.sh/uv/), and Git.

```bash
git clone git@github.com:ikadekrangga/stock-pipeline.git
cd stock-pipeline
uv sync
uv run pre-commit install
```

`uv sync` creates the virtual environment and installs the exact package versions
from `uv.lock`. `pre-commit install` sets up the checks that run before every commit.

## Docs

- [Server setup notes](docs/server-setup.md): how the Ubuntu server was set up
  and secured (SSH keys, firewall, automatic security updates)

## Running tests

``` bash
uv run pytest
```
