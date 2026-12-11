import os, sys, tempfile
os.environ['WMS_DATA'] = tempfile.mkdtemp()
sys.path.insert(0, '/home/claude/wms')
from app import db, core
db.init()
with db.tx() as c:
    core.setup_system(c, {'company_name':'x','project_name':'y','full_name':'a','username':'dev','password':'dev12345'})
    u = db.one(c, "SELECT * FROM users LIMIT 1"); u['perms']='*'
    u = core.session_user(c, core.create_session(c, u['id']))
    cat = db.one(c, "SELECT id FROM categories LIMIT 1")['id']
    it = core.create_item(c, u, {'part_no':'P1','name':'t','unit':'pc','category_id':cat})['id']
    m = core.save_machine(c, u, {'code':'M1','name':'m','fleet':'heavy'})['id']
    a = core.create_voucher(c, u, {'type':'IN','lines':[{'item_id':it,'qty':10,'unit_cost':5}]})
    pass
    o = core.create_voucher(c, u, {'type':'OUT','machine_id':m,'receiver_name':'r','lines':[{'item_id':it,'qty':10}]})
    b = core.create_voucher(c, u, {'type':'IN','lines':[{'item_id':it,'qty':10,'unit_cost':8}]})
    print('OUT total before cancel', db.one(c,'SELECT total FROM vouchers WHERE id=?',(o['id'],))['total'])
    core.cancel_voucher(c, u, a['id'], 'wrong invoice')
    print('OUT total after cancelling IN@5:', db.one(c,'SELECT total FROM vouchers WHERE id=?',(o['id'],))['total'], '(expected 80: goods really came from IN@8)')
    i = db.one(c,'SELECT qty, avg_cost FROM items WHERE id=?',(it,)); print('item', i)
    print('ledger', [(r['qty_in'],r['qty_out'],r['unit_cost']) for r in db.all_rows(c,'SELECT * FROM stock_ledger WHERE item_id=? ORDER BY id',(it,))])
