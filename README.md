# CS213 Project2 (code)

This repository contains the ETL scripts and final SQL artifacts for Project2.

## What’s included

- `etl/`: IMDb + TMDB ETL pipeline (generates FilmDB update SQL)
- `etl/out/filmdb_update_pg.sql`: final PostgreSQL update SQL
- `etl/out/filmdb_update_og.sql`: final openGauss-compatible update SQL
- `etl/out/movie_list.csv`: the selected movie list (500)
- `filmdb_opengauss.sql`: openGauss-compatible import script for the provided `filmdb.sql`

## Quick start (ETL)

1. Download IMDb data files into `IMDb/` (not committed):
   - `title.basics.tsv.gz`
   - `title.ratings.tsv.gz`
   - `title.principals.tsv.gz`
   - `name.basics.tsv.gz`
   - `title.akas.tsv.gz`
2. Set TMDB token (required):
   - `export TMDB_READ_TOKEN='...'`
3. Run:
   - `python3 etl/etl_imdb.py`

Then generate openGauss SQL:

- `python3 etl/convert_to_og.py`
