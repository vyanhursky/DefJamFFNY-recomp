"""Source-art match summary bound to an already applied native fight receipt.

This is an inert presentation ledger. It never calls completion, computes new
scoring bonuses or publishes campaign state. Continue releases the controller's
existing dispatch only after the actual renderer acknowledgement is verified.
"""
from pathlib import Path
from djtt_frontend_assets import pi_dictionary,require
from djtt_typeface import Typeface
from djtt_story_campaign import digest,json_bytes,write_once
from djtt_story_checkpoint import encode
from djtt_story_rewards import read
from djtt_story_campaign_continuous import publish
from djtt_scene_ui import UiTrace
from djtt_campaign_frontend import capture_line,window_digest

SCHEMA='djtt-source-match-summary-1'
AWARD_SCHEMA='djtt-native-saved-result-awards-1'
LAYOUT=dict(canvas=[480,272],atlas=[512,512],paper=[145,36,190,218],rows=8,
            qualification='Source artwork/fonts; reconstructed geometry and host backdrop; provisional scoring.')


def integer(value):
    require(type(value)is int and -(2**31)<=value<2**32,'summary receipt number outside bound')
    return value


def receipt_rows(before,after,receipt):
    earnings=receipt['earnings'];before_cash=read(before.profile,0x18);after_cash=read(after.profile,0x18)
    credit=integer(earnings['credited_amount']);authored=integer(receipt['authored_cash_delta'])
    require(earnings['accuracy']=='provisional'and earnings['donor_score_conversion_qualified']is False,'summary requires the existing provisional receipt policy')
    require(integer(earnings['cash_before'])==before_cash+authored and integer(earnings['cash_after'])==after_cash and before_cash+authored+credit==after_cash,'summary wallet does not reconcile with applied receipt')
    performance=integer(earnings['performance_bonus']);purse=integer(earnings['stage_purse'])
    require(performance+purse==credit,'summary earnings components do not reconcile')
    return [dict(label=k,value=v)for k,v in (
        ('NATIVE SCORE',f"{integer(earnings['score_input']):,}"),
        ('PERFORMANCE',f'${performance:,}'),('PURSE',f'${purse:,}'),
        ('FIGHT EARNINGS',f'${credit:,}'),('STORY CASH',f'${authored:,}'),
        ('SKILL POINTS',f'{read(after.profile,0x1c)-read(before.profile,0x1c):+,}'),
        ('WALLET',f'${after_cash:,}'),('SKILL BALANCE',f'{read(after.profile,0x1c):,}'))]


class ResultsPresentation:
    def __init__(self,assets):
        from PIL import Image
        raw=(Path(assets)/'maestro/gamehud.pitd').read_bytes();source,textures=pi_dictionary(raw)
        expected={'mount_smmry01':(128,128),'mount_smmry02':(128,32),'title_SMMRY':(128,16),'mount_red01':(128,32)}
        self.font=Typeface(assets);atlas=Image.new('RGBA',(512,512),(0,0,0,0))
        for name,(x,y)in {'mount_smmry01':(0,0),'mount_smmry02':(0,128),'title_SMMRY':(256,0),'mount_red01':(256,32)}.items():
            t=textures[name];require((t['width'],t['height'])==expected[name],'summary source texture dimensions differ')
            atlas.alpha_composite(Image.frombytes('RGBA',expected[name],t['pixels']),(x,y))
        # Reuse the source paper's blank interior behind the extended R&D rows.
        patch=atlas.crop((8,38,111,96));atlas.alpha_composite(patch.resize((112,100)),(0,170))
        self.pixels=atlas.tobytes();self.source=dict(schema=SCHEMA,source=source,layout=LAYOUT,ack_policy='sha256-window-1',
            atlas_sha256=digest(self.pixels),typeface=self.font.record,
            textures=[{k:textures[n][k]for k in('name','width','height','native_sha256','rgba_sha256')}for n in sorted(expected)])

    def value(self,before,after,receipt,number,*,recorded_preview=False):
        require(type(number)is int and 1<=number<=100,'summary match number differs')
        require(type(recorded_preview)is bool and type(receipt['won'])is bool,'summary outcome differs')
        require(receipt['before_checkpoint_sha256']==digest(encode(before)),'summary receipt belongs to another checkpoint')
        require(all(isinstance(receipt[k],str)and len(receipt[k])==64 and all(c in'0123456789abcdef'for c in receipt[k])for k in('input_sha256','native_summary_sha256')),'summary capture hash differs')
        record=dict(schema=SCHEMA,source_sha256=digest(json_bytes(self.source)),
            before_sha256=digest(encode(before)),after_sha256=digest(encode(after)),receipt_sha256=digest(json_bytes(receipt)),
            native_result_sha256=receipt['input_sha256'],native_summary_sha256=receipt['native_summary_sha256'],
            match=number,recorded_preview=recorded_preview,rows=receipt_rows(before,after,receipt),
            outcome='WIN'if receipt['won']else'LOSS',new_credits=0)
        record['token']=digest(json_bytes(record));return record

    def card(self,value):
        awards=value['schema']==AWARD_SCHEMA
        require(value['schema'] in (SCHEMA,AWARD_SCHEMA) and value['source_sha256']==digest(json_bytes(self.source)),'summary source differs')
        require(len(value['rows'])==(4 if awards else 8),'summary row count differs')
        text=f"DJTR1\n{value['token']}\n{len(value['rows'])}\n"
        for row in value['rows']:
            require(0<len(row['label'])<64 and 0<len(row['value'])<32 and '\n'not in row['label']+row['value'],'summary row bounds differ')
            text+=row['label']+'\n'+row['value']+'\n'
        if awards:
            title,subtitle,footer='MATCH SUMMARY','FIGHT AWARDS','Saved to your fighter'
        else:
            title='RECORDED '+value['outcome']+' UI PREVIEW'if value['recorded_preview']else'MATCH SUMMARY'
            subtitle='PLAYER - '+value['outcome']
            footer='RECORDED RESULT / NO NEW FIGHT OR CREDIT'if value['recorded_preview']else'PROVISIONAL EARNINGS / DJFFNY COMBAT'
        return(text+f'512 512\nSHA256 {self.source["atlas_sha256"]}\nTYPEFACE {self.font.sha256}\n{title}\n{subtitle}\n{footer}\n').encode('ascii')


def saved_awards(source,request,proof):
    """Present only the exact deltas from a published native/source pair."""
    from djtt_owned_wallet import packet
    require(proof['signed_save_verified'] is True and proof['source_save_published'] is True and
            proof['request']==digest(packet(request)), 'result awards require the published signed wallet')
    cash=request['cash_after']-request['cash_before']
    points=request['dp_after']-request['dp_before']
    rows=[dict(label=label,value=value) for label,value in (
        ('FIGHT EARNINGS',f'${cash:,}'),('DEVELOPMENT POINTS',f'+{points:,}'),
        ('CASH BALANCE',f"${request['cash_after']:,}"),('POINTS BALANCE',f"{request['dp_after']:,}"))]
    result=dict(schema=AWARD_SCHEMA,source_sha256=digest(json_bytes(source.source)),
                save_proof=digest(json_bytes(proof)),rows=rows)
    result['token']=digest(json_bytes(result))
    return result


class PendingSavedAwards:
    def __init__(self,root,directory,source,request,proof,log_start):
        self.root,self.path,self.source=root,directory/'awards',source
        self.path.mkdir()
        self.view=saved_awards(source,request,proof)
        self.trace=UiTrace(log_start)
        token=self.view['token']
        write_once(self.path/'view.json',json_bytes(self.view))
        card=source.card(self.view)
        write_once(self.path/'card.txt',card)
        write_once(root/(token+'.rgba'),source.pixels)
        write_once(root/(token+'.typeface'),source.font.data)
        publish(root/'card.txt',card)

    def poll(self,log):
        self.trace.poll(log)
        if not self.trace.acks:return False
        token=self.view['token']
        verify(self.root,self.path,self.view,self.source,self.trace,(self.root/'acks'/(token+'.ack')).read_bytes())
        publish(self.root/'card.txt',b'')
        return True


def verify(root,path,view,source,trace,ack):
    token=view['token'];raw=source.card(view)
    require((path/'view.json').read_bytes()==json_bytes(view)and(path/'card.txt').read_bytes()==raw,'summary immutable view differs')
    require((Path(root)/(token+'.rgba')).read_bytes()==source.pixels and(Path(root)/(token+'.typeface')).read_bytes()==source.font.data,'summary sidecar bytes differ')
    require(trace.events==[('page',token),('ack',token)]and trace.pictures==[(token,512,512)]and trace.typefaces=={token},'summary renderer sequence differs')
    blobs={(t,k):(sha,size)for t,k,sha,size in trace.blobs}
    require(blobs=={(token,'rgba'):(digest(source.pixels),len(source.pixels)),(token,'typeface'):(source.font.sha256,len(source.font.data))}and set(blobs)<=trace.page_blobs.get(token,set()),'summary verified media did not precede PAGE')
    require(ack==f'DJTA1\n{token}\n'.encode('ascii'),'summary acknowledgment differs')


class PendingResult:
    def __init__(self,root,before,after,receipt,source,number,start,raw):
        self.root=Path(root);(self.root/'scene-acks').mkdir(exist_ok=True);self.source=source;self.view=source.value(before,after,receipt,number)
        self.path=self.root/'results'/f'{number:04d}';self.path.mkdir(parents=True,exist_ok=False)
        self.start=start;self.trace=UiTrace(start,capture_line(raw));self.raw=raw;self.record=None
        write_once(self.path/'view.json',json_bytes(self.view));write_once(self.path/'card.txt',source.card(self.view))

    def show(self,card):
        token=self.view['token'];write_once(self.root/(token+'.rgba'),self.source.pixels);write_once(self.root/(token+'.typeface'),self.source.font.data)
        publish(card,self.source.card(self.view))

    def poll(self,log):
        require(self.record is None,'summary cannot be consumed twice');self.trace.poll(log)
        if not self.trace.acks:return False
        ack=(self.root/'scene-acks'/(self.view['token']+'.ack')).read_bytes()
        verify(self.root,self.path,self.view,self.source,self.trace,ack)
        end=self.trace.position-len(self.trace.rest)
        self.record=dict(match=self.view['match'],token=self.view['token'],view_sha256=digest(json_bytes(self.view)),log_start=self.start,log_end=end,window_sha256=window_digest(log,self.start,end),new_credits=0)
        write_once(self.path/'acknowledged.json',json_bytes(self.record));return True


def replay(root,before,after,receipt,source,number,raw,log,record):
    path=Path(root)/'results'/f'{number:04d}';view=source.value(before,after,receipt,number)
    require(type(record.get('log_start'))is int and type(record.get('log_end'))is int and 0<=record['log_start']<record['log_end'],'summary log interval differs')
    trace=UiTrace(record['log_start'],capture_line(raw));trace.poll(log,record['log_end'])
    expected=dict(match=number,token=view['token'],view_sha256=digest(json_bytes(view)),log_start=record['log_start'],log_end=record['log_end'],window_sha256=window_digest(log,record['log_start'],record['log_end']),new_credits=0)
    require(record==expected and(path/'acknowledged.json').read_bytes()==json_bytes(expected),'summary ledger differs')
    verify(root,path,view,source,trace,(Path(root)/'scene-acks'/(view['token']+'.ack')).read_bytes())
    return view['token']


def service(services):
    if not getattr(getattr(services,'args',None),'source_results',False):return None
    value=getattr(services,'source_results',None)
    if value is None:value=ResultsPresentation(services.args.assets);services.source_results=value
    return value
