const s=require('fs').readFileSync(process.argv[2],'utf8');const j=JSON.parse(s);
const ids=new Set([...s.matchAll(/"unique_name": "([^"]+)"/g)].map(m=>m[1]));
const refs=[...s.matchAll(/\$(?:workflow|activity)\.([A-Za-z0-9_]+)\.(input|output|local)\.([A-Za-z0-9_]+)/g)];
const bad=refs.filter(m=>!ids.has(m[1])||(m[3].startsWith('variable_')&&!ids.has(m[3])));
const tgt=[...s.matchAll(/"target_id": "([^"]+)"/g)].filter(m=>!j.targets[m[1]]);
console.log('refs',refs.length,'unresolved',bad.length,'bad target ids',tgt.length,'activities',[...s.matchAll(/"object_type": "definition_activity"/g)].length);
// Meraki Workflows validates every ID: "02" + 11 base36 uppercase + 1 octal digit + 21 base62.
const ID_RULE=/^02[0-9A-Z]{11}[0-7][0-9A-Za-z]{21}$/;
const badIds=[...new Set([...s.matchAll(/_(02[0-9A-Za-z]+)\b/g)].map(m=>m[1]))].filter(x=>!ID_RULE.test(x));
console.log('ids with invalid format',badIds.length);
if(bad.length||tgt.length||badIds.length)process.exitCode=1;
