"""Named native Map V4 data; old capsules/filename projections stay frozen.

A display capsule never launches a fight or authorizes a shop transaction.
Shared venues keep their original native photo/widget IDs. Imported venues
have distinct IDs and require the matching composed frontend assets.
"""
from djtt_native_map_identity import STOCK,IMPORTS
from djtt_native_hub_data import phone_capsule,field
from djtt_story_campaign import digest,json_bytes

POLICY='djtt-native-named-stock-map-1'
SCHEMA='djtt-native-complete-source-inbox-2'
FRONTENDS={**{source:value[1]for source,value in STOCK.items()},**{source:value[1]for source,value in IMPORTS.items()}}
IDENTITY=digest(json_bytes(dict(policy=POLICY,frontends=FRONTENDS)))


def require(ok,message):
 if not ok:raise ValueError(message)


def validate_venues(venues):
 require(isinstance(venues,list)and len(venues)<=24,'named Map venue extent differs')
 seen=set();front=set()
 for row in venues:
  require(isinstance(row,dict)and set(row)=={'source_id','fe_id','description'},'named Map venue fields differ')
  source,fe=row['source_id'],row['fe_id']
  require(type(source)is int and type(fe)is int and source in FRONTENDS and fe==FRONTENDS[source]and source not in seen and fe not in front,'named Map source/native identity differs')
  field(row['description'],257);seen.add(source);front.add(fe)
 return venues


def named_phone_capsule(token,profile,messages,venues,archive_hash):
 validate_venues(venues)
 # Preserve the full V3 phone field codec. The explicit V4 domain, rather
 # than widening V3's FE0..33 range, admits named FE34..38 import photos.
 prefix=phone_capsule(token,profile,messages,[],archive_hash).split(b'\n',2)[2]
 require(prefix.endswith(b'0\n'),'empty native phone venue suffix differs')
 fields=[str(len(venues))]
 for row in venues:fields +=[str(row['source_id']),str(row['fe_id']),field(row['description'],257)]
 payload=prefix[:-2]+('\n'.join(fields)+'\n').encode('ascii')
 result=b'DJNH4\n'+digest(payload).encode('ascii')+b'\n'+payload
 require(len(result)<=262144,'named native capsule exceeds bound');return result


def map_descriptions(services,asset_proof):
 if asset_proof.get('native_venue_descriptions')=='ffny-en-1':
  from djtt_native_venue_descriptions import venue_descriptions
  descriptions=venue_descriptions(services.args.host)
  return {source:descriptions[pin] for source,pin in FRONTENDS.items()}
 from djtt_hub import venue_labels
 return venue_labels(services.args.assets)


def offered_venues(hub,services,asset_proof=None):
 from djtt_hub import destinations
 labels=map_descriptions(services,asset_proof or {});rows=[]
 for offer in destinations(hub,services):
  if not offer['supported']:continue
  source=offer['venue'];require(source in FRONTENDS and bool(labels.get(source)),'offered source venue has no named native correspondence')
  rows.append(dict(source_id=source,fe_id=FRONTENDS[source],description=labels[source]))
 return validate_venues(sorted(rows,key=lambda v:v['source_id']))


def source_named_capsule(hub,services,profile,venues,asset_proof):
 from djtt_native_hub_data import source_phone_capsule
 from djtt_hub import destinations
 validate_venues(venues);proof=asset_proof.get('native_named_map')
 require(isinstance(proof,dict)and proof.get('policy')==POLICY and proof.get('identity_sha256')==IDENTITY,'named native Map recipe provenance differs')
 allowed={r['venue']for r in destinations(hub,services)if r['supported']};labels=map_descriptions(services,asset_proof)
 require(all(v['source_id']in allowed and v['description']==labels[v['source_id']]for v in venues),'named native Map differs from actual source offers/labels')
 _,base=source_phone_capsule(hub,services,profile,[],asset_proof)
 raw=named_phone_capsule(digest(hub.encode()),profile,base['selected_messages'],venues,asset_proof['patched_archive_sha256'])
 return raw,dict(**{k:v for k,v in base.items()if k not in('schema','capsule_sha256','native_venues')},schema=SCHEMA,capsule_sha256=digest(raw),native_venues=venues,native_map_policy=POLICY,native_map_identity_sha256=IDENTITY)


def current_source_capsule(hub,services,profile,asset_proof,*,battle_ready=False,first_serial=1):
 """Installed policy chooses a codec; legacy producers keep exact V3 bytes."""
 if asset_proof.get('native_named_map')is not None:
  venues=offered_venues(hub,services,asset_proof)
  if battle_ready:
   from djtt_owned_cap_plan import installed_choices
   venues=installed_choices(hub,services,venues,first_serial=first_serial)
  return source_named_capsule(hub,services,profile,venues,asset_proof)
 from djtt_native_hub_data import source_phone_capsule
 return source_phone_capsule(hub,services,profile,[],asset_proof)
