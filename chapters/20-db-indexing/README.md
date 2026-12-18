# Chapter 20 — Database Indexing (Compound Indexes, ESR, Covered Query)

Chapter 19 mein naapa tha: followed feed 20 posts ke liye
2,005 documents examine karti hai, plan SORT → COLLSCAN.
Is chapter mein wahi query, wahi data, sirf indexes badle —
aur examined 2,000 se 20 ho gaya. Covered query mein 0.

## Concept — index order query se milna chahiye

Index query ko poori collection chhaanne se bachata hai, lekin
sirf tab jab index ka order query ke filter + sort se mile.
Sort keys index ka **prefix** hon, usi order mein, tabhi index
sort bhi bacha leta hai.

Purani haalat: index sirf `created_at` par tha, lekin queries
badal gayin theen:

- Global feed: sort `(created_at desc, _id desc)` — do fields,
  index aik ka. Planner ko COLLSCAN + memory SORT karna para.
  Ye surprise tha: index maujood hone ke bawajood global feed
  bhi scan karti thi.
- Followed feed: `username IN (...)` + wahi sort — `username`
  par index tha hi nahi.

**ESR rule: Equality pehle, phir Sort, phir Range.** Followed
feed mein `username` equality hai, phir sort. Is liye:

```python
posts_collection.create_index([("username", 1), ("created_at", -1), ("_id", -1)])
posts_collection.create_index([("created_at", -1), ("_id", -1)])
```

Purana single-field index hata diya: wo `(created_at, _id)` ka
prefix hai, compound wahi query bhi serve kar leta hai. Do
index rakhna har write par double maintenance + storage hai.

**Migration note:** indexes app code mein bante hain (startup
par, idempotent `create_index`), is liye rebuild-proof hain.
Lekin `create_index` sirf jorta hai — purana index maujooda
database se haath se drop karna parta hai:
`db.posts.drop_index("created_at_-1")`. Fleet par yehi kiya:
app start par chaar indexes thay, purana drop karne ke baad
teen reh gaye (`_id_` + do compound).

## Naapa hua nateeja (fleet, 2026-12-17)

2,000 seed posts, wahi measure script dono taraf:

| Query | Pehle | Examined | Baad mein | Examined |
|---|---|---|---|---|
| Followed feed | SORT → COLLSCAN | **2000** | LIMIT → FETCH → SORT_MERGE | **20** (keys 21) |
| Global feed | SORT → COLLSCAN | **2000** | LIMIT → FETCH → IXSCAN | **20** (keys 20) |
| Covered query | PROJECTION_SIMPLE → SORT → COLLSCAN | **2000** | LIMIT → PROJECTION_DEFAULT → SORT_MERGE | **0** (keys 21) |

Timings (3 runs, app-server se database-server):

```
followed: 2.61/2.47/2.35 ms -> 1.13/0.86/0.93 ms
global:   3.30/2.39/2.11 ms -> 0.79/0.78/0.82 ms
```

Teen cheezein parho:

1. **SORT gayab, SORT_MERGE aaya followed mein.** `$in` ke har
   username ki apni index stream hai, dono pehle se sorted
   hain, planner unhein merge karta hai — memory sort nahi.
   Global mein seedha IXSCAN hai.
2. **LIMIT upar aa gaya.** Pehle sort ke liye saare 2,000 docs
   chahiye thay, tab 20 kat-te thay. Ab index order mein chalte
   hue 20 milte hi ruk jata hai. Isi liye examined 100x kam.
3. **FETCH vs covered.** Feed ko poora document chahiye
   (content, likes), index sirf location deta hai, phir doc
   parhna parta hai — ye normal hai. Covered query mein
   projection ke fields (`username`, `created_at`, `_id`) sab
   index mein hain, document khole baghair jawab mil gaya,
   is liye docs examined **0**. Aik field bhi index se bahar
   hua to FETCH wapas aa jaye ga.

Index sizes fleet par: dono compound indexes 69,632 bytes
each (2,000 docs par), `_id_` 12,288 bytes. Ye index ki
qeemat ka aik hisa hai: storage + har write par maintenance.

Functional sanity compound indexes ke saath: global feed 20
posts MISS, followed feed 20 posts sirf bob/carol MISS, cursor
page 2 `seed post 20` se shuru — kuch tootta nahi.

Timings app-server par naape gaye, k6 nahi (stress/monitoring
band; `load-testing/db-indexing.js` tayyar hai, cache band kar
ke chalana hai warna HIT index ka farq chhupa de ga). Cleanup:
seed 2000 delete, test users delete, users 10,002, posts 0,
follows 0, sessions 0, Redis khaali, app band. **Compound
indexes rehte hain — wo code ka hissa hain, test data nahi.**

## Chalana

```bash
cd chapters/20-db-indexing
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
docker compose up -d redis
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  REDIS_URL=redis://127.0.0.1:6379/0 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

Purani database ho to aik dafa migration:
`db.posts.drop_index("created_at_-1")` — naya index us ka
prefix cover karta hai.

## Architect ka faisla

- **Explain pehle, index baad mein.** Query ka plan naapo,
  phir index banao. Andazay se index lagana storage aur write
  cost ka zaya hai.
- **ESR order rakho:** Equality, Sort, Range. Order ghalat ho
  to index maujood hote hue bhi scan hota hai.
- **Har field par index nahi.** Har index har write ko mehnga
  karta hai. Sirf un queries par jo asal mein chalti hain.
- **Purana index drop karna migration hai.** Code mein line
  hatana kaafi nahi, maujooda database se bhi hatana parta hai.
- **Cache masla chhupata hai, index khatam karta hai.** Dono
  chahiye, lekin pehle query durust karo.

## Kamzoriyan baaki

- Naap 2,000 documents par hai. Production scale par farq aur
  bara ho ga, pattern wahi hai.
- Chhoti collection par planner COLLSCAN bhi chun sakta hai —
  index hona har dafa index use hone ki guarantee nahi, planner
  cost dekh kar faisla karta hai.
- `create_index` default build bari collection par writes rok
  sakta hai; wahan rolling/background build ka tareeqa hota
  hai, is chapter ka hissa nahi.
- Aik hi database server hai ab bhi. Agla qadam replication
  hai: database gir jaye to app bhi girti hai, aur reads aik hi
  machine par hain.


## Scale measurement — asal headline (fresh fleet, 2026-12-18)

Har VM **2 core / 913MB RAM**: app 172.31.24.99 (`--workers 2`),
database 172.31.18.35, cache 172.31.27.91, monitoring
172.31.25.94, stress 172.31.24.157. **200,000 posts**, feed cache
**band** dono taraf (warna HIT index ka farq chhupa deta).

### Explain: wahi query, wahi data

| Query | Pehle (sirf `created_at_-1`) | Baad (compound) |
|---|---|---|
| Global feed limit 20 | examined **200,000**, 182ms | examined **20**, 0ms |
| Username feed limit 20 | examined **200,000**, 201ms | examined **20**, 0ms |

Indexes baad mein: `created_at_-1__id_-1` aur
`username_1_created_at_-1__id_-1`; purana `created_at_-1` drop
kiya gaya (migration note code mein hai).

### Load: 50 users, 30s, cache band

| Index | Req/s | Avg | p90 | p95 | k6 data received |
|---|---|---|---|---|---|
| Pehle | 5.10 | 9.71s | 10.71s | 10.75s | 940 kB |
| **Compound** | **235.1** | 211.9ms | 259.9ms | **277.5ms** | 33 MB |

**46 guna capacity, wahi machine**, sirf index ka order theek kiya.
Data received zyada hai kyunke jawab 35 guna zyada mile; database
data per request baad mein 4.43 KB hai (cache band hai, har jawab
database se ban raha hai — cache Chapter 18 mein tha, index us ke
neeche wala asal ilaaj hai).

![App feed](images/app-feed.png)

### Commands, tartib se, har VM labelled

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99):

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true MONGO_URI=mongodb://172.31.18.35:27017 REDIS_URL=redis://172.31.27.91:6379/0 FEED_CACHE_ENABLED=false .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=50 DURATION=30s k6 run --quiet load-testing/feed-cache.js
```

**Database wali VM ka terminal** (172.31.18.35):

```bash
docker compose -f docker-compose.database-server.yml up -d
```

Cleanup: 200,000 posts delete, users 110,002, compound indexes
rehte hain. Raw: [`results/`](results/).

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
