# Chapter 13 — Unique Views (Redis HyperLogLog)

Chapter 12 tak views sirf total thay: refresh bhi ginna jata
tha, aik banda sau dafa bhi. Number barhta tha lekin ye nahi
batata tha kitnay bandon ne dekha. Ye chapter total ke saath
unique views lagata hai — Redis HyperLogLog se, taake har post
ke viewers ki list RAM mein na rakhni pare.

## Step 1 — Baseline (Chapter 12 app, fleet par naapa)

Aik post, aik hi banda, paanch refresh, view public tha login
bhi nahi chahiye tha:

```
view 1..5 code=200 time=0.0044-0.0062s
feed: views 5, unique_views field hai? False
```

Paanch views — lekin ye aik banda tha ya paanch, number bata
hi nahi sakta. Yehi masla hai.

## Step 2 — Redis haath se pehle

Redis RAM wali data-structure store hai: table/row/SQL nahi,
key + structure hai (String, Hash, Set, HyperLogLog...).
HyperLogLog naam store nahi karta, hash ka chhota sketch
rakhta hai:

```
PFADD demo:uv ep13alice            -> 1
PFADD demo:uv ep13alice ep13alice ep13bob -> 1
PFCOUNT demo:uv                    -> 2   (4 dafa add, 2 banday)
```

Doosra PFADD 1 is liye ke bob naya tha; alice dobara add honay
se sketch nahi badla.

**Sketch ka size, fleet par naapa (10,000 banday):**

```
PFCOUNT asal 10,000 par:        9,957   (0.43% error)
HyperLogLog MEMORY USAGE:      14,392 bytes
exact Set MEMORY USAGE:       596,720 bytes   (~41 guna zyada)
```

Yehi trade-off hai: taqreeban ginti, ~0.81% error ki hadd,
badlay mein fixed chhota size — chahe 100 banday hon ya
100,000, sketch ~12-14KB hi rehta hai. Aur "kis ne dekha" ka
jawab HyperLogLog de hi nahi sakta, naam hai hi nahi.

## Step 3 — Patch

- Key `uv:post:<post_id>`, view par `PFADD username`, feed par
  `PFCOUNT`. Total views MongoDB mein waisay hi.
- **Do writes, tartib jaan boojh kar:** pehle MongoDB `$inc`
  (total, asal sach), phir Redis PFADD (sketch). PFADD akela
  hota to total freeze ho jata — Redis MongoDB ko kuch nahi
  batata.
- **View ab authenticated hai + CSRF header lazmi.** Unique
  ginna hai to pehchan chahiye, aur Chapter 12 ka qaaida hai
  ke authenticated POST par CSRF check lagta hai. Chapter 12
  ki view exemption yahin khatam hui.
- **Fail-open:** Redis band ho to view phir bhi kamyab, total
  barhta hai, `unique_views: null` aata hai — jhoota 0 nahi.
  "Maloom nahi" aur "zero" alag baatein hain.
- Flag `UNIQUE_VIEWS_ENABLED` (default true). Off ho to
  unique null, frontend unique wala hisa chhupa deta hai.
- Redis container cache-server par (alag machine, 172.31.27.91),
  port sirf private IP par, append-only on
  taake container restart par sketches bach jayen. Redis par
  default password nahi hota — isay internet par khula
  chhorna apna data har kisi ko dena hai.
- Frontend: meta line mein `views | unique views`, null par
  unique hisa gayab; view fetch ab CSRF header bhejta hai.

## Step 4 — Naapa hua nateeja (fleet, 2026-12-17)

| Check | Pehle | Baad mein |
|---|---|---|
| Aik banda, 5 refresh | total 5, unique hai hi nahi | — |
| View baghair login | 200 (public) | 401 invalid or expired session |
| View baghair CSRF header | 200 | 403 csrf token missing |
| Alice 3 views | total +3 | total 6,7,8 — unique 1,1,1 |
| Bob 1 view | total +1 | total 9, unique 2 |
| Feed | views 5 | views 9, unique_views 2, 3.9ms |
| Flag off | — | total 10, unique null |
| Redis band (ghalat port) | — | app up, view 200 total 11, unique null |
| Redis wapis | — | unique 2 wapis, sketch bacha hua |
| 10,000 banday sketch | Set 596,720B | HLL 14,392B, PFCOUNT 9,957 |

Flag-off aur Redis-band walay views unique mein nahi gine
gaye — wo views kho gaye unique ke liye, total mein hain.
Ye fail-open ki qeemat hai, chhupayi nahi gayi.

Timings app-server curl samples hain, k6 load metrics nahi
(stress/monitoring band thay; `load-testing/unique-views.js`
tayyar hai, Ch12 vs Ch13 view/feed before/after compare ke
liye). Cleanup: users 10,002, posts 0, sessions 0, Redis keys
0, app band. Redis container database-server par chalta raha
(agle chapters ke liye), data khaali.

## Chalana

```bash
cd chapters/13-unique-views
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
docker compose -f docker-compose.cache-server.yml up -d
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://172.31.18.35:27017 \
  REDIS_URL=redis://172.31.27.91:6379/0 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

Frontend badla hai to hard refresh (Ctrl+Shift+R) lazmi —
purani cached `feed.js` baghair CSRF header view bhejay gi
aur 403 toota hua patch lage ga.

## Architect ka faisla

- **Total asal sach hai, unique sketch hai.** Jo number
  paisay/billing se juray wo exact rakho; jo andaza chal
  sakta hai wahan sketch rakho aur error likho.
- **Redis accelerator hai, source of truth nahi.** Us ke
  girnay se app nahi girni chahiye — fail-open, null jawab.
- **Pehchan chahiye to endpoint authenticated karo**, aur
  authenticated POST par CSRF lazmi hai (Chapter 12).
- **Do writes ki tartib soch kar rakho:** pehle wo jo kho
  nahi sakta (MongoDB), phir wo jo dobara ban sakta hai
  (sketch).
- **Redis kabhi internet par khula mat chhoro.** Private IP
  ya localhost, memory cap, aur persistence ka faisla
  likha hua.

## Kamzoriyan baaki

- Unique taqreeban hai (~0.81% error), exact nahi; chhoti
  ginti par error zyada mehsoos hota hai.
- Redis volume kho jaye to unique zero se dobara bane ga;
  jo banday dobara nahi dekhen ge wo kabhi nahi gine jayen
  ge. Ilaaj aage: waqtan PFCOUNT ka snapshot MongoDB mein.
- Anonymous views ab ginay hi nahi jate (login lazmi hai).
  IP-based sketch alag maslay lata hai (shared network).
- Feed mein har post ka alag PFCOUNT hai (20 posts = 20
  calls, N+1 ki shakal). Pipeline aage ke chapter mein.
- Post delete ho to sketch key reh jati hai (Chapter 16
  mein delete ke saath saaf karen ge).


## Scale measurement — asal headline (fresh fleet, 2026-12-18)

Har VM **2 core / 913MB RAM**: app 172.31.24.99 (`--workers 2`),
database 172.31.18.35 (MongoDB), **cache 172.31.27.91 (sirf Redis)**,
monitoring 172.31.25.94, stress 172.31.24.157 (k6).

### Memory: exact list vs sketch

Cache wali VM par Redis mein asal add kar ke `MEMORY USAGE` naapa:

| Unique viewers | Exact SET | HyperLogLog | HLL ginti | Error | Farq |
|---|---|---|---|---|---|
| 100,000 | 5,572,976 B (5.6 MB) | **14,392 B** | 99,374 | -0.63% | **387x kam** |
| 1,000,000 | 48,388,720 B (48.4 MB) | **14,392 B** | 1,006,383 | +0.64% | **3,362x kam** |

Sketch ka size viewers ke saath barhta hi nahi. Har post par exact
list rakho to lakhon posts par RAM ka bill aaye ga; sketch se wahi
chhoti cache machine sambhal leti hai. Qeemat: ginti taqreeban hai,
kis ne dekha ye jawab nahi milta.

### Load qeemat: view + feed, 50 users, 30s

| Unique views | Req/s (view+feed) | Avg | p90 | p95 | Errors | k6 data recv/sent |
|---|---|---|---|---|---|---|
| OFF (sirf Mongo $inc) | 804.4 | 61.3ms | 81.8ms | 89.9ms | 0% | 8.5 MB / 8.5 MB |
| ON (+ Redis PFADD/PFCOUNT) | 687.6 | 71.8ms | 97.9ms | 107.4ms | 0% | 7.2 MB / 7.2 MB |

Thodi latency qeemat hai, badlay mein unique ginti 14KB mein hai.
PFCOUNT load ke baad 1 raha (aik hi user baar baar view kar raha tha).

### App asal screenshots

![App home](images/app-home.png)

![App login](images/app-login.png)

![App feed](images/app-feed.png)

### Commands, tartib se, har VM labelled

**Ye cache wali VM ka terminal hai** (172.31.27.91), yahan sirf Redis hai:

```bash
docker compose -f docker-compose.cache-server.yml up -d
```

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99):

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true MONGO_URI=mongodb://172.31.18.35:27017 REDIS_URL=redis://172.31.27.91:6379/0 UNIQUE_VIEWS_ENABLED=true .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=50 DURATION=30s USERNAME=scale13_user PASSWORD=scale13-secret POST_ID=<post-id> k6 run --quiet load-testing/unique-views.js
```

**Database wali VM ka terminal** (172.31.18.35):

```bash
docker compose -f docker-compose.database-server.yml up -d
```

Cleanup: test user/post/sessions delete, Redis scale keys delete,
users wapas 110,002, posts 0. Raw: [`results/`](results/).

## Commands — copy-paste, har VM labelled

**Database wali VM ka terminal** (172.31.18.35):

```bash
docker compose -f docker-compose.database-server.yml up -d
```

**Ye cache wali VM ka terminal hai** (172.31.27.91, sirf Redis):

```bash
docker compose -f docker-compose.cache-server.yml up -d
```

**Ye Grafana wali VM ka terminal hai, yahan dashboard ke metrics aa rahe hain** (172.31.25.94):

```bash
docker compose -f docker-compose.monitoring-server.yml up -d
```

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99, sirf app, dono cores):

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true MONGO_URI='mongodb://172.31.18.35:27017,172.31.28.7:27017/?replicaSet=rs0' REDIS_URL=redis://172.31.27.91:6379/0 KAFKA_BOOTSTRAP_SERVERS=172.31.20.52:9092 .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=50 DURATION=30s k6 run --quiet load-testing/feed-cache.js
```

Raw outputs sirf supporting evidence hain, asal numbers upar wali
tables mein hain: [`results/`](results/) (jahan maujood ho).
