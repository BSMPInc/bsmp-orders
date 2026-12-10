# Builds _pdtest.html: the WHOLE orders.html on fake data with Firebase stubbed (nothing read from or
# written to the live database). Used to check Plan dates in the order confirmation window.
# Run this, then open http://localhost:8123/_pdtest.html . Delete _pdtest.html when done.
import io, re, json, datetime
src = io.open('C:/Users/info/bsmp-orders/orders.html', encoding='utf-8').read()
today = datetime.date.today()
d = lambda n: (today + datetime.timedelta(days=n)).isoformat()
def steps(*xs):
    return {'steps': [dict({'name': n, 'enabled': True, 'duration': 1, 'start': ''}, **kw) for n, kw in xs]}
DRAW = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 220 160'%3E%3Crect width='220' height='160' fill='white'/%3E%3Cpath d='M30 120V40h110l40 40v40z' fill='none' stroke='black' stroke-width='2'/%3E%3Ccircle cx='70' cy='80' r='12' fill='none' stroke='black'/%3E%3C/svg%3E"
orders = [
 # no steps at all, never planned
 {'id':'o1','customer':'Absolute Mfg','po':'11207','job':'J-1001','part':'AB-4417-01','desc':'Bracket, 3 bend','qty':250,'cost':6.4,'due':d(21),'ordered':d(0),'status':'Received'},
 # shop steps + hardware + plating, no dates
 {'id':'o2','customer':'Absolute Mfg','po':'11207','job':'J-1002','part':'AB-4417-02','desc':'Cover plate','qty':250,'cost':3.1,'due':d(21),'ordered':d(0),'status':'Received',
  'schedule':steps(('Laser',{}),('Form',{}),('Hardware/Assembly',{}),('Purchasing- Hardware',{'duration':5}),('Outsource- Plating',{'duration':5}))},
 # due too soon: order-by will be in the past; material already sent
 {'id':'o3','customer':'Absolute Mfg','po':'11207','job':'J-1003','part':'AB-4417-03','desc':'Gusset','qty':50,'cost':12,'due':d(5),'ordered':d(0),'status':'Received',
  'schedule':steps(('Laser',{}),('Purchasing- Material',{'duration':5,'sentAt':d(-1),'start':d(-1),'needBy':d(3),'vendor':'Ryerson','vendorPO':'5001'}),('Outsource- Paint',{'duration':7}))},
 {'id':'o4','customer':'NBS','po':'77','job':'J-1004','part':'H314','desc':'Spring clip','qty':100,'cost':8.4,'due':d(30),'ordered':d(-1),'status':'Confirmed','datesPlanned':{'at':1,'by':'x'}},
]
team = {'p1':{'id':'p1','name':'Carlos','processes':['Laser']},'p2':{'id':'p2','name':'Miguel','processes':['Form']},
        'p3':{'id':'p3','name':'Tony','processes':['Weld']},'p4':{'id':'p4','name':'Rosa','processes':['Delivery']}}
board = {'b1':{'id':'b1','type':'frame','label':'Absolute Must','x':40,'y':40,'w':460,'h':300,'z':5},
         'b2':{'id':'b2','type':'order','gk':'Absolute Mfg||11207','x':70,'y':90,'z':100},
         'b3':{'id':'b3','type':'part','refId':'o3','x':280,'y':90,'z':101},
         'b4':{'id':'b4','type':'order','gk':'NBS||verbal','x':70,'y':210,'z':102}}
quotes = {
 '1796780969262': {'id':1796780969262,'quoteNo':'Q-2101','date':'2026-12-08','status':'','partNum':'Aluminum Fire Pan 39-1/2 dia (Joey - Newport)','revision':'','customer':'Ernsdorf Design','qty':1,'material':'.125 5052 Aluminum','pricePerPart':235,'breaksSynced':True,'mailKey':'THREAD1',
   'laborLines':[{'op':'201 Programming','mins':'10'},{'op':'401 SA Laser','mins':'4'},{'op':'504 Time Saver','mins':'5'}]},
 '1796780970232': {'id':1796780970232,'quoteNo':'Q-2102','date':'2026-12-08','status':'','partNum':'Hillside Fire Pan','revision':'','customer':'Ernsdorf Design','qty':1,'material':'16 ga 304 SS','pricePerPart':360,'breaksSynced':True,
   'laborLines':[{'op':'401 SA Laser','mins':'6'},{'op':'603 L2 Form','mins':'8'},{'op':'701 TIG','mins':'20'}],
   'hwLines':[{'desc':'PEM CLS-632-2','q':'4','c':'0.21'}], 'outLines':[{'desc':'Passivate','q':'1','c':'45'}]},
 '1796780971000': {'id':1796780971000,'quoteNo':'Q-2103','date':'2026-12-08','status':'','partNum':'Custom Ring Burner','revision':'','customer':'Ernsdorf Design','qty':2,'material':'304 SS tube','pricePerPart':90,'breaksSynced':True,'poNumber':'5521',
   'laborLines':[{'op':'101 Saw','mins':'5'},{'op':'701 TIG','mins':'15'}]},
}
fake = {'orders':{o['id']:o for o in orders}, 'team':team, 'board/items':board, 'quotes':quotes}
stub = u'''
const __FAKE=%s;
const __p=r=>(r&&r.path)||'';
const initializeApp=()=>({});
const getDatabase=()=>({}), ref=(db,path)=>({path:path||''});
const onValue=(r,cb)=>{ setTimeout(()=>cb({val:()=>__FAKE[__p(r)]??null, exists:()=>__FAKE[__p(r)]!=null}),0); return ()=>{}; };
const set=async(r,v)=>{ (window.__writes=window.__writes||[]).push(['set',__p(r)]); }, remove=async(r)=>{ (window.__writes=window.__writes||[]).push(['remove',__p(r)]); }, update=async(r,v)=>{ (window.__writes=window.__writes||[]).push(['update',__p(r)]); };
const get=async(r)=>({val:()=>__FAKE[__p(r)]??null, exists:()=>__FAKE[__p(r)]!=null});
const getStorage=()=>({}), sRef=()=>({}), uploadBytesResumable=()=>({on(){}}), getDownloadURL=async()=>'', deleteObject=async()=>{};
const getAuth=()=>({currentUser:{email:'info@bertsmp.com',uid:'u1'}}), signInWithEmailAndPassword=async()=>{}, signOut=async()=>{};
const onAuthStateChanged=(a,cb)=>{ setTimeout(()=>cb({email:'info@bertsmp.com',uid:'u1'}),0); };
const setPersistence=async()=>{}, browserLocalPersistence={}, browserSessionPersistence={};
''' % json.dumps(fake)
n = 0
def kill(m):
    global n; n += 1
    return stub if n == 1 else ''
out = re.sub(r"^import \{[^}]*\} from 'https://www\.gstatic\.com/firebasejs/[^']+';\s*$", kill, src, flags=re.M)
assert n == 4, n
assert 'gstatic.com/firebasejs' not in out
out = out.replace('<title>', '<title>TEST COPY (fake data) ', 1)
io.open('C:/Users/info/bsmp-orders/_pdtest.html', 'w', encoding='utf-8', newline='').write(out)
print('wrote _pdtest.html')
