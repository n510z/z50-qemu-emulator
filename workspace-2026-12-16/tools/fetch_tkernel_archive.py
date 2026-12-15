"""Cache linked primary-source T-Kernel documentation with source URL and SHA.

Only fetch pages linked by the supplied local table of contents. HTML is
parsed as research data, never executed. HTTP failures remain in the manifest.
"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import time
import urllib.request
import urllib.parse


class Parser(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag=='a':self.links.extend(v for k,v in attrs if k=='href')
    def handle_data(self,data):self.parts.append(data)
    def handle_endtag(self,tag):
        if tag in ('p','li','tr','pre','dt','dd','h1','h2','h3','h4','h5','h6'):
            self.parts.append('\n')
    def text(self):
        return '\n'.join(line for line in (' '.join(s.split()) for s in ''.join(self.parts).splitlines()) if line)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--toc',type=Path,default=Path('reports/document-review-s26/archive-2.html'))
    p.add_argument('--output',type=Path,default=Path('reports/tkernel-library'))
    p.add_argument('--page',action='append',required=True)
    a=p.parse_args();toc=Parser();toc.feed(a.toc.read_text(encoding='utf-8'))
    linked={urllib.parse.urlsplit(x).path for x in toc.links if not urllib.parse.urlsplit(x).scheme}
    a.output.mkdir(parents=True,exist_ok=True);manifest=a.output/'manifest.json'
    rows=json.loads(manifest.read_text()) if manifest.exists() else []
    for page in a.page:
        if page not in linked or '/' in page:raise ValueError('Not a linked chapter: '+page)
        dest=a.output/page
        if dest.exists():print('cached',page,flush=True);continue
        url='https://web.archive.org/web/20260418074325id_/https://www.tron.org/wp-content/themes/dp-magjam/pdf/t-kernel_2.0/html_en/'+page
        row=dict(page=page,url=url)
        try:
            with urllib.request.urlopen(url,timeout=25) as response:
                raw=response.read();row['resolved_url']=response.url
            parsed=Parser();parsed.feed(raw.decode('utf-8'))
            dest.write_bytes(raw);dest.with_suffix('.txt').write_text(parsed.text(),encoding='utf-8')
            row.update(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),status='downloaded')
            print('downloaded',page,len(raw),flush=True)
        except Exception as e:
            row.update(status='unavailable',error=str(e));print('unavailable',page,str(e),flush=True)
        rows.append(row);manifest.write_text(json.dumps(rows,indent=2)+'\n',encoding='utf-8')
        if row.get('error','').startswith('HTTP Error 429'):break
        time.sleep(2)


if __name__=='__main__':main()
