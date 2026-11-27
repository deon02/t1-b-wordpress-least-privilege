from pathlib import Path
import hashlib,json,requests
root=Path(__file__).resolve().parent
out=root/'private';out.mkdir(exist_ok=True)
items=[('wordpress-6.9.zip','https://wordpress.org/wordpress-6.9.zip'),
 ('wordpress-6.9-checksums.json','https://api.wordpress.org/core/checksums/1.0/?version=6.9&locale=en_US')]
manifest=[]
for name,url in items:
 try:
  r=requests.get(url,timeout=90);r.raise_for_status()
  if not r.content:raise RuntimeError('Empty download response')
  (out/name).write_bytes(r.content)
  manifest.append({'name':name,'url':url,'sha256':hashlib.sha256(r.content).hexdigest(),'bytes':len(r.content)})
  print(name,len(r.content),flush=True)
 except Exception as e:manifest.append({'name':name,'url':url,'error':str(e)});print(name,type(e).__name__,flush=True)
(root/'results/downloads.json').write_text(json.dumps(manifest,indent=2)+'\n')
