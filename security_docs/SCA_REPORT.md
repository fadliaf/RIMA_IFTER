# Software Composition Analysis (SCA) Report — R.I.M.A. IFTER

**Tanggal Pemindaian:** 8 Desember 2026  
**Tool:** `pip-audit 2.10.1`  
**Cakupan:**  
1. `python -m pip_audit -r requirements.txt -f json` (resolusi `requirements.txt`)  
2. `python -m pip_audit -f columns` (lingkungan Python 3.12 aktual terpasang; 41 paket global terdampak, difilter khusus paket yang dipakai `RIMA_IFTER`)

---

## 1. Hasil Audit `requirements.txt` (Resolusi Dependensi)
* **Total Paket Teraudit:** 54 paket (utama + transitif).
* **Paket Rentan:** **1 paket (`starlette==0.47.3`)** sebagai dependensi transitif dari `fastapi==0.116.1`.

| Paket & Versi | Vulnerability / CVE ID | Ringkasan Dampak | Versi Perbaikan |
|---|---|---|---|
| `starlette==0.47.3` | `CVE-2025-62727` (`PYSEC-2026-1942`, `GHSA-7f5h-v6xp-fcq8`) | Range header $O(n^2)$ ReDoS pada `FileResponse`/`StaticFiles` (DoS CPU). | `0.49.1` |
| `starlette==0.47.3` | `CVE-2026-48710` (`PYSEC-2026-161`, `GHSA-86qp-5c8j-p5mr`) | Kerentanan pada Starlette sesuai advisory `PYSEC-2026-161`. | `1.0.1` |
| `starlette==0.47.3` | `CVE-2026-48817` (`PYSEC-2026-2280`, `GHSA-x746-7m8f-x49c`) | `HTTPEndpoint` memanggil method atribut via verb HTTP non-standar *(R.I.M.A. tidak memakai `HTTPEndpoint`)*. | `1.1.0` |
| `starlette==0.47.3` | `CVE-2026-48818` (`PYSEC-2026-2281`, `GHSA-wqp7-x3pw-xc5r`) | `StaticFiles` di Windows rentan terhadap path UNC (`\\host\share`) yang memicu SMB keluar sebelum 404. | `1.1.0` |
| `starlette==0.47.3` | `CVE-2026-54282` (`PYSEC-2026-248`, `GHSA-jp82-jpqv-5vv3`) | Kerentanan pada Starlette sesuai advisory `PYSEC-2026-248`. | `1.3.0` |
| `starlette==0.47.3` | `CVE-2026-54283` (`PYSEC-2026-249`, `GHSA-82w8-qh3p-5jfq`) | Kerentanan pada Starlette sesuai advisory `PYSEC-2026-249`. | `1.3.1` |

---

## 2. Perbandingan dengan Lingkungan Python Lokal Terpasang (`pip-audit` global env)
Karena beberapa paket di `requirements.txt` (`torch`, `python-dotenv`, dll.) belum di-*pin* versinya, versi yang terpasang di mesin lokal berbeda dari versi terbaru yang diresolusi oleh `pip-audit -r requirements.txt`:

| Paket Terpasang | Versi Lokal | Advisory ID Terdeteksi | Versi Perbaikan Tersedia |
|---|---|---|---|
| `starlette` | `0.47.3` | `PYSEC-2026-1942`, `161`, `2281`, `2280`, `249`, `248` (6 CVE) | `0.49.1` – `1.3.1` |
| `torch` | `2.8.0` | `PYSEC-2025-206`, `204`, `203`, `193`, `194`, `195`, `PYSEC-2026-139` *(tanpa fix)*, `2286`, `1856` (9 advisory) | `2.9.0` – `2.13.0` (kecuali `PYSEC-2026-139`) |
| `python-dotenv` | `1.1.1` | `PYSEC-2026-2270` | `1.2.2` |
| `urllib3` | `2.4.0` | `PYSEC-2026-1997`, `1999`, `1998`, `1994`, `1996`, `141`, `4177`, `4175` (8 advisory) | `2.5.0` – `2.8.0` |
| `requests` | `2.32.5` | `PYSEC-2026-2275` | `2.33.0` |

*(Paket lain seperti `uvicorn 0.35.0`, `cryptography 50.0.2`, `passlib 1.9.5`, `bcrypt 5.0.0`, `pyserial 3.5`, `httpx 0.28.1`, `pytest 9.2.0`, `librosa`, `pygame 2.6.1`, `sounddevice`, `soundfile`, `av` tidak memiliki advisory pada `requirements.txt`.)*

---

## 3. Evaluasi Kompatibilitas & Rekomendasi
1. **Jangan auto-upgrade membabi buta:**
   * `fastapi==0.116.1` mensyaratkan `starlette<0.48.0,>=0.40.0`, sehingga upgrade `starlette` ke `>=1.3.1` harus disertai evaluasi upgrade `fastapi` dan uji regresi WebSocket (`/ws/pitch`, `/ws/midi`), CORS, serta `StaticFiles`.
   * Upgrade `torch` dari `2.8.0` ke `>=2.13.0` harus diuji kompatibilitasnya dengan `torchaudio`, `librosa`, `numpy`, dan pemuatan `models_saved/best_model_CRNN.pth` (`weights_only=True`).
2. **Locking & Virtualenv Terisolasi:** Gunakan *virtual environment* (`.venv`) khusus `RIMA_IFTER` dengan seluruh versi terkunci (`lockfile` / `requirements.txt` ter-pin) agar tidak tercampur paket global (`dash`, `jupyter_client`, `streamlit`, dll.).
3. **Mitigasi Sementara:** Server hanya bind `127.0.0.1` dan tidak memakai `HTTPEndpoint`; disarankan blokir outbound SMB (port 445) pada Windows Firewall untuk memitigasi `CVE-2026-48818`.
