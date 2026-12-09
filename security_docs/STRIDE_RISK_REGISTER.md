# Threat Modeling (STRIDE) & Risk Register — R.I.M.A. IFTER

> **Status Dokumen:** Mitigasi pada tabel di bawah membedakan antara **Dirancang**, **Diimplementasikan**, dan **Terverifikasi**. Seluruh pengujian runtime saat ini berstatus **NOT RUN (Belum Dijalankan)** sesuai ketentuan isolasi sebelum persetujuan pengujian.

## 1. Aktor dan Entitas
- **Guest (Pengunjung Museum):** Anonim, tidak login. Mengakses Pustaka Lagu, Virtual Keyboard, MIDI play, Repeater, Deteksi Sapaan Daerah, Game Not Angka, Edukasi, dan NYAI.
- **Operator Museum (`operator1`, `operator2`):** Akun individual OIDC. Mengakses panel operasional, pengaturan volume, Emergency Stop & Resume.
- **Admin / Teknisi IT (`admin1`):** Akun individual OIDC. Mengakses seluruh hak Operator + konfigurasi port COM Arduino, mode simulasi, perangkat MIDI, serta pembacaan/verifikasi/ekspor Audit Trail.
- **Chrome Kiosk / Web UI:** Proses klien penampil antarmuka; bukan sumber otoritas role, sesi, atau konfigurasi.
- **FastAPI BFF & Local OIDC Provider:** Menegakkan autentikasi OAuth 2.0 + OIDC PKCE (`RS256`), sesi server-side, RBAC + ABAC, enkripsi AES-256-GCM, Audit Trail HMAC-SHA256, dan Hardware Safety Gateway.
- **Perangkat Keras (Arduino Nano 1/2, 74HC595, ULN2803, Motor DC, Mikrofon, Keyboard MIDI):** Eksekutor fisik & input audio/MIDI.

## 2. Matriks Ancaman STRIDE & Status Implementasi

| ID | Kategori | Boundary / Aset | Ancaman | L×I | Status Mitigasi | Lokasi Kode & Catatan | Status Verifikasi |
|---|---|---|---|---|---|---|---|
| S01 | **Spoofing** | TB2/TB3 — A01 | Pemalsuan identitas petugas atau penyalahgunaan PIN bersama | 3×3=9 | **Diimplementasikan** (PIN bersama dihapus; OIDC individual + PKCE S256 + `tx_binding` cookie + exact redirect URI) | `src/security/authentication.py` | **NOT RUN** |
| S02 | **Spoofing** | TB1/TB4 — A07 | Perangkat/input tidak sah memicu aktuasi hardware | 2×3=6 | **Diimplementasikan** di gateway (validasi board `1..3` & nada `0..16`); allowlist USB/HWID OS masih **Dirancang** | `src/hardware_gateway.py` | **NOT RUN** |
| T01 | **Tampering** | TB2 — A03 | Perubahan port serial / mode simulasi tanpa hak | 3×3=9 | **Diimplementasikan** (RBAC Admin + ABAC `peer` lokal + `robot_idle` + CSRF) | `src/security/authorization.py`, `policies.py` | **NOT RUN** |
| T02 | **Tampering** | TB5 — A03 | Modifikasi file konfigurasi sensitif di disk | 2×3=6 | **Diimplementasikan** (`AES-256-GCM` + fail-safe ke `SIMULATION_MODE=True` + log audit saat gagal dekripsi) | `src/security/encryption.py`, `src/api.py` | **NOT RUN** |
| T03 | **Tampering** | TB4 — A07 | Perintah nada/durasi raw di luar batas aman | 3×3=9 | **Diimplementasikan** (gateway tersinkronisasi `_GATEWAY_LOCK` + `emergency_latch`; batas fisik motor menunggu konfirmasi spec) | `src/hardware_gateway.py` | **NOT RUN** |
| R01 | **Repudiation** | TB2/TB3 — A06 | Perubahan sistem tidak terlacak ke individu | 3×2=6 | **Diimplementasikan** (`sub`, `role`, `client_ip`, `endpoint`, `outcome`, `policy_id` tanpa secret/audio) | `src/security/audit.py` | **NOT RUN** |
| R02 | **Repudiation / Tampering** | TB5 — A06 | Log audit dihapus, diedit, atau dipotong di ujung (tail truncation) | 2×3=6 | **Diimplementasikan** (rantai **HMAC-SHA256** + `audit_checkpoint.json` periodik + `/api/admin/audit/verify`). *Keterbatasan:* checkpoint lokal pada host yang sama tidak melindungi terhadap penyerang dengan akses penuh OS/root tanpa ekspor eksternal | `src/security/audit.py` | **NOT RUN** |
| I01 | **Information Disclosure** | TB2/TB3 — A01/A02 | Token/kredensial terbaca saat transmisi atau di browser | 2×3=6 | **Diimplementasikan** (Local Root CA + TLS `8443` tanpa fallback HTTP di production, cookie `HttpOnly`, token server-side) | `deployment/generate_certs.py`, `start_kiosk.bat`, `src/api.py` | **NOT RUN** |
| I02 | **Information Disclosure** | TB2/TB5 — A03 | Kebocoran daftar port COM / HWID ke Guest | 2×2=4 | **Diimplementasikan** (`/api/ports` & `/api/midi/devices` dikunci untuk Admin) | `src/api.py` | **NOT RUN** |
| D01 | **Denial of Service** | TB2 — A08 | Brute-force login atau flood WebSocket | 3×2=6 | **Diimplementasikan** (rate limiter login `10/60s` + limit koneksi WS + origin check; rate limit audio/WS penuh masih **Dirancang**) | `src/security/rate_limiter.py`, `src/api.py` | **NOT RUN** |
| D02 | **Denial of Service** | TB4 — A07 | Aktuasi motor terus-menerus atau gagal henti | 2×3=6 | **Diimplementasikan** (`/api/operator/emergency-stop` & `/api/arduino/stop_song` diprioritaskan di `P04`) | `src/security/policies.py`, `src/api.py` | **NOT RUN** |
| E01 | **Elevation of Privilege** | TB2 — A03 | Guest/Operator mengakses fungsi Admin | 3×3=9 | **Diimplementasikan** (`require_policy()` pada semua route sensitif + UI memisahkan hak Operator/Admin) | `src/security/authorization.py`, `public/app.js` | **NOT RUN** |
| E02 | **Elevation of Privilege** | TB1/TB2 — A01 | Sesi petugas tertinggal di layar sentuh publik | 3×3=9 | **Diimplementasikan** (Idle Lock 60s + `/api/auth/lock` saat panel ditutup + Bearer token terikat ke sesi) | `src/security/authentication.py`, `public/app.js` | **NOT RUN** |
| E03 | **Elevation of Privilege** | TB1 — A02 | Pengunjung keluar dari browser kiosk ke OS | 2×3=6 | **Dirancang** di level OS (`start_kiosk.bat` `--kiosk`, akun OS non-admin & kebijakan Windows belum diaudit di mesin target) | `start_kiosk.bat` | **NOT RUN** |


---

## 3. Pembaruan Hasil Verifikasi Fase 2 (8 Desember 2026)

| Temuan Fase 2 | Sumber | Kaitan Aset / Risk ID | Status & Tindak Lanjut |
|---|---|---|---|
| `torch.load` tanpa `weights_only=True` (`src/api.py:138`) | SAST (`Bandit B614`, Medium) | **A04 / T02** (Integritas model AI) | **Diidentifikasi.** Rekomendasi: aktifkan `weights_only=True` dan verifikasi SHA-256 `best_model_CRNN.pth`. |
| `starlette==0.47.3` (6 CVE, termasuk Windows `StaticFiles` UNC SMB SSRF `CVE-2026-48818` & Range ReDoS `CVE-2025-62727`) | SCA (`pip-audit`) | **A02, A08 / D01, I03** | **Diidentifikasi.** Mitigasi sementara: bind `127.0.0.1`. Rencana: evaluasi upgrade `fastapi` + `starlette>=1.3.1` dengan uji regresi. |
| Paket lokal `torch 2.8.0`, `python-dotenv 1.1.1`, `urllib3 2.4.0`, `requests 2.32.5` memiliki advisory | SCA (`pip-audit` global env) | **A04, A08** | **Diidentifikasi.** Gunakan `.venv` terisolasi dengan lockfile ter-pin dan uji kompatibilitas sebelum upgrade. |
| Dummy key statis di `tests/security/conftest.py:38-39` | Secret Scan (`Gitleaks`) | **A02** (Kebersihan repositori) | **Bukan rahasia produksi.** Rekomendasi: ganti dengan key dinamis via `secrets.token_bytes(32)` di `conftest.py`. |
