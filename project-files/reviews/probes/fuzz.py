import os, sys, tempfile, random
os.environ['WMS_DATA'] = tempfile.mkdtemp()
sys.path.insert(0, '/home/claude/wms')
from app import db, core
from app.core import AppError
db.init()
with db.tx() as c:
    core.setup_system(c, {'company_name':'x','project_name':'y','full_name':'a','username':'dev','password':'dev12345'})
    uid = db.one(c, "SELECT id FROM users LIMIT 1")['id']
    U = core.session_user(c, core.create_session(c, uid))
    cat = db.one(c, "SELECT id FROM categories LIMIT 1")['id']
    M = core.save_machine(c, U, {'code':'M1','name':'m','fleet':'heavy'})['id']
viol = {}
OPS = sys.argv[1].split(',')
CT = sys.argv[2].split(',') if len(sys.argv)>2 else None
for seed in range(300):
    rnd = random.Random(seed)
    with db.tx() as c:
        it = core.create_item(c, U, {'part_no':'P%d'%seed,'name':'t','unit':'pc','category_id':cat})['id']
        vs = []
        ops=[]
        for step in range(14):
            op = rnd.choice(OPS)
            try:
                if op=='IN': d={'type':'IN','lines':[{'item_id':it,'qty':rnd.randint(1,10),'unit_cost':rnd.choice([5,8,13,20])}]}
                elif op=='OUT': d={'type':'OUT','machine_id':M,'receiver_name':'r','lines':[{'item_id':it,'qty':rnd.randint(1,8)}]}
                elif op=='RET': d={'type':'RET','machine_id':M,'lines':[{'item_id':it,'qty':rnd.randint(1,3)}]}
                elif op=='ADJ': d={'type':'ADJ','reason':'x','lines':[{'item_id':it,'qty':rnd.choice([-2,-1,1,2])}]}
                if op=='CANCEL':
                    if not vs: continue
                    cands=[x for x in vs if CT is None or db.one(c,'SELECT type FROM vouchers WHERE id=?',(x,))['type'] in CT]
                    if not cands: continue
                    v = rnd.choice(cands); c.execute('SAVEPOINT s'); core.cancel_voucher(c, U, v, 'x'); c.execute('RELEASE s'); ops.append('X%d'%v); continue
                c.execute('SAVEPOINT s'); r = core.create_voucher(c, U, d, internal=True); c.execute('RELEASE s'); vs.append(r['id']); ops.append(op)
            except AppError:
                c.execute('ROLLBACK TO s'); c.execute('RELEASE s')
        # invariant: value of receipts - value of issues == remaining value (ledger based on voucher lines of posted+cancel moves)
        L = db.all_rows(c,'SELECT qty_in, qty_out, unit_cost FROM stock_ledger WHERE item_id=?',(it,))
        val = sum(r['qty_in']*r['unit_cost']-r['qty_out']*r['unit_cost'] for r in L)
        i = db.one(c,'SELECT qty, avg_cost FROM items WHERE id=?',(it,))
        rem = i['qty']*i['avg_cost']
        P = db.all_rows(c, "SELECT v.type, vl.qty, vl.total FROM voucher_lines vl JOIN vouchers v ON v.id=vl.voucher_id WHERE vl.item_id=? AND v.status='posted'", (it,))
        pv = sum((r['total'] if r['type'] in ('IN','RET','OPEN','ADJ') else -r['total']) for r in P)
        if abs(pv-rem) > 0.01:
            viol.setdefault('posted voucher value != stock value', []).append((seed, round(pv,2), round(rem,2), ' '.join(ops)))
        lots = core.item_lots(c, it)
        if abs(sum(l['left_qty'] for l in lots) - i['qty']) > 1e-6:
            viol.setdefault('lots qty != stock qty', []).append((seed, ' '.join(ops)))
        if abs(val-rem) > 0.01:
            viol.setdefault('ledger value != stock value', []).append((seed, round(val,2), round(rem,2), ' '.join(ops)))
for k,v in viol.items():
    print(k, len(v)); [print('  ',x) for x in v[:6]]
print('done')
