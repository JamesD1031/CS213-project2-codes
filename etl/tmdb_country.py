"""
TMDB API客户端 - 获取电影制片国家信息
"""

import json
import os
import time
import random
import requests
from typing import Optional, Dict

from config import TMDB_READ_TOKEN, TMDB_CACHE_PATH, DEFAULT_COUNTRY


class TMDBClient:
    """TMDB API客户端，带缓存和限流"""
    
    BASE_URL = "https://api.themoviedb.org/3"
    
    def __init__(self, cache_path: str = TMDB_CACHE_PATH):
        self.cache_path = cache_path
        self.cache: Dict[str, dict] = {}
        self.enabled = bool(TMDB_READ_TOKEN)
        self.headers = (
            {"Authorization": f"Bearer {TMDB_READ_TOKEN}", "accept": "application/json"}
            if self.enabled
            else {}
        )
        self._load_cache()
    
    def _load_cache(self):
        """加载缓存"""
        if os.path.exists(self.cache_path):
            with open(self.cache_path, 'r', encoding='utf-8') as f:
                for line in f:
                    try:
                        entry = json.loads(line.strip())
                        if 'imdb_id' in entry:
                            self.cache[entry['imdb_id']] = entry
                    except json.JSONDecodeError:
                        continue
    
    def _save_cache_entry(self, entry: dict):
        """保存单条缓存"""
        os.makedirs(os.path.dirname(self.cache_path), exist_ok=True)
        with open(self.cache_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(entry, ensure_ascii=False) + '\n')
    
    def _request_with_retry(self, url: str, max_retries: int = 5) -> Optional[dict]:
        """带重试的请求"""
        if not self.enabled:
            return None
        for attempt in range(max_retries):
            try:
                resp = requests.get(url, headers=self.headers, timeout=10)
                
                if resp.status_code == 200:
                    return resp.json()
                elif resp.status_code == 429:
                    wait_time = (2 ** attempt) + random.uniform(0, 1)
                    time.sleep(wait_time)
                elif resp.status_code == 404:
                    return None
                else:
                    return None
            except requests.RequestException:
                time.sleep(1)
        
        return None
    
    def find_movie_by_imdb(self, imdb_id: str) -> Optional[int]:
        """通过IMDb ID查找TMDB ID"""
        url = f"{self.BASE_URL}/find/{imdb_id}?external_source=imdb_id"
        result = self._request_with_retry(url)
        
        if result and result.get('movie_results'):
            return result['movie_results'][0]['id']
        return None
    
    def get_movie_country(self, imdb_id: str) -> str:
        """获取电影制片国家代码"""
        if imdb_id in self.cache:
            return self.cache[imdb_id].get('country', DEFAULT_COUNTRY)
        if not self.enabled:
            entry = {'imdb_id': imdb_id, 'tmdb_id': None, 'country': DEFAULT_COUNTRY, 'error': 'tmdb_token_missing'}
            self.cache[imdb_id] = entry
            self._save_cache_entry(entry)
            return DEFAULT_COUNTRY
        
        tmdb_id = self.find_movie_by_imdb(imdb_id)
        
        if not tmdb_id:
            entry = {'imdb_id': imdb_id, 'tmdb_id': None, 'country': DEFAULT_COUNTRY}
            self.cache[imdb_id] = entry
            self._save_cache_entry(entry)
            return DEFAULT_COUNTRY
        
        url = f"{self.BASE_URL}/movie/{tmdb_id}"
        details = self._request_with_retry(url)
        
        country = DEFAULT_COUNTRY
        if details and details.get('production_countries'):
            country = details['production_countries'][0]['iso_3166_1'].lower()
        
        entry = {
            'imdb_id': imdb_id,
            'tmdb_id': tmdb_id,
            'country': country,
            'production_countries': [c['iso_3166_1'] for c in details.get('production_countries', [])] if details else []
        }
        self.cache[imdb_id] = entry
        self._save_cache_entry(entry)
        
        time.sleep(0.1)
        return country
    
    def get_tmdb_id(self, imdb_id: str) -> Optional[int]:
        """获取缓存的TMDB ID"""
        if imdb_id in self.cache:
            return self.cache[imdb_id].get('tmdb_id')
        return None


# 国家代码映射表
COUNTRY_NAMES = {
    'us': ('United States', 'NORTH AMERICA'),
    'gb': ('United Kingdom', 'EUROPE'),
    'uk': ('United Kingdom', 'EUROPE'),
    'fr': ('France', 'EUROPE'),
    'de': ('Germany', 'EUROPE'),
    'jp': ('Japan', 'ASIA'),
    'cn': ('China', 'ASIA'),
    'kr': ('South Korea', 'ASIA'),
    'in': ('India', 'ASIA'),
    'it': ('Italy', 'EUROPE'),
    'es': ('Spain', 'EUROPE'),
    'ca': ('Canada', 'NORTH AMERICA'),
    'au': ('Australia', 'OCEANIA'),
    'br': ('Brazil', 'SOUTH AMERICA'),
    'mx': ('Mexico', 'NORTH AMERICA'),
    'ru': ('Russia', 'EUROPE'),
    'se': ('Sweden', 'EUROPE'),
    'dk': ('Denmark', 'EUROPE'),
    'no': ('Norway', 'EUROPE'),
    'nl': ('Netherlands', 'EUROPE'),
    'be': ('Belgium', 'EUROPE'),
    'at': ('Austria', 'EUROPE'),
    'ch': ('Switzerland', 'EUROPE'),
    'ie': ('Ireland', 'EUROPE'),
    'nz': ('New Zealand', 'OCEANIA'),
    'ar': ('Argentina', 'SOUTH AMERICA'),
    'hk': ('Hong Kong', 'ASIA'),
    'tw': ('Taiwan', 'ASIA'),
    'th': ('Thailand', 'ASIA'),
    'pl': ('Poland', 'EUROPE'),
    'za': ('South Africa', 'AFRICA'),
    'tr': ('Turkey', 'ASIA'),
    'il': ('Israel', 'ASIA'),
    'eg': ('Egypt', 'AFRICA'),
    'ng': ('Nigeria', 'AFRICA'),
    'ph': ('Philippines', 'ASIA'),
    'id': ('Indonesia', 'ASIA'),
    'my': ('Malaysia', 'ASIA'),
    'sg': ('Singapore', 'ASIA'),
}


def get_country_info(code: str) -> tuple:
    """获取国家名称和大洲"""
    code = code.lower()
    if code in COUNTRY_NAMES:
        return COUNTRY_NAMES[code]
    return (code.upper(), 'UNKNOWN')
