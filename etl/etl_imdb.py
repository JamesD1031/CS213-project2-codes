"""
主ETL流水线 - IMDb + TMDB -> FilmDB
"""

import gzip
import csv
import os
import sys
from typing import Dict, List, Set, Optional, Tuple
from collections import defaultdict

csv.field_size_limit(sys.maxsize)

from config import (
    PATH_TITLE_BASICS, PATH_TITLE_RATINGS, PATH_TITLE_PRINCIPALS,
    PATH_NAME_BASICS, PATH_TITLE_AKAS, OUTPUT_DIR, OUTPUT_SQL_PATH,
    OUTPUT_MOVIE_LIST_CSV, YEAR_FROM, YEAR_TO, MIN_VOTES, MOVIE_LIMIT,
    TOP_CAST, BORN_FALLBACK, MOVIE_ID_START, PEOPLE_ID_START, TITLE_ID_START
)
from tmdb_country import TMDBClient, get_country_info
from sql_writer import SQLWriter, tokenize_title


def read_tsv_gz(filepath: str, limit: int = None):
    """读取gzip压缩的TSV文件"""
    with gzip.open(filepath, 'rt', encoding='utf-8') as f:
        reader = csv.DictReader(f, delimiter='\t')
        count = 0
        for row in reader:
            for key in row:
                if row[key] == '\\N':
                    row[key] = None
            yield row
            count += 1
            if limit and count >= limit:
                break


def parse_int(val: str) -> Optional[int]:
    """安全解析整数"""
    if val is None:
        return None
    try:
        return int(val)
    except (ValueError, TypeError):
        return None


def split_name(primary_name: str) -> Tuple[Optional[str], str]:
    """拆分全名为名和姓"""
    if not primary_name:
        return (None, '?')
    
    parts = primary_name.strip().split()
    if len(parts) == 1:
        return (parts[0], '?')
    else:
        surname = parts[-1]
        first_name = ' '.join(parts[:-1])
        return (first_name, surname)


class IMDbETL:
    """IMDb -> FilmDB ETL处理类"""
    
    def __init__(self):
        self.tmdb = TMDBClient()
        self.sql = SQLWriter()
        
        self.movies: Dict[str, dict] = {}
        self.people: Dict[str, dict] = {}
        self.credits: List[dict] = []
        self.alt_titles: Dict[str, List[str]] = defaultdict(list)
        
        self.movie_id_map: Dict[str, int] = {}
        self.people_id_map: Dict[str, int] = {}
        self.people_by_name: Dict[Tuple, str] = {}
        
        self.next_movie_id = MOVIE_ID_START
        self.next_people_id = PEOPLE_ID_START
        self.next_title_id = TITLE_ID_START
        
        self.countries_used: Set[str] = set()
    
    def step1_load_movies(self):
        """加载电影数据并应用选片规则"""
        ratings: Dict[str, dict] = {}
        for row in read_tsv_gz(PATH_TITLE_RATINGS):
            tconst = row['tconst']
            num_votes = parse_int(row.get('numVotes'))
            avg_rating = row.get('averageRating')
            if num_votes and num_votes >= MIN_VOTES:
                ratings[tconst] = {
                    'numVotes': num_votes,
                    'averageRating': float(avg_rating) if avg_rating else 0
                }
        
        candidates = []
        for row in read_tsv_gz(PATH_TITLE_BASICS):
            tconst = row['tconst']
            
            if row.get('titleType') != 'movie':
                continue
            
            year = parse_int(row.get('startYear'))
            if year is None or year < YEAR_FROM or year > YEAR_TO:
                continue
            
            if tconst not in ratings:
                continue
            
            runtime = parse_int(row.get('runtimeMinutes'))
            
            candidates.append({
                'tconst': tconst,
                'primaryTitle': row.get('primaryTitle', ''),
                'originalTitle': row.get('originalTitle'),
                'startYear': year,
                'runtimeMinutes': runtime,
                'numVotes': ratings[tconst]['numVotes'],
                'averageRating': ratings[tconst]['averageRating']
            })
        
        # 按年份均匀分配
        by_year = defaultdict(list)
        for m in candidates:
            by_year[m['startYear']].append(m)
        
        for year in by_year:
            by_year[year].sort(key=lambda x: x['numVotes'], reverse=True)
        
        num_years = YEAR_TO - YEAR_FROM + 1
        per_year = MOVIE_LIMIT // num_years
        extra = MOVIE_LIMIT % num_years
        
        selected = []
        for year in sorted(by_year.keys()):
            take = per_year + (1 if extra > 0 else 0)
            extra -= 1
            selected.extend(by_year[year][:take])
        
        if len(selected) < MOVIE_LIMIT:
            remaining = sorted(candidates, key=lambda x: x['numVotes'], reverse=True)
            selected_tconsts = {m['tconst'] for m in selected}
            for m in remaining:
                if m['tconst'] not in selected_tconsts:
                    selected.append(m)
                    if len(selected) >= MOVIE_LIMIT:
                        break
        
        for movie in selected[:MOVIE_LIMIT]:
            self.movies[movie['tconst']] = movie
    
    def step2_fetch_countries(self):
        """从TMDB获取制片国家"""
        for tconst, movie in self.movies.items():
            country = self.tmdb.get_movie_country(tconst)
            movie['country'] = country
            self.countries_used.add(country)
    
    def step3_load_principals(self):
        """加载演职人员信息"""
        movie_tconsts = set(self.movies.keys())
        needed_people: Set[str] = set()
        
        movie_principals = defaultdict(list)
        
        for row in read_tsv_gz(PATH_TITLE_PRINCIPALS):
            tconst = row['tconst']
            if tconst not in movie_tconsts:
                continue
            
            category = row.get('category', '')
            nconst = row.get('nconst')
            
            if not nconst:
                continue
            
            if category in ('actor', 'actress'):
                credited_as = 'A'
            elif category == 'director':
                credited_as = 'D'
            else:
                continue
            
            movie_principals[tconst].append({
                'nconst': nconst,
                'credited_as': credited_as,
                'ordering': parse_int(row.get('ordering')) or 999
            })
            needed_people.add(nconst)
        
        for tconst, principals in movie_principals.items():
            principals.sort(key=lambda x: x['ordering'])
            
            actor_count = 0
            for p in principals:
                if p['credited_as'] == 'A':
                    if actor_count >= TOP_CAST:
                        continue
                    actor_count += 1
                
                self.credits.append({
                    'tconst': tconst,
                    'nconst': p['nconst'],
                    'credited_as': p['credited_as']
                })
        
        self._needed_people = needed_people
    
    def step4_load_people(self):
        """加载人物基本信息"""
        found = 0
        for row in read_tsv_gz(PATH_NAME_BASICS):
            nconst = row['nconst']
            if nconst not in self._needed_people:
                continue
            
            primary_name = row.get('primaryName', '')
            first_name, surname = split_name(primary_name)
            birth_year = parse_int(row.get('birthYear'))
            death_year = parse_int(row.get('deathYear'))
            
            self.people[nconst] = {
                'nconst': nconst,
                'primaryName': primary_name,
                'first_name': first_name,
                'surname': surname,
                'birthYear': birth_year if birth_year else BORN_FALLBACK,
                'deathYear': death_year
            }
            found += 1
        
        # 为缺失的人物创建占位记录
        missing = self._needed_people - set(self.people.keys())
        for nconst in missing:
            self.people[nconst] = {
                'nconst': nconst,
                'primaryName': f'Unknown {nconst}',
                'first_name': 'Unknown',
                'surname': nconst,
                'birthYear': BORN_FALLBACK,
                'deathYear': None
            }
    
    def step5_load_alt_titles(self):
        """加载多语言别名"""
        movie_tconsts = set(self.movies.keys())
        
        for row in read_tsv_gz(PATH_TITLE_AKAS):
            tconst = row.get('titleId')
            if tconst not in movie_tconsts:
                continue
            
            title = row.get('title')
            if title:
                self.alt_titles[tconst].append(title)
        
        for tconst, movie in self.movies.items():
            if movie['primaryTitle']:
                self.alt_titles[tconst].append(movie['primaryTitle'])
            if movie.get('originalTitle') and movie['originalTitle'] != movie['primaryTitle']:
                self.alt_titles[tconst].append(movie['originalTitle'])
    
    def step6_assign_ids(self):
        """分配FilmDB ID"""
        for tconst in self.movies:
            self.movie_id_map[tconst] = self.next_movie_id
            self.next_movie_id += 1
        
        for nconst, person in self.people.items():
            key = (person['surname'], person['first_name'])
            
            if key in self.people_by_name:
                existing_nconst = self.people_by_name[key]
                existing = self.people[existing_nconst]
                
                if abs(person['birthYear'] - existing['birthYear']) <= 5:
                    self.people_id_map[nconst] = self.people_id_map[existing_nconst]
                else:
                    person['first_name'] = f"{person['first_name']}#{nconst[-4:]}"
                    self.people_id_map[nconst] = self.next_people_id
                    self.next_people_id += 1
            else:
                self.people_by_name[key] = nconst
                self.people_id_map[nconst] = self.next_people_id
                self.next_people_id += 1
    
    def step7_generate_sql(self):
        """生成SQL语句"""
        self.sql.add_comment("=" * 60)
        self.sql.add_comment("FilmDB Update - IMDb ETL Pipeline")
        self.sql.add_comment(f"Movies: {len(self.movies)}, People: {len(self.people)}")
        self.sql.add_comment("=" * 60)
        self.sql.add_blank()
        self.sql.begin_transaction()
        self.sql.add_blank()
        
        # Countries
        self.sql.add_comment("-" * 40)
        self.sql.add_comment("COUNTRIES")
        self.sql.add_comment("-" * 40)
        for code in sorted(self.countries_used):
            name, continent = get_country_info(code)
            self.sql.insert_country(code, name, continent)
        self.sql.add_blank()
        
        # Movies
        self.sql.add_comment("-" * 40)
        self.sql.add_comment("MOVIES")
        self.sql.add_comment("-" * 40)
        for tconst, movie in self.movies.items():
            movieid = self.movie_id_map[tconst]
            self.sql.insert_movie(
                movieid=movieid,
                title=movie['primaryTitle'],
                country=movie['country'],
                year_released=movie['startYear'],
                runtime=movie.get('runtimeMinutes')
            )
        self.sql.add_blank()
        
        # People
        self.sql.add_comment("-" * 40)
        self.sql.add_comment("PEOPLE")
        self.sql.add_comment("-" * 40)
        inserted_people = set()
        for nconst, person in self.people.items():
            peopleid = self.people_id_map.get(nconst)
            if peopleid is None or peopleid in inserted_people:
                continue
            inserted_people.add(peopleid)
            
            self.sql.insert_person(
                peopleid=peopleid,
                first_name=person['first_name'],
                surname=person['surname'],
                born=person['birthYear'],
                died=person.get('deathYear'),
                gender='?'
            )
        self.sql.add_blank()
        
        # Credits
        self.sql.add_comment("-" * 40)
        self.sql.add_comment("CREDITS")
        self.sql.add_comment("-" * 40)
        credit_keys = set()
        for credit in self.credits:
            movieid = self.movie_id_map.get(credit['tconst'])
            peopleid = self.people_id_map.get(credit['nconst'])
            
            if not movieid or not peopleid:
                continue
            
            key = (movieid, peopleid, credit['credited_as'])
            if key in credit_keys:
                continue
            credit_keys.add(key)
            
            self.sql.insert_credit(movieid, peopleid, credit['credited_as'])
        self.sql.add_blank()
        
        # Alt Titles
        self.sql.add_comment("-" * 40)
        self.sql.add_comment("ALT_TITLES")
        self.sql.add_comment("-" * 40)
        title_map = {}
        for tconst, titles in self.alt_titles.items():
            movieid = self.movie_id_map.get(tconst)
            if not movieid:
                continue
            
            seen_titles = set()
            for title in titles:
                if not title or title in seen_titles:
                    continue
                seen_titles.add(title)
                
                key = (movieid, title)
                if key in title_map:
                    continue
                
                titleid = self.next_title_id
                self.next_title_id += 1
                title_map[key] = titleid
                
                self.sql.insert_alt_title(titleid, movieid, title)
        self.sql.add_blank()
        
        # FT Index
        self.sql.add_comment("-" * 40)
        self.sql.add_comment("MOVIE_TITLE_FT_INDEX2")
        self.sql.add_comment("-" * 40)
        ft_keys = set()
        for (movieid, title), titleid in title_map.items():
            tokens = tokenize_title(title)
            for token in tokens:
                key = (token, movieid, titleid)
                if key in ft_keys:
                    continue
                ft_keys.add(key)
                self.sql.insert_ft_index(token, movieid, titleid)
        self.sql.add_blank()
        
        self.sql.commit_transaction()
        
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        self.sql.write_to_file(OUTPUT_SQL_PATH)
    
    def step8_export_csv(self):
        """导出电影清单CSV"""
        with open(OUTPUT_MOVIE_LIST_CSV, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['title', 'year', 'country', 'imdb_tconst', 'tmdb_id'])
            
            for tconst, movie in sorted(self.movies.items(), key=lambda x: x[1]['startYear']):
                tmdb_id = self.tmdb.get_tmdb_id(tconst)
                writer.writerow([
                    movie['primaryTitle'],
                    movie['startYear'],
                    movie['country'],
                    tconst,
                    tmdb_id or ''
                ])
    
    def run(self):
        """执行完整ETL流程"""
        self.step1_load_movies()
        self.step2_fetch_countries()
        self.step3_load_principals()
        self.step4_load_people()
        self.step5_load_alt_titles()
        self.step6_assign_ids()
        self.step7_generate_sql()
        self.step8_export_csv()


if __name__ == "__main__":
    etl = IMDbETL()
    etl.run()
