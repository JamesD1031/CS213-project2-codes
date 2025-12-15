"""
openGauss兼容性转换脚本
将 ON CONFLICT DO NOTHING 转换为 INSERT ... WHERE NOT EXISTS 格式
"""

import re
from pathlib import Path

def convert_line(line):
    """将单行INSERT ON CONFLICT语句转换为openGauss兼容格式"""
    pattern = r"INSERT INTO (\w+) \((.*?)\)\s+VALUES \((.*)\)\s+ON CONFLICT(?:\s*\((.*?)\))? DO NOTHING;"
    match = re.search(pattern, line, re.IGNORECASE)
    
    if not match:
        return line

    table = match.group(1)
    cols = match.group(2).split(', ')
    vals = match.group(3)
    conflict_cols_str = match.group(4)
    
    # 解析值列表（处理引号内的逗号）
    val_list = []
    current = []
    in_quote = False
    for char in vals:
        if char == "'" and (not current or current[-1] != "\\"):
             in_quote = not in_quote
        if char == ',' and not in_quote:
            val_list.append("".join(current).strip())
            current = []
        else:
            current.append(char)
    val_list.append("".join(current).strip())
    
    col_list = [c.strip() for c in cols]
    col_map = dict(zip(col_list, val_list))
    
    where_parts = []
    
    if not conflict_cols_str:
        if table == 'countries':
            where_parts.append(f"country_code = {col_map['country_code']}")
        else:
            return f"-- SKIPPED: {line}"
    else:
        conflict_cols = [c.strip() for c in conflict_cols_str.split(',')]
        for cc in conflict_cols:
            if cc in col_map:
                where_parts.append(f"{cc} = {col_map[cc]}")
    
    where_clause = " AND ".join(where_parts)
    new_line = f"INSERT INTO {table} ({', '.join(col_list)}) SELECT {vals} WHERE NOT EXISTS (SELECT 1 FROM {table} WHERE {where_clause});"
    return new_line


def main():
    base_dir = Path(__file__).resolve().parent
    input_path = base_dir / "out" / "filmdb_update_pg.sql"
    output_path = base_dir / "out" / "filmdb_update_og.sql"
    
    with open(input_path, 'r', encoding='utf-8') as fin, open(output_path, 'w', encoding='utf-8') as fout:
        
        for line in fin:
            if "ON CONFLICT" in line:
                try:
                    new_line = convert_line(line.strip())
                    fout.write(new_line + "\n")
                except Exception:
                    fout.write(line)
            else:
                fout.write(line)


if __name__ == "__main__":
    main()
