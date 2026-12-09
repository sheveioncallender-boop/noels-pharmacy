import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
let decisions=[], popups=0, response, alerts=0, calls=0, validation, rejectPayment=false;
class PosStore {
    constructor() {
        this.dialog={add:()=>alerts++};
        this.config={id:1};
        this.data={call:async (model,method,args)=>{
            calls++;
            if (method==='noel_choices') return response;
            validation=args[1];
            if (rejectPayment) throw Error('not enough');
            return true;
        }};
    }
    async addLineToOrder(v,o,opts) {
        const line=Object.assign(new PosOrderline(),{qty:v.qty??1, product_id:{id:42}, uiState:{},
            update(data){Object.assign(this,data)},merge:opts?.merge});
        o.lines.push(line);
        return line;
    }
}
class PosOrderline {canBeMergedWith(){return true}}
class OrderPaymentValidation {async isOrderValid(){return true}}
function patch(target,methods){
    Object.setPrototypeOf(methods,Object.create(null,Object.getOwnPropertyDescriptors(target)));
    Object.assign(target,methods);
}
const makeAwaitable=async (d,c,{list})=>{popups++;return list[decisions.shift()]?.item};
const _t=s=>s,AlertDialog={},SelectionPopup={};
const source=readFileSync('noels_pos_batch/static/src/batch.js','utf8').replace(/^import .*$/gm,'');
eval(source);
const order={lines:[],getOrderlines(){return this.lines},removeOrderline(l){this.lines.splice(this.lines.indexOf(l),1)}};
const pos=new PosStore(),pay=Object.assign(new OrderPaymentValidation(),{pos,order});
const input={product_tmpl_id:{noel_batch_lookup:true}};
await pos.addLineToOrder({product_tmpl_id:{}},order);
await pos.addLineToOrder(input,order,{},false);
await pos.addLineToOrder({...input,qty:-1},order);
assert.equal(calls,0);
const a={id:1,label:'A · 2027-02-01',balance:4},b={...a,id:2,label:'B · 2027-02-01'};
response=[a];
const one=await pos.addLineToOrder(input,order);
assert.equal(one.noel_batch_key,1);assert.equal(popups,0);
response=[a,b];decisions=[1,0,undefined];
const scan=await pos.addLineToOrder(input,order,{code:{code:'111'}},false);
assert.equal(scan.noel_batch_key,2);assert.equal(scan.merge,false);assert.equal(popups,1);
const click=await pos.addLineToOrder(input,order);
assert.equal(click.noel_batch_key,1);assert.equal(popups,2);
assert.equal(click.canBeMergedWith(scan),false);
let size=order.lines.length;
await pos.addLineToOrder(input,order);assert.equal(popups,3);assert.equal(size,order.lines.length);
one.qty=3;
assert.equal((await pos.addLineToOrder(input,order)).noel_batch_key,2);
assert.equal(popups,3);
response=[];
await pos.addLineToOrder(input,order);assert.equal(alerts,1);assert.equal(size+1,order.lines.length);
assert.equal(await pay.isOrderValid(),true);assert.equal(validation.length,4);
rejectPayment=true;
assert.equal(await pay.isOrderValid(),false);
console.log('PASS: ordinary, prescription, refund, one batch, scan, click, same-date choices, no merge, cancel, depleted, unavailable, payment check');
