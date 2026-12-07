"""把已下载的 DB-IP Lite CSV 构建为只读本地国家库；目标必须为新文件。"""
import argparse,csv,gzip,hashlib,ipaddress,json,os,re,sqlite3
from pathlib import Path

def build(source,target,release,expected_sha1=None):
    source=Path(source);target=Path(target)
    if not re.fullmatch(r'20\d{2}-(0[1-9]|1[0-2])',release):raise ValueError('无效的归属库版本')
    checksum=hashlib.sha1()
    with (gzip.open(source,'rb') if source.suffix=='.gz' else source.open('rb')) as data:
        for chunk in iter(lambda:data.read(1048576),b''):checksum.update(chunk)
    digest=checksum.hexdigest()
    if expected_sha1 and digest!=expected_sha1:raise ValueError('国家库下载文件校验不匹配')
    fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    with sqlite3.connect(target) as c:
        c.executescript('CREATE TABLE ranges(family INTEGER,first TEXT,last TEXT,country TEXT,PRIMARY KEY(family,first)) WITHOUT ROWID;CREATE TABLE metadata(key TEXT PRIMARY KEY,value TEXT);')
        previous={};batch=[];count=0
        with (gzip.open(source,'rt',encoding='utf-8',newline='') if source.suffix=='.gz' else source.open(encoding='utf-8',newline='')) as f:
            for row in csv.reader(f):
                if len(row)!=3:raise ValueError('国家库格式不完整')
                first,last=ipaddress.ip_address(row[0]),ipaddress.ip_address(row[1]);country=row[2]
                if first.version!=last.version or int(first)>int(last) or not re.fullmatch('[A-Z]{2}',country):raise ValueError('国家库范围不正确')
                if int(first)<=previous.get(first.version,-1):raise ValueError('国家库范围重叠或未排序')
                previous[first.version]=int(last);batch.append((first.version,f'{int(first):032x}',f'{int(last):032x}',country));count+=1
                if len(batch)==5000:c.executemany('INSERT INTO ranges VALUES(?,?,?,?)',batch);batch=[]
        c.executemany('INSERT INTO ranges VALUES(?,?,?,?)',batch)
        if count==0:raise ValueError('国家库为空')
        c.executemany('INSERT INTO metadata VALUES(?,?)',[('release',release),('provider','DB-IP'),('license','CC BY 4.0'),('source','https://db-ip.com/db/download/ip-to-country-lite'),('csvSha1',digest),('archiveSha256',hashlib.sha256(source.read_bytes()).hexdigest()),('records',str(count))])
        assert c.execute('PRAGMA quick_check').fetchone()[0]=='ok'
    return count

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--release',required=True);p.add_argument('--sha1');a=p.parse_args()
    print(json.dumps({'records':build(a.source,a.output,a.release,a.sha1),'output':str(a.output)}))
