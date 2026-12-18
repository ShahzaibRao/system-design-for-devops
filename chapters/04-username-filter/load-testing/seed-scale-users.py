# Ye script database wali VM ke terminal par nahi, app wali VM se
# MongoDB PRIMARY (172.31.18.35:27017, replica set rs0) par chalti hai.
# Maqsad: scale test ke liye 100,000 extra users (scaleuser000001...)
# seedha bulk insert, signup se nahi, dummy hash ke saath.
import os, time
from pymongo import MongoClient, InsertOne
uri=os.environ.get("MONGO_URI","mongodb://172.31.18.35:27017")
count=int(os.environ.get("COUNT","100000"))
c=MongoClient(uri); db=c["social_lab"]; users=db["users"]
print("before users=",users.estimated_document_count())
t=time.time(); inserted=0
for start in range(1,count+1,5000):
    ops=[InsertOne({"username":f"scaleuser{i:06d}","email":f"scaleuser{i:06d}@example.com","password_hash":b"dummy-hash-scale-test"}) for i in range(start,min(start+5000,count+1))]
    try:
        r=users.bulk_write(ops,ordered=False); inserted+=r.inserted_count
    except Exception as e:
        print("batch",start,"partial",getattr(e,'details',{}).get('nInserted') if hasattr(e,'details') else e)
    print(f"seeded up to {min(start+4999,count)} elapsed={time.time()-t:.1f}s",flush=True)
print("inserted=",inserted,"after users=",users.estimated_document_count(),"seconds=",round(time.time()-t,1))
