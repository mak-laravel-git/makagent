"""WhatsApp webhook and messaging tests against a controlled upstream fixture. NOT a live Meta authorization."""
import sys,json,hmac,hashlib,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import httpx
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.core import Settings,create_owner,now

TOKEN='FAKE_TEST_ACCESS_TOKEN_NEVER_LIVE'
SECRET='FAKE_TEST_APP_SECRET_NEVER_LIVE'
VERIFY='FAKE_TEST_VERIFY_TOKEN'
PASSWORD='Only-a-test-passphrase-123!'
PHONE_ID='12345678';WABA='123456789';CUSTOMER='8801712345678';BSUID='BD.13491208655302741918'
HOOK='/api/webhooks/whatsapp'

class WhatsAppTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.temp=tempfile.TemporaryDirectory();cls.calls=[];cls.mode=None;cls.counter=0
  cls.cfg=Settings(Path(cls.temp.name),'http://localhost',False,values={'META_GRAPH_VERSION':'v99.0','WHATSAPP_APP_SECRET':SECRET,'WHATSAPP_VERIFY_TOKEN':VERIFY})
  def upstream(req):
   cls.calls.append(req);path=req.url.path
   assert req.url.host=='graph.facebook.com'
   if cls.mode=='timeout':raise httpx.ReadTimeout('slow',request=req)
   if cls.mode=='offline':raise httpx.ConnectError('down',request=req)
   if isinstance(cls.mode,int):return httpx.Response(400,json={'error':{'code':cls.mode,'message':'UPSTREAM SECRET '+TOKEN}},request=req)
   if path.endswith('/phone_numbers'):d={'data':[{'id':PHONE_ID,'display_phone_number':'+880 TEST PHONE'}]}
   elif path.endswith('/subscribed_apps'):d={'success':True}
   elif path.endswith('/message_templates'):
    d={'data':[{'name':'order_update','language':'en_US','status':'APPROVED','components':[{'type':'BODY','text':'Hi {{1}}, order {{2}} is ready.'}]},
     {'name':'pending_one','language':'en_US','status':'PENDING','components':[{'type':'BODY','text':'x'}]},
     {'name':'image_header','language':'en_US','status':'APPROVED','components':[{'type':'HEADER','format':'IMAGE'},{'type':'BODY','text':'Look'}]}]}
   elif path.endswith('/messages'):
    cls.counter+=1;body=json.loads(req.content)
    contact={'input':body.get('to') or body.get('recipient')}
    if 'to' in body:contact['wa_id']=body['to']
    else:contact['user_id']=body['recipient']
    d={'messaging_product':'whatsapp','contacts':[contact],'messages':[{'id':f'wamid.OUT{cls.counter}'}]}
   else:raise AssertionError('Unexpected upstream path '+path)
   return httpx.Response(200,json=d,request=req)
  cls.app=create_app(cls.cfg,httpx.MockTransport(upstream));cls.db=cls.app.state.db
  create_owner(cls.db,'owner1@example.com',PASSWORD);create_owner(cls.db,'owner2@example.com',PASSWORD)
  cls.client=TestClient(cls.app,base_url='http://localhost');cls.client.__enter__()
 @classmethod
 def tearDownClass(cls):cls.client.__exit__(None,None,None);cls.temp.cleanup()
 def setUp(self):
  type(self).mode=None
  with self.db.open() as c:
   for t in ['limits','wa_messages','wa_contacts','wa_orphan_status','connections']:c.execute('DELETE FROM '+t)
  self.login('owner1@example.com')
  r=self.post('/api/connections/whatsapp/credential',{'token':TOKEN,'waba_id':WABA,'phone_id':PHONE_ID});self.assertEqual(r.status_code,200,r.text)
  self.number=r.json()['connection']['id']
 # helpers
 def login(self,email):
  self.client.cookies.clear();r=self.client.post('/api/auth/login',json={'email':email,'password':PASSWORD},headers={'Origin':'http://localhost'})
  self.assertEqual(r.status_code,200,r.text);self.headers={'Origin':'http://localhost','X-CSRF-Token':r.json()['csrf']}
 def post(self,path,data=None):return self.client.post(path,json=data,headers=self.headers)
 def hook(self,value,signature=None,raw=None):
  raw=raw if raw is not None else json.dumps({'object':'whatsapp_business_account','entry':[{'id':WABA,'changes':[{'field':'messages','value':{'messaging_product':'whatsapp','metadata':{'phone_number_id':PHONE_ID},**value}}]}]},ensure_ascii=False).encode()
  signature=signature if signature is not None else 'sha256='+hmac.new(SECRET.encode(),raw,hashlib.sha256).hexdigest()
  return self.client.post(HOOK,content=raw,headers={'X-Hub-Signature-256':signature,'Content-Type':'application/json'})
 def inbound(self,wamid='wamid.IN1',text='ভাই price koto?',phone=CUSTOMER,bsuid=BSUID,at=None,name='Rakib'):
  m={'id':wamid,'timestamp':str(at or now()),'type':'text','text':{'body':text}};c={'profile':{'name':name}}
  if phone:m['from']=phone;c['wa_id']=phone
  if bsuid:m['from_user_id']=bsuid;c['user_id']=bsuid
  r=self.hook({'contacts':[c],'messages':[m]});self.assertEqual(r.status_code,200,r.text)
 def threads(self):r=self.client.get(f'/api/whatsapp/{self.number}/threads');self.assertEqual(r.status_code,200,r.text);return r.json()['threads']
 def messages(self,tid):r=self.client.get(f'/api/whatsapp/threads/{tid}/messages');self.assertEqual(r.status_code,200,r.text);return r.json()['messages']
 def sent(self):return [json.loads(q.content) for q in self.calls if q.method=='POST' and q.url.path.endswith('/messages')]
 def statuses(self,wamid,status,errors=None):
  s={'id':wamid,'status':status,'timestamp':str(now())}
  if errors:s['errors']=errors
  self.assertEqual(self.hook({'statuses':[s]}).status_code,200)

 def test_01_verification_handshake(self):
  q={'hub.mode':'subscribe','hub.verify_token':VERIFY,'hub.challenge':'1158201444'}
  r=self.client.get(HOOK,params=q);self.assertEqual((r.status_code,r.text),(200,'1158201444'))
  for bad in [{**q,'hub.verify_token':'wrong'},{**q,'hub.mode':'other'},{**q,'hub.challenge':'<script>'},{}]:
   self.assertEqual(self.client.get(HOOK,params=bad).status_code,403)
  old=self.cfg.values['WHATSAPP_VERIFY_TOKEN'];self.cfg.values['WHATSAPP_VERIFY_TOKEN']=''
  try:self.assertEqual(self.client.get(HOOK,params={**q,'hub.verify_token':''}).status_code,403)
  finally:self.cfg.values['WHATSAPP_VERIFY_TOKEN']=old
 def test_02_signature_is_required(self):
  value={'messages':[{'id':'wamid.X','from':CUSTOMER,'timestamp':str(now()),'type':'text','text':{'body':'forged'}}]}
  for sig in ['','sha256=00','sha1=abc','sha256='+'0'*64]:self.assertEqual(self.hook(value,signature=sig).status_code,401)
  self.assertEqual(self.threads(),[])
  old=self.cfg.values['WHATSAPP_APP_SECRET'];self.cfg.values['WHATSAPP_APP_SECRET']=''
  try:self.assertEqual(self.hook(value).status_code,503)
  finally:self.cfg.values['WHATSAPP_APP_SECRET']=old
  self.assertEqual(self.hook(None,raw=b'not json').status_code,400)
  self.assertEqual(self.hook(None,raw=b'x'*(3*1024*1024+1)).status_code,413)
  # malformed but correctly signed shapes never crash the receiver
  for raw in [b'{"object":"whatsapp_business_account","entry":"x"}',b'{"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages","value":{"metadata":{"phone_number_id":"12345678"},"messages":[1,{"id":5}],"statuses":{}}}]}]}',b'{"object":"page"}']:
   self.assertEqual(self.hook(None,raw=raw).status_code,200)
  self.assertEqual(self.threads(),[])
 def test_03_inbound_is_stored_encrypted_and_deduplicated(self):
  self.inbound();self.inbound()
  t=self.threads();self.assertEqual(len(t),1);self.assertEqual((t[0]['name'],t[0]['phone'],t[0]['unread'],t[0]['window_open']),('Rakib',CUSTOMER,1,True))
  self.assertEqual([m['text'] for m in self.messages(t[0]['id'])],['ভাই price koto?'])
  raw=self.db.path.read_bytes()
  for secret in ['ভাই price koto?'.encode(),CUSTOMER.encode(),b'Rakib',BSUID.encode()]:self.assertNotIn(secret,raw)
  self.assertEqual(self.post(f"/api/whatsapp/threads/{t[0]['id']}/read").status_code,200);self.assertEqual(self.threads()[0]['unread'],0)
 def test_04_reply_inside_window_and_status_progression(self):
  self.inbound();tid=self.threads()[0]['id']
  r=self.post(f'/api/whatsapp/threads/{tid}/messages',{'text':'  ৳1,200. Order korben?  '});self.assertEqual(r.status_code,200,r.text);self.assertNotIn(TOKEN,r.text)
  body=self.sent()[-1];self.assertEqual((body['to'],body['type'],body['text']['body'],body['messaging_product']),(CUSTOMER,'text','৳1,200. Order korben?','whatsapp'))
  self.assertNotIn('recipient',body);self.assertEqual(self.calls[-1].headers['authorization'],'Bearer '+TOKEN)
  self.assertEqual(self.calls[-1].url.path,f'/v99.0/{PHONE_ID}/messages')
  wamid=f'wamid.OUT{self.counter}';last=lambda:self.messages(tid)[-1]
  self.assertEqual(last()['status'],'accepted')
  self.statuses(wamid,'delivered');self.assertEqual(last()['status'],'delivered')
  self.statuses(wamid,'sent');self.assertEqual(last()['status'],'delivered')       # out of order never regresses
  self.statuses(wamid,'read');self.statuses(wamid,'failed',[{'code':131026}]);self.assertEqual(last()['status'],'read')
 def test_05_status_before_record_and_failure_code(self):
  self.inbound();tid=self.threads()[0]['id']
  nxt=f'wamid.OUT{self.counter+1}';self.statuses(nxt,'failed',[{'code':131047,'title':'x'}])
  self.assertEqual(self.post(f'/api/whatsapp/threads/{tid}/messages',{'text':'hello'}).status_code,200)
  m=self.messages(tid)[-1];self.assertEqual((m['status'],m['error_code']),('failed','131047'))
 def test_06_closed_window_blocks_free_text(self):
  self.inbound(at=now()-90000);t=self.threads()[0];self.assertFalse(t['window_open']);before=len(self.calls)
  r=self.post(f"/api/whatsapp/threads/{t['id']}/messages",{'text':'late'});self.assertEqual((r.status_code,r.json()['code']),(409,'window_closed'));self.assertEqual(before,len(self.calls))
 def test_06b_threads_are_ordered_by_message_time(self):
  self.inbound(wamid='wamid.NEW',at=now()-60);self.inbound(wamid='wamid.OLD',phone='8801811111111',bsuid='',at=now()-90000,name='Older')
  t=self.threads();self.assertEqual([x['name'] for x in t],['Rakib','Older']);self.assertLess(t[1]['last_message_at'],now()-80000)
 def test_07_username_customer_without_phone_uses_bsuid(self):
  self.inbound(phone='',name='Mim');t=self.threads()[0];self.assertEqual(t['phone'],'')
  self.assertEqual(self.post(f"/api/whatsapp/threads/{t['id']}/messages",{'text':'hi'}).status_code,200)
  body=self.sent()[-1];self.assertEqual(body['recipient'],BSUID);self.assertNotIn('to',body);self.assertEqual(len(self.threads()),1)
 def test_08_template_send_and_thread_merge(self):
  base={'to':'01712345678','template':'order_update','language':'en_US','params':['Rakib','SP-1'],'opt_in':True}
  url=f'/api/whatsapp/{self.number}/templates/send';untouched=len(self.sent())
  listing=self.client.get(f'/api/whatsapp/{self.number}/templates').json()['templates']
  self.assertEqual([(x['name'],x['variables'],x['supported']) for x in listing],[('order_update',2,True),('image_header',0,False)])
  for change,code in [({'opt_in':False},'opt_in_required'),({'params':['one']},'template_params'),({'template':'pending_one','params':[]},'template_missing'),({'template':'image_header','params':[]},'template_missing'),({'to':'12'},'invalid_recipient')]:
   r=self.post(url,{**base,**change});self.assertEqual(r.json().get('code'),code,r.text)
  self.assertEqual(len(self.sent()),untouched)                # rejected requests never reach WhatsApp
  before=len(self.sent());r=self.post(url,base);self.assertEqual(r.status_code,200,r.text)
  body=self.sent()[-1];self.assertEqual(len(self.sent()),before+1);self.assertEqual(body['to'],'8801712345678')
  self.assertEqual(body['template'],{'name':'order_update','language':{'code':'en_US'},'components':[{'type':'body','parameters':[{'type':'text','text':'Rakib'},{'type':'text','text':'SP-1'}]}]})
  self.assertEqual(r.json()['message']['text'],'Hi Rakib, order SP-1 is ready.')
  self.assertFalse(self.threads()[0]['window_open'])           # a template never opens the free-text window
  self.inbound();t=self.threads();self.assertEqual(len(t),1);self.assertTrue(t[0]['window_open'])
  self.assertEqual([m['direction'] for m in self.messages(t[0]['id'])],['out','in'])
  # known by phone and by BSUID separately, then linked by one webhook: merged into a single thread
  self.inbound(wamid='wamid.IN2',phone='8801999999999',bsuid='');self.inbound(wamid='wamid.IN3',phone='',bsuid='BD.999')
  self.assertEqual(len(self.threads()),3)
  self.inbound(wamid='wamid.IN4',phone='8801999999999',bsuid='BD.999');merged=self.threads();self.assertEqual(len(merged),2)
  target=next(x for x in merged if x['phone']=='8801999999999');self.assertEqual(len(self.messages(target['id'])),3);self.assertEqual(target['unread'],3)
 def test_09_auth_csrf_origin_and_isolation(self):
  self.inbound();tid=self.threads()[0]['id'];url=f'/api/whatsapp/threads/{tid}/messages';untouched=len(self.calls)
  self.assertEqual(self.client.post(url,json={'text':'x'},headers={'Origin':'http://localhost'}).status_code,403)
  self.assertEqual(self.client.post(url,json={'text':'x'},headers={**self.headers,'Origin':'https://evil.example'}).status_code,403)
  self.assertEqual(self.client.post(HOOK+'/',content=b'{}').status_code,403)   # only the exact webhook path skips the origin check
  self.login('owner2@example.com')
  for r in [self.client.get(url),self.post(url,{'text':'x'}),self.client.get(f'/api/whatsapp/{self.number}/threads'),self.post(f'/api/whatsapp/{self.number}/subscribe'),self.post(f'/api/whatsapp/threads/{tid}/read')]:
   self.assertEqual(r.status_code,404,r.text)
  self.assertEqual(self.client.get('/api/whatsapp/status').json()['numbers'],[])
  self.client.cookies.clear()
  for path in ['/api/whatsapp/status',url,f'/api/whatsapp/{self.number}/threads']:self.assertEqual(self.client.get(path).status_code,401)
  self.assertEqual(len(self.calls),untouched)                 # nothing reached WhatsApp
 def test_10_provider_errors_are_honest(self):
  self.inbound();tid=self.threads()[0]['id'];url=f'/api/whatsapp/threads/{tid}/messages'
  type(self).mode='offline';r=self.post(url,{'text':'a'});self.assertEqual((r.status_code,r.json()['code']),(503,'provider_unavailable'))
  type(self).mode=131030;r=self.post(url,{'text':'b'});self.assertEqual(r.json()['code'],'recipient_not_allowed');self.assertNotIn(TOKEN,r.text);self.assertNotIn('UPSTREAM',r.text)
  self.assertEqual(len(self.messages(tid)),1)
  type(self).mode='timeout';r=self.post(url,{'text':'c'});self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['message']['status'],'unconfirmed');self.assertTrue(r.json()['warning'])
  type(self).mode=190;r=self.post(url,{'text':'d'});self.assertEqual(r.json()['code'],'authorization_rejected')
  self.assertEqual(self.client.get('/api/whatsapp/status').json()['numbers'][0]['status'],'needs_reconnect')
 def test_11_subscribe_status_removal_and_retention(self):
  r=self.post(f'/api/whatsapp/{self.number}/subscribe');self.assertEqual(r.status_code,200,r.text);self.assertEqual(self.calls[-1].url.path,f'/v99.0/{WABA}/subscribed_apps')
  s=self.client.get('/api/whatsapp/status').json();self.assertEqual(s['webhook']['url'],'http://localhost'+HOOK);self.assertTrue(s['webhook']['signing_secret_configured'])
  self.assertNotIn(SECRET,json.dumps(s));self.assertNotIn(VERIFY,json.dumps(s));self.assertEqual(s['retention_days'],90)
  self.inbound(wamid='wamid.OLD',at=now()-91*86400,phone='8801888888888',bsuid='');self.inbound()
  self.db.prune();self.assertEqual(len(self.threads()),1)
  self.assertEqual(self.client.delete('/api/connections/'+self.number,headers=self.headers).status_code,200)
  with self.db.open() as c:self.assertEqual((c.execute('SELECT COUNT(*) FROM wa_contacts').fetchone()[0],c.execute('SELECT COUNT(*) FROM wa_messages').fetchone()[0]),(0,0))
  self.inbound(wamid='wamid.AFTER')
  with self.db.open() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM wa_messages').fetchone()[0],0)

if __name__=='__main__':unittest.main(verbosity=2)
