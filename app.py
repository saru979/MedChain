import argparse,json
from pathlib import Path
from datetime import date
from flask import Flask,request,render_template,jsonify,redirect,url_for
from Crypto.PublicKey import RSA
from blockchain import Blockchain,sign

parser=argparse.ArgumentParser(); parser.add_argument('--port',type=int,default=5001); args=parser.parse_args() if __name__ == "__main__" else parser.parse_args([])
path=Path(__file__).with_name('demo_keys.json')
roles={'PharmaCo':'manufacturer','Warehouse':'distributor','CityPharmacy':'pharmacy'}
if not path.exists(): path.write_text(json.dumps({n:RSA.generate(2048).export_key().decode() for n in roles}))
keys={n:RSA.import_key(k) for n,k in json.loads(path.read_text()).items()}
ledger=Blockchain({n:{'role':r,'public_key':keys[n].publickey().export_key().decode()} for n,r in roles.items()})
app=Flask(__name__)
@app.get('/')
def index():
    batch=request.args.get('batch',''); status=''; details=''
    if batch:
        b=ledger.state().get(batch) if ledger.valid_chain(ledger.chain) else None
        if not ledger.valid_chain(ledger.chain): status='Invalid ledger'
        elif not b: status='Unregistered batch'
        else:
            status='Recalled' if b['recalled'] else 'Expired' if date.fromisoformat(b['expiry'])<date.today() else 'Registered batch'
            history=[{k:v for k,v in t.items() if k!='signature'} for block in ledger.chain for t in block['transactions'] if t['batch_id']==batch]
            details=json.dumps({'batch':b,'history':history},indent=2)
    return render_template('index.html',port=args.port,message=request.args.get('message',''),blocks=len(ledger.chain),pending=len(ledger.transactions),valid=ledger.valid_chain(ledger.chain),roles=roles,batch=batch,status=status,details=details,nodes=', '.join(sorted(ledger.nodes)))
def back(message): return redirect(url_for('index',message=message))
@app.post('/transactions/new')
def submit():
    try:
        t={k:request.form[k].strip() for k in ('type','sender','recipient','batch_id','medicine','manufactured','expiry')}; t['quantity']=int(request.form['quantity']); t['signature']=sign(keys[t['sender']],t); ledger.submit_transaction(t); return back('Signed transaction accepted; mine to confirm.')
    except (ValueError,KeyError,TypeError) as e: return back(str(e))
@app.post('/mine')
def mine():
    try: return back('Mined block '+str(ledger.mine()['block_number']))
    except ValueError as e: return back(str(e))
@app.get('/chain')
def chain(): return jsonify(chain=ledger.chain,length=len(ledger.chain))
@app.get('/transactions/get')
def pending(): return jsonify(transactions=ledger.transactions)
@app.post('/nodes/register')
def register():
    try:
        p=int(request.form['port']); 
        if not 5001<=p<=5009 or p==args.port: raise ValueError('Invalid peer port')
        ledger.nodes.add(f'http://127.0.0.1:{p}'); return back('Peer registered')
    except (ValueError,AssertionError,KeyError): return back('Invalid peer port')
@app.post('/nodes/resolve')
def resolve(): return back('Chain updated' if ledger.resolve_conflicts() else 'No longer valid chain found')
if __name__=='__main__': app.run(host='127.0.0.1',port=args.port,threaded=False)
