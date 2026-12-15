"""Fetch pacman's resolved archives; pacman still verifies all signatures."""
from pathlib import Path
import concurrent.futures
import urllib.request
import time

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / '.toolchain/msys64/var/cache/pacman/pkg'

def fetch(url):
    url = url.replace('https://mirror.msys2.org/', 'https://mirror.yandex.ru/mirrors/msys2/')
    path = CACHE / url.rsplit('/', 1)[1]
    if path.exists():
        return path.name + ' cached'
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=45) as response:
                data = response.read()
            partial = path.with_name(path.name + '.download')
            partial.write_bytes(data)
            partial.replace(path)
            return path.name + ' ' + str(len(data))
        except Exception:
            if attempt == 3:
                raise
            time.sleep(1)

if __name__ == '__main__':
    urls = (ROOT / 'emulator/.build/package-urls.txt').read_text().splitlines()
    urls = [item for url in urls if url.startswith('https://') for item in (url, url + '.sig')]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for result in pool.map(fetch, urls):
            print(result, flush=True)
