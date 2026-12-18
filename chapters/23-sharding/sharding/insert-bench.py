"""Chapter 23 insert bench — mongos par parallel writers.

Wahi 30,000 docs, wahi size, teen collections:
  posts_unsharded  sharding se pehle (aik hi shard)
  posts_range      ghalat shard key (hot shard)
  posts_hashed     sahi shard key (dono shards)
Har run ka waqt aur docs/s print hota hai. Machine
configuration script/README mein likhi hai: har VM
2 CPU / 913MiB, shard1 cache wali VM par, shard2 Grafana
wali VM par, config+mongos stress par, balancer band.
  MONGOS_URI=mongodb://<ip>:27024 python3 insert-bench.py
"""
import os, threading, time
from datetime import datetime, timezone
from pymongo import MongoClient

URI = os.environ.get("MONGOS_URI", "mongodb://127.0.0.1:27024")
TOTAL = int(os.environ.get("TOTAL", "30000"))
THREADS = int(os.environ.get("THREADS", "8"))
PAD = "x" * 700

def worker(coll_name, start, count):
    db = MongoClient(URI)["shardlab"]
    coll = db[coll_name]
    done = 0
    while done < count:
        batch = []
        for i in range(start + done, min(start + done + 500, start + count)):
            batch.append({
                "username": "user%d" % i,
                "created_at": datetime.now(timezone.utc),
                "text": PAD,
            })
        coll.insert_many(batch, ordered=False)
        done += len(batch)

for name in ["posts_unsharded", "posts_range", "posts_hashed"]:
    per = TOTAL // THREADS
    threads = [threading.Thread(target=worker,
               args=(name, t * per, per)) for t in range(THREADS)]
    t0 = time.time()
    for th in threads: th.start()
    for th in threads: th.join()
    dt = time.time() - t0
    n = MongoClient(URI)["shardlab"][name].count_documents({})
    print("%s docs=%d seconds=%.2f docs_per_sec=%.0f" %
          (name, n, dt, n / dt), flush=True)
