"""从官网专属日志导入独立访问记录库；不修改原日志和经营数据库。"""
import argparse,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server.visit_records import collect
from server.visit_watch import process

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--state',type=Path,required=True);ap.add_argument('--logs',type=Path,required=True);ap.add_argument('--country-db',type=Path);args=ap.parse_args()
    paths=sorted([p for prefix in ['website.jsonl','probes.jsonl'] for p in args.logs.glob(prefix+'*') if p.is_file()])
    # Do not print individual IPs or original log content.
    result=collect(args.state/'visits.sqlite',paths,args.country_db)
    process(args.state)
    print('官网访问记录已更新：处理%s条，跳过%s条。'%(result['parsed'],result['skipped']))
if __name__=='__main__':main()
