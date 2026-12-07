# Builds _bodtest.html: the WHOLE orders.html running on fake data, with Firebase swapped
# for an in-page stub (nothing is read from or written to the live database). Used to check
# the Board order dialog and Work Queues > By employee. Run this, then open
# http://localhost:8123/_bodtest.html . Delete _bodtest.html when done.
import io, re, json, datetime
src = io.open('C:/Users/info/bsmp-orders/orders.html', encoding='utf-8').read()
today = datetime.date.today()
d = lambda n: (today + datetime.timedelta(days=n)).isoformat()
def steps(*xs):
    return {'steps': [dict({'name': n, 'enabled': True, 'duration': 1, 'start': ''}, **kw) for n, kw in xs]}
DRAW = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 220 160'%3E%3Crect width='220' height='160' fill='white'/%3E%3Cpath d='M30 120V40h110l40 40v40z' fill='none' stroke='black' stroke-width='2'/%3E%3Ccircle cx='70' cy='80' r='12' fill='none' stroke='black'/%3E%3C/svg%3E"
orders = [
 {'id':'o1','customer':'Absolute Mfg','po':'11207','job':'J-1001','part':'AB-4417-01','drawing':{'url':DRAW,'name':'AB-4417-01.png','ctype':'image/svg+xml'},'desc':'Bracket, 3 bend','qty':250,'cost':6.4,'due':d(4),'ordered':d(-6),'status':'In Production',
  'schedule':steps(('Laser',{'done':True,'assignee':'p1'}),('Form',{'assignee':'p2','sheet':True,'qtyDone':40}),('Weld',{'assignee':'p3'}))},
 {'id':'o2','customer':'Absolute Mfg','po':'11207','job':'J-1002','part':'AB-4417-02','desc':'Cover plate','qty':250,'cost':3.1,'due':d(4),'ordered':d(-6),'status':'In Production',
  'schedule':steps(('Laser',{'assignee':'p1','sheet':True}),('Form',{}))},
 {'id':'o3','customer':'Dynamo','po':'DA-88213','job':'J-1003','part':'DA1840425','desc':'Striker fork','qty':50,'cost':75,'due':d(-2),'ordered':d(-12),'status':'In Production',
  'schedule':steps(('Laser',{'assignee':'p1'}),('Form',{'assignee':'p2'}))},
 {'id':'o4','customer':'NBS','po':'','job':'J-1004','part':'H314','drawing':{'url':DRAW,'name':'H314.png','ctype':'image/svg+xml'},'desc':'Spring clip','qty':100,'cost':8.4,'due':d(9),'ordered':d(-1),'status':'Confirmed',
  'schedule':steps(('Laser',{}),('Form',{'assignee':'p2','sheet':True}))},
]
team = {'p1':{'id':'p1','name':'Carlos','processes':['Laser']},'p2':{'id':'p2','name':'Miguel','processes':['Form']},
        'p3':{'id':'p3','name':'Tony','processes':['Weld']},'p4':{'id':'p4','name':'Rosa','processes':['Delivery']}}
board = {'b1':{'id':'b1','type':'frame','label':'Absolute Must','x':40,'y':40,'w':460,'h':300,'z':5},
         'b2':{'id':'b2','type':'order','gk':'Absolute Mfg||11207','x':70,'y':90,'z':100},
         'b3':{'id':'b3','type':'part','refId':'o3','x':280,'y':90,'z':101},
         'b4':{'id':'b4','type':'order','gk':'NBS||verbal','x':70,'y':210,'z':102}}
fake = {'orders':{o['id']:o for o in orders}, 'team':team, 'board/items':board}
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
io.open('C:/Users/info/bsmp-orders/_bodtest.html', 'w', encoding='utf-8', newline='').write(out)
print('wrote _bodtest.html')
