// Stage 6: the seats are not in the document database. Run in mongosh ("tickets").
print("collections in this database: " + db.getCollectionNames().join(", "));
print("a join from the concert's page to its seats ($lookup from 'seats'):");
const r = db.pages.aggregate([{$match: {event: 3}},
  {$lookup: {from: "seats", localField: "event", foreignField: "event_id", as: "seats"}},
  {$project: {_id: 0, event: 1, title: 1, seats: 1}}]).toArray();
print(EJSON.stringify(r));
print("no error: a $lookup on a collection that does not exist gives an empty list. The seats are in Postgres.");
