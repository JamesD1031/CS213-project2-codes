# IMDb + TMDB -> FilmDB ETL Pipeline

这个 ETL 流水线用于将 IMDb 官方数据集导入到课程的 FilmDB 数据库中，同时使用 TMDB API 补充电影的制片国家信息。

## 目录结构

```
etl/
├── config.py          # 配置文件（路径、选片规则；不包含任何密钥）
├── tmdb_country.py    # TMDB API 客户端（带缓存和限流）
├── sql_writer.py      # SQL 语句生成器
├── etl_imdb.py        # 主 ETL 流水线
├── README.md          # 本文件
└── out/               # 输出目录（自动创建）
    ├── filmdb_update_pg.sql   # PostgreSQL 版最终更新 SQL
    ├── filmdb_update_og.sql   # openGauss 兼容版最终更新 SQL（由 convert_to_og.py 生成）
    ├── movie_list.csv      # 电影清单
    └── tmdb_cache.jsonl    # TMDB API 缓存
```

## 前置条件

1. **Python 3.7+** 已安装
2. 安装依赖：
   ```bash
   pip install requests
   ```
3. **IMDb 数据文件** 已下载到仓库根目录的 `IMDb/`：
   - `title.basics.tsv.gz`
   - `title.ratings.tsv.gz`
   - `title.principals.tsv.gz`
   - `name.basics.tsv.gz`
   - `title.akas.tsv.gz`
4. 设置 TMDB Token（不提交到仓库）：
   ```bash
   export TMDB_READ_TOKEN='...'
   ```

## 运行方式

```bash
python3 etl/etl_imdb.py
```

## 选片规则（可在 config.py 中修改）

- **年份范围**: 2019-2024

- **最低投票数**: 20,000

- **电影数量**: 500 部 

  > 这里考虑到原数据库也仅有500行，所以没有进行大幅度添加

- **每年均匀分布**: 自动从每个年份选取等量电影，确保覆盖所有年份

## 输出文件

### 1. `out/filmdb_update_pg.sql`

可直接在 PostgreSQL 中执行的 SQL 文件：
```bash
psql -d filmdb -f etl/out/filmdb_update_pg.sql
```

### 1.1 `out/filmdb_update_og.sql`

openGauss 兼容版（将 `ON CONFLICT DO NOTHING` 转为 `WHERE NOT EXISTS`）：
```bash
python3 etl/convert_to_og.py
psql -d filmdb -f etl/out/filmdb_update_og.sql
```

### 2. `out/movie_list.csv`
电影清单，包含：
- title, year, country, imdb_tconst, tmdb_id

## 设计取舍

### 1. Country 来源
- IMDb 不提供 production country
- 使用 TMDB API 的 `/find/{imdb_id}` + `/movie/{tmdb_id}` 接口补充
- 取 `production_countries[0]` 作为主国家

### 2. People 处理
- `primaryName` 按最后一个空格拆分为 `first_name` + `surname`
- 单名（如艺名）：`first_name = 名字`, `surname = '?'`
- 同名冲突：若出生年相近则复用 ID，否则在 `first_name` 后追加 `#nconst`

### 3. Credits 处理
- 只保留 actor/actress (→ 'A') 和 director (→ 'D')
- 每部电影最多 10 个演员（按 ordering 排序取前 10）

### 4. 全文索引
- 使用正则表达式分词
- 保留 >= 2 字符的 token
- 支持中日韩字符

### 5. ID 分配
- Movie ID 从 10000 开始
- People ID 从 20000 开始
- Title ID 从 50000 开始
- 避免与现有 filmdb 数据冲突

## TMDB API 限流

- 每次请求间隔 100ms
- 遇到 429 时指数退避（2^n 秒 + 随机抖动）
- 所有请求结果缓存到 `tmdb_cache.jsonl`，避免重复请求

## 常见问题

### Q: TMDB 找不到某部电影怎么办？
A: 使用默认国家 `us`，并在缓存中记录 `error: not_found`

### Q: 如何修改电影数量？
A: 编辑 `config.py` 中的 `MOVIE_LIMIT`

### Q: 如何查看 TMDB 缓存？
A: 缓存在 `out/tmdb_cache.jsonl`，每行一个 JSON 对象

## 验证

导入后可运行以下查询验证：
```sql
-- 检查电影数量
SELECT COUNT(*) FROM movies WHERE movieid >= 10000;

-- 检查年份分布
SELECT year_released, COUNT(*) 
FROM movies WHERE movieid >= 10000 
GROUP BY year_released ORDER BY year_released;

-- 检查国家分布
SELECT country, COUNT(*) 
FROM movies WHERE movieid >= 10000 
GROUP BY country ORDER BY COUNT(*) DESC LIMIT 10;
```
