"""
SQL生成器 - 生成FilmDB兼容的SQL语句
"""

import re
from typing import List, Dict, Set, Optional


def escape_sql_string(s: str) -> str:
    """转义SQL字符串中的单引号"""
    if s is None:
        return 'NULL'
    return s.replace("'", "''")


def sql_string(s: Optional[str]) -> str:
    """转换为SQL字符串或NULL"""
    if s is None or s == '':
        return 'NULL'
    return f"'{escape_sql_string(s)}'"


def sql_int(val: Optional[int]) -> str:
    """转换为SQL整数或NULL"""
    if val is None:
        return 'NULL'
    return str(val)


def sql_char(s: Optional[str], length: int = None) -> str:
    """转换为SQL char类型，可选截断"""
    if s is None or s == '':
        return 'NULL'
    if length:
        s = s[:length]
    return f"'{escape_sql_string(s)}'"


class SQLWriter:
    """FilmDB SQL语句生成器"""
    
    def __init__(self):
        self.statements: List[str] = []
        self.countries_inserted: Set[str] = set()
        
    def add_comment(self, comment: str):
        self.statements.append(f"-- {comment}")
    
    def add_blank(self):
        self.statements.append("")
    
    def begin_transaction(self):
        self.statements.append("BEGIN;")
    
    def commit_transaction(self):
        self.statements.append("COMMIT;")
    
    def insert_country(self, code: str, name: str, continent: str):
        code = code.lower()[:2]
        if code in self.countries_inserted:
            return
        self.countries_inserted.add(code)
        
        stmt = f"""INSERT INTO countries (country_code, country_name, continent)
VALUES ({sql_char(code, 2)}, {sql_string(name[:50])}, {sql_string(continent[:20])})
ON CONFLICT (country_code) DO NOTHING;"""
        self.statements.append(stmt)
    
    def insert_movie(self, movieid: int, title: str, country: str, 
                     year_released: int, runtime: Optional[int] = None):
        stmt = f"""INSERT INTO movies (movieid, title, country, year_released, runtime)
VALUES ({movieid}, {sql_string(title[:100])}, {sql_char(country, 2)}, {year_released}, {sql_int(runtime)})
ON CONFLICT (title, country, year_released) DO NOTHING;"""
        self.statements.append(stmt)
    
    def insert_person(self, peopleid: int, first_name: Optional[str], 
                      surname: str, born: int, died: Optional[int] = None,
                      gender: str = '?'):
        if born is None:
            born = 0
        
        first_name_sql = sql_string(first_name[:30] if first_name else None)
        surname_sql = sql_string(surname[:30] if surname else '?')
        
        stmt = f"""INSERT INTO people (peopleid, first_name, surname, born, died, gender)
VALUES ({peopleid}, {first_name_sql}, {surname_sql}, {born}, {sql_int(died)}, {sql_char(gender, 1)})
ON CONFLICT (surname, first_name) DO NOTHING;"""
        self.statements.append(stmt)
    
    def insert_credit(self, movieid: int, peopleid: int, credited_as: str):
        stmt = f"""INSERT INTO credits (movieid, peopleid, credited_as)
VALUES ({movieid}, {peopleid}, {sql_char(credited_as, 1)})
ON CONFLICT (movieid, peopleid, credited_as) DO NOTHING;"""
        self.statements.append(stmt)
    
    def insert_alt_title(self, titleid: int, movieid: int, title: str):
        stmt = f"""INSERT INTO alt_titles (titleid, movieid, title)
VALUES ({titleid}, {movieid}, {sql_string(title[:250])})
ON CONFLICT (movieid, title) DO NOTHING;"""
        self.statements.append(stmt)
    
    def insert_ft_index(self, title_word: str, movieid: int, titleid: int):
        title_word = title_word[:50].lower()
        stmt = f"""INSERT INTO movie_title_ft_index2 (title_word, movieid, titleid)
VALUES ({sql_string(title_word)}, {movieid}, {titleid})
ON CONFLICT (title_word, movieid, titleid) DO NOTHING;"""
        self.statements.append(stmt)
    
    def get_sql(self) -> str:
        return '\n'.join(self.statements)
    
    def write_to_file(self, filepath: str):
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(self.get_sql())


def tokenize_title(title: str) -> List[str]:
    """将标题分词用于全文索引"""
    tokens = re.split(r'[^a-zA-Z0-9\u4e00-\u9fff\u3040-\u30ff]+', title.lower())
    tokens = [t.strip() for t in tokens if t.strip() and len(t.strip()) >= 2]
    seen = set()
    result = []
    for t in tokens:
        if t not in seen:
            seen.add(t)
            result.append(t)
    return result
