# Covers 2.0 scenarios: the dealer, the six layouts, drawings, folder looks and the
# cover desk. Run by run.py (exec) after the 1.x scenarios, with its helpers.
from PySide6.QtGui import QFontMetricsF
from PySide6.QtSvg import QSvgRenderer

S = ['s%d' % n for n in range(18)]
def svg_of(i):
    p = os.path.join(COV, i + '.svg')
    return open(p).read() if os.path.exists(p) else ''
def hands(ids=S):
    ix = index()
    return {i: ix.get(i, {}).get('hand') or {} for i in ids}
def all_ready(ids):
    ix = index()
    return all(ix.get(i, {}).get('state') == 'ready' for i in ids)
def prop(name):
    v = eng.property(name)
    return v.toVariant() if hasattr(v, 'toVariant') else v

# 11. titles: cleaned from file names, broken into lines that fit
check('title: file name cleaned', ask('titleClean', 'antibiotic_guide_v3.pdf') == 'Antibiotic Guide', ask('titleClean', 'antibiotic_guide_v3.pdf'))
check('title: mixed case kept', ask('titleClean', 'ACC AHA Guideline (2)') == 'ACC AHA Guideline')
check('title: small words stay small', ask('titleClean', 'notes on the heart') == 'Notes on the Heart', ask('titleClean', 'notes on the heart'))
f = ask('titleIn', 'journal', 'Quick Sheets')
check('title: two short words stack at full size', f['lines'] == ['Quick', 'Sheets'] and f['size'] == 270, f)

# 12. quick covers: no key, no request, and a varied shelf
os.rename(os.path.join(COV, 'api-key'), os.path.join(COV, 'api-key.off'))
n0 = len(calls)
call('request', S, 'quick')
check('quick: 18 covers set without a key', until(lambda: all_ready(S), 30000), {i: index().get(i, {}).get('state') for i in S})
check('quick: no request sent', len(calls) == n0)
os.rename(os.path.join(COV, 'api-key.off'), os.path.join(COV, 'api-key'))
H = hands()
lay = [h.get('layout') for h in H.values()]
clo = [h.get('cloth') for h in H.values()]
check('dealer: all six layouts used', len(set(lay)) == 6, sorted(set(lay)))
check('dealer: layouts spread evenly', max(lay.count(x) for x in set(lay)) <= 5, {x: lay.count(x) for x in set(lay)})
check('dealer: at least 8 cloth colours', len(set(clo)) >= 8, sorted(set(clo)))
check('dealer: no two covers share layout and colour', len(set(zip(lay, clo))) == 18, sorted(zip(lay, clo)))
same = [(a, b) for a in S[:6] for b in S[:6] if a < b and H[a]['layout'] == H[b]['layout'] and H[a]['cloth'] == H[b]['cloth']]
check('dealer: none alike within a folder', same == [])

# every line of type sits inside its cover and its label
LIMIT = {'journal': 1150, 'folio': 1200, 'banded': 1400, 'block': 1230, 'pattern': 1130, 'quarter': 830}
bad = []
for i in S:
    svg = svg_of(i)
    r = QSvgRenderer(bytearray(svg, 'utf8'))
    if not r.isValid():
        bad.append((i, 'invalid svg'))
    if '#f0f00' in svg:
        bad.append((i, 'tone token left in'))
    for m in re.finditer(r"<text x='(\d+)' y='(\d+)'[^>]*font-size='(\d+)'[^>]*>([^<]*)</text>", svg):
        x, y, size, text = int(m.group(1)), int(m.group(2)), int(m.group(3)), html_unescape(m.group(4))
        fnt = QFont('EB Garamond'); fnt.setBold(True); fnt.setPixelSize(size)
        w = QFontMetricsF(fnt).horizontalAdvance(text)
        if w > LIMIT[H[i]['layout']] + 4 or x - w / 2 < 40 or x + w / 2 > 1580 or y > 2100 or y - size * 0.75 < 40:
            bad.append((i, H[i]['layout'], text, size, round(w)))
check('titles fit their labels on all 18 covers', bad == [], bad)
long_svg = svg_of('s12')
check('long title: set in up to five lines, 100 px or more', 2 <= long_svg.count('<text') <= 6 and all(int(z) >= 100 for z in re.findall(r"font-size='(\d+)'", long_svg)[:1]), re.findall(r"font-size='(\d+)'", long_svg))
check('title text is escaped', '&amp;' in svg_of('s15') and '&lt;draft&gt;' in svg_of('s15'), svg_of('s15')[-400:])
shot('4-shelf.png')

# 13. draw: Claude returns only the drawing; the tablet sets the book
n0 = len(calls)
call('request', ['s0'], 'draw', {'layout': 'block'})
check('draw: cover ready', until(lambda: len(calls) > n0 and index().get('s0', {}).get('state') == 'ready' and len(index()['s0'].get('arts', [])) == 1), index().get('s0'))
e = index().get('s0', {})
b = calls[-1]['body']
brief = b['messages'][0]['content'][-1]['text']
check('draw: brief asks for a drawing only', 'Mode: draw' in brief and 'printed straight onto' in brief and 'viewBox=\'0 0 1000 1100\'' in b['system'], brief[:300])
check('draw: brief deals a subject', 'dealt for it: ' + e['hand']['subject'] in brief, brief)
check('draw: schema is title, subject, note, bounds, svg', sorted(b['output_config']['format']['schema']['required']) == ['bounds', 'note', 'subject', 'svg', 'title'])
check('draw: high effort and room to draw', b['output_config']['effort'] == 'high' and b['max_tokens'] == 32000, (b['output_config'].get('effort'), b['max_tokens']))
check('draw: bounds kept with the drawing', e.get('arts', [{}])[0].get('bounds', {}).get('w') == 880, e.get('arts'))
check('draw: pinned layout kept, style is flat', e['hand']['layout'] == 'block' and e['hand']['style'] == 'flat', e['hand'])
art = open(os.path.join(COV, 's0.a0')).read() if os.path.exists(os.path.join(COV, 's0.a0')) else ''
check('draw: drawing kept, cleaned', art and '<text' not in art and '<script' not in art and '<image' not in art and '<svg' not in art, art[-300:])
svg = svg_of('s0')
check('draw: tones swapped for the cloth', '#f0f00' not in svg and svg.count('<path') >= 8 and QSvgRenderer(bytearray(svg, 'utf8')).isValid())
check('draw: Claude\'s title used', e.get('title') == 'Quick Sheets' and e.get('titleBy') == 'claude', e)

# 14. a new layout and colour for the same drawing: no request
n0 = len(calls)
v0 = e.get('v')
call('request', ['s0'], 'quick', {'layout': 'quarter', 'cloth': 'teal'})
check('recompose: new layout and colour', until(lambda: index().get('s0', {}).get('v', 0) > v0 and index()['s0']['hand'].get('layout') == 'quarter'), index().get('s0'))
check('recompose: no request, drawing kept', len(calls) == n0 and '#4f7f86' in svg_of('s0') and svg_of('s0').count('<path') >= 8 and len(index()['s0']['arts']) == 1)

# 15. pen and wash stays on paper; a cloth layout falls back to the stand-in motif
call('request', ['s1'], 'draw', {'layout': 'folio', 'style': 'wash'})
check('wash: drawn for a folio', until(lambda: index().get('s1', {}).get('state') == 'ready' and len(index()['s1'].get('arts', [])) == 1 and index()['s1']['arts'][0]['kind'] == 'wash'), index().get('s1'))
check('wash: colours left as drawn', '#8a9a7b' in svg_of('s1') and 'pen and wash' in calls[-1]['body']['messages'][0]['content'][-1]['text'])
v0 = index()['s1']['v']
call('request', ['s1'], 'quick', {'layout': 'block'})
check('wash drawing is not printed on cloth', until(lambda: index().get('s1', {}).get('v', 0) > v0) and '#8a9a7b' not in svg_of('s1') and 'block, ' in logtext() and logtext().rstrip().split('\n')[-1].endswith('stock)') or 'stock)' in logtext()[-300:], logtext()[-300:])

# 16. the last three drawings are kept
for k in range(3):
    n0 = len(calls)
    call('request', ['s0'], 'draw', {'layout': 'block'})
    until(lambda: len(calls) > n0 and index().get('s0', {}).get('state') == 'ready')
e = index().get('s0', {})
check('history: three drawings kept in three slots', len(e.get('arts', [])) == 3 and sorted(a['slot'] for a in e['arts']) == [0, 1, 2] and e.get('art') == 2, e.get('arts'))
check('history: brief lists what is on the shelf', 'Already on the owner\'s shelf' in calls[-1]['body']['messages'][0]['content'][-1]['text'])

# 17. folder looks: a series for Clinic, inherited by the folder inside it
call('setSeries', 'folder-2', {'layout': 'banded', 'cloth': 'teal', 'style': 'flat', 'name': 'Clinic'})
call('tap', S[:9], 'reset', None)
until(lambda: not any(i in index() for i in S[:9]))
call('request', S[:9], 'quick')
check('series: covers set', until(lambda: all_ready(S[:9]), 20000))
H = hands(S[:9])
check('series: every cover in the folder is banded', all(h.get('layout') == 'banded' for h in H.values()), {i: h.get('layout') for i, h in H.items()})
check('series: colours stay in the family and vary', set(h.get('cloth') for h in H.values()) == {'forest', 'teal', 'indigo'}, [h.get('cloth') for h in H.values()])
check('series: saved', json.load(open(os.path.join(COV, 'series.json'))).get('folder-2', {}).get('layout') == 'banded')
check('series: folder name on the band', '>Clinic</text>' in svg_of('s0') and '>Cardiology</text>' in svg_of('s7'), svg_of('s7')[-300:])
check('series: loose documents are not touched', hands(['s10'])['s10'].get('layout') == lay[10])

# 18. a painted plate on a dealt cover
call('request', ['s9'], 'quick', {'layout': 'journal', 'style': 'plate'})
check('plate: set', until(lambda: index().get('s9', {}).get('plate') == 'agave.png' or index().get('s9', {}).get('plate') == 'quail.png'), index().get('s9'))
e = index().get('s9', {})
check('plate: window left open for it', e.get('box', {}).get('w') == 1240 and "x='0' y='0' width='1620' height='2160'" not in svg_of('s9'), e.get('box'))

# 19. the cover desk
call('openDesk', ['s10', 's11'])
check('desk: opens with a preview', until(lambda: prop('deskOpen') and prop('deskV') > 0 and os.path.exists(os.path.join(COV, 'desk.svg'))))
h0 = json.loads(prop('deskHand'))
check('desk: an existing cover opens as it is', h0.get('layout') == lay[10] and h0.get('cloth') == clo[10], h0)
call('deskPin', 'layout', 'folio')
check('desk: layout fixed', until(lambda: json.loads(prop('deskHand')).get('layout') == 'folio'), prop('deskHand'))
call('deskPin', 'cloth', 'plum')
check('desk: colour fixed', until(lambda: json.loads(prop('deskHand')).get('cloth') == 'plum' and '#7a5a73' in open(os.path.join(COV, 'desk.svg')).read()), prop('deskHand'))
call('deskPin', 'style', 'wash')
until(lambda: json.loads(prop('deskHand')).get('style') == 'wash')
m0 = json.loads(prop('deskHand')).get('motif')
call('deskDeal')
check('desk: deal again keeps what is fixed and moves the rest', until(lambda: json.loads(prop('deskHand')).get('motif') != m0) and json.loads(prop('deskHand')).get('layout') == 'folio' and json.loads(prop('deskHand')).get('cloth') == 'plum', prop('deskHand'))
shot('5-desk.png')
shown = json.loads(prop('deskHand'))
n0 = len(calls)
call('deskApply', 'quick')
check('desk: closes on apply', prop('deskOpen') is False)
check('desk: the cover shown is the cover set', until(lambda: index().get('s10', {}).get('hand') == shown and index()['s10'].get('state') == 'ready' and all_ready(['s11'])), index().get('s10', {}).get('hand'))
h11 = index().get('s11', {}).get('hand', {})
check('desk: the second document is dealt within the fixed choices', h11.get('layout') == 'folio' and h11.get('cloth') == 'plum' and len(calls) == n0, h11)
# unpin: tap the fixed choice again
call('openDesk', ['s12'])
until(lambda: prop('deskV') > 0 and json.loads(prop('deskInfo')).get('title'))
p0 = json.loads(prop('deskPins'))
call('deskPin', 'layout', p0.get('layout'))
check('desk: tapping a fixed choice frees it', until(lambda: 'layout' not in json.loads(prop('deskPins'))), prop('deskPins'))
call('deskSeries')
check('desk: folder look saved for loose documents', until(lambda: 'root' in json.load(open(os.path.join(COV, 'series.json')))), open(os.path.join(COV, 'series.json')).read())
call('deskSeries')
check('desk: folder look cleared', until(lambda: 'root' not in json.load(open(os.path.join(COV, 'series.json')))))
call('deskApply', 'close')
check('desk: close changes nothing', prop('deskOpen') is False and index().get('s12', {}).get('state') == 'ready')
call('openDesk', ['s13'])
until(lambda: prop('deskOpen'))
call('deskApply', 'reset')
check('desk: original cover', until(lambda: 's13' not in index()))

# 20. a 1.x cover can still be redone the 1.x way, and carries no hand
call('request', ['s14'], 'custom')
check('1.x mode still works on a dealt cover', until(lambda: index().get('s14', {}).get('mode') == 'custom' and index()['s14'].get('state') == 'ready' and 'hand' not in index()['s14']), index().get('s14'))
shot('6-final.png')

# full-size sheets of the six layouts, for the reviewer
os.makedirs(os.path.join(OUT, 'layouts'), exist_ok=True)
for L in ('journal', 'folio', 'banded', 'block', 'pattern', 'quarter'):
    for k, title in enumerate(('Quick Sheets', 'Management of Atrial Fibrillation in Adults')):
        hand = {'layout': L, 'cloth': ['terracotta', 'teal', 'plum', 'forest', 'indigo', 'ochre'][('journal', 'folio', 'banded', 'block', 'pattern', 'quarter').index(L)],
                'style': 'flat', 'motif': ['agave', 'foxglove', 'prickly pear', 'saguaro', 'ocotillo', 'ridge'][('journal', 'folio', 'banded', 'block', 'pattern', 'quarter').index(L)],
                'strap': 'indigo' if L != 'pattern' and L != 'folio' else 'ochre', 'flip': k == 1, 'subject': '', 'plate': ''}
        out = ask('compose', hand, title, {'kind': 'stock', 'body': ''}, 'Clinic')
        r = QSvgRenderer(bytearray(out['svg'], 'utf8'))
        img = QImage(810, 1080, QImage.Format_RGB32); img.fill(QColor('white'))
        pp = QPainter(img); r.render(pp); pp.end()
        img.save(os.path.join(OUT, 'layouts', '%s-%d.png' % (L, k)))
