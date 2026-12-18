// Chapter 23 shardlab setup — mongos se chalao:
//   mongosh "mongodb://<mongos-ip>:27024" sharding/setup-shardlab.js
// Balancer band rakha hai taake distribution ka naap saaf
// ho: jo shard likha gaya, wahi dikhe. Baad mein balancer
// on karke migration alag se dekho.
printjson(sh.enableSharding("shardlab"));
// Chunk size 1MB: chhote dataset par bhi chunks banein,
// warna 128MB default par sab aik chunk mein rehta aur
// distribution dikhta hi nahi. Production default 128MB.
printjson(db.getSiblingDB("config").settings.updateOne(
  {_id: "chunksize"}, {$set: {value: 1}}, {upsert: true}));
printjson(sh.stopBalancer());
// Hashed username: likhai dono shards par bant-ti hai.
// numInitialChunks se chunks pehle se dono taraf hain.
printjson(sh.shardCollection("shardlab.posts_hashed",
  {username: "hashed"}, false, {numInitialChunks: 8}));
// Range created_at: nayi post hamesha sab se bari value,
// yani hamesha aakhri chunk — hot shard.
printjson(sh.shardCollection("shardlab.posts_range",
  {created_at: 1}));
printjson(db.adminCommand({listShards: 1}));
