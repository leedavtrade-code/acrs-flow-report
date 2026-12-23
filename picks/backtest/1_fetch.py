import sys,requests,os,re
from concurrent.futures import ThreadPoolExecutor as T
repo,pat,out=sys.argv[1:4]
j=requests.get(f'https://huggingface.co/api/datasets/{repo}?blobs=true',timeout=60).json()
fs=[(x['rfilename'],x.get('size')or 0) for x in j['siblings'] if re.search(pat,x['rfilename'])]
print(repo,j['sha'],len(fs),round(sum(s for _,s in fs)/1e6),'MB')
def g(x):
    f,s=x;p=f'{out}/{f}';os.makedirs(os.path.dirname(p),exist_ok=True)
    if os.path.exists(p) and os.path.getsize(p)==s:return 0
    for k in range(4):
        try:
            with requests.get(f'https://huggingface.co/datasets/{repo}/resolve/{j["sha"]}/{f}',stream=True,timeout=60) as r:
                r.raise_for_status()
                with open(p,'wb') as h:
                    for c in r.iter_content(1<<20):h.write(c)
            if os.path.getsize(p)==s:return 0
        except Exception as e:err=e
    print('FAIL',f,err);return 1
print('failed',sum(T(12).map(g,fs)))
