"""
ETL config - IMDb + TMDB -> FilmDB

Notes:
- No secrets are committed. Set `TMDB_READ_TOKEN` in your environment to enable TMDB calls.
- Paths are resolved relative to this file, so running from any working directory is OK.
"""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent

# ==================== Paths ====================
IMDB_DIR = Path(os.environ.get("IMDB_DIR", REPO_ROOT / "IMDb"))
PATH_TITLE_BASICS = str(IMDB_DIR / "title.basics.tsv.gz")
PATH_TITLE_RATINGS = str(IMDB_DIR / "title.ratings.tsv.gz")
PATH_TITLE_PRINCIPALS = str(IMDB_DIR / "title.principals.tsv.gz")
PATH_NAME_BASICS = str(IMDB_DIR / "name.basics.tsv.gz")
PATH_TITLE_AKAS = str(IMDB_DIR / "title.akas.tsv.gz")

OUTPUT_DIR = Path(os.environ.get("ETL_OUTPUT_DIR", BASE_DIR / "out"))
OUTPUT_SQL_PATH = str(OUTPUT_DIR / "filmdb_update_pg.sql")
OUTPUT_MOVIE_LIST_CSV = str(OUTPUT_DIR / "movie_list.csv")
TMDB_CACHE_PATH = str(OUTPUT_DIR / "tmdb_cache.jsonl")

# ==================== Movie selection ====================
YEAR_FROM = 2019
YEAR_TO = 2024
MIN_VOTES = 20000
MOVIE_LIMIT = 500

# ==================== TMDB ====================
TMDB_READ_TOKEN = os.environ.get("TMDB_READ_TOKEN")
DEFAULT_COUNTRY = "us"

# ==================== Processing ====================
TOP_CAST = 10
BORN_FALLBACK = 0

# ==================== FilmDB ID starts ====================
MOVIE_ID_START = 10000
PEOPLE_ID_START = 20000
TITLE_ID_START = 50000
