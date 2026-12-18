import os, secrets, time, tempfile, math, io, threading
from datetime import date
from collections import defaultdict, deque
from pathlib import Path
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, abort, flash, g, send_file
from werkzeug.utils import secure_filename
from itsdangerous import URLSafeTimedSerializer, BadSignature
from PIL import Image
from src import storage, auth, certificates
from src.services import ScholarshipService, BusinessError
from src.models import GROUPS

app=Flask(__name__)
if os.getenv('RENDER') and not all(os.getenv(k) for k in ('SECRET_KEY','ADMIN_PASSWORD','DATABASE_URL')):
    raise RuntimeError('Render: set SECRET_KEY, ADMIN_PASSWORD and DATABASE_URL first')
app.config.update(SECRET_KEY=os.getenv('SECRET_KEY') or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=24*1024*1024, SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=bool(os.getenv('RENDER')), PERMANENT_SESSION_LIFETIME=3600)
if os.getenv('ADMIN_PASSWORD') and len(os.environ['ADMIN_PASSWORD'])<12:
    raise RuntimeError('ADMIN_PASSWORD must contain at least 12 characters')
DOWNLOAD_URL=os.getenv('DOWNLOAD_URL','https://github.com/an1526-top/Nhom_03-lop_python04/releases/latest')
limiter=defaultdict(deque)
rate_lock=threading.Lock()
def rate(key, count=10, interval=60):
    with rate_lock:
        now=time.monotonic()
        if len(limiter)>10000: limiter.clear()
        q=limiter[(key,request.remote_addr)]
        while q and now-q[0]>interval: q.popleft()
        if len(q)>=count: abort(429)
        q.append(now)
@app.before_request
def begin():
    if request.endpoint in ('static','health'): return
    if request.method=='POST':
        if not session.get('csrf') or not secrets.compare_digest(session['csrf'].encode(),request.form.get('csrf','').encode()):
            abort(400,'Phiên biểu mẫu không hợp lệ. Hãy tải lại trang.')
    g.db=storage.open_db()
    g.user=session.get('user')
@app.after_request
def end(response):
    handle=g.pop('db',None)
    if handle: storage.finish(handle,response.status_code<400)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' data:; style-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'self'"
    if request.endpoint!='static': response.headers['Cache-Control']='no-store'
    return response
@app.teardown_request
def rollback(exc):
    handle=g.pop('db',None)
    if handle: storage.finish(handle,False)
@app.context_processor
def context():
    if 'csrf' not in session: session['csrf']=secrets.token_urlsafe(32)
    return dict(user=getattr(g,'user',None),csrf=session['csrf'],download_url=DOWNLOAD_URL,groups=GROUPS,today=date.today().isoformat())
@app.template_filter('money')
def money(value): return f'{value:,.0f}'.replace(',','.')+' ₫'
def require(role=None):
    def dec(fun):
        @wraps(fun)
        def wrapped(*a,**kw):
            if not g.user: return redirect(url_for('login'))
            if role and g.user['role']!=role: abort(403)
            return fun(*a,**kw)
        return wrapped
    return dec
def val(name,maxlen=150):
    v=request.form.get(name,'').strip()
    if len(v)>maxlen: raise ValueError('Dữ liệu quá dài.')
    return v
def num(name,kind=float):
    v=kind(val(name,40))
    if not math.isfinite(v): raise ValueError('Số không hợp lệ.')
    return v
def view(page,**kw): return render_template('page.html',page=page,**kw)
def svc(): return ScholarshipService()
def done(endpoint,message,**kw):
    flash(message,'success'); return redirect(url_for(endpoint,**kw))
def get_app(service,key):
    a=next((a for a in service.applications if a.application_id==key),None)
    if not a: abort(404)
    if g.user['role']!='admin' and a.student_id!=g.user['student_id']: abort(403)
    return a
def notify(a):
    for u in auth._read(auth.USERS_FILE):
        if u.get('student_id')==a.student_id:
            auth.add_notification(u['username'],f'Hồ sơ {a.application_id} học bổng {a.scholarship_code}: {a.status}.')
            break
@app.errorhandler(BusinessError)
@app.errorhandler(ValueError)
@app.errorhandler(RuntimeError)
def error(exc): return view('error',message=str(exc)),400
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(413)
@app.errorhandler(429)
@app.errorhandler(400)
def http_error(exc): return view('error',message={403:'Bạn không có quyền truy cập.',404:'Không tìm thấy nội dung.',413:'Dung lượng tệp vượt giới hạn 24 MB.',429:'Thao tác quá nhiều. Hãy thử lại sau.',400:'Yêu cầu không hợp lệ. Hãy tải lại trang.'}.get(exc.code)),exc.code
@app.get('/health')
def health(): return 'ok'
@app.get('/')
def home():
    s=svc()
    if g.user:
        if g.user['role']=='admin': return redirect(url_for('dashboard'))
        rows=s.student_applications(g.user['student_id'])
        return view('student_home',rows=rows,items=s.list_scholarships(),notices=auth.get_notifications(g.user['username']))
    return view('home',items=[x for x in s.scholarships if x.is_open and x.available_slots>0 and x.deadline>=date.today().isoformat()])
@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        rate('login',8,60)
        u=auth.login(val('identifier'),val('password',200))
        if not u: raise ValueError('Tên đăng nhập hoặc mật khẩu không đúng.')
        session.clear();session.permanent=True
        session['user']={k:u[k] for k in ('username','email','full_name','student_id','role')}
        return redirect(url_for('home'))
    return view('login')
@app.post('/logout')
def logout(): session.clear();return redirect(url_for('home'))
@app.route('/register',methods=['GET','POST'])
def register():
    if request.method=='POST':
        rate('register',5,300)
        auth.register(val('username'),val('password',200),val('full_name',90),val('student_id'),val('email'))
        return done('login','Tạo tài khoản thành công.')
    return view('register')
@app.route('/forgot',methods=['GET','POST'])
def forgot():
    if request.method=='POST':
        email=val('email')
        if request.form.get('action')=='send':
            rate('otp',4,300)
            try: auth.send_password_reset_otp(email)
            except ValueError: pass # do not enumerate accounts
            return view('forgot',email=email,sent=True)
        rate('reset',10,300)
        p=val('password',200)
        if p!=val('confirm',200): raise ValueError('Mật khẩu nhập lại không khớp.')
        auth.reset_password_with_otp(email,val('otp',6),p)
        return done('login','Đã đặt lại mật khẩu.')
    return view('forgot')
@app.get('/scholarships')
def scholarships():
    s=svc();items=[x for x in s.scholarships if x.is_open and x.available_slots>0 and x.deadline>=date.today().isoformat()]
    group=request.args.get('group','')
    if group: items=[x for x in items if x.group==group]
    if request.args.get('gpa') and request.args.get('drl'):
        eligible=s.eligible_scholarships(float(request.args['gpa']),int(request.args['drl']))
        items=[x for x in items if x in eligible]
    return view('scholarships',items=items)
@app.route('/apply/<code>',methods=['GET','POST'])
@require('student')
def apply(code):
    s=svc();sch=s.get_scholarship(code)
    if request.method=='POST':
        files=[f for f in request.files.getlist('evidence') if f.filename]
        if not 1<=len(files)<=8: raise ValueError('Chọn từ 1 đến 8 tệp minh chứng.')
        with tempfile.TemporaryDirectory() as folder:
            paths=[]
            for i,f in enumerate(files):
                name=secure_filename(f.filename);ext=Path(f.filename).suffix.lower()
                if ext not in ('.pdf','.png','.jpg','.jpeg'): raise ValueError('Chỉ hỗ trợ PDF, PNG, JPG.')
                p=Path(folder)/(str(i)+'_'+(name or 'proof'+ext))
                f.save(p)
                if p.stat().st_size>8*1024*1024: raise ValueError('Mỗi tệp tối đa 8 MB.')
                if ext=='.pdf':
                    with p.open('rb') as fh:
                        if fh.read(5)!=b'%PDF-': raise ValueError('Tệp PDF không hợp lệ.')
                else:
                    try:
                        with Image.open(p) as im: im.verify()
                        with Image.open(p) as im:
                            if im.format not in ('PNG','JPEG') or im.width*im.height>25_000_000: raise ValueError('Ảnh không hợp lệ.')
                            im.load()
                            clean=im.convert('RGB'); clean.save(p,format='PNG' if ext=='.png' else 'JPEG')
                    except Exception: raise ValueError('Ảnh minh chứng không hợp lệ.')
                paths.append(p)
            s.submit_application(g.user['student_id'],g.user['full_name'],num('gpa'),code,num('drl',int),g.user['email'],val('class_name',50),val('major',100),evidence_paths=paths)
        return done('my_apps','Đã gửi hồ sơ thành công.')
    return view('apply',sch=sch)
@app.get('/my-applications')
@require('student')
def my_apps(): return view('my_apps',rows=svc().student_applications(g.user['student_id']),service=svc())
@app.post('/cancel/<key>')
@require('student')
def cancel(key):
    svc().cancel_application(key,g.user['student_id']);return done('my_apps','Đã hủy hồ sơ.')
@app.get('/evidence/<key>/<int:index>')
@require()
def evidence(key,index):
    a=get_app(svc(),key)
    if index>=len(a.evidence_paths): abort(404)
    name=Path(a.evidence_paths[index]).name;data=storage.read_evidence(name)
    if data is None: abort(404)
    ext=Path(name).suffix.lower()
    mime={'.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg','.pdf':'application/pdf'}.get(ext,'application/octet-stream')
    return send_file(io.BytesIO(data),mimetype=mime,download_name=name,as_attachment=(ext=='.pdf'))
@app.route('/notifications',methods=['GET','POST'])
@require('student')
def notifications():
    if request.method=='POST':
        auth.mark_notifications_read(g.user['username']);return redirect(url_for('notifications'))
    return view('notifications',rows=list(reversed(auth.get_notifications(g.user['username']))),service=svc())
@app.route('/account',methods=['GET','POST'])
@require('student')
def account():
    if request.method=='POST':
        p=val('password',200)
        if p!=val('confirm',200): raise ValueError('Mật khẩu nhập lại không khớp.')
        auth.change_password(g.user['username'],val('old',200),p)
        return done('account','Đã đổi mật khẩu.')
    return view('account')
@app.get('/admin')
@require('admin')
def dashboard():
    s=svc();counts,cost=s.statistics()
    return view('dashboard',counts=counts,cost=cost,items=s.scholarships,rows=s.list_applications()[:6],service=s)
@app.get('/admin/scholarships')
@require('admin')
def manage(): return view('manage',items=svc().scholarships)
@app.route('/admin/scholarship/new',methods=['GET','POST'],defaults={'code':None})
@app.route('/admin/scholarship/<code>',methods=['GET','POST'])
@require('admin')
def edit_sch(code):
    s=svc();sch=s.get_scholarship(code) if code else None
    if request.method=='POST':
        name=val('name',110);group=val('group')
        if not name or group not in GROUPS: raise ValueError('Nhập tên và chọn nhóm học bổng.')
        args=dict(name=name,fund=num('fund'),min_gpa=num('gpa'),slots=num('slots',int),deadline=val('deadline'),min_training_score=num('drl',int),group=group)
        if sch: s.update_scholarship(code,**args)
        else:
            new=val('code',20).upper()
            if not new or not new.isalnum(): raise ValueError('Mã học bổng không hợp lệ.')
            s.add_scholarship(new,**args)
        return done('manage','Đã lưu học bổng.')
    return view('edit_sch',sch=sch)
@app.post('/admin/scholarship/<code>/<action>')
@require('admin')
def sch_action(code,action):
    s=svc()
    if action=='toggle': s.toggle_scholarship(code)
    elif action=='delete': s.delete_scholarship(code)
    else: abort(404)
    return done('manage','Đã cập nhật học bổng.')
@app.get('/admin/classification')
@require('admin')
def classification(): return view('classification',rows=svc().classification_rows())
@app.get('/admin/reviews')
@require('admin')
def reviews():
    s=svc()
    return view('reviews',service=s,items=s.scholarships,rows=s.filter_applications(request.args.get('code') or None,request.args.get('status') or None,request.args.get('eligibility') or None))
@app.post('/admin/review/<key>/<action>')
@require('admin')
def review(key,action):
    if action not in ('approve','reject'): abort(404)
    a=svc().review_application(key,action=='approve');notify(a)
    return done('reviews','Đã xét duyệt hồ sơ.')
@app.post('/admin/rank')
@require('admin')
def rank():
    s=svc();code=val('code');pending=[a.application_id for a in s.list_applications(code,'Chờ duyệt')]
    approved=s.approve_by_ranking(code)
    for a in s.applications:
        if a.application_id in pending and a.status!='Chờ duyệt': notify(a)
    return done('reviews',f'Đã duyệt {len(approved)} hồ sơ theo điểm.')
@app.get('/admin/report')
@require('admin')
def report():
    s=svc();counts,cost=s.statistics()
    return view('report',counts=counts,cost=cost,rows=s.classification_rows())
@app.get('/admin/export')
@require('admin')
def export():
    with tempfile.TemporaryDirectory() as d:
        p=svc().export_approved_csv(Path(d)/'danh_sach.csv')
        return send_file(io.BytesIO(p.read_bytes()),mimetype='text/csv',as_attachment=True,download_name='danh_sach_trung_tuyen.csv')
def signer():return URLSafeTimedSerializer(app.secret_key,salt='certificate-share')
@app.get('/certificate/<key>')
@require('student')
def certificate(key):
    record=certificates.issue_certificate(svc(),key,g.user['student_id'])
    return view('certificate',record=record)
@app.post('/certificate/<key>/share')
@require('student')
def share(key):
    record=certificates.issue_certificate(svc(),key,g.user['student_id'])
    token=signer().dumps(key)
    link=os.getenv('RENDER_EXTERNAL_URL',request.host_url.rstrip('/'))+url_for('public_cert',token=token)
    return view('certificate',record=record,share_url=link,token=token)
@app.get('/certificate/<key>/image')
@require('student')
def cert_image(key):
    record=certificates.issue_certificate(svc(),key,g.user['student_id'])
    return send_file(io.BytesIO(certificates.certificate_png(record)),mimetype='image/png',as_attachment=request.args.get('download')=='1',download_name=record['certificate_id']+'.png')
@app.get('/share/<token>')
def public_cert(token):
    try: key=signer().loads(token,max_age=900)
    except BadSignature: abort(404)
    row=next((x for x in storage._read(storage.DATA_DIR/'certificates.json') if x['application_id']==key),None)
    if not row: abort(404)
    return send_file(io.BytesIO(certificates.certificate_png(row)),mimetype='image/png',download_name=row['certificate_id']+'.png')
@app.get('/qr/<token>')
@require('student')
def qr(token):
    try: key=signer().loads(token,max_age=900)
    except BadSignature: abort(404)
    get_app(svc(),key)
    link=os.getenv('RENDER_EXTERNAL_URL',request.host_url.rstrip('/'))+url_for('public_cert',token=token)
    return send_file(io.BytesIO(certificates.qr_png(certificates.qr_matrix(link),6)),mimetype='image/png')
if __name__=='__main__': app.run(host='127.0.0.1',port=5000)
