import ast
from types import SimpleNamespace
from datetime import date, timedelta
from pathlib import Path
import xml.etree.ElementTree as ET
addon=Path('noels_expiry_display')
for f in addon.rglob("*.xml"):
    ET.parse(f)
model=ast.parse((addon/'models.py').read_text())
exec(compile(ast.Module(body=[node for node in model.body if isinstance(node,ast.FunctionDef)],type_ignores=[]),'display','exec'))
today=date(2026,12,9)
def row(days,qty):
    return SimpleNamespace(expiry_date=today+timedelta(days=days), noel_balance=qty, warning_days=30,product_uom_id=SimpleNamespace(display_name="Units"))
assert describe([], today)[1]=='No expiry recorded'
assert describe([row(1,0)],today)[1]=='No remaining batch'
assert describe([row(-7,60)],today)[2]=='expired'
assert describe([row(0,60)],today)[2]=='soon'
assert describe([row(30,1)],today)[2]=='soon'
assert describe([row(31,1)],today)[2]=='normal'
assert describe([row(387,60),row(508,30)],today)==('Exp 31 Dec 2027 · 60 Units\nExp 30 Apr 2028 · 30 Units','Exp 31 Dec 2027\nExp 30 Apr 2028','normal')
assert describe([row(30,3),row(30,2)],today)[1].count("Exp ")==1
assert describe([row(-1,0),row(45,5)],today)[2]=='normal'
assert not any(isinstance(n,ast.Attribute) and n.attr in {'write','create','unlink'} for n in ast.walk(model))
print('Display tests passed')
