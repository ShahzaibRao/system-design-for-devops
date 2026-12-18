# Chapter 04 — Username Filter (Bloom)

Episode 3 mein users MongoDB mein chale gaye. Ab naya masla:
signup page par user username type karta hai, aur har check
"ye username khaali hai?" database tak jata hai. Das hazaar users par
ye har-check-database-wala tareeqa mehnga parta hai.

Hal: Bloom filter. Database asal sach rehta hai, filter RAM mein
pehla jawab deta hai.

## Bloom filter kaisay kaam karta hai
- Aik bit array hai, shuru mein saaray bits off.
- Username add karne par hash functions chand bits on kar dete hain.
- Check karne par aik bhi bit off hai to jawab pakka hai:
  ye username **nahi** hai. Database tak jaane ki zaroorat nahi.
- Saaray bits on hain to jawab sirf "shayad hai" hai.
  Ye case database se confirm hota hai, kyunke false positive
  mumkin hai.
- False positive ki qeemat sirf aik extra database query hai,
  ghalat jawab kabhi nahi — aakhri faisla hamesha database ka hai.

## Code
- `bloom.py` — standalone Bloom filter, koi nayi dependency nahi.
  Double hashing: MD5 + SHA256 se 6 jaghein banti hain.
  Capacity env se (`FILTER_CAPACITY`, default 10,000). Scale test mein
  120,000 rakhi thi. 10,000 par size 95,850 bits, sirf 11.7 KB RAM.
- `main.py` — Episode 3 wala code, teen tabdeeliyan:
  1. `GET /api/v1/auth/check-username?username=<name>`
     → `{"username": ..., "available": true/false}`.
     Filter "pakka nahi" kahe to jawab RAM se, database query bachi.
     "Shayad" kahe to database `find_one` se confirm.
  2. Signup mein username check pehle filter se; insert ke baad
     username filter mein add. Order: pehle database, phir filter.
  3. Startup par saaray usernames MongoDB se filter mein load —
     filter RAM mein hai, restart par khaali ho jata hai.
     Khaali filter par kabhi bharosa mat karo.
- `FILTER_ENABLED` env var (default `true`). `false` karne par purana
  database-only check chalta hai — simple version toggleable rehta hai,
  taake dono ko naap kar compare kar sako.
- `GET /api/v1/auth/filter-stats` — kitne usernames load hue,
  kitni DB queries huin, kitni filter ne bachayin.
- `measure.py` — 1000 checks ki timing naapta hai:
  `.venv/bin/python measure.py free 1000` / `taken 1000`.

## Chalana
```bash
cd chapters/04-username-filter
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
FILTER_ENABLED=true FILTER_CAPACITY=120000 MONGO_URI=mongodb://172.31.18.35:27017 .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```
Startup line dekho: `Bloom filter loaded: N usernames from MongoDB`.

```bash
curl "http://127.0.0.1:8000/api/v1/auth/check-username?username=ali"
curl -X POST http://127.0.0.1:8000/api/v1/auth/signup -H "Content-Type: application/json" -d '{"username":"ali","email":"ali@example.com","password":"secret123"}'
curl "http://127.0.0.1:8000/api/v1/auth/check-username?username=ali"
curl http://127.0.0.1:8000/api/v1/auth/filter-stats
```

## Purani chhoti measurement (labelled history, 2026-12-17)

Ye 1,000-check wale numbers sirf history hain. Asal headline
neeche scale measurement hai jahan machine choke hoti hai.
App aur MongoDB alag machines par thay, har DB query network par
jati thi. 10,000 seed users seedha MongoDB mein bulk insert kiye
(signup se nahi, dummy hash ke saath — maqsad sirf username check
naapna tha). Har test do dafa chalaya:

| Test | Filter ON | Filter OFF |
|---|---|---|
| 1000 free (khaali) checks | 0.863s / 0.884s | 1.606s / 1.764s |
| 1000 taken checks | 1.772s / 1.656s | 1.579s / 1.654s |
| DB queries (2000 checks par) | 1007 | 2000 |
| DB queries saved | 993 | 0 |
| False positives | 7/1000 free (0.7%) | — |

- Khaali naamon par filter ~2x tez hai HTTP par, aur 993/1000 checks
  database tak gaye hi nahi.
- Taken naamon par koi faida nahi — "shayad hai" hamesha database se
  confirm hota hai. Numbers mein bhi dono taraf ~1.65ms raha.
- HTTP ke baghair raw check: filter 4.4 microsecond, MongoDB
  `find_one` 0.596ms — takreeban 135x farq. HTTP par farq is liye
  chhota dikhta hai kyunke har request ka apna kharcha dono taraf hai.
- False positive live mila: `fpprobe00059` filter mein "shayad" tha,
  database ne "nahi hai" kaha, user ko sahi `available: true` mila,
  qeemat sirf aik extra query.

## Kamzoriyan baaki
- Aik filter har app process mein, sirf RAM mein. Doosra server aaya
  to dono ke filter alag honge — sync ka masla aage aayega.
- Bloom filter mein delete nahi hota. Username delete ho jaye to
  filter "shayad" kehta rahe ga, database jawab durust kar de ga.
- Capacity se zyada users aaye to false positive barhta jaye ga —
  filter ka size users ke hisaab se rakhna parta hai.
- Login par rate limit abhi nahi hai, frontend baaki hai.


## Scale measurement — asal headline (fresh fleet, 2026-12-18)

Machine config pehle, kyunke numbers machine ke baghair matlab nahi rakhte:
har VM **2 core / 913MB RAM** (t3.micro class). Koi stacking nahi:

```mermaid
flowchart LR
    S["Stress server<br/>172.31.24.157<br/>sirf k6"] -->|"username checks"| A["App wali VM<br/>172.31.24.99<br/>sirf app, --workers 2"]
    A -->|"sirf shayad walay checks<br/>(filter ON)"| D["Database wali VM<br/>172.31.18.35<br/>sirf MongoDB"]
    A -.->|"filter OFF: har check"| D
```

Setup: database mein **110,002 users** (10,000 seeduser + 100,000
scaleuser + ali + ep4ali, bulk insert, dummy hash — signup se nahi).
`FILTER_CAPACITY=120000`. k6 mix signup page jaisa: 90% khaali naam,
10% liye hue naam, sleep nahi, har run 30 second.

### Capacity: wahi machine, pehle vs baad

| Users (VU) | Filter | Req/s | Avg | p90 | p95 | Errors |
|---|---|---|---|---|---|---|
| 100 | OFF (har check DB) | 1,327 | 75.0ms | 98.8ms | 112.7ms | 0% |
| 100 | **ON (Bloom)** | **1,837** | **51.8ms** | **55.7ms** | **92.6ms** | 0% |
| 200 | OFF | 1,289 | 154.4ms | 311.3ms | 329.3ms | 0% |
| 200 | **ON** | **1,767** | **109.0ms** | **146.5ms** | **157.2ms** | 0% |
| 400 | OFF | 1,167 | 339.7ms | 391.6ms | 399.6ms | 0% |
| 400 | **ON** | **1,690** | **235.5ms** | **284.6ms** | **291.5ms** | 0% |
| 800 | OFF | 1,187 | 665.4ms | 729.4ms | 744.4ms | 0% |
| 800 | ON | 787 | 486.4ms | 706.1ms | 714.6ms | 0% (max 7.12s, choke) |

ON 100VU repeat run (counters wala): 1,682 req/s, p95 135.0ms —
variance asal hai, chhupayi nahi. Parho is tarah: filter OFF par
100 users hi p95 112ms par hain; filter ON par 200 users p95 157ms
par hain. **Wahi chhoti machine takreeban dugnay users sambhalti hai.**
800VU par dono choke hain — ye bhi measurement hai, hadd yahin hai.

### Data / bandwidth: database tak kitna data gaya

Method: database wali VM ke interface counters (`/proc/net/dev`,
ens5 rx+tx) run se pehle aur baad. k6 ke apnay bytes bhi verbatim
raw files mein hain.

| Run (30s) | Checks | k6 data received / sent | DB VM rx+tx | DB data per 1,000 checks |
|---|---|---|---|---|
| OFF 100VU | 39,880 | 6.8 MB / 5.3 MB | 16.75 MB | **420 KB** |
| ON 100VU | 50,529 | 8.7 MB / 6.7 MB | 2.81 MB | **56 KB** |

k6 data ON par zyada hai kyunke requests zyada huin — ye jeet hai.
Asal bachat database par hai: **har 1,000 checks par database tak
jaane wala data 420KB se 56KB, takreeban 7.5 guna kam (87% kam).**
Database queries bhi isi hisaab se: OFF par 1,327 queries/s, ON par
sirf liye hue naam + false positive, takreeban 200/s ke qareeb.

### Cost / architect framing

Client meeting mein ye numbers is tarah kaam aate hain: developer
kahe ga "database slow hai, bari machine lo". Tum pooch sakte ho
"sawal database tak ja hi kyun raha hai?" Aik chhota Bloom filter
lagane se wahi 2-core machine dugnay users sambhalti hai aur
database ka load 7 guna kam ho jata hai — bari database machine ka
kharcha bacha, aur masla bhi hal hua. Yehi DevOps ka engineering
wala hissa hai, sirf tools chalana nahi.

### Commands, tartib se, har VM labelled

**Pehle database wali VM ka terminal hai** (172.31.18.35), yahan sirf MongoDB chalega:

```bash
docker compose -f docker-compose.database-server.yml up -d
```

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99), yahan sirf app chalti hai, dono cores par:

```bash
FILTER_ENABLED=false FILTER_CAPACITY=120000 MONGO_URI=mongodb://172.31.18.35:27017 .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=100 DURATION=30s k6 run --quiet load-testing/check-username-scale.js
```

Phir app wali VM par filter on kar ke wahi k6 command dobara:

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 MONGO_URI=mongodb://172.31.18.35:27017 .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

```bash
BASE_URL=http://172.31.24.99:8000 VUS=100 DURATION=30s k6 run --quiet load-testing/check-username-scale.js
```

Seed (100,000 scale users) app wali VM se:

```bash
MONGO_URI=mongodb://172.31.18.35:27017 COUNT=100000 .venv/bin/python load-testing/seed-scale-users.py
```

### Raw evidence (supporting, main show upar wali tables hain)

- [`results/k6-filter-off-vus100.txt`](results/k6-filter-off-vus100.txt)
- [`results/k6-filter-on-vus100.txt`](results/k6-filter-on-vus100.txt)
- [`results/k6-filter-off-vus200.txt`](results/k6-filter-off-vus200.txt)
- [`results/k6-filter-on-vus200.txt`](results/k6-filter-on-vus200.txt)
- [`results/k6-filter-off-vus400.txt`](results/k6-filter-off-vus400.txt)
- [`results/k6-filter-on-vus400.txt`](results/k6-filter-on-vus400.txt)
- [`results/k6-filter-off-vus800.txt`](results/k6-filter-off-vus800.txt)
- [`results/k6-filter-on-vus800.txt`](results/k6-filter-on-vus800.txt)
- Counters: `results/counters-filter-*.txt`, seed: `results/seed-fresh-110002.txt`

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
