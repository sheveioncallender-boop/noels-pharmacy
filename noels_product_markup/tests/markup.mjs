import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import test from "node:test";
const source = readFileSync(new URL("../static/src/markup.js", import.meta.url), "utf8");
const { markupRatio, ProductMarkup } = await import("data:text/javascript;base64," +
    Buffer.from("class Component {} const standardWidgetProps = {}; const formatPercentage = n => (n * 100).toFixed(2) + '%';\n" +
    source.replace(/^import .*;$/gm, "").split("registry.category")[0]).toString("base64"));
for (const [price, cost, expected] of [[100,80,0.25],[80,100,-0.2],[80,80,0],[0,80,-1],[2.5,1,1.5],[100,0,null],[100,-5,null],[null,80,null],[100,undefined,null]]) {
    test("sales " + price + ", cost " + cost, () => assert.equal(markupRatio(price, cost),expected));
}
test("form, preview, reset and variant prices", () => {
    const widget = Object.create(ProductMarkup.prototype);
    const data = Object.freeze({standard_price:80,list_price:100,lst_price:120});
    widget.props = {record:{resModel:"product.template",data}};
    widget.preview = {field:null};
    assert.equal(widget.indicator.label,"25.00%");
    widget.preview = {field:"list_price",value:60};
    assert.equal(widget.indicator.label,"-25.00%");
    widget.preview = {field:"standard_price",value:50};
    assert.equal(widget.indicator.label,"100.00%");
    widget.preview.field = null;
    assert.equal(widget.indicator.label,"25.00%");
    widget.props.record.resModel = "product.product";
    assert.equal(widget.indicator.label,"50.00%");
});
