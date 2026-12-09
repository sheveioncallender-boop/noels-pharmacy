"""Offline checks for the actual XML filters and backend batch selection methods."""
import ast
import operator
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from xml.etree import ElementTree as ET
from dateutil.relativedelta import relativedelta

doc = ET.parse("importable_addons/noels_batch_monitor/batches.xml")
ops = {"<": operator.lt, ">": operator.gt, "<=": operator.le, ">=": operator.ge}
for now in [date(2026, 12, 9), date(2028, 2, 28), date(2027, 12, 31)]:
    filters = {f.get("name"): eval(f.get("domain"), {"context_today": lambda: now, "relativedelta": relativedelta})
               for f in doc.findall(".//filter[@name='expired']/filter")}
    for d in range(-365, 366):
        actual = (now + timedelta(days=d)).isoformat()
        matches = [key for key, dom in filters.items() if all(ops[op](actual, b) for field, op, b in dom)]
        assert matches == ["expired" if d < 0 else "due30" if d <= 30 else "due60" if d <= 60 else "due90" if d <= 90 else "later"]
print("2193 date windows passed")

# Load pure method bodies with fake records, no Odoo or database required.
import math
today = date(2026, 12, 9)
fields = NS(Date=NS(context_today=lambda rec: today))
UserError = ValueError
_ = lambda s: s
tree = ast.parse(Path("noels_pos_batch/models.py").read_text())
for cls in tree.body:
    if not isinstance(cls, ast.ClassDef):
        continue
    for fn in cls.body:
        if isinstance(fn, ast.FunctionDef) and fn.name in ("_noel_totals", "_noel_label", "_noel_validate", "noel_choices"):
            fn.decorator_list = []
            exec(compile(ast.Module(body=[fn], type_ignores=[]), "models.py", "exec"))

class Rows(list):
    def filtered(self, fn):
        return Rows(filter(fn, self))
    def mapped(self, key):
        return [getattr(l, key) for l in self]

class Batch(NS):
    def ensure_one(self):
        pass
    def with_context(self, **kw):
        return self
    def __getitem__(self, key):
        return getattr(self, key)
    _noel_label = _noel_label

unit = NS(compare=lambda a, b: (a>b)-(a<b))
product = NS(id=1, tracking="none", uom_id=unit)
company = NS(id=5)
def line(qty, state, counted=True):
    return NS(noel_counted=counted, qty=qty, order_id=NS(state=state))
b = Batch(id=1, product_id=product, company_id=company, product_uom_id=unit, active=True,
          expiry_date=today, name="EXP/1", _fields=["x_noel_batch"], x_noel_batch="B51",
          available_quantity=12, noel_retail_lines=Rows([line(2,"paid"), line(1,"done"), line(2,"invoiced"),
          line(3,"draft"), line(4,"cancel"), line(-1,"paid"), line(1,"paid",False)]))
_noel_totals([b])
assert b.noel_balance == 7 and b.noel_retail_qty == 5
label = b._noel_label()
assert label == "B51 · 2026-12-09 · EXP/1"
_noel_validate(b, product, company, 7, label)
for p, c, qty, code in [(product,company,8,label),(product,company,-1,label),(product,company,1,"old"),
                         (product,company,float("nan"),label),(product,None,1,label),(None,company,1,label)]:
    try:
        _noel_validate(b,p,c,qty,code)
        raise AssertionError("Invalid assignment accepted")
    except ValueError:
        pass
old = Batch(**vars(b))
old.expiry_date -= timedelta(days=1)
empty = Batch(**vars(b))
empty.noel_balance = 0
config = Batch(company_id=company, _noel_product=lambda pid:product, env={"pharmacy.expiry.record":NS(
    sudo=lambda:NS(search=lambda *a,**k:[old,empty,b]))})
assert noel_choices(config,1)==[{"id":1, "label":label,"balance":7}]
product.tracking = "lot"
assert noel_choices(config,1) is False
print("Balances, dates, native lot exclusion, identity, company and over-allocation checks passed")
