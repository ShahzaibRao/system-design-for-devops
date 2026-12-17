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
  Capacity 10,000 usernames, error rate 1% → size 95,850 bits,
  sirf 11.7 KB RAM.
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
MONGO_URI=mongodb://localhost:27017 .venv/bin/uvicorn main:app --port 8000
```
Startup line dekho: `Bloom filter loaded: N usernames from MongoDB`.

```bash
curl "http://127.0.0.1:8000/api/v1/auth/check-username?username=ali"
curl -X POST http://127.0.0.1:8000/api/v1/auth/signup -H "Content-Type: application/json" -d '{"username":"ali","email":"ali@example.com","password":"secret123"}'
curl "http://127.0.0.1:8000/api/v1/auth/check-username?username=ali"
curl http://127.0.0.1:8000/api/v1/auth/filter-stats
```

## Asal measurement (VM par verify kiya gaya)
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
