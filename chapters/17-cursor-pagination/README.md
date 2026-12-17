# Chapter 17 — Cursor Pagination

Feed sirf newest 20 posts deti thi. Post 21 tak pohanchne ka
rasta hi nahi tha. Is chapter mein feed pages mein bantti hai,
lekin page number se nahi, cursor se: client aakhri dekhi hui
post ka marker wapas bhejta hai, database seedha wahan seek
karta hai.

## Step 1 — Baseline (Chapter 16 app, fleet par)

2,000 seed posts daale (direct Mongo insert, test data sirf,
chapter ke aakhir mein delete). Purani feed:

```
feed type: list len: 20
first: seed post 0 | 20th: seed post 19
unreachable posts: 1980
```

Limit 20 hifazat thi, lekin us ke peeche 1,980 posts band thay.

## Step 2 — Offset kyun nahi, cursor kyun

Offset pagination `skip(page * size)` hai. Page 100 ke liye
database pehle 1,980 posts parh kar phenkta hai, phir 20 deta
hai. Qeemat page number ke saath barhti hai. Aur paging ke
darmiyan nayi post aa jaye to har page khisak jata hai —
fleet par naapa: offset page 2 mein page 1 ki **1 post
duplicate** aayi, cursor page 2 mein overlap **0**.

Cursor `created_at + id` hai. Sirf time kaafi nahi, do posts ka
time aik ho sakta hai. Query seek hai: cursor se purani posts,
time barabar ho to id mein chhoti. `limit + 1` maangte hain,
extra post "aik aur page hai" ka signal hai, warna
`next_cursor` null aur Load More button gayab.

Jawab ki shakal badli hai: bare list ki jagah
`{"posts": [...], "next_cursor": ...}`. Ye breaking change hai,
frontend isi patch mein saath update hua. Flag
`CURSOR_PAGINATION_ENABLED=false` purani list wali feed wapas
laata hai, frontend dono shaklein samajhta hai. Flag sirf demo
ke liye hai.

- Ghalat cursor: `400 invalid cursor`, 500 nahi.
- Limit 1–100 bandhi hai: `limit=1000` par 100 mile, `limit=0`
  par 1.
- Frontend: Load More button `next_cursor` se chalta hai,
  `hidden` attribute se (CSP `style-src` se takrata nahi).
  `loadFeed` hamesha page 1 se restart, `loadMore` jorta hai.

## Step 3 — Naapa hua nateeja (fleet, 2026-12-17)

Full walk, limit 20, `next_cursor` follow karte hue:

```
full walk: pages 100 posts seen 2000 unique 2000 final next_cursor: None
overlap page1/page2: 0 overlap page2/page3: 0
```

Aakhri page, wahi data, explain:

| Query | Plan | Docs examined | Time (3 runs) |
|---|---|---|---|
| Offset `skip(1980)` | SKIP → SORT → COLLSCAN | **2000** | 3.22 / 3.17 / 3.56 ms |
| Cursor (post 1980 ke baad) | SUBPLAN → SORT → FETCH → OR | **21** | 1.24 / 1.22 / 1.10 ms |

Imaandari wali baat: cursor query mein ab bhi SORT stage hai,
kyunke sort do fields ka hai (`created_at`, `_id`) aur index
aik field ka hai (`created_at_-1`). Examined phir bhi 2000 se
21 ho gaya. Sort wala masla indexing chapter ka hai, wahan
compound index se ye stage bhi gayab ho ga.

| | Pehle (limit 20, pages nahi) | Baad mein (cursor) |
|---|---|---|
| Pohanchne wali posts | 20 of 2000 | Saari 2000, 100 pages mein |
| Aakhri page ki qeemat | 2000 examined | 21 examined |
| Paging mein nayi post | Page khisakta hai, duplicate | Cursor nahi hilta, overlap 0 |
| Qeemat ka barhna | Page number ke saath | Har page aik page jitna |

Timings app-server par naape gaye, k6 nahi (stress/monitoring
band; `load-testing/cursor-pagination.js` tayyar hai, gehray
page ka cursor de kar chalana hai). Cleanup: seed 2000 delete,
users 10,002, posts 0, sessions 0, Redis khaali, app band.

## Chalana

```bash
cd chapters/17-cursor-pagination
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
docker compose up -d redis
FILTER_ENABLED=true BCRYPT_ROUNDS=12 RATE_LIMIT_ENABLED=true \
  MONGO_URI=mongodb://localhost:27017 \
  REDIS_URL=redis://127.0.0.1:6379/0 \
  .venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
```

Frontend badla hai to hard refresh (Ctrl+Shift+R) lazmi.
Load More button browser mein recording par dikhe ga; server ka
saboot upar wale numbers hain.

## Architect ka faisla

- **Feed jaisi list par cursor, page number nahi.** Qeemat flat
  hai aur nayi post pages nahi khiskati.
- **Cursor mein time + id dono.** Tie par bhi order pakka.
- **Limit hamesha bandho.** Client lakhon rows nahi maang sakta.
- **Response shape badlo to saaf kaho** aur consumer saath
  update karo. Chhupa hua breaking change production mein
  phat-ta hai.

## Kamzoriyan baaki

- Random page jump nahi hai: "page 47 par jao" cursor se nahi
  hota. Page numbers chahiye hon to offset hi auzaar hai, usi
  qeemat ke saath jo upar naapi.
- Cursor opaque hai lekin signed nahi. Feed public hai is liye
  cursor badal kar private data nahi milta. Private feed ho to
  cursor sign/validate karna pare ga.
- Sort stage ab bhi hai (index aik field ka, sort do ka) —
  indexing chapter mein compound index se khatam ho ga.
- Har feed request ab bhi MongoDB + 20 PFCOUNT karti hai.
  Agla chapter cache hai.
