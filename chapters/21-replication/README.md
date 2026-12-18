# Chapter 21 — Replication + Read/Write Split (mongosh level)

Chapter 20 tak database aik hi machine thi. Wo gir jaye to app
bhi gir jati hai, aur saari reads bhi usi par hain. Is chapter
mein MongoDB replica set bana: primary database-server par,
secondary + arbiter app-server par. App ka code nahi badla —
ye chapter mongosh level par hai, app ko replicaSet URI dena
Chapter 22 hai. Aur wahi is chapter ka sab se bara sabak hai:
**replication akeli app ko nahi bachati.**

## Concept

- **Primary** writes leta hai, **secondary** us ki copy rakhta
  hai (oplog se, async), **arbiter** data nahi rakhta sirf
  election mein vote deta hai.
- Teen votes is liye: majority (2) hamesha saaf bane. Do
  members mein aik gir jaye to baaki akela primary nahi ban
  sakta — split-brain se bachne ki qeemat yehi hai.
- Writes hamesha primary par. Reads secondary se ho sakti
  hain, lekin secondary peeche ho sakta hai (lag) — stale
  read ki qeemat yahin se aati hai.
- **Replication backup nahi hai.** Ghalti se delete karo to
  delete bhi copy ho jata hai. Backup alag cheez hai.

## Topology (fleet, imaandari wali hadd ke saath)

| Member | Machine | Port (private IP par) |
|---|---|---|
| PRIMARY | database-server 172.31.18.35 | 27017 |
| SECONDARY | app-server 172.31.24.99 | 27017 |
| ARBITER | app-server 172.31.24.99 | 27018 |

Hamaray paas 2 machines hain, is liye secondary aur arbiter
aik hi machine par hain. Database machine gir jaye to
election ho jaye gi (secondary+arbiter majority), lekin app
machine gir jaye to primary majority kho de ga aur writes
ruk jayen gi. Production mein teeno members alag
machines/AZ mein hote hain. WiredTiger cache 0.25GB per
member, chhoti machines ke liye.

Purani lab mein teenon members aik hi laptop par thay
(27017/27018/27019). Yahan do asal machines hain, is liye lag
aur election asal network par naape gaye.

## Migration — data mehfooz rakh kar

1. **Backup pehle:** `mongodump --archive --gzip` (76K,
   `mongorestore --dryRun` se verify). Replication backup
   nahi, is liye conversion se pehle backup lazmi hai.
2. Primary container band karke wahi volume
   (`social-lab-mongo-data`) ke saath `--replSet rs0` flag
   laga kar dobara start. Data copy nahi hua, volume wahi hai.
3. Secondary + arbiter start, phir `rs.initiate(...)` teeno
   members ke private IP ke saath.
4. Verify: users primary par 10,002, secondary par bhi
   10,002 (initial sync), posts 0. Kuch gum nahi hua.

Compose files: `replication/docker-compose.primary.yml`
(database-server) aur `replication/docker-compose.secondary.yml`
(app-server). `MONGO_BIND` private IP do, warna default
127.0.0.1 hai — MongoDB internet par khula kabhi mat chhoro
(pehle wo 0.0.0.0 par tha, is chapter mein private IP par
band kiya).

## Naapa hua nateeja (fleet, 2026-12-17)

App-server timings, k6 nahi (stress/monitoring band;
`load-testing/replication.js` tayyar hai).

**Baseline (standalone):** feed 200 (7.7ms). Mongo band kiya
to feed **500, 30.43 second** ke baad — driver ka server
selection timeout. Koi copy nahi, koi failover nahi.

**Demo A — write primary, read secondary:** `repltest-1`
primary par likha, secondary se `setReadPref("secondary")`
ke saath parha, mil gaya. 1,000 documents primary par 0.037s
mein likhe, secondary catchup 0.059s. Optime dono ka barabar.
Lag asal hai lekin is scale par milliseconds ka hai.

**Demo B — sync vs async:** secondary band karke `w:1` write
25ms mein acknowledged. `w:"majority", wtimeout:5000` write
**WriteConcernFailed, 5,020ms** — majority ke liye 2 acks
chahiye, arbiter vote deta hai lekin data ka ack nahi de
sakta. Bareek nuqta: error ka matlab ye nahi ke document
likha nahi gaya — primary ne likh liya tha, secondary wapas
aane par count 1,003 dono taraf barabar, "failed" document
bhi maujood tha. Uncertain outcome: error par dobara parh
kar hi pata chalta hai.

**Demo C — failover:** primary band kiya. Docker stop ko
11s lage (graceful shutdown), phir election: naya primary
polling ke 22.63s par, yani primary ke unreachable hone ke
~11s baad (electionTimeoutMillis default 10s).
**Lekin app ka feed phir bhi 500, 30.24s** — kyunke app abhi
bhi purani standalone URI (`mongodb://172.31.18.35:27017`)
par hai, usay naye primary ka pata hi nahi. Replica set ne
apna kaam kiya, app ne nahi. Yehi Chapter 22 ka kaam hai.

Aik imaandari wali ghalti bhi hui: pehli feed-down check
**200** aayi — feed cache HIT tha (TTL 60s), database tak
request gayi hi nahi. Cache saaf karke dobara naapa to 500
aaya. Cache database ki maut bhi chhupa sakta hai; failover
test mein cache band ya saaf rakho.

Primary wapas aaya to SECONDARY ban kar aaya, khud primary
nahi bana. `rs.stepDown()` se primary database-server par
wapas laya, feed 200.

**Replication backup nahi, saboot:** `repltest` collection
(1,003 docs) primary par drop ki, 3s baad secondary par bhi
0. Delete bhi replicate hota hai.

## Chalana

```bash
# database-server par
MONGO_BIND=<db-private-ip> docker compose -f replication/docker-compose.primary.yml up -d
# app-server par
MONGO_BIND=<app-private-ip> docker compose -f replication/docker-compose.secondary.yml up -d
# aik dafa initiate (primary par mongosh se)
rs.initiate({_id:"rs0",members:[{_id:0,host:"<db-ip>:27017"},{_id:1,host:"<app-ip>:27017"},{_id:2,host:"<app-ip>:27018",arbiterOnly:true}]})
# app (Chapter 21 mein abhi purani URI — jaan boojh kar)
MONGO_URI=mongodb://<db-ip>:27017 REDIS_URL=redis://<db-ip>:6379/0 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

Local aik machine par chalao to `MONGO_BIND` default
127.0.0.1 rehne do aur initiate hosts bhi 127.0.0.1 ke ports
rakho.

## Architect ka faisla

- **Backup pehle, conversion baad mein.** Replication machine
  ki maut se bachata hai, ghalti se nahi.
- **Teen votes, majority saaf.** Arbiter sasta vote hai,
  lekin data ki durability mein hissa nahi leta —
  `w:majority` us se ack nahi le sakta.
- **Write concern soch kar:** `w:1` tez lekin crash par
  taaza write gum sakta hai; `w:majority` mehfooz lekin
  secondary down ho to write timeout. Har write par nahi,
  ahem writes par.
- **Replication app ko nahi bachati** jab tak driver ko
  replica set ka pata na ho. URI Chapter 22 mein badle gi.
- **Failover test mein cache saaf rakho**, warna HIT maut
  chhupa de ga.

## Kamzoriyan baaki

- Secondary+arbiter aik machine par hain (2-machine hadd).
  App machine gir jaye to primary majority kho de ga.
- Lag milliseconds ka hai is scale par; production mein
  network distance par lag seconds/minutes ho sakta hai,
  stale read wahan asal masla banta hai.
- App abhi bhi standalone URI par hai — failover ka faida
  app ko nahi mil raha. Agla chapter yehi theek kare ga.
- Writes ab bhi aik primary par hain; replication reads
  baant-ta hai, writes scale nahi karta. Us ke liye
  sharding hai (Chapter 23).
- MongoDB par auth nahi hai; private IP bind se internet se
  band hai, lekin production mein auth + TLS lazmi hai.


## Fresh fleet topology (2026-12-18)

Har VM 2 core / 913MB RAM: app 172.31.24.99 (`--workers 2`), **database 172.31.18.35 (PRIMARY)**, **replica 172.31.28.7 (SECONDARY + ARBITER — secondary ab app wali VM par nahi, apni machine par hai)**, cache 172.31.27.91, monitoring 172.31.25.94, stress 172.31.24.157. Replica set `rs0` fresh fleet par Chapter 22 mein dobara banaya aur failover test kiya gaya.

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
