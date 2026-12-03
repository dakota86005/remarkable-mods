import sys, collections
from rmscene import read_tree, read_blocks
from rmscene import scene_items as si
def _pc_missing(cls, v):
    m = int.__new__(cls, v) if issubclass(cls, int) else object.__new__(cls); m._name_ = f'UNKNOWN_{v}'; m._value_ = v; return m
si.PenColor._missing_ = classmethod(_pc_missing)
for path in sys.argv[1:]:
    blocks = collections.Counter(type(b).__name__ for b in read_blocks(open(path,'rb')))
    tree = read_tree(open(path,'rb'))
    lines=[]; groups=[]
    def walk(g, depth=0):
        groups.append((g.node_id, depth, getattr(g,'anchor_id',None) and g.anchor_id.value, getattr(g,'anchor_origin_x',None) and g.anchor_origin_x.value))
        for it in g.children.sequence_items():
            v=it.value
            if isinstance(v, si.Group): walk(v, depth+1)
            elif isinstance(v, si.Line): lines.append((it.item_id, v))
    walk(tree.root)
    print('==', path.split('/')[-1]); print('blocks:', dict(blocks)); print('groups:', len(groups), 'with anchor:', sum(1 for g in groups if g[2]))
    print('Line items:', len(lines))
    print('tools:', dict(collections.Counter(str(l.tool) for _, l in lines)))
    print('colours:', dict(collections.Counter(str(l.color) for _, l in lines)))
    print('thickness_scale:', sorted({round(l.thickness_scale,3) for _, l in lines})[:10])
    pts=[p for _, l in lines for p in l.points]
    print('points:', len(pts), 'point fields:', [a for a in ('x','y','speed','direction','width','pressure') if hasattr(pts[0],a)] if pts else None)
    for a in ('pressure','width','speed','direction'):
        vals=[getattr(p,a) for p in pts]; print(f'  {a}: min={min(vals)} max={max(vals)} distinct={len(set(vals))}')
    r=collections.defaultdict(list)
    for iid,_ in lines: r[iid.part1].append(iid.part2)
    print('CrdtId part1 -> (n, min part2, max part2):', {k:(len(v),min(v),max(v)) for k,v in sorted(r.items())})
