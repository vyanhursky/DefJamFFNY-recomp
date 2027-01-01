"""A current native results action may return only after paired publication."""
from djtt_native_session_data import hexfield
from djtt_native_shop_wallet import require
from djtt_story_campaign import digest
FIELDS={'bank','menu','nonce','profile','match','request','next','capsule','proof','native','commit','settlement'}


def packet(p):
 require(type(p)is dict and set(p) in (FIELDS,FIELDS|{'protocol'}),'owned native publication fields differ')
 require(hexfield(p['bank'],16)and all(hexfield(p[k],64)for k in('nonce','request','next','capsule','proof','native','commit','settlement')),'owned native publication digests differ')
 version=p.get('protocol',1)
 require(type(version)is int and version==(2 if 'protocol' in p else 1),'owned publication packet version differs')
 require(type(p['menu'])is int and 1<=p['menu']<=0xffffffff and type(p['profile'])is int and 0<=p['profile']<4 and type(p['match'])is int and (p['match']==1 if version==1 else 2<=p['match']<=100),'owned native publication epoch differs')
 return(f"DJWP{version}\n{p['bank']}\n{p['menu']}\n{p['nonce']}\n{p['profile']} {p['match']}\n"+'\n'.join(p[k]for k in('request','next','capsule','proof','native','commit','settlement'))+'\n').encode('ascii')
