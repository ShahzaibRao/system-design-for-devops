# Chapter 21 — Replication

Chapter 20 tak database aik hi machine thi. Wo gir jaye to app
bhi gir jati hai. Is chapter mein MongoDB replica set hai:
primary database wali VM par, secondary + arbiter replica
wali VM par. Sab se bara sabak: **replication akeli app ko
nahi bachati — driver ko URI mein replica set ka pata dena
parta hai.** Dono URI ka farq fresh fleet par naapa gaya hai.

## Headline — machine configuration aur pehle/baad

Har VM **2 core / 913MB RAM** hai (fresh 7-VM fleet,
2026-12-18). Users shuru mein **110,002**, feed cache OFF.

| Naap | Nateeja |
|---|---|
| Baseline feed | 200, 4.4 / 6.7 / 4.2 ms |
| 1,000 docs insert primary | 27 ms (doosray 1,000: 48 ms) |
| Secondary catchup | 7 ms, count 2,001 dono taraf |
| Secondary down, `w:1` write | ack 4 ms |
| Secondary down, `w:"majority"` (wtimeout 5000) | **WriteConcernFailed, 5,021 ms** — doc phir bhi primary par likha tha |
| Primary band, election | docker stop ~12.6s, secondary PRIMARY stop-start se ~12s mein |
| Purani URI query, primary down | **ServerSelectionTimeoutError, 30.08s** |
| replicaSet URI query, primary down | **74 ms**, naya primary replica wali VM |
| App feed, primary down | **200, 5.5 ms** (app restart nahi hui) |
| Test collection drop 2,003 docs | 3s baad secondary par bhi 0 |

Matlab: **election ~12 second mein ho gaya, purani URI
30 second mein giri, replicaSet URI 74 millisecond mein
jawab de gayi.** Farq sirf URI ka hai.

Data/bandwidth ki qeemat: har write network par replica
wali VM tak dobara jata hai — copy muft nahi hai.
Majority write ka matlab hai data do machines par pohanch
kar ack mile, is liye mehfooz lekin sust; sirf ahem writes
par lagao. Client meeting mein: aik extra VM ka kharcha
downtime se sasta hai, lekin har write par majority lagana
latency ka bill hai.

## Topology — konsi machine par kya

```text
app wali VM (172.31.24.99)        sirf app, uvicorn --workers 2
database wali VM (172.31.18.35)   MongoDB PRIMARY (priority 2)
replica wali VM (172.31.28.7)     MongoDB SECONDARY + ARBITER
cache wali VM (172.31.27.91)      sirf Redis
Grafana wali VM (172.31.25.94)    Grafana + Prometheus
stress server (172.31.24.157)     k6
kafka wali VM (172.31.20.52)      Kafka
```

Hadd imaandari se: secondary aur arbiter aik hi replica
wali VM par hain — wo giri to primary majority kho de ga
aur writes ruk jayen gi. Production mein teenon members
alag machines/AZ mein hote hain. WiredTiger cache 0.25GB
per member (chhoti machines). Primary ki priority 2 hai,
is liye wapas aane par wo khud dobara PRIMARY ban gaya
(naapa gaya), secondary apni jagah par chala gaya.

- **Primary** writes leta hai, **secondary** oplog se copy
  rakhta hai (async), **arbiter** data nahi rakhta sirf
  vote deta hai. Teen votes: majority (2) hamesha saaf.
- **Replication backup nahi hai.** Drop bhi replicate hota
  hai (2,003 -> 0 dono taraf, upar table mein hai).
- Error ka matlab hamesha "kaam nahi hua" nahi: majority
  timeout ke bawajood document primary par tha, secondary
  wapas aane par count 2,003 barabar. Uncertain outcome par
  dobara parh kar hi pata chalta hai.

## Khud chalana hai to — exact commands, order mein

1. **Database wali VM ka terminal** (172.31.18.35), primary
   start kar raha hun:

```bash
docker compose -f docker-compose.database-server.yml up -d
docker exec social-lab-mongo mongosh --quiet --eval 'rs.status().members.forEach(m=>print(m.name,m.stateStr,m.health))'
```

2. **Ye replica wali VM ka terminal hai** (172.31.28.7),
   secondary + arbiter start kar raha hun:

```bash
docker compose -f docker-compose.replica-server.yml up -d
```

3. **Ye main app wali VM ke terminal par run kar raha hun**
   (172.31.24.99, sirf app, dono cores):

```bash
FILTER_ENABLED=true FILTER_CAPACITY=120000 BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true FEED_CACHE_ENABLED=false MONGO_URI='mongodb://172.31.18.35:27017,172.31.28.7:27017/?replicaSet=rs0' REDIS_URL=redis://172.31.27.91:6379/0 KAFKA_BOOTSTRAP_SERVERS=172.31.20.52:9092 .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
curl -s -o /dev/null -w "feed %{http_code} %{time_total}s\n" "http://127.0.0.1:8000/api/v1/feed?limit=20"
```

4. Failover test: **database wali VM ka terminal** par
   `docker stop social-lab-mongo`, phir app wali VM par
   feed dobara maango (200 aana chahiye), phir
   `docker start social-lab-mongo` aur rs.status verify.
   Purani URI (`mongodb://172.31.18.35:27017`) se wahi
   query 30s timeout de gi — yehi is chapter ka sabak hai.

5. **Ye mera stress server hai, yahan main k6 ki command
   run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 k6 run load-testing/replication.js
```

Raw outputs sirf supporting evidence hain, asal numbers
upar wali table mein hain: [`results/`](results/)

## Architect ka faisla

- **Teen votes, majority saaf.** Arbiter sasta vote hai,
  lekin data ki durability mein hissa nahi leta.
- **Write concern soch kar:** `w:1` tez (4 ms), majority
  mehfooz lekin secondary down ho to 5s timeout.
- **URI hi failover hai.** Replica set banana kaafi nahi,
  driver ko set ka pata do.
- **Failover test mein cache band rakho**, warna HIT
  database ki maut chhupa de ga.
- **Backup alag rakho** — replication ghalti se nahi
  bachata.

## Kamzoriyan baaki

- Secondary+arbiter aik VM par hain (hadd upar hai).
- Lag is scale par milliseconds ka hai; production mein
  network distance par stale read asal masla banta hai —
  Chapter 22 mein reads secondary par bhejte hain aur
  read-after-write ka bug bhi wahi pakra gaya tha.
- Writes ab bhi aik primary par hain; writes scale karne
  ke liye sharding hai (Chapter 23).
- MongoDB par auth nahi, private IP bind hai; production
  mein auth + TLS lazmi hai.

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
