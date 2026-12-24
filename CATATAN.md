# Website v2: cara memasang

Salin file ke proyek DETEKSI_KWH (timpa yang lama):
- server/aplikasi.py
- server/static/app.js
- server/templates/index.html
- requirements.txt (ringan: tanpa tensorflow dan scikit-learn; model LSTM tidak dipakai server ini)

Atur variabel lingkungan di Railway:
- ADMIN_TOKEN  = kata sandi panjang untuk reset dan pengaturan (wajib; tanpa ini keduanya ditolak)
- DEVICE_KEY   = kunci acak; samakan dengan DEVICE_KEY di firmware_v2.ino
- OFFLINE_SECONDS (opsional, bawaan 25)
- DATA_DIR (opsional) bila memakai Railway Volume agar CSV tidak hilang saat deploy ulang

Uji lokal: `pip install flask flask-cors pandas` lalu `python uji_server.py` (semua baris harus LULUS).
