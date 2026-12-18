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

## Prometheus + Grafana (docker-compose.yml)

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

**Topology ki imaandari:** test ke waqt Prometheus/Grafana app-server
par hi thay kyunke monitoring-server band tha. Recording/production
topology mein ye compose monitoring-server par chalega aur
`observability/prometheus.yml` ka target `host.docker.internal:8000`
ki jagah app-server ka private IP ho ga, jaise `172.31.17.215:8000`.
Sirf aik line badlegi. Wajah: monitoring app ki CPU/RAM na khaye,
aur app gir jaye to bhi metrics ki history doosri machine par mehfooz rahe.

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

**Topology ki imaandari:** test mein k6 bhi app-server par chala
(stress-testing server band tha). Recording mein k6 alag
stress-testing server par chalega aur `BASE_URL` app-server ka
private IP ho ga. Load bhejne wala aur load lene wala aik hi chhoti
machine par hon to dono aik doosray ki CPU khaate hain aur numbers
ganday ho jate hain. Neeche walay numbers is liye "app-server par
naapay gaye" likhe hain — alag machines par latency aur behtar
aane ki umeed hai, lekin dawa wahi karo jo naapa hai.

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

## Asal measurement (fleet par verify kiya gaya, 2026-12-17)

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


## Re-measure (asal chaar machine topology, 2026-12-18)

Is dafa monitoring aur stress-testing machinein chalu theen, to
naap asal topology par hua: app app-server par, MongoDB
database-server par, Prometheus + Grafana monitoring-server par
(scrape target app ka private IP `172.31.17.215:8000`), aur k6
stress-testing server se `BASE_URL=http://172.31.17.215:8000`.
Wahi script, wahi params dono taraf: 10 VU, 30s, sleep 0.1,
80% khaali naam / 20% liye hue naam. Pehle filter OFF, phir ON.

| k6 username check (stress VM se) | Filter OFF | Filter ON |
|---|---|---|
| Iterations | 2849 | 2905 |
| Rate | 94.68 req/s | 96.51 req/s |
| Avg latency | 4.6ms | 2.77ms |
| p90 latency | 7.16ms | 4.41ms |
| p95 latency | 8.24ms | 5.35ms |
| Max latency | 40.66ms | 51.55ms |
| Errors / failed checks | 0% | 0% |
| DB hits | 2849/2849 (100%) | 553/2905 (19.0%) |
| Filter ne bachaye | 0 | 2352 (81.0%) |
| False positives | — | 30/2382 (1.26%) |

Checks dono taraf 100% pass hue. Kahani wahi hai jo app-server
walay naap mein thi, ab saaf topology par bhi: filter ON par
average latency kam, aur database par load 100% se 19% reh gaya.

Grafana dashboard load se pehle (asal Grafana, monitoring-server):

![Grafana dashboard k6 load se pehle](images/grafana-before-k6.png)

Grafana dashboard OFF phir ON load ke darmiyan/baad — pehle
`db_available` upar hai (har khaali naam database tak gaya), phir
app restart ke baad `filter_no_db` uth'ta hai aur database wali
lines gir jati hain:

![Grafana dashboard k6 OFF aur ON load ke baad](images/grafana-after-k6-off-on.png)

## Kamzoriyan baaki

- Metrics sirf username check ke hain. Signup/login ki latency aur
  errors abhi nahi naapay ja rahe.
- Alerts nahi hain. Graph dekhna insaan ka kaam hai abhi — p95
  barhay to khabar kaun de ga? Ye aage ka kaam hai.
- Load test sirf check-username ka hai, signup load baaki hai.
- Login par rate limit abhi bhi nahi hai.
- Prometheus ki retention sirf 2 din hai (chhoti machine). Lambi
  history chahiye to disk aur retention barhao.
