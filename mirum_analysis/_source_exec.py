"""Internal bootstrap: preserve source, optionally bind exact path literals."""
from __future__ import annotations
import ast
import builtins
import json
from pathlib import Path
import sys

def main():
    p=Path(sys.argv[1])
    work=Path(sys.argv[2]).resolve()
    maps=json.loads(sys.argv[3])
    root=Path(sys.argv[4]).resolve()
    args=sys.argv[5:]
    code=p.read_bytes()
    if maps:
        tree=ast.parse(code,filename=str(p))
        seen=set()
        for n in ast.walk(tree):
            if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value in maps:
                seen.add(n.value)
                n.value=maps[n.value]
        if set(maps)-seen:
            raise ValueError('Unused path bindings: '+', '.join(sorted(set(maps)-seen)))
        compiled=compile(tree,str(p),'exec')
    else:
        compiled=compile(code,str(p),'exec')
    # Retain local imports for source scripts bundled alongside common.py.
    dirs=[]
    for parent in p.parents:
        if not parent.is_relative_to(root):
            break
        dirs.append(str(parent))
    sys.path[:0]=dirs
    sys.argv=[str(p),*args]
    scope={'__name__':'__main__','__file__':str(p),'__package__':None,
           '__builtins__':builtins,'__spec__':None,'__cached__':None}
    # Use the process's real __main__ so dataclasses and multiprocessing can resolve it.
    vars(sys.modules['__main__']).update(scope)
    exec(compiled,vars(sys.modules['__main__']))

if __name__=='__main__':
    main()
