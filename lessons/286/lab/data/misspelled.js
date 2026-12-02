// Stage 6: nothing checks a page's shape. Run in mongosh against the "tickets" database.
print("the concert's doors_open before: " + db.pages.findOne({event: 3}).doors_open);
print("an editor moves the doors to 7:00 PM, and types the field's name wrong (doors_opne):");
printjson(db.pages.updateOne({event: 3}, {$set: {doors_opne: "7:00 PM"}}));
const p = db.pages.findOne({event: 3}, {_id: 0, doors_open: 1, doors_opne: 1});
print("the page now: " + EJSON.stringify(p));
print("what the page shows buyers (doors_open): " + p.doors_open);
print("a search on a misspelled field finds nothing, and says nothing more:");
print("  db.pages.countDocuments({doors_opne: '6:30 PM'}) = " + db.pages.countDocuments({doors_opne: "6:30 PM"}));
print("  db.pages.countDocuments({'lineup.dya': 1}) = " + db.pages.countDocuments({"lineup.dya": 1}) + "   (the field is lineup.day)");
print("  db.pages.countDocuments({'lineup.day': 1}) = " + db.pages.countDocuments({"lineup.day": 1}));
print("the collection's options (no validator):");
printjson(db.getCollectionInfos({name: "pages"})[0].options);
db.pages.updateOne({event: 3}, {$unset: {doors_opne: ""}});
print("(the wrong field is taken out again for the next run)");
