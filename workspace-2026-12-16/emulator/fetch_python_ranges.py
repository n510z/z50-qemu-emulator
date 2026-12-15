"""Resume a slow public package download; pacman verifies its signature later."""
from pathlib import Path
import concurrent.futures
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
NAME = 'mingw-w64-x86_64-python-3.14.9-1-any.pkg.tar.zst'
URL = 'https://mirror.yandex.ru/mirrors/msys2/mingw/mingw64/' + NAME
TOTAL = 27867200
CHUNK = 1024 * 1024
PARTS = ROOT / 'emulator/.build/python-parts'
PARTS.mkdir(exist_ok=True)

def fetch(start):
    end = min(TOTAL, start + CHUNK) - 1
    path = PARTS / str(start)
    if not path.exists() or path.stat().st_size != end - start + 1:
        req = urllib.request.Request(URL, headers={'Range': f'bytes={start}-{end}'})
        with urllib.request.urlopen(req, timeout=60) as response:
            assert response.status == 206
            assert response.headers['Content-Range'] == f'bytes {start}-{end}/{TOTAL}'
            data = response.read()
        assert len(data) == end - start + 1
        path.write_bytes(data)
    print('range completed', start, end, flush=True)
    return path

if __name__ == '__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        paths = list(pool.map(fetch, range(0, TOTAL, CHUNK)))
    output = ROOT / '.toolchain/msys64/var/cache/pacman/pkg' / NAME
    partial = output.with_suffix('.ranges')
    with partial.open('wb') as stream:
        for path in paths:
            stream.write(path.read_bytes())
    assert partial.stat().st_size == TOTAL
    partial.replace(output)
    print('Package fetched; signature verification pending', flush=True)
