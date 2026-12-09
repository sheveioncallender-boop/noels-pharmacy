import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
const source = readFileSync(new URL("../static/src/label_print.js", import.meta.url),"utf8")
    .replace(/^import .*;$/gm,"");
const action = { report_type:"qweb-pdf", report_name:"noels_pharmacy.report_pharmacy_medication_label",
    context:{active_ids:[11,12]} };
function setup({width=215,height=145,failAt=0,blocked=false,invalid=false}={}) {
    let handle, notice, css, afterprint, rendering;
    const events = [];
    const env={services:{ui:{block:()=>events.push("block"),unblock:()=>events.push("unblock")},
        notification:{add:(msg,options)=>{ notice=options;return options.onClose; }}}};
    const frame={remove:()=>events.push("remove"),contentDocument:{
        head:{appendChild:style=>css=style.textContent},body:{appendChild:()=>{}},
        createElement:()=>({getContext:()=>({})})},contentWindow:{
        addEventListener:(name,fn)=>afterprint=fn,
        print(){if(blocked) throw Error();events.push("print");afterprint();}
    },style:{}};
    const pdf={numPages:2,getPage:async i=>({getViewport:()=>({width,height}),
        render:()=>({promise:Promise.resolve().then(()=>{if(failAt===i)throw Error();events.push(i);})}),cleanup(){}})};
    const lib={GlobalWorkerOptions:{},getDocument:opts=>{ rendering=opts; return {promise:Promise.resolve(pdf),destroy(){}}; }};
    const file=new Blob(["%PDF-sample"],{type:"application/pdf"});
    vm.runInNewContext(source,{
        registry:{category:()=>({add:(name,fn)=>handle=fn})},document:{createElement:()=>frame,body:{appendChild(){}}},
        window:{pdfjsLib:lib,requestAnimationFrame:fn=>fn()},user:{context:{}},odoo:{csrf_token:"test"},
        getReportUrl:a=>"/report/pdf/"+a.report_name+"/"+a.context.active_ids.join(","),
        FormData,AbortSignal,loadJS:async()=>{},clearTimeout(){},setTimeout:(fn,n)=>{if(!n)fn();},
        fetch:async(url,{body})=>{events.push("fetch");assert.equal(url,"/report/download");
            assert.equal(body.get("csrf_token"),"test");assert.match(body.get("data"),/11,12/);
            return {ok:!invalid,headers:{get:()=>"application/pdf"},blob:async()=>file};},
        downloadFile:f=>{assert.equal(f,file);events.push("download");}
    });
    return {run:(a=action)=>handle(a,{},env),events,opts:()=>rendering,doc:frame.contentDocument,css:()=>css,notice:()=>notice};
}
test("other reports and HTML use normal Odoo behavior",async()=>{
    const s=setup();
    assert.equal(await s.run({...action,report_name:"hr.print_employee_badge"}),false);
    assert.equal(await s.run({...action,report_type:"qweb-html"}),false);
    assert.deepEqual(s.events,[]);
});
for(const width of [215,289])test("render all labels, one dialog, no download "+width,async()=>{
    const s=setup({width});assert.equal(await s.run(),true);
    assert.deepEqual(s.events,["block","fetch",1,2,"unblock","print","remove"]);
    assert.ok(s.css().includes("size: "+Math.round(width/72)+"in 2in"));
    assert.ok(s.css().includes("break-before: page"));
});
for(const opts of [{failAt:2},{blocked:true},{width:595}])test("manual fallback "+JSON.stringify(opts),async()=>{
    const s=setup(opts);assert.equal(await s.run(),true);
    assert.ok(!s.events.includes("print")&&!s.events.includes("download"));
    assert.equal(s.notice().type,"warning");s.notice().buttons[0].onClick();
    assert.equal(s.events.at(-1),"download");assert.equal(s.events.filter(x=>x==="fetch").length,1);
});
test("invalid response returns to Odoo and unblocks UI",async()=>{
    const s=setup({invalid:true});assert.equal(await s.run(),false);
    assert.deepEqual(s.events,["block","fetch","unblock"]);
});

test("draw embedded glyph outlines in the print frame without OS or parent fonts",async()=>{
    const s=setup();
    await s.run();
    assert.equal(s.opts().ownerDocument,s.doc);
    assert.equal(s.opts().disableFontFace,true);
    assert.equal(s.opts().useSystemFonts,false);
    assert.equal(s.opts().stopAtErrors,true);
    assert.equal(s.opts().isEvalSupported,false);
});

const po = {...action,report_name:"purchase.report_purchaseorder"};
for (const [width,height,expected] of [[595,842,"210mm 297mm"],[612,792,"612pt 792pt"],[842,595,"297mm 210mm"]]) {
    test("purchase order, two pages, one dialog at "+expected,async()=>{
        const s=setup({width,height});
        assert.equal(await s.run(po),true);
        assert.deepEqual(s.events,["block","fetch",1,2,"unblock","print","remove"]);
        assert.ok(s.css().includes("size: "+expected+";"));
        assert.equal(s.opts().disableFontFace,true);
        assert.equal(s.notice().title,"Purchase order");
    });
}
test("PO print failure retains manual download and never prints partial pages",async()=>{
    const s=setup({width:595,height:842,failAt:2});
    assert.equal(await s.run(po),true);
    assert.deepEqual(s.events,["block","fetch",1,"remove","unblock"]);
    s.notice().buttons[0].onClick();
    assert.equal(s.events.at(-1),"download");
});
test("standard RFQ and invoice buttons are unaffected",async()=>{
    const s=setup();
    for(const report_name of ["purchase.report_purchasequotation","account.report_invoice_with_payments"]) {
        assert.equal(await s.run({...action,report_name}),false);
    }
    assert.deepEqual(s.events,[]);
});
