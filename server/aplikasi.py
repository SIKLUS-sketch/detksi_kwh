"""Server Smart KUPIT (versi 2, selaras dengan firmware v2).

Variabel lingkungan (atur di Railway):
  ADMIN_TOKEN   wajib untuk POST /api/settings dan POST /api/reset-proteksi
  DEVICE_KEY    kunci perangkat; jika diisi, ESP32 harus mengirim header X-Device-Key
  OFFLINE_SECONDS  batas tanpa data sebelum ESP_OFFLINE (bawaan 25)
  DATA_DIR      folder data (bawaan server/data). Disk Railway tanpa volume tidak permanen.
"""
import os, re, csv, json, time, hmac, threading
from datetime import datetime
from flask import Flask, request, jsonify, render_template, send_from_directory
from flask_cors import CORS

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, 'templates'),
            static_folder=os.path.join(BASE_DIR, 'static'))
CORS(app)

DATA_DIR = os.environ.get('DATA_DIR', os.path.join(BASE_DIR, 'data'))
CSV_FILE = os.path.join(DATA_DIR, 'data.csv')
TEST_DIR = os.path.join(DATA_DIR, 'pengujian')
SETTINGS_FILE = os.path.join(DATA_DIR, 'settings.json')
os.makedirs(TEST_DIR, exist_ok=True)

OFFLINE_SECONDS = float(os.environ.get('OFFLINE_SECONDS', 25))
CSV_FIELDS = ['timestamp', 'voltage', 'current', 'power', 'frequency', 'pf', 'kwh',
              'status', 'deltaPower', 'deltaPowerRate', 'temporal', 'deviceCycling',
              'relay', 'pln']
VALID_STATUS = {'NO_LOAD', 'NORMAL', 'WARNING', 'HIGH_CONSUMPTION',
                'HIGH_POWER_FAULT', 'SENSOR_ERROR', 'SHORT_CIRCUIT'}   # SHORT_CIRCUIT: kompatibilitas lama
LIMITS = {'voltage': (0, 300), 'current': (0, 100), 'power': (0, 30000),
          'frequency': (0, 70), 'pf': (0, 1.2), 'kwh': (0, 1e7)}
WARN_MIN, WARN_MAX = 50, 850      # sama dengan firmware v2; 0 = pakai batas arus 3,2 A

_lock = threading.Lock()
last_update = 0.0
latest_data = {}
SETTINGS = {'warnPower': 0}
RESET_PROTEKSI = False
TOKENS = []


def _load_settings():
    try:
        with open(SETTINGS_FILE, encoding='utf-8') as f:
            w = float(json.load(f).get('warnPower', 0))
        if w == 0 or WARN_MIN <= w <= WARN_MAX:
            SETTINGS['warnPower'] = w
    except Exception:
        pass


def _save_settings():
    try:
        with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(SETTINGS, f)
    except Exception as e:
        print('Gagal menyimpan pengaturan:', e)


_load_settings()


def _same(a, b):
    return bool(b) and hmac.compare_digest(a.encode(), b.encode())


def device_ok():
    key = os.environ.get('DEVICE_KEY', '')
    return True if not key else _same(request.headers.get('X-Device-Key', ''), key)


def admin_check():
    """Mengembalikan None bila boleh; selain itu respons galat."""
    tok = os.environ.get('ADMIN_TOKEN', '')
    if not tok:
        return jsonify(success=False, error='ADMIN_TOKEN belum diatur di server'), 503
    if not _same(request.headers.get('X-Admin-Token', ''), tok):
        return jsonify(success=False, error='Token admin salah'), 403
    return None


def append_csv(row):
    with _lock:
        if os.path.exists(CSV_FILE):
            with open(CSV_FILE, encoding='utf-8', newline='') as f:
                head = f.readline().strip().split(',')
            if head != CSV_FIELDS:   # format lama: simpan terpisah, jangan dicampur
                os.replace(CSV_FILE, CSV_FILE.replace('.csv', datetime.now().strftime('_lama_%Y%m%d_%H%M%S.csv')))
        new = not os.path.exists(CSV_FILE)
        with open(CSV_FILE, 'a', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS)
            if new:
                w.writeheader()
            w.writerow(row)


@app.route('/')
@app.route('/dashboard')
def home():
    return render_template('index.html')


@app.route('/api/latest')
def api_latest():
    age = time.time() - last_update
    if not latest_data or age > OFFLINE_SECONDS:
        return jsonify(voltage=0, current=0, power=0, frequency=0, pf=0, kwh=0,
                       status='ESP_OFFLINE', relay=False, pln=False)
    data = dict(latest_data)
    # Pembacaan sensor gagal tidak sama dengan PLN mati: jangan menimpa SENSOR_ERROR.
    if data['status'] != 'SENSOR_ERROR':
        if data['voltage'] < 10:
            data['status'], data['pln'] = 'PLN_OFFLINE', False
        else:
            data['pln'] = True
    data['ageSeconds'] = round(age, 1)
    return jsonify(data)


@app.route('/api/update', methods=['POST'])
def api_update():
    global latest_data, last_update
    if not device_ok():
        return jsonify(success=False, error='Kunci perangkat salah'), 403
    d = request.get_json(silent=True) or {}
    try:
        row = {}
        for k, (lo, hi) in LIMITS.items():
            v = float(d.get(k, 50 if k == 'frequency' else 0))
            if not lo <= v <= hi:
                raise ValueError(f'{k} di luar rentang')
            row[k] = v
        status = str(d.get('status', 'NORMAL'))
        if status not in VALID_STATUS:
            raise ValueError('status tidak dikenal')
        row.update(status=status,
                   deltaPower=float(d.get('deltaPower', 0)),
                   deltaPowerRate=float(d.get('deltaPowerRate', 0)),
                   temporal=str(d.get('temporal', 'NORMAL'))[:32],
                   deviceCycling=bool(d.get('deviceCycling', False)),
                   relay=bool(d.get('relay', True)),
                   pln=bool(d.get('pln', True)))
    except (ValueError, TypeError) as e:
        return jsonify(success=False, error=str(e)), 400
    latest_data = row
    last_update = time.time()
    try:
        append_csv({'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'), **row})
    except Exception as e:
        print('CSV gagal:', e)
    return jsonify(success=True, data=row)


@app.route('/api/csv')
def api_csv():
    try:
        with open(CSV_FILE, encoding='utf-8', newline='') as f:
            rows = list(csv.DictReader(f))
        return jsonify(rows[-20:])
    except Exception as e:
        return jsonify(error=str(e))


@app.route('/api/settings')
def get_settings():
    # highPower/shortPower hanya untuk mode simulasi dashboard; tidak dipakai firmware.
    return jsonify(warnPower=SETTINGS['warnPower'], highPower=2200, shortPower=3000)


@app.route('/api/settings', methods=['POST'])
def save_settings():
    bad = admin_check()
    if bad:
        return bad
    d = request.get_json(silent=True) or {}
    try:
        w = float(d.get('warnPower', 0))
    except (TypeError, ValueError):
        return jsonify(success=False, error='warnPower harus angka'), 400
    if not (w == 0 or WARN_MIN <= w <= WARN_MAX):
        return jsonify(success=False,
                       error=f'warnPower harus 0 (bawaan 3,2 A) atau {WARN_MIN}-{WARN_MAX} W'), 400
    SETTINGS['warnPower'] = w
    _save_settings()
    return jsonify(success=True, settings=SETTINGS)


@app.route('/api/reset-proteksi', methods=['POST'])
def reset_proteksi():
    global RESET_PROTEKSI
    bad = admin_check()
    if bad:
        return bad
    RESET_PROTEKSI = True
    print('Reset proteksi diminta', datetime.now().isoformat())
    return jsonify(success=True)


@app.route('/api/reset-proteksi')
def get_reset_proteksi():
    global RESET_PROTEKSI
    if not device_ok():
        return jsonify(reset=False), 403
    status, RESET_PROTEKSI = RESET_PROTEKSI, False
    return jsonify(reset=status)


@app.route('/api/save-pengujian', methods=['POST'])
def save_pengujian():
    import pandas as pd
    d = request.get_json(silent=True) or {}
    hasil = d.get('data', [])
    if not isinstance(hasil, list) or not hasil or len(hasil) > 100000:
        return jsonify(success=False, error='data kosong atau terlalu besar'), 400
    nama = re.sub(r'[^A-Za-z0-9_-]', '_', str(d.get('namaAlat', 'Tanpa_Nama')))[:60] or 'Tanpa_Nama'
    nama_file = f"{nama}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    try:
        pd.DataFrame(hasil).to_csv(os.path.join(TEST_DIR, nama_file), index=False)
    except Exception as e:
        return jsonify(success=False, error=str(e)), 500
    return jsonify(success=True, file=nama_file)


@app.route('/save-token', methods=['POST'])
def save_token():
    t = (request.get_json(silent=True) or {}).get('token')
    if isinstance(t, str) and 0 < len(t) < 4096 and t not in TOKENS and len(TOKENS) < 100:
        TOKENS.append(t)
    return jsonify(success=True)


@app.route('/health')
def health():
    return jsonify(status='healthy')


@app.route('/firebase-messaging-sw.js')
def firebase_sw():
    return send_from_directory(app.static_folder, 'firebase-messaging-sw.js',
                               mimetype='application/javascript')


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
