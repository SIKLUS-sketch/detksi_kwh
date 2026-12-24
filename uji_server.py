import os, sys, importlib, tempfile, time, json
os.environ.update(ADMIN_TOKEN='adm', DEVICE_KEY='dev', DATA_DIR=tempfile.mkdtemp())
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'server'))
import aplikasi as a
c=a.app.test_client(); D={'X-Device-Key':'dev'}; A={'X-Admin-Token':'adm'}
ok=lambda n,x: print(('LULUS ' if x else 'GAGAL ')+n)
base=dict(voltage=220,current=1,power=200,frequency=50,pf=.9,kwh=.1,status='NORMAL',relay=True,pln=True,temporal='NORMAL',deviceCycling=False,deltaPower=0,deltaPowerRate=0)
ok('update tanpa kunci ditolak',c.post('/api/update',json=base).status_code==403)
ok('update valid',c.post('/api/update',json=base,headers=D).status_code==200)
ok('status tidak dikenal ditolak',c.post('/api/update',json={**base,'status':'X'},headers=D).status_code==400)
ok('nilai di luar rentang ditolak',c.post('/api/update',json={**base,'current':500},headers=D).status_code==400)
ok('latest NORMAL',c.get('/api/latest').json['status']=='NORMAL')
c.post('/api/update',json={**base,'voltage':0,'status':'SENSOR_ERROR','pln':False},headers=D)
ok('SENSOR_ERROR tidak jadi PLN_OFFLINE',c.get('/api/latest').json['status']=='SENSOR_ERROR')
c.post('/api/update',json={**base,'voltage':3,'status':'NORMAL'},headers=D)
ok('V<10 jadi PLN_OFFLINE',c.get('/api/latest').json['status']=='PLN_OFFLINE')
c.post('/api/update',json={**base,'status':'HIGH_POWER_FAULT','relay':False},headers=D)
ok('HIGH_POWER_FAULT diterima',c.get('/api/latest').json['status']=='HIGH_POWER_FAULT')
ok('settings tanpa token ditolak',c.post('/api/settings',json={'warnPower':500}).status_code==403)
ok('settings 900 ditolak',c.post('/api/settings',json={'warnPower':900},headers=A).status_code==400)
ok('settings 500 diterima',c.post('/api/settings',json={'warnPower':500},headers=A).status_code==200 and c.get('/api/settings').json['warnPower']==500)
ok('settings 0 diterima',c.post('/api/settings',json={'warnPower':0},headers=A).status_code==200)
ok('reset tanpa token ditolak',c.post('/api/reset-proteksi').status_code==403)
ok('reset GET tanpa kunci perangkat ditolak',c.get('/api/reset-proteksi').status_code==403)
ok('reset POST admin',c.post('/api/reset-proteksi',headers=A).status_code==200)
ok('reset GET sekali pakai',c.get('/api/reset-proteksi',headers=D).json['reset'] is True and c.get('/api/reset-proteksi',headers=D).json['reset'] is False)
r=c.post('/api/save-pengujian',json={'namaAlat':'../../etc/x y','data':[{'a':1}]})
ok('nama file aman',r.status_code==200 and '/' not in r.json['file'] and '..' not in r.json['file'].replace('_',''))
rows=c.get('/api/csv').json
ok('CSV kolom seragam',len(rows)>=4 and all(len(r)==len(a.CSV_FIELDS) for r in rows) and rows[0]['status']=='NORMAL')
a.last_update=time.time()-60
ok('offline setelah batas',c.get('/api/latest').json['status']=='ESP_OFFLINE')
# CSV lama dipindah
open(a.CSV_FILE,'w').write('timestamp,voltage\n1,2\n'); c.post('/api/update',json=base,headers=D)
ok('header lama dipindah',any('_lama_' in f for f in os.listdir(a.DATA_DIR)))
os.environ['ADMIN_TOKEN']=''
ok('tanpa ADMIN_TOKEN: 503',c.post('/api/settings',json={'warnPower':0},headers=A).status_code==503)
