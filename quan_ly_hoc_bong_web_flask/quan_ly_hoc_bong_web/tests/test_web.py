import io,os,tempfile,unittest
from unittest.mock import patch
from PIL import Image
os.environ.setdefault('ADMIN_PASSWORD','TestAdmin123456')
os.environ.setdefault('SECRET_KEY','test-key-only')
from app import app
from src import auth
class WebTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        os.environ['SQLITE_PATH']=self.tmp.name+'/test.sqlite3'
        self.c=app.test_client();self.a=app.test_client()
    def tearDown(self):
        os.environ.pop('SQLITE_PATH',None);self.tmp.cleanup()
    def post(self,c,path,data=None,**kw):
        with c.session_transaction() as ss: csrf=ss['csrf']
        return c.post(path,data={'csrf':csrf,**(data or {})},**kw)
    def login(self,c,user,password):
        c.get('/login')
        r=self.post(c,'/login',dict(identifier=user,password=password)); c.get('/', follow_redirects=True); return r
    def register(self,c,sid='SV001',username='student1',email='student@example.invalid'):
        c.get('/register')
        return self.post(c,'/register',dict(student_id=sid,username=username,email=email,password='testpass1',full_name='Nguyễn Văn A'))
    def test_flow(self):
        self.assertEqual(self.register(self.c).status_code,302)
        self.assertEqual(self.login(self.c,'student1','testpass1').status_code,302)
        self.assertEqual(self.c.get('/admin').status_code,403)
        self.assertEqual(self.login(self.a,'Admin',os.environ['ADMIN_PASSWORD']).status_code,302)
        self.assertEqual(self.post(self.a,'/admin/scholarship/new',dict(code='DEMO',name='Học bổng thử nghiệm',group='Học bổng học tập',fund='1000000',gpa='7',slots='2',deadline='2099-12-31',drl='70')).status_code,302)
        self.assertEqual(self.c.get('/apply/DEMO').status_code,200)
        self.assertEqual(self.post(self.c,'/apply/DEMO',dict(gpa='9',drl='90',class_name='L01',major='CNTT')).status_code,400)
        b=io.BytesIO();Image.new('RGB',(20,20),'white').save(b,'PNG');data=b.getvalue()
        self.assertEqual(self.post(self.c,'/apply/DEMO',dict(gpa='9',drl='90',class_name='L01',major='CNTT',evidence=[(io.BytesIO(data),'a.png'),(io.BytesIO(data),'b.png')]),content_type='multipart/form-data').status_code,302)
        from src import storage
        h=storage.open_db()
        key=storage.load_applications()[0]['application_id']; storage.finish(h,True)
        self.assertEqual(self.a.get('/evidence/'+key+'/0').status_code,200)
        self.assertEqual(self.post(self.a,'/admin/review/'+key+'/approve').status_code,302)
        self.assertIn(b'1/2',self.a.get('/admin/classification').data)
        self.assertEqual(self.c.get('/certificate/'+key).status_code,200)
        self.assertEqual(self.c.get('/certificate/'+key+'/image').mimetype,'image/png')
        r=self.post(self.c,'/certificate/'+key+'/share')
        self.assertEqual(r.status_code,200)
        import re
        token=re.search(rb'/qr/([^"]+)',r.data).group(1).decode()
        self.assertEqual(self.c.get('/qr/'+token).status_code,200)
        self.assertEqual(app.test_client().get('/share/'+token).mimetype,'image/png')
        other=app.test_client();self.register(other,'SV002','student2','other@example.invalid');self.login(other,'student2','testpass1')
        self.assertEqual(other.get('/evidence/'+key+'/0').status_code,403)
        self.assertEqual(other.get('/certificate/'+key).status_code,400)
        self.assertEqual(self.a.get('/admin/export').status_code,200)
        self.assertEqual(self.c.get('/notifications').status_code,200)
    def test_otp_csrf(self):
        self.assertEqual(self.register(self.c,'12345').status_code,400)
        self.assertEqual(self.register(self.c).status_code,302)
        self.assertEqual(self.c.post('/forgot',data={}).status_code,400)
        with patch.object(auth,'send_otp_email') as mock:
            self.assertEqual(self.post(self.c,'/forgot',dict(action='send',email='student@example.invalid')).status_code,200)
            otp=mock.call_args.args[1]
        self.assertEqual(self.post(self.c,'/forgot',dict(action='reset',email='student@example.invalid',otp=otp,password='newpass1',confirm='newpass1')).status_code,302)
        self.assertEqual(self.login(self.c,'student1','newpass1').status_code,302)
