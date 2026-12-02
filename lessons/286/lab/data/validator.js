// Stage 6: the same mistake with a validator that names the fields a page may have. Run in mongosh ("tickets").
const fields = ["_id", "event", "kind", "title", "venue", "date", "dates", "doors_open", "gates_open", "headliner",
  "support", "age_limit", "price_from", "league", "home", "away", "puck_drop", "promotions", "stages", "lineup",
  "camping", "shuttle", "parking"];
const props = {}; fields.forEach(f => props[f] = {});
props.event = {bsonType: "int"}; props.kind = {enum: ["concert", "game", "festival"]};
printjson(db.runCommand({collMod: "pages", validator: {$jsonSchema: {
  bsonType: "object", required: ["event", "kind", "title"], properties: props, additionalProperties: false}},
  validationLevel: "strict", validationAction: "error"}));
print("the same misspelled field, with the validator:");
try { printjson(db.pages.updateOne({event: 3}, {$set: {doors_opne: "7:00 PM"}})); }
catch (e) { print(e.name + ": " + e.message); if (e.errInfo) print(EJSON.stringify(e.errInfo.details.schemaRulesNotSatisfied)); }
print("the right field name still works:");
printjson(db.pages.updateOne({event: 3}, {$set: {doors_open: "7:00 PM"}}));
db.pages.updateOne({event: 3}, {$set: {doors_open: "6:30 PM"}});
printjson(db.runCommand({collMod: "pages", validator: {}, validationLevel: "off"}));
print("(doors_open back to 6:30 PM, and the validator removed again)");
