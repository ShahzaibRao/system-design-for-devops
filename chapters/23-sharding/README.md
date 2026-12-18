# Chapter 23 — Sharding

Chapter 22 mein reads bant gayin, lekin writes ab bhi aik
hi primary par hain. Aik machine ki hadd aa jaye to
sharding: data ko tukron (chunks) mein baant kar alag
machines (shards) par rakho, mongos router har query ko
sahi shard par bhejta hai.

## Headline — machine configuration aur pehle/baad

Har VM **2 CPU / 913MiB RAM** hai. Isi configuration par:

| | Sharding se pehle (1 shard) | Ghalat key (range `created_at`) | Sahi key (hashed `username`) |
|---|---|---|---|
| 100,000 docs kahan | **100,000 / 0** (100% aik machine) | 30,000 / 0 (100% aik machine, hot shard) | **49,915 / 50,085 (49.9% / 50.1%)** |
| Poora scan (single thread) | 0.18s | — | 0.13s |
| `username` query docs examined | — | **30,000** (poora scan) | **1** (targeted, aik shard) |
| Parallel scan 8 threads | shard mem-limit par thrash, primary step-down | wahi shard | dono shards kaam baant-te hain |

Matlab saaf hai: **pehle aik machine saara bojh utha rahi
thi, concept lagane ke baad usi size ki do machines bojh
aadha aadha utha rahi hain.** Storage aur CPU ki ceiling
shards ke saath barhti hai — yehi sharding khareedta hai.

Imaandari: 30,000 docs ke insert bench mein farq nahi
aaya (unsharded 48,032 docs/s, range 61,617, hashed
44,847 — sab in-memory, network hashed ko sust karta
hai). Sharding insert speed ka jadoo nahi hai; ye
**ceiling** uthata hai jab data/cache aik machine se
bara ho jaye. Raw output: `results/` (supporting raw evidence)

## Topology — konsi file konsi VM par

App aur database wali VM ko haath nahi lagaya (kal
2026-12-17 sharding wahan rakha tha aur dono ~1GB
machines wedge ho gayi theen — replica set ne data
bachaya). Playground khaali machines par hai:

| VM | Private IP | File | Kya chalta hai |
|---|---|---|---|
| Grafana wali VM (monitoring-server) | 172.31.25.94 | `sharding/docker-compose.monitoring-server.yml` | shard1 (port 27021) |
| Stress server (stress-testing) | 172.31.24.157 | `sharding/docker-compose.stress-server.yml` | config (27020) + shard2 (27022) + mongos (27024) |
| App wali VM (app-server) | 172.31.24.99 | kuch nahi | rs0 secondary+arbiter, app band |
| Database wali VM (database-server) | 172.31.18.35 | kuch nahi | rs0 secondary |

Hadd: config single-member (production 3), har shard
single mongod (production mein har shard khud replica
set). WiredTiger cache 0.25GB hai kyunke Mongo is se
kam qabool nahi karta (`cacheSizeGB must be greater
than or equal to 0.25` — 0.1 try kiya tha, error
`results/` (supporting raw evidence) mein hai).
Mem limit cache se bara rakho: 192m/256m par config
OOM-kill hua aur shard1 thrash hua, is liye shard
384–512m, config/mongos 320m.

## Khud chalana hai to — exact commands, order mein

1. **Ye Grafana wali VM ka terminal hai**, yahan shard1
   start kar raha hun:
   

```bash
MONGO_BIND=172.31.25.94 docker compose -f sharding/docker-compose.monitoring-server.yml up -d
```

   phir container ke andar initiate:
   

```bash
docker exec social-lab-shard1 mongosh --quiet "mongodb://127.0.0.1:27017/?directConnection=true" --eval 'printjson(rs.initiate({_id:"shard1rs",members:[{_id:0,host:"172.31.25.94:27021"}]}))'
```

2. **Ye mera stress server hai**, yahan config+shard2
   start kar raha hun:
   

```bash
MONGO_BIND=172.31.24.157 CONFIG_HOST=172.31.24.157:27020 docker compose -f sharding/docker-compose.stress-server.yml up -d config shard2
```

   phir dono initiate (config `configsvr:true` ke saath,
   host `172.31.24.157:27020`; shard2 host
   `172.31.24.157:27022`), phir mongos:
   

```bash
MONGO_BIND=172.31.24.157 CONFIG_HOST=172.31.24.157:27020 docker compose -f sharding/docker-compose.stress-server.yml up -d mongos
```

3. **Ye mera stress server hai**, yahan mongos se shards
   jor raha hun: `sh.addShard("shard1rs/172.31.25.94:27021")`
   aur `sh.addShard("shard2rs/172.31.24.157:27022")`
   (raw: `results/` (supporting raw evidence))
4. **Ye mera stress server hai**, yahan shardlab setup
   chala raha hun (chunk size 1MB taake chhote dataset
   par chunks banein, balancer band, hashed + range
   collections):

```bash
mongosh "mongodb://172.31.24.157:27024" sharding/setup-shardlab.js
```
   (raw: `results/` (supporting raw evidence))
5. **Ye mera stress server hai**, yahan insert bench
   chala raha hun: `MONGOS_URI=mongodb://172.31.24.157:27024 python3 sharding/insert-bench.py`

Har qadam se pehle `free -m` dekho. Available 150Mi se
neeche jaye to ruk jao — yehi kal ki wedge ki wajah thi.

## Naapa hua nateeja (fleet, 2026-12-18)

Distribution 30k par bhi wahi thi (hashed 14,999/15,001),
100k par upar wali table. Raw:
`results/` (supporting raw evidence),
`results/` (supporting raw evidence) (targeted 1 doc
examined vs range-key par 30,000).

Balancer on kiya to 90 second mein range collection ke
chunks migrate hona shuru ho gaye (shard2 par 13,000
copies aa gayin, purani copies abhi saaf nahi hui
theen). Sabak: **balancer chunks hilaata hai, waqt
lagta hai; ghalat key ki likhai phir bhi hot shard par
hi jati hai.** Raw: `results/` (supporting raw evidence)

Parallel scan wala choke bhi naapa gaya: 8 threads ka
aggregation scan unsharded collection par shard1 ko
mem-limit (384MiB) par thrash kar gaya, primary
step-down ho gaya, `FailedToSatisfyReadPreference`
aaya. Container restart (limit 512m) se wapas aaya,
data volume mehfooz tha. Raw:
`results/` (supporting raw evidence)

## Cleanup aur data ki hifazat

Playground alag database (`shardlab`) tha, app ka
`social_lab` chhua hi nahi. Aakhir mein dono compose
`down -v`, phir counts verify: **users 10,002, posts 0**,
rs0 healthy. Raw: `results/` (supporting raw evidence)

## Architect ka faisla

- **Shard key hi faisla hai.** Hashed username bojh
  baant-ta hai; range created_at har nayi post ko aik
  hi shard par bhejta hai — sharding ho kar bhi hot shard.
- **Query key se milti ho to targeted** (1 doc), warna
  scatter-gather har shard ko jagata hai.
- **Chhoti machines par pehle memory ka hisaab.** Cache
  minimum 0.25GB, mem limit us se bara, aik aik
  container, `free -m` har qadam par.
- Sharding tab lao jab aik machine ki ceiling asal mein
  aa jaye — pehle din se nahi, is ki qeemat complexity hai.

## Kamzoriyan baaki

- Single-member config aur single-mongod shards sirf
  seekhne ke liye hain; production mein config 3, har
  shard replica set, auth lazmi.
- App abhi mongos se nahi jurti — migration agla qadam
  hai, `load-testing/sharding.js` usi ke liye tayyar hai.
- Grafana screenshot nahi ban saka: image renderer
  plugin installed nahi aur headless browser maujood
  nahi tha; dashboard ke metrics Prometheus query se
  verify kiye, nakli screenshot nahi banaya.


## Fresh fleet topology note (2026-12-18) — imaandari

Fresh fleet: app 172.31.24.99 (`--workers 2`), database 172.31.18.35, replica 172.31.28.7, cache 172.31.27.91, monitoring 172.31.25.94 (sirf Grafana+Prometheus), stress 172.31.24.157, kafka 172.31.20.52. **Sharding wala purana setup shard ko monitoring VM par rakhta tha — ye nayi topology ke khilaf hai. Fresh fleet par sharding re-run pending hai** (shard apni machine par hona chahiye); is chapter ke numbers purani fleet ke hain, labelled. Per-server compose files chapter root mein hain.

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
