# Security Test Report — R.I.M.A. IFTER

**Tanggal Pengujian:** 5 Desember 2026  
**Lingkup:** `d:\Kuliah\KP\RIMA_IFTER` (salinan terisolasi; versi asli KP di `d:\Kuliah\KP\SORA_Angklung` tidak disentuh)  
**Acuan:** `security_docs/SECURITY_BLUEPRINT_RIMA_IFTER.md` & `security_docs/STRIDE_RISK_REGISTER.md`

---

## 1. Lingkungan Pengujian
* **Sistem Operasi & Runtime:** Windows, Python `3.12.0`, `pytest 9.2.0`, `httpx 0.28.1`, `anyio 4.10.0`.
* **Isolasi Lingkungan (`tests/security/conftest.py`):**
  * Variabel lingkungan ditetapkan sebelum impor `src.api`: `RIMA_APP_MODE=demo`, `RIMA_LOCK_SIMULATION=true`, kunci AES/HMAC uji, dan kredensial dummy (`TestOp1#2026`, `TestAdm1#2026`).
  * Seluruh penyimpanan persisten diarahkan ke `tmp_path` (`AUDIT_DB_PATH`, `CHECKPOINT_PATH`, `SECURE_CONFIG_PATH`, `ENV_PATH`).
  * Perangkat keras fisik diblokir total: `SIMULATION_MODE = True`, `serial.Serial` dimock melempar `RuntimeError`, `get_arduino_connection` mengembalikan `None`, `init_midi` dimatikan, `play_local_sound` di-noop, dan `sounddevice.rec`/`InputStream` diblokir.
* **Catatan Eksekusi:** Pengujian `anyio`/`ASGITransport` dijalankan di luar sandbox jaringan terbatas karena event loop Windows memerlukan loopback `socketpair()`.

---

## 2. Hasil Pengujian — Tahap 1 (Baseline Regression Testing)
**Perintah:** `python -m pytest tests/security/test_baseline_regression.py -v`  
**Ringkasan Aktual:** `6 passed, 6 warnings in 4.19s`

| ID | Tujuan Pengujian | Skenario | Expected Result | Actual Result | Status | Kaitan STRIDE |
|---|---|---|---|---|---|---|
| B01 | `test_simulation_mode_enforced` | Verifikasi `SIMULATION_MODE` aktif dan `get_arduino_connection(1/3)` mengembalikan `None` | `SIMULATION_MODE is True` & koneksi `None` | Sesuai expected | **PASS** | S02, D02 |
| B02 | `test_health_endpoint` | `GET /api/health` oleh Guest tanpa login | HTTP `200`, `status == "healthy"`, ada `classes` | HTTP `200`, `status == "healthy"` | **PASS** | A08 |
| B03 | `test_songs_catalog_available` | `GET /api/songs` oleh Guest | HTTP `200`, respons berupa `list` katalog lagu | HTTP `200`, `list` | **PASS** | A08 |
| B04 | `test_arduino_status_in_simulation_mode` | `GET /api/arduino/status` pada mode simulasi | HTTP `200`, status `angklung1/2/3 == "simulation"` | HTTP `200`, ketiganya `"simulation"` | **PASS** | A07 |
| B05 | `test_play_note_and_stop_song_in_simulation_mode` | `GET /api/arduino/play?note=1&angklung_id=1` lalu `GET /api/arduino/stop_song` | HTTP `200`, `mode == "simulation"`, `hardware_dispatched == False` | HTTP `200`, sesuai expected | **PASS** | T03, D02 |
| B06 | `test_midi_status_baseline` | `GET /api/midi/status` oleh Guest | HTTP `200`, field `"active"` tersedia | HTTP `200`, `"active"` ada | **PASS** | A08 |

---

## 3. Hasil Pengujian — Tahap 2 (Security Controls Testing)
**Perintah:** `python -m pytest tests/security/test_security_controls.py -v`  
**Ringkasan Aktual:** `7 passed, 6 warnings in 8.32s`

| ID | Tujuan Pengujian | Skenario | Expected Result | Actual Result | Status | Kaitan STRIDE |
|---|---|---|---|---|---|---|
| SC01 | `test_oidc_negative_cases` | Uji `redirect_uri` ilegal, PKCE verifier salah, code replay, callback beda browser tanpa cookie `tx`, `/oidc/userinfo` tanpa token, `/oidc/token` -> `/oidc/userinfo` valid, mode `production` tanpa password default | Penolakan `400`/`401` pada kasus negatif; `200` pada token valid; akun demo tidak dimuat di `production` | Seluruh assertion terpenuhi | **PASS** | S01, I01 |
| SC02 | `test_session_idle_timeout_and_polling_does_not_extend` | Login `operator1`, polling `/api/auth/session`, lalu majukan `last_activity` melampaui `IDLE_TIMEOUT_SEC` | Polling tidak memperpanjang sesi; setelah timeout `/api/auth/session` `authenticated=False` & mutasi ditolak `401` | Sesuai expected | **PASS** | E02 |
| SC03 | `test_rbac_abac_csrf_simulation_lock_and_audit` | Guest (`401`), Operator tanpa CSRF (`403`), Operator volume + CSRF (`200` & masuk audit), Operator akses admin/audit (`403`), `/api/auth/lock`, Emergency Stop (`emergency_latch=True`, `serial_stop_dispatched=False`, `physical_stop_confirmed=False`), `RIMA_LOCK_SIMULATION=true` (`403`), ABAC non-local IP (`403`) & robot busy (`409`) | Seluruh kontrol RBAC, ABAC, CSRF, dan lock bekerja sesuai peran & konteks | Seluruh assertion terpenuhi | **PASS** | T01, E01, D02, R01 |
| SC04 | `test_websocket_origin_rejection` | Koneksi WebSocket `/ws/midi` dengan header `origin: https://evil.example` | Koneksi ditolak (`code=1008`) | Koneksi ditolak sesuai expected | **PASS** | D01, E01 |
| SC05 | `test_serial_failure_and_corrupt_config_failsafe` | Uji `send_to_arduino_detailed` saat `SIMULATION_MODE=False` dan port `None` (`offline`); uji `load_encrypted_file` pada `secure_config.enc` rusak | `ok=False`, `delivery_status="offline"`, `hardware_dispatched=False`; config rusak melempar `EncryptionError` | Sesuai expected | **PASS** | T02, T03, D02 |
| SC06 | `test_audit_chain_and_checkpoint_separation` | Tulis 2 event audit (dengan field `password` & `audio`), buat checkpoint, hapus baris `seq=2` (tail truncation), lalu panggil `verify_chain()` | Sebelum hapus: `chain_valid=True`, `checkpoint_valid=True`. Sesudah hapus: `chain_valid=True`, `checkpoint_valid=False`, `valid=False` | Sesuai expected | **PASS** | R01, R02 |
| SC07 | `test_hardware_gateway_and_rate_limiter` | Aktifkan `emergency_latch`, uji blokir nada `[1]` & izinkan stop `[0]`, uji `validate_raw_command`, uji `SlidingWindowRateLimiter` (batas 2 req) | Nada `[1]` diblokir, `[0]` diizinkan, format raw invalid ditolak, request ke-3 rate limiter ditolak | Sesuai expected | **PASS** | T03, D01, D02 |

---

## 4. Pengujian yang Belum Dijalankan (Status: `NOT RUN`)
Pengujian berikut **belum dijalankan** pada tahap ini karena berada di luar ruang lingkup verifikasi unit/integrasi terisolasi atau memerlukan persetujuan/perangkat terpisah:

| ID | Jenis Pengujian | Status | Keterangan |
|---|---|---|---|
| NR01 | Uji browser end-to-end HTTPS (`https://localhost:8443`) + `start_kiosk.bat` + Windows Cert Store | **NOT RUN** | Menunggu instalasi `ca.crt` & persetujuan deployment |
| NR02 | SAST (`bandit`), SCA (`pip-audit`), Secret Scanning | **NOT RUN** | Belum dijalankan di pipeline |
| NR03 | DAST terkontrol (OWASP ZAP) & latihan Red Team / Blue Team | **NOT RUN** | Dilakukan bersama tim mitra |
| NR04 | Uji kompatibilitas perangkat keras fisik (Arduino Nano 1/2 & Motor DC) | **NOT RUN** | Dilarang mengaktifkan perangkat keras museum saat pengujian keamanan |

---

## 5. Temuan & Tindakan Perbaikan Selama Persiapan Verifikasi
1. **Isolasi `secure_config.enc`:** Sebelumnya `SECURE_CONFIG_PATH` mengarah ke `data/secure_config.enc` di direktori proyek. Diperbaiki dengan memindahkan definisi ke variabel modul `SECURE_CONFIG_PATH` di `src/api.py` dan me-monkeypatch-nya ke `tmp_path` pada `conftest.py`.
2. **Keselarasan `/oidc/token` dengan `/oidc/userinfo`:** Sebelumnya `/oidc/token` menerbitkan `access_token` tanpa klaim `sid` sementara `/oidc/userinfo` memvalidasi sesi aktif. Diperbaiki agar `/oidc/token` mendaftarkan sesi terkait dan menyematkan klaim `sid`.
3. **Konfirmasi Penghentian Fisik Motor DC:** Sebelumnya `physical_stop_confirmed` pada `/api/operator/emergency-stop` bernilai `True` ketika pengiriman serial berhasil. Diperbaiki menjadi `serial_stop_dispatched` untuk status kirim serial dan `physical_stop_confirmed = False` karena firmware tidak menyediakan sensor feedback fisik.
4. **Hasil Retest:** Setelah seluruh perbaikan di atas diterapkan, `test_baseline_regression.py` (`6 passed`) dan `test_security_controls.py` (`7 passed`) lulus seluruhnya tanpa error pada eksekusi pertama setelah koreksi.

---

## 6. Keterbatasan Pengujian
* Seluruh pengujian berjalan menggunakan **mode simulasi terkunci** (`RIMA_LOCK_SIMULATION=true`) dan *mock* perangkat keras; perilaku fisik motor DC, mikrokontroler Arduino, dan mikrofon aktual tidak diuji.
* Pengujian dilakukan melalui ASGI transport (`httpx.ASGITransport` dan `starlette.testclient.TestClient`) pada lingkungan lokal Windows, bukan melalui koneksi TLS Chrome Kiosk nyata.


---

## 7. Ringkasan Verifikasi Fase 2 (SAST, SCA, Secret Scanning) — 8 Desember 2026

| Tahap | Tool | Hasil Aktual | Laporan Rinci |
|---|---|---|---|
| Tahap 3 — SAST | `bandit 1.9.4` (`src/`, `deployment/`) | `0` High, `3` Medium (`1` True Positive `B614` `torch.load` di `src/api.py:138`; `2` False Positive `B608` parameterized SQL di `audit.py`), `23` Low (`17` `B110`, `5` False Positive `B105`, `1` False Positive `B311`) | [SAST_REPORT.md](file:///d:/Kuliah/KP/RIMA_IFTER/security_docs/SAST_REPORT.md) |
| Tahap 4 — SCA | `pip-audit 2.10.1` | `requirements.txt`: `starlette==0.47.3` (`6` CVE). Lingkungan Python lokal terpasang juga memiliki advisory pada `torch 2.8.0`, `python-dotenv 1.1.1`, `urllib3 2.4.0`, `requests 2.32.5` | [SCA_REPORT.md](file:///d:/Kuliah/KP/RIMA_IFTER/security_docs/SCA_REPORT.md) |
| Tahap 5 — Secret Scan | `gitleaks 8.30.1` (`--redact`) | `0` leaks pada 246 commit riwayat Git `SORA_Angklung`; `4` temuan `generic-api-key` pada dummy test key statis di `tests/security/conftest.py:38-39` | [SECRET_SCAN_REPORT.md](file:///d:/Kuliah/KP/RIMA_IFTER/security_docs/SECRET_SCAN_REPORT.md) |

---

## 8. Analisis 6 Warnings dari Hasil Pytest Sebelumnya & Dampaknya

Pada eksekusi Tahap 1 & Tahap 2 (`pytest`), muncul **6 warnings**:

1. **`jupyter_client/connect.py:22` (`JUPYTER_PLATFORM_DIRS=1` deprecation):** Berasal dari paket global `jupyter_client` yang otomatis terdeteksi plugin `pytest`. **Dampak ke R.I.M.A.:** **Nihil** (tidak dipakai runtime; hilang bila memakai `.venv` terisolasi).
2. **`dash/_jupyter.py:30` (`ipykernel.comm.Comm` deprecation):** Berasal dari paket global `dash` yang mendaftarkan plugin `pytest`. **Dampak ke R.I.M.A.:** **Nihil** (tidak dipakai R.I.M.A.).
3. **`dash/testing/plugin.py:104` (`PytestRemovedIn10Warning` pada `pytest_addhooks`):** Plugin global `dash` memakai API hook lama yang akan dihapus di `pytest 10`. **Dampak ke R.I.M.A.:** **Rendah** (hanya berdampak jika upgrade ke `pytest 10` di Python global tanpa `.venv`; tidak memengaruhi aplikasi).
4. **`pygame/pkgdata.py:25` (`pkg_resources is deprecated ... Setuptools<81`):** `pygame 2.6.1` menggunakan `pkg_resources` yang akan dihapus oleh `setuptools>=81`. **Dampak ke R.I.M.A.:** **Sedang pada masa depan** — bila `setuptools` diperbarui ke `>=81` tanpa pembaruan `pygame`, inisialisasi `pygame` bisa gagal. Mitigasi: pin `setuptools<81` atau uji pembaruan `pygame-ce` / `pygame` pada `.venv`.
5. **`src/api.py:2447` (`@app.on_event("startup")` deprecated in FastAPI):** FastAPI merekomendasikan migrasi dari `@app.on_event("startup")` ke `lifespan` context manager. **Dampak ke R.I.M.A.:** **Rendah-Sedang** — saat ini masih berfungsi penuh, namun berpotensi rusak pada rilis FastAPI mendatang saat upgrade Starlette/FastAPI.
6. **`fastapi/applications.py:4495` (`return self.router.on_event(event_type)`):** Konsekuensi internal dari warning nomor 5. **Dampak ke R.I.M.A.:** Hilang otomatis setelah migrasi ke `lifespan` handler.

---

## 9. Evaluasi Pipeline Integrasi Keamanan (CI)

Agar pengujian dan pemeriksaan keamanan berjalan konsisten tanpa menyentuh perangkat keras museum:
* **Lingkungan Terisolasi:** Wajib menggunakan `python -m venv .venv` khusus proyek dengan `requirements.txt` ter-pin, sehingga plugin global (`dash`, `jupyter_client`) dan paket global rentan tidak mencemari hasil uji maupun SCA.
* **Tahapan Pipeline yang Direkomendasikan (berjalan pada mode simulasi terkunci `RIMA_LOCK_SIMULATION=true`):**
  1. `py_compile` + `node -c` (validasi sintaks cepat).
  2. `pytest tests/security/test_baseline_regression.py tests/security/test_security_controls.py -v` (dengan isolasi `tmp_path` dan mock serial/audio).
  3. `bandit -r src deployment -ll` (gagal bila ada temuan Medium/High baru yang belum ditriase).
  4. `pip-audit -r requirements.txt` (memantau CVE baru sebelum rilis; dikombinasikan dengan lockfile agar versi teraudit = versi terpasang).
  5. `gitleaks detect --redact` (mencegah masuknya kunci/password/token nyata ke repo).
* **Batasan Pipeline:** DAST (OWASP ZAP) dan pengujian perangkat keras fisik **tidak** dijalankan otomatis di CI standar; hanya dijalankan terjadwal secara terkontrol pada lingkungan uji khusus.
