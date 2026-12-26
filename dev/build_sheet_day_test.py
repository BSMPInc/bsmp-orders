# Builds _daytest.html: the WHOLE orders.html running on fake data, with Firebase swapped
# for an in-page stub (nothing is read from or written to the live database). Used to check
# the work day on task-sheet lines (Work Queues > By employee, Order pop-up, printed sheet). Run this, then open
# http://localhost:8123/_daytest.html . Delete _daytest.html when done.
import io, re, json, datetime
src = io.open('C:/Users/info/bsmp-orders/orders.html', encoding='utf-8').read()
today = datetime.date.today()
d = lambda n: (today + datetime.timedelta(days=n)).isoformat()
def steps(*xs):
    return {'steps': [dict({'name': n, 'enabled': True, 'duration': 1, 'start': ''}, **kw) for n, kw in xs]}
DRAW = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 220 160'%3E%3Crect width='220' height='160' fill='white'/%3E%3Cpath d='M30 120V40h110l40 40v40z' fill='none' stroke='black' stroke-width='2'/%3E%3Ccircle cx='70' cy='80' r='12' fill='none' stroke='black'/%3E%3C/svg%3E"
mon = today + datetime.timedelta(days=(7 - today.weekday()) % 7 or 7)
D = lambda n: (mon + datetime.timedelta(days=n)).isoformat()
def o(i, cust, part, qty, due, *st):
    return {'id':'o%d'%i,'customer':cust,'po':'P%d'%i,'job':'J-%d'%(1000+i),'part':part,'drawing':{'url':DRAW,'name':part+'.png','ctype':'image/svg+xml'},
            'desc':'','qty':qty,'cost':5,'due':d(due),'ordered':d(-9),'status':'In Production','schedule':steps(*st)}
orders = [
 o(1,'Custom Metal Products','7020-0104-111',27,-40,('De-Burr/Finish',{'assignee':'p2','sheet':True,'eseq':0,'sheetDay':D(0)})),
 o(2,'Macro-Blue Inc','610-1054',50,-8,('Machining',{'assignee':'p2','sheet':True,'eseq':1,'sheetDay':D(1)}),('De-Burr/Finish',{'assignee':'p2','sheet':True,'eseq':3,'sheetDay':D(1),'sheetNote':'Break all edges'})),
 o(3,'Macro-Blue Inc','610-1055',50,-8,('Machining',{'assignee':'p2','sheet':True,'eseq':2,'sheetDay':D(1)}),('De-Burr/Finish',{'assignee':'p2','sheet':True,'eseq':4,'sheetDay':D(1)})),
 o(4,'Smith Miller','Clicker Handle',1000,-120,('De-Burr/Finish',{'assignee':'p2','sheet':True,'eseq':5,'sheetDay':D(2)})),
 o(5,'Macro-Blue Inc','610-0808',286,-8,('De-Burr/Finish',{'assignee':'p2','sheet':True,'eseq':6,'sheetDay':D(2)})),
 o(6,'Macro-Blue Inc','610-0767',300,-8,('De-Burr/Finish',{'assignee':'p2','sheet':True,'eseq':7})),
 o(7,'Macro-Blue Inc','610-0849',190,-8,('Hardware/Assembly',{'assignee':'p2','eseq':8})),
 o(8,'Absolute Mfg','AB-4417-01',250,4,('Laser',{'assignee':'p1','sheet':True}),('Form',{'assignee':'p3','sheet':True})),
]
team = {'p1':{'id':'p1','name':'Carlos','processes':['Laser']},'p2':{'id':'p2','name':'Hector Test','processes':['De-Burr/Finish','Machining']},
        'p3':{'id':'p3','name':'Tony','processes':['Form']}}
board = {}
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
io.open('C:/Users/info/bsmp-orders/_daytest.html', 'w', encoding='utf-8', newline='').write(out)
print('wrote _daytest.html')
