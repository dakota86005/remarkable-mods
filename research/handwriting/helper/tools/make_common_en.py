"""Write common-en.txt, the everyday-English list the Register weighs words against (register.c), from
the wordfreq package's English data: one line per word, "word<TAB>Zipf frequency", most frequent first.

    python3 make_common_en.py <wordfreq-3.1.1-py3-none-any.whl> > common-en.txt

Takes the wheel itself (pip download wordfreq==3.1.1 --no-deps); nothing is installed or imported from it:
the data file is read from the zip and decoded here (a small msgpack reader). Keeps lower-case words
(letters, apostrophes, hyphens) at Zipf 3.0 and above: about 28,500 words, 330 KB.

Licence: wordfreq's code is Apache-2.0; its data is CC BY-SA 4.0 (Robyn Speer and contributors, built from
Wikipedia, subtitles, news, books, web text, Twitter and Reddit). common-en.txt is derived from that data,
so ship it with that attribution and under that licence. It is not committed here.
"""
import gzip, re, struct, sys, zipfile

def unpack(b, i=0):
    c = b[i]; i += 1
    if c <= 0x7f: return c, i
    if 0x80 <= c <= 0x8f: return _map(b, i, c & 15)
    if 0x90 <= c <= 0x9f: return _arr(b, i, c & 15)
    if 0xa0 <= c <= 0xbf: n = c & 31; return b[i:i + n].decode(), i + n
    if c == 0xc0: return None, i
    if c in (0xc2, 0xc3): return c == 0xc3, i
    if c == 0xcc: return b[i], i + 1
    if c == 0xcd: return struct.unpack('>H', b[i:i + 2])[0], i + 2
    if c == 0xce: return struct.unpack('>I', b[i:i + 4])[0], i + 4
    if c == 0xd9: n = b[i]; return b[i + 1:i + 1 + n].decode(), i + 1 + n
    if c == 0xda: n = struct.unpack('>H', b[i:i + 2])[0]; return b[i + 2:i + 2 + n].decode(), i + 2 + n
    if c == 0xdb: n = struct.unpack('>I', b[i:i + 4])[0]; return b[i + 4:i + 4 + n].decode(), i + 4 + n
    if c == 0xdc: return _arr(b, i + 2, struct.unpack('>H', b[i:i + 2])[0])
    if c == 0xdd: return _arr(b, i + 4, struct.unpack('>I', b[i:i + 4])[0])
    if c == 0xde: return _map(b, i + 2, struct.unpack('>H', b[i:i + 2])[0])
    if c >= 0xe0: return c - 256, i
    raise ValueError(f'msgpack type {c:#x}')
def _arr(b, i, n):
    out = []
    for _ in range(n): v, i = unpack(b, i); out.append(v)
    return out, i
def _map(b, i, n):
    out = {}
    for _ in range(n): k, i = unpack(b, i); out[k], i = unpack(b, i)
    return out, i

data = gzip.decompress(zipfile.ZipFile(sys.argv[1]).read('wordfreq/data/small_en.msgpack.gz'))
v, _ = unpack(data)
assert v[0].get('format') == 'cB', v[0]
print('# common-en.txt: English word frequencies (Zipf) from wordfreq 3.1.1, CC BY-SA 4.0, Robyn Speer and contributors')
for cb, words in enumerate(v[1:]):          # bucket cb holds words of frequency 10^(-cb/100); Zipf = 9 + log10(freq)
    z = (900 - cb) / 100
    if z < 3.0: break
    for w in words:
        if re.fullmatch(r"[a-z][a-z'-]*", w): print(f'{w}\t{z:.2f}')
