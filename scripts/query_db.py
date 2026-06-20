#!/usr/bin/env python3
"""
高考录取数据库查询工具

用法:
  python3 query_db.py --province 浙江 --major 计算机 --limit 20
  python3 query_db.py --province 山东 --school 清华 --limit 10
  python3 query_db.py --province 河北 --rank 30000 --major 电气 --limit 20
  python3 query_db.py --province 浙江 --rank 10000 --score 650 --limit 30
  python3 query_db.py --stats  # 显示数据库统计信息
  python3 query_db.py --list-provinces  # 列出所有省份
"""

import sqlite3, gzip, shutil, os, sys, argparse, json

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
DEFAULT_DB = os.path.join(SKILL_ROOT, 'admission_clean.db')
DEFAULT_GZ = os.path.join(SKILL_ROOT, 'assets', 'admission_clean.db.gz')

def ensure_db(db_path=None):
    """确保数据库已解压，返回路径"""
    if db_path and os.path.exists(db_path):
        return db_path
    if os.path.exists(DEFAULT_DB):
        return DEFAULT_DB
    if os.path.exists(DEFAULT_GZ):
        print(f"[解压] 正在解压数据库 {DEFAULT_GZ} ...", file=sys.stderr)
        with gzip.open(DEFAULT_GZ, 'rb') as gz:
            with open(DEFAULT_DB, 'wb') as f:
                shutil.copyfileobj(gz, f)
        print(f"[解压] 完成 → {DEFAULT_DB}", file=sys.stderr)
        return DEFAULT_DB
    print("[错误] 找不到数据库文件", file=sys.stderr)
    sys.exit(1)

def query(province=None, school=None, major=None, rank=None, score=None, limit=50, db_path=None):
    """查询数据库，返回结果列表"""
    db = ensure_db(db_path)
    conn = sqlite3.connect(db)
    conds, params = [], []

    if province:
        conds.append("province LIKE ?")
        params.append(f"%{province}%")
    if school:
        conds.append("school_name LIKE ?")
        params.append(f"%{school}%")
    if major:
        conds.append("major_name LIKE ?")
        params.append(f"%{major}%")

    if not conds:
        conn.close()
        return []

    sql = f"SELECT province, year, school_name, major_name, score, rank FROM admission WHERE {' AND '.join(conds)}"

    if rank and rank > 0:
        sql += f" ORDER BY ABS(rank - {int(rank)}) ASC, year DESC LIMIT ?"
    else:
        sql += " ORDER BY year DESC, rank ASC LIMIT ?"

    params.append(limit)
    rows = conn.execute(sql, params).fetchall()
    conn.close()

    return [{'province': r[0], 'year': r[1], 'school': r[2], 'major': r[3], 'score': r[4], 'rank': r[5]} for r in rows]

def recommend(province, rank=None, score=None, major_keyword=None, limit=30, db_path=None):
    """冲-稳-保推荐"""
    db = ensure_db(db_path)
    conn = sqlite3.connect(db)
    results = {'冲': [], '稳': [], '保': []}

    if not province or (not rank and not score):
        conn.close()
        return results

    base_conds = ["province LIKE ?"]
    base_params = [f"%{province}%"]

    if major_keyword:
        kws = [k.strip() for k in major_keyword.split(',') if k.strip()]
        if kws:
            kw_conds = " OR ".join(["major_name LIKE ?" for _ in kws])
            base_conds.append(f"({kw_conds})")
            base_params.extend([f"%{k}%" for k in kws])

    base_where = " AND ".join(base_conds)

    if rank and rank > 0:
        r = int(rank)
        # 冲：位次高于自己 0~15000
        sql_rush = f"SELECT province, year, school_name, major_name, score, rank FROM admission WHERE {base_where} AND rank >= ? AND rank < ? ORDER BY year DESC, rank ASC LIMIT ?"
        results['冲'] = [{'province':x[0],'year':x[1],'school':x[2],'major':x[3],'score':x[4],'rank':x[5]}
                        for x in conn.execute(sql_rush, base_params + [max(1, r - 15000), r, limit]).fetchall()]

        # 稳：位次在自己附近 ±3000
        sql_steady = f"SELECT province, year, school_name, major_name, score, rank FROM admission WHERE {base_where} AND rank >= ? AND rank <= ? ORDER BY year DESC, rank ASC LIMIT ?"
        results['稳'] = [{'province':x[0],'year':x[1],'school':x[2],'major':x[3],'score':x[4],'rank':x[5]}
                        for x in conn.execute(sql_steady, base_params + [r, r + 9000, limit]).fetchall()]

        # 保：位次低于自己 9000~30000
        sql_safe = f"SELECT province, year, school_name, major_name, score, rank FROM admission WHERE {base_where} AND rank > ? AND rank <= ? ORDER BY year DESC, rank ASC LIMIT ?"
        results['保'] = [{'province':x[0],'year':x[1],'school':x[2],'major':x[3],'score':x[4],'rank':x[5]}
                        for x in conn.execute(sql_safe, base_params + [r + 9000, r + 30000, limit]).fetchall()]

    conn.close()
    return results

def stats(db_path=None):
    """数据库统计"""
    db = ensure_db(db_path)
    conn = sqlite3.connect(db)
    total = conn.execute("SELECT COUNT(*) FROM admission").fetchone()[0]
    provinces = conn.execute("SELECT DISTINCT province FROM admission ORDER BY province").fetchall()
    years = conn.execute("SELECT DISTINCT year FROM admission ORDER BY year DESC").fetchall()
    schools = conn.execute("SELECT COUNT(DISTINCT school_name) FROM admission").fetchone()[0]
    majors = conn.execute("SELECT COUNT(DISTINCT major_name) FROM admission").fetchone()[0]
    conn.close()
    return {
        'total_records': total,
        'provinces': [p[0] for p in provinces],
        'years': [y[0] for y in years],
        'distinct_schools': schools,
        'distinct_majors': majors
    }

def list_provinces(db_path=None):
    """列出所有省份"""
    db = ensure_db(db_path)
    conn = sqlite3.connect(db)
    rows = conn.execute("SELECT DISTINCT province, COUNT(*) FROM admission GROUP BY province ORDER BY province").fetchall()
    conn.close()
    return {r[0]: r[1] for r in rows}

def main():
    parser = argparse.ArgumentParser(description='高考录取数据库查询')
    parser.add_argument('--province', '-p', help='省份')
    parser.add_argument('--school', '-s', help='学校名')
    parser.add_argument('--major', '-m', help='专业名')
    parser.add_argument('--rank', '-r', type=int, help='位次')
    parser.add_argument('--score', type=int, help='分数')
    parser.add_argument('--limit', '-l', type=int, default=50, help='返回条数')
    parser.add_argument('--stats', action='store_true', help='显示统计')
    parser.add_argument('--list-provinces', action='store_true', help='列出省份')
    parser.add_argument('--recommend', action='store_true', help='冲稳保推荐')
    parser.add_argument('--db', help='数据库路径')
    parser.add_argument('--json', action='store_true', help='JSON输出')

    args = parser.parse_args()

    if args.stats:
        s = stats(args.db)
        if args.json:
            print(json.dumps(s, ensure_ascii=False, indent=2))
        else:
            print(f"总记录数: {s['total_records']:,}")
            print(f"省份数: {len(s['provinces'])}")
            print(f"年份: {', '.join(map(str, s['years']))}")
            print(f"学校数: {s['distinct_schools']:,}")
            print(f"专业数: {s['distinct_majors']:,}")
            print(f"省份列表: {', '.join(s['provinces'])}")
        return

    if args.list_provinces:
        p = list_provinces(args.db)
        if args.json:
            print(json.dumps(p, ensure_ascii=False, indent=2))
        else:
            for name, cnt in p.items():
                print(f"  {name}: {cnt:,} 条")
        return

    if args.recommend:
        kw = args.major or ''
        results = recommend(args.province, args.rank, args.score, kw, args.limit, args.db)
        if args.json:
            print(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            for tier in ['冲', '稳', '保']:
                items = results[tier]
                print(f"\n{'='*60}")
                print(f"  {tier}（{len(items)} 条）")
                print(f"{'='*60}")
                if not items:
                    print("  无结果")
                    continue
                for i, r in enumerate(items, 1):
                    print(f"  {i}. {r['school']} | {r['major']} | {r['score']}分/{r['rank']}位 | {r['year']}年 [{r['province']}]")
        return

    # 普通查询
    results = query(args.province, args.school, args.major, args.rank, args.score, args.limit, args.db)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        if not results:
            print("无结果")
            return
        print(f"共 {len(results)} 条结果:\n")
        for i, r in enumerate(results, 1):
            print(f"  {i}. {r['school']} | {r['major']} | {r['score']}分/{r['rank']}位 | {r['year']}年 [{r['province']}]")

if __name__ == '__main__':
    main()
