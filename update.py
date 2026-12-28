import time,urllib.request,urllib.parse,json,re,math,collections,unicodedata,sys

# Prenese lokale iz OpenStreetMap in pripravi slovenia.json za aplikacijo Lakota?.
# Uporaba: python3 update.py slovenia.json
def fetch(query):
    for host in ('https://overpass-api.de/api/interpreter','https://overpass.private.coffee/api/interpreter')*2:
        try:
            r=urllib.request.Request(host,data=urllib.parse.urlencode({'data':query}).encode(),headers={'User-Agent':'slovenia-food-data'})
            return json.load(urllib.request.urlopen(r,timeout=120))
        except Exception as e: print(host,e); time.sleep(20)
    sys.exit('Prenos ni uspel.')
AREA='area["ISO3166-1"="SI"][admin_level=2]->.a;'
raw=fetch('[out:json][timeout:110];'+AREA+'(nwr["amenity"~"^(restaurant|fast_food|cafe|ice_cream)$"](area.a);nwr["shop"~"^(bakery|pastry)$"](area.a););out tags center;')
borders=fetch('[out:json][timeout:110];'+AREA+'rel["boundary"="administrative"]["admin_level"="8"](area.a);out geom;')
els=raw['elements']; stamp=raw['osm3s']['timestamp_osm_base'][:10]
D=['Mo','Tu','We','Th','Fr','Sa','Su']
def days(s):
    out=set()
    for p in s.split(','):
        p=p.strip()
        if p in('PH','SH'): out.add(p); continue
        a,_,b=p.partition('-'); a=a.strip();b=b.strip()
        if a not in D or (b and b not in D): return None
        i=D.index(a); j=D.index(b) if b else i
        while True:
            out.add(i)
            if i==j: break
            i=(i+1)%7
    return out
T=r'(\d{1,2}):(\d\d)\s*-\s*(\d{1,2}):(\d\d)'
def hours(s):
    s=re.sub(r'(:\d\d)\s*,\s*(?=(?:Mo|Tu|We|Th|Fr|Sa|Su|PH)\b)',r'\1;',s.replace('–','-').strip())
    if s=='24/7': return [['00:00-24:00']]*7
    wk=[[] for _ in D]; known=False
    for r in s.rstrip('; ').split(';'):
        r=r.strip()
        if not r: continue
        m=re.match(r'^((?:(?:Mo|Tu|We|Th|Fr|Sa|Su|PH|SH)[\s,\-]*)*)\s*(.*)$',r)
        ds=m[1].strip().rstrip(',').strip(); rest=m[2].strip()
        d=set(range(7)) if not ds else days(ds)
        if d is None: return None
        if rest.lower() in('off','closed'): iv=[]
        else:
            iv=[]
            for p in rest.split(','):
                t=re.fullmatch(T,p.strip())
                if not t: return None
                a,b,c,e=map(int,t.groups())
                if a>24 or c>26 or b>59 or e>59: return None
                if c>24: c-=24
                iv.append('%02d:%02d-%02d:%02d'%(a,b,c,e))
        w=[x for x in d if isinstance(x,int)]
        if w: known=True
        for x in w: wk[x]=iv
    return wk if known and any(wk) else None
# municipalities
mun=[]
for r in borders['elements']:
    t=r['tags']; n=(t.get('name:sl') or t['name']).split(' / ')[0].split('/')[0].strip()
    seg=[]
    for m in r['members']:
        g=m.get('geometry')
        if m['type']=='way' and g and m['role'] in('outer','inner',''):
            seg+= [(a['lon'],a['lat'],b['lon'],b['lat']) for a,b in zip(g,g[1:])]
    b=r['bounds']; mun.append((n,b,seg))
def where(lon,lat):
    for n,b,seg in mun:
        if not(b['minlat']<=lat<=b['maxlat'] and b['minlon']<=lon<=b['maxlon']): continue
        c=False
        for x1,y1,x2,y2 in seg:
            if (y1>lat)!=(y2>lat) and lon<(x2-x1)*(lat-y1)/(y2-y1)+x1: c=not c
        if c: return n
def dist(a,b): return math.hypot((a[0]-b[0])*111320,(a[1]-b[1])*111320*math.cos(math.radians(46)))
GEN=set('restavracija gostilna gostisce picerija pizzerija pizzeria pica kavarna cafe caffe bar slascicarna pekarna okrepcevalnica bistro pub lokal hotel in pri the sladoledarna penzion'.split())
def key(n):
    n=unicodedata.normalize('NFD',n.lower()); n=''.join(c for c in n if not unicodedata.combining(c))
    w=re.findall(r'[a-z0-9]+',n); return set(x for x in w if x not in GEN) or set(w)
DISH={'pizza':'pizza|calzone','burger':'burger|american','kebab':'kebab|turkish|doner|falafel|gyro|jufk','grill':'grill|barbecue|balkan|bosnian|serbian|steak|čevap|cevap|pleskavic|žar','home':'regional|local|slovenian|gostiln|gostišč|domač|kmetij|turizem','pasta':'pasta|italian|mediterranean|spaghetti|testenin','asian':'asian|chinese|thai|japanese|sushi|korean|vietnamese|indian|noodle|ramen|wok|kitajsk|dumpling','fish':r'fish|seafood|\brib[aeji]\b','mexican':'mexican|tex-mex|burrito|taco','sweets':'ice_cream|cake|dessert|pastry|donut|pancake|waffle|sladoled|slaščič|palačink|crepe','bakery':'burek|sandwich|bakery|pekarn|bagel','coffee':r'coffee|\btea\b|bubble_tea|kavarn|caff?e'}
def dishes(t,n,cat):
    x=(t.get('cuisine','')+' '+n).lower(); d={k for k,v in DISH.items() if re.search(v,x)}
    if cat in('pizza',): d.add('pizza')
    if cat=='cafe': d.add('coffee')
    if t.get('shop')=='bakery': d.add('bakery')
    if t.get('shop')=='pastry' or t.get('amenity')=='ice_cream': d.add('sweets')
    if t.get('diet:vegetarian') in('yes','only') or t.get('diet:vegan') in('yes','only') or 'vegetarian' in x or 'vegan' in x: d.add('vegetarian')
    return [k for k in [*DISH,'vegetarian'] if k in d]
# Only what is stated in OpenStreetMap; a missing diet means nobody has confirmed it.
def diets(t,n):
    x=(t.get('cuisine','')+' '+n).lower()
    def has(tag,word=None):
        v=t.get('diet:'+tag)
        return v in('yes','only') if v else bool(word and re.search(word,x))
    r=[]
    if has('vegan','vegan'): r.append('vegan')
    if r or has('vegetarian','vegetar|vegetarian'): r.append('vegetarian')
    if has('gluten_free','gluten.?free|brez glutena'): r.append('glutenFree')
    return r
out=[];stats=collections.Counter();bad=collections.Counter()
for e in els:
    t=e['tags']; n=t.get('name')
    if not n: stats['noname']+=1; continue
    c=e.get('center',e); lat,lon=round(c['lat'],6),round(c['lon'],6)
    m=where(lon,lat)
    if not m: stats['outside']+=1; continue
    if t.get('opening_hours','').strip().lower() in('closed','off'): stats['closed']+=1; continue
    a=t.get('amenity');s=t.get('shop'); cu=t.get('cuisine','').lower(); nl=n.lower()
    if 'pizza' in cu.split(';')[0] or re.search('picer|pizz',nl): cat='pizza'
    elif s in('bakery','pastry') or a=='ice_cream' or re.search('slaščič|pekarn|sladoled',nl): cat='bakery'
    elif a=='fast_food': cat='fastfood'
    elif a=='cafe': cat='cafe'
    else: cat='restaurant'
    st=t.get('addr:street') or t.get('addr:place') or t.get('addr:city'); h=t.get('addr:housenumber')
    city=' '.join(x for x in(t.get('addr:postcode'),t.get('addr:city') or m) if x)
    ad=f'{st} {h}, {city}' if st and h else (f'{st}, {city}' if t.get('addr:street') else city)
    ph=t.get('phone') or t.get('contact:phone') or t.get('contact:mobile')
    if ph: ph=re.split('[;,/]',ph)[0].strip(); ph=ph if len(re.sub(r'\D','',ph))>=8 else None
    if ph:
        q=re.sub(r'[^\d+]','',ph.replace('(0)','')); 
        q=re.sub(r'^(\+386|00386)0?','0',q)
        if re.fullmatch(r'0\d{8}',q): ph=f'{q[:3]} {q[3:6]} {q[6:]}' if q[1] in '34567' and q[2] in '01' or q[:3] in('051','064','065','068','069','070','071') else f'{q[:2]} {q[2:5]} {q[5:7]} {q[7:]}'
    web=t.get('website') or t.get('contact:website')
    if web:
        web=web.split(';')[0].strip(); web=web if re.match('https?://',web) else 'https://'+web
        if not re.fullmatch(r"https?://[A-Za-z0-9.\-]+\.[a-z]{2,}(:\d+)?([/?#][!-~]*)?",web): web=None
    oh=t.get('opening_hours'); hh=hours(oh) if oh else None
    if oh and not hh: bad[oh]+=1
    yn=lambda v:{'yes':True,'only':True,'no':False}.get(v)
    p=dict(id=f"osm-{e['type'][0]}{e['id']}",name=n,category=cat,municipality=m,address=ad,latitude=lat,longitude=lon,mentions=[],mentionsSl=[])
    p['dishes']=dishes(t,n,cat)
    d=diets(t,n)
    if d: p['diets']=d
    menu=t.get('website:menu')
    if menu and re.fullmatch(r"https?://[!-~]+",menu): p['menu']=menu
    for f,v in(('phone',ph),('website',web),('hours',hh),('takeout',yn(t.get('takeaway'))),('delivery',yn(t.get('delivery')))):
        if v is not None: p[f]=v
    out.append(p)
uni=[]; seen=collections.defaultdict(list)
for p in sorted(out,key=lambda p:-len(p)):
    k=' '.join(sorted(key(p['name'])))
    if any(dist(x,(p['latitude'],p['longitude']))<60 for x in seen[k]): stats['dupe']+=1; continue
    seen[k].append((p['latitude'],p['longitude'])); uni.append(p)
uni.sort(key=lambda p:(p['municipality'],p['name']))
if len(uni)<3500: sys.exit(f'Premalo lokalov ({len(uni)}), stara datoteka ostane.')
with open(sys.argv[1],'w') as f: json.dump({'checked':stamp,'places':uni},f,ensure_ascii=False,separators=(',',':'))
print(len(uni),'lokalov,',stamp,dict(stats),dict(collections.Counter(d for p in uni for d in p['dishes'])),dict(collections.Counter(d for p in uni for d in p.get('diets',[]))))
