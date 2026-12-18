# Chapter 05 — Observability + Load Testing (Prometheus/Grafana/k6)

Episode 4 mein Bloom filter lag gaya, aur `filter-stats` se hum ne
naap bhi liya ke kitni queries bachin. Lekin wo numbers sirf usi
lamhay ke thay — server restart, numbers gayab. Aur asal load mein
system kaisa bartao kare ga, ye abhi tak andaza tha.

Is chapter mein do kaam hain:

1. **Observability** — app apnay numbers khud bataye (`/metrics`),
   Prometheus unhein jama kare, Grafana mein graph banay.
2. **Load testing** — k6 se asal load bhejo, filter ON aur OFF,
   wahi test, aur farq numbers mein dekho.

## Metrics (main.py)

`prometheus-client` se do metrics:

- Counter `sociallab_username_check_total`, label `result`:
  - `filter_no_db` — filter ne pakka nahi kaha, database tak gaye hi nahi.
  - `db_taken` — filter ne shayad kaha, database ne liya hua confirm kiya.
  - `db_available` — filter ne shayad kaha, database ne khaali kaha.
    Ye false positive hai jo database ne durust kar diya. Filter band
    ho to har khaali naam yahin aata hai.
- Histogram `sociallab_username_check_duration_seconds` — har check
  ka waqt, taake p95 nikaal saken. Sirf average mat dekho, average
  sust users ko chhupa deta hai.

`GET /metrics` par ye numbers milte hain. Prometheus har 5 second
baad aa kar utha le jata hai — isay scrape kehte hain, aur ye pull
model hai: app kuch bhejti nahi, Prometheus khud leta hai.

Counters RAM mein hain, restart par zero se shuru hote hain. Ye
normal hai — history Prometheus ke paas rehti hai. Aur labeled
counter ki series tab tak exist hi nahi karti jab tak pehli dafa
wo wala check na ho jaye. Target UP ka matlab hai scrape chal raha
hai, data generate karna tumhara kaam hai.

## Prometheus + Grafana (docker-compose.monitoring-server.yml)

Sirf Prometheus aur Grafana compose mein hain. App uvicorn se host
par, MongoDB alag database-server par.

- Prometheus `127.0.0.1:9090`, Grafana `127.0.0.1:3000` — sirf
  localhost par bind. Prometheus par login nahi hota, isay internet
  par khula mat chhoro. Bahar se dekhna ho to SSH tunnel.
- Grafana admin password env se aata hai, code mein hardcode nahi:
  `GRAFANA_ADMIN_PASSWORD='<apna-password>' docker compose up -d`
  Env na do to compose error de kar ruk jata hai — ye jaan boojh kar hai.
- Chhoti machine ke liye halki settings: Prometheus retention 2 din /
  256MB, memory limits 256m (Prometheus) aur 384m (Grafana).
  Asal istemal mein dono containers mila kar ~75MiB RAM le rahe thay.
- Grafana datasource aur dashboard provisioning se aate hain
  (`observability/grafana/`), haath se click karke nahi banaye.
  Dashboard "Social Lab", 4 panels: checks per second by outcome,
  checks total by outcome, duration p95, duration count.
  Dashboard as code — git mein hai, dobara banana nahi parta.

**Topology (fresh fleet 2026-12-18):** Prometheus+Grafana monitoring-server (172.31.25.94) par hain, target app-server ka private IP `172.31.24.99:8000` hai, target UP verify kiya gaya. Monitoring app ki CPU nahi khaati, app gir jaye to bhi history doosri machine par mehfooz hai.

Aik asal ghalti jo test mein hui: config files ki permission `660`
thi, Prometheus container `nobody` user se chalta hai, file parh nahi
saka — `permission denied`, container restart loop mein chala gaya.
`chmod -R a+rX` se theek hua. Container ke andar tum nahi ho, koi
aur user hai — file permissions wahan bhi matter karti hain.

Aur uvicorn `--host 0.0.0.0` par chalana zaroori hai. Default
`127.0.0.1` par container ka scrape connection refused ho jata hai,
kyunke loopback sirf usi machine ke andar hai.

## Load test (load-testing/check-username.js)

k6 script: 10 virtual users, 30 second, har iteration ke baad 0.1s
sleep. Mix asal signup page jaisa: 80% khaali naam, 20% liye hue
seed naam (`seeduser00001`–`seeduser10000`). Har jawab check hota
hai ke `available` umeed ke mutabiq hai — sirf tez hona kaafi nahi,
sahi hona bhi zaroori hai.

```bash
docker run --rm --network host \
  -v "$PWD/load-testing:/scripts:ro" \
  -e BASE_URL=http://127.0.0.1:8000 \
  grafana/k6:latest run /scripts/check-username.js
```

**Topology:** k6 stress-testing server (172.31.24.157) par chalta hai, `BASE_URL=http://172.31.24.99:8000` app ka private IP hai. Load bhejne wala aur lene wala alag machinein hain, numbers saaf hain.

Note: 10 VU aur 0.1s sleep ka matlab hai zyada se zyada ~100 req/s.
Rate is test ki design se bandhi hui hai, is liye ON/OFF mein rate
takreeban barabar aata hai. Farq latency aur database hits mein
dikhta hai — wahi asal kahani hai.

## Chalana

```bash
cd chapters/05-observability-load-testing
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
FILTER_ENABLED=true MONGO_URI=mongodb://localhost:27017 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000

# doosri terminal mein
GRAFANA_ADMIN_PASSWORD='<apna-password>' docker compose up -d
curl "http://127.0.0.1:8000/api/v1/auth/check-username?username=ali"
curl -s http://127.0.0.1:8000/metrics | grep sociallab
curl -s "http://127.0.0.1:9090/api/v1/query?query=sociallab_username_check_total"
# Grafana: http://127.0.0.1:3000  (admin / tumhara env wala password)
```

## Purani chhoti measurement (labelled history, 2026-12-17)

App, Prometheus, Grafana aur k6 — chaaron app-server (2 CPU, 913Mi
RAM) par thay, MongoDB database-server par alag machine mein,
10,002 users loaded. Har test 10 VU, 30s, 80% khaali / 20% liye hue naam.

| Test | Filter ON | Filter ON (repeat) | Filter OFF |
|---|---|---|---|
| Iterations | 2906 | 2905 | 2845 |
| Rate | 96.57 req/s | 96.50 req/s | 94.56 req/s |
| Avg latency | 2.56ms | 2.64ms | 4.81ms |
| p95 latency | 4.52ms | 5.05ms | 8.11ms |
| Max latency | 15.06ms | 22.5ms | 35.9ms |
| Errors / failed checks | 0% | 0% | 0% |
| DB hits | 596 (20.5%) | 668 (23.0%) | 2845 (100%) |
| Filter ne bachaye | 2310 (79.5%) | 2237 (77.0%) | 0 |
| False positives | 24/2334 (1.03%) | 22/2259 (0.97%) | — |

- Filter ON par average latency takreeban aadhi hai (2.56ms vs
  4.81ms), p95 mein 3.59ms ka farq hai.
- Asal jeet database hits mein hai: OFF par har check database tak
  gaya, ON par sirf ~21–23%. Matlab database par takreeban 4.8 guna
  kam load, wahi test, wahi jawab.
- False positive rate 0.97–1.03% aaya, design 1% tha. Filter apnay
  waaday par hai, aur har false positive ka jawab database ne
  durust kiya — checks 100% pass dono taraf.
- Rate teeno runs mein ~95–97 req/s raha kyunke test design
  (10 VU × 0.1s sleep) rate ko ~100 req/s par bandh deta hai.
  Rate barhana ho to VU barhao ya sleep ghatao — phir asal
  capacity pata chale gi.

Purani single-machine measurement (sab kuch aik hi machine par,
database bhi wahi) mein ON avg 2.84ms, p95 6.95ms, 94.21 req/s aur
~79% DB hits bache thay. Fleet par database alag machine mein hai,
is liye OFF zyada sust hua (har query network par) aur filter ka
faida zyada saaf dikha. Numbers machine ke saath badalte hain —
is liye har number ke saath ye likhna zaroori hai ke naapa kahan gaya.

## Kamzoriyan baaki

- Metrics sirf username check ke hain. Signup/login ki latency aur
  errors abhi nahi naapay ja rahe.
- Alerts nahi hain. Graph dekhna insaan ka kaam hai abhi — p95
  barhay to khabar kaun de ga? Ye aage ka kaam hai.
- Load test sirf check-username ka hai, signup load baaki hai.
- Login par rate limit abhi bhi nahi hai.
- Prometheus ki retention sirf 2 din hai (chhoti machine). Lambi
  history chahiye to disk aur retention barhao.


## Scale measurement — asal headline (fresh fleet, 2026-12-18)

Har VM **2 core / 913MB RAM**, koi stacking nahi:

```mermaid
flowchart LR
    S["Stress server<br/>172.31.24.157<br/>sirf k6"] --> A["App wali VM<br/>172.31.24.99<br/>sirf app, --workers 2"]
    A --> D["Database wali VM<br/>172.31.18.35<br/>sirf MongoDB"]
    M["Grafana wali VM<br/>172.31.25.94<br/>Prometheus + Grafana"] -->|"scrape 172.31.24.99:8000/metrics"| A
```

Users 110,002, mix 90% khaali / 10% liye hue, 30s, sleep nahi.

| Users (VU) | Filter | Req/s | Avg | p90 | p95 | Errors |
|---|---|---|---|---|---|---|
| 100 | OFF | 1,289 | 77.3ms | 91.9ms | 121.1ms | 0% |
| 100 | **ON** | **1,846** | **53.1ms** | **57.6ms** | **95.9ms** | 0% |
| 200 | OFF | 1,192 | 167.2ms | 212.9ms | 223.5ms | 0% |
| 200 | **ON** | **1,775** | **112.2ms** | **151.0ms** | **166.4ms** | 0% |

### Data / bandwidth

| Run (30s) | Checks | k6 received / sent | DB data per 1,000 checks |
|---|---|---|---|
| OFF 100VU | 38,720 | 6.6 MB / 5.2 MB | 418 KB |
| ON 100VU | 56,620 | 9.7 MB / 7.5 MB | **57 KB (7.3x kam)** |

Method: database VM interface counters pehle/baad; k6 bytes verbatim raw mein.

### Grafana asal screenshots (SSH tunnel + headless Chromium)

Load se pehle dashboard khaali:

![Grafana before k6](images/grafana-before-k6.png)

Filter OFF load ke baad (saari ginti database wali line mein):

![Grafana after filter OFF](images/grafana-after-filter-off.png)

Filter ON load ke baad (neeli `filter_no_db` line zyada tar checks le gayi):

![Grafana after filter ON](images/grafana-after-filter-on.png)

Imaandari: app `--workers 2` hai, har worker ke apnay counters;
Prometheus aik scrape mein aik worker ko milta hai, is liye Grafana
ginti kul k6 checks se kam dikhti hai. Kul numbers k6 ke hain,
graph raasta dikhata hai.

### Commands, tartib se, har VM labelled

**Ye Grafana wali VM ka terminal hai** (172.31.25.94), yahan dashboard ke metrics aa rahe hain:

```bash
GRAFANA_ADMIN_PASSWORD=apna-password docker compose -f docker-compose.monitoring-server.yml up -d
```

**Ye main app wali VM ke terminal par run kar raha hun** (172.31.24.99):

```bash
FILTER_ENABLED=false FILTER_CAPACITY=120000 MONGO_URI=mongodb://172.31.18.35:27017 .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

**Ye mera stress server hai, yahan main k6 ki command run kar raha hun** (172.31.24.157):

```bash
BASE_URL=http://172.31.24.99:8000 VUS=100 DURATION=30s k6 run --quiet load-testing/check-username-scale.js
```

**Database wali VM ka terminal** (172.31.18.35), sirf MongoDB:

```bash
docker compose -f docker-compose.database-server.yml up -d
```

Raw supporting evidence: [`results/`](results/) mein k6 + counters files.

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
