# Chapter 23 — Sharding

Chapter 22 mein reads bant gayin, lekin writes ab bhi aik
hi primary par hain. Aik machine ki hadd aa jaye to
sharding: data ko chunks mein baant kar alag machines
(shards) par rakho, mongos router har query ko sahi shard
par bhejta hai. **Shard key hi faisla hai** — ghalat key
par sharding ho kar bhi saara bojh aik machine par rehta
hai. Dono fresh fleet par naape gaye hain.

## Headline — machine configuration aur pehle/baad

Har VM **2 core / 913MB RAM** hai (fresh 7-VM fleet,
2026-12-18). Har document ~776 byte, 100,000 docs = 74.1MB.

| | Sharding se pehle (1 shard) | Ghalat key (range `created_at`) | Sahi key (hashed `username`) |
|---|---|---|---|
| Docs kahan | **100,000 / 0** (100% aik machine) | 30,000 / 0 (100% aik machine, hot shard) | **49,915 / 50,085 (49.9% / 50.1%)** |
| `username` query docs examined | — | **30,000** (poora scan, ~23MB parha) | **1** (targeted, aik shard) |
| Insert 30,000 docs, 8 threads | 53,253 docs/s | 67,825 docs/s | 69,936 docs/s |
| Poora agg scan 100,000 docs | 0.181s | — | 0.128s |

Matlab saaf hai: **pehle aik machine saara bojh utha rahi
thi, sahi key ke baad usi size ki do machines bojh aadha
aadha utha rahi hain** — 74.1MB mein se ~37MB doosri
machine par chala gaya. Storage aur CPU ki ceiling shards
ke saath barhti hai, yehi sharding khareedta hai.

Imaandari: insert speed mein farq chhota hai kyunke sab
in-memory tha aur data cache mein sama raha tha. Sharding
speed ka jadoo nahi hai; ye **ceiling** uthata hai jab
data/cache aik machine se bara ho jaye. Jo query shard key
se nahi milti wo dono shards ko jagati hai (scatter-gather,
`SHARD_MERGE` explain mein naapa gaya).

Qeemat: doosri machine har waqt chalti hai, balancer data
hilaaye to network par MBs chalte hain. Client meeting
mein: sharding tab khareedo jab aik machine ki ceiling
asal mein aa jaye — ghalat key par bill do machines ka
aaye ga, bojh phir bhi aik par rahe ga.

## Topology — konsi file konsi VM par

App, database aur replica wali VM ko haath nahi lagaya —
app chalti rahi, feed 200. Playground alag `shardlab`
database mein tha:

```text
cache wali VM (172.31.27.91)    shard1 :27021  (Redis ke saath)
Grafana wali VM (172.31.25.94)  shard2 :27022  (Grafana+Prometheus ke saath)
stress server (172.31.24.157)   config :27020 + mongos :27024
app wali VM (172.31.24.99)      sirf app, --workers 2 (chhua nahi)
database wali VM (172.31.18.35) rs0 PRIMARY (chhua nahi)
replica wali VM (172.31.28.7)   rs0 SECONDARY+ARBITER (chhua nahi)
```

Hadd: config single-member (production 3), har shard
single mongod (production mein har shard khud replica
set). WiredTiger cache 0.25GB hai kyunke Mongo is se kam
qabool nahi karta. Mem limit: shard 384m, config 320m,
mongos 256m. 100,000 docs par shard1 356.7/384MiB par tha
aur cache wali VM par sirf 163MB available bacha tha —
chhoti machine par margin patla hai, har qadam se pehle
`free -m` dekho.

## Khud chalana hai to — exact commands, order mein

1. **Ye cache wali VM ka terminal hai, yahan shard1 chala
   raha hun** (172.31.27.91):

```bash
MONGO_BIND=172.31.27.91 docker compose -f sharding/docker-compose.cache-server.yml up -d
docker exec social-lab-shard1 mongosh --quiet "mongodb://127.0.0.1:27017/?directConnection=true" --eval 'printjson(rs.initiate({_id:"shard1rs",members:[{_id:0,host:"172.31.27.91:27021"}]}))'
free -m
```

2. **Ye Grafana wali VM ka terminal hai, yahan shard2 chala
   raha hun** (172.31.25.94):

```bash
MONGO_BIND=172.31.25.94 docker compose -f sharding/docker-compose.monitoring-server.yml up -d
docker exec social-lab-shard2 mongosh --quiet "mongodb://127.0.0.1:27017/?directConnection=true" --eval 'printjson(rs.initiate({_id:"shard2rs",members:[{_id:0,host:"172.31.25.94:27022"}]}))'
free -m
```

3. **Ye mera stress server hai, yahan config aur mongos
   chala raha hun** (172.31.24.157):

```bash
MONGO_BIND=172.31.24.157 CONFIG_HOST=172.31.24.157:27020 docker compose -f sharding/docker-compose.stress-server.yml up -d config
docker exec social-lab-config mongosh --quiet "mongodb://127.0.0.1:27017/?directConnection=true" --eval 'printjson(rs.initiate({_id:"configrs",configsvr:true,members:[{_id:0,host:"172.31.24.157:27020"}]}))'
MONGO_BIND=172.31.24.157 CONFIG_HOST=172.31.24.157:27020 docker compose -f sharding/docker-compose.stress-server.yml up -d mongos
docker exec social-lab-mongos mongosh --quiet --eval 'printjson(sh.addShard("shard1rs/172.31.27.91:27021")); printjson(sh.addShard("shard2rs/172.31.25.94:27022"))'
```

4. **Ye mera stress server hai**, yahan shardlab setup
   (chunk size 1MB, balancer band, hashed + range
   collections) aur insert bench chala raha hun:

```bash
docker cp sharding/setup-shardlab.js social-lab-mongos:/tmp/setup-shardlab.js
docker exec social-lab-mongos mongosh --quiet /tmp/setup-shardlab.js
MONGOS_URI=mongodb://172.31.24.157:27024 TOTAL=30000 THREADS=8 python3 sharding/insert-bench.py
```

Har qadam se pehle `free -m` dekho. Available 150MB se
neeche jaye to ruk jao.

## Naapa hua nateeja (fresh fleet, 2026-12-18)

Distribution 30,000 par hashed 14,999/15,001 thi, 100,000
par upar wali table (49,915/50,085). Range key par 30,000
ke 30,000 shard1 par rahe — hot shard.

Balancer on kiya to 15 second ke andar range collection
ki 13,655 copies shard2 par aa gayin, lekin purani copies
abhi saaf nahi hui theen (kul 43,655). Sabak: **balancer
chunks hilaata hai, waqt lagta hai; ghalat key ki nayi
likhai phir bhi hot shard par hi jati hai.** Balancer band
kar diya gaya.

Raw outputs sirf supporting evidence hain, asal numbers
upar wali table mein hain: [`results/`](results/)

## Cleanup aur data ki hifazat

Playground alag database (`shardlab`) tha, app ka
`social_lab` chhua hi nahi. Aakhir mein teeno compose
`down -v`, phir verify: Redis up, Grafana+Prometheus up,
rs0 PRIMARY/SECONDARY/ARBITER healthy, app feed 200,
users mehfooz (~110k). Cache wali VM available wapas
520MB, Grafana wali 469MB.

## Architect ka faisla

- **Shard key hi faisla hai.** Hashed username bojh
  baant-ta hai; range created_at har nayi post ko aik hi
  shard par bhejta hai — sharding ho kar bhi hot shard.
- **Query key se milti ho to targeted** (1 doc), warna
  scatter-gather har shard ko jagata hai.
- **Chhoti machines par pehle memory ka hisaab.** Cache
  minimum 0.25GB, mem limit us se bara, aik aik
  container, `free -m` har qadam par.
- Sharding tab lao jab aik machine ki ceiling asal mein
  aa jaye — pehle din se nahi, is ki qeemat complexity
  aur doosri machine ka bill hai.

## Kamzoriyan baaki

- Single-member config aur single-mongod shards sirf
  seekhne ke liye hain; production mein config 3, har
  shard replica set, auth lazmi.
- App abhi mongos se nahi jurti — migration agla qadam
  hai, `load-testing/sharding.js` usi ke liye tayyar hai.
- Grafana screenshot nahi ban saka: image renderer plugin
  installed nahi; dashboard ke metrics Prometheus se
  verify kiye, nakli screenshot nahi banaya.
