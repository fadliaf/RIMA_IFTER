# Baseline Inventory — R.I.M.A. (Versi IFTER)

**Tanggal Baseline:** 5 Desember 2026  
**Sumber Snapshot:** `d:\Kuliah\KP\SORA_Angklung` (branch `production`)  
**Direktori Kerja IFTER:** `d:\Kuliah\KP\RIMA_IFTER`  
**Acuan Blueprint:** `security_docs/SECURITY_BLUEPRINT_RIMA_IFTER.md`

---

## 1. Inventaris Endpoint API & WebSocket (`src/api.py`)

Total teridentifikasi: **22 HTTP routes**, **2 WebSocket routes**, **1 StaticFiles mount**, dan **1 startup event**.

| No | Route | Metode | Baris | Kategori | Catatan Baseline |
|---|---|---|---|---|---|
| 1 | `/api/health` | `GET` | 507 | Publik / Health | Respons status backend |
| 2 | `/api/verify-pin` | `POST` | 813 | Auth Legacy | Verifikasi Bcrypt `.env`; belum ada rate limit/sesi |
| 3 | `/api/change-pin` | `POST` | 822 | Auth Legacy | Ubah PIN `.env`; belum ada rate limit/sesi |
| 4 | `/api/config-arduino` | `POST` | 840 | Admin / Hardware | PIN opsional; ubah `SERIAL_PORTS` dan `SIMULATION_MODE` |
| 5 | `/api/ports` | `GET` | 890 | Admin / Hardware | Mengekspos port COM & `hwid` secara publik |
| 6 | `/api/arduino/status` | `GET` | 906 | Status | Status koneksi 3 unit angklung |
| 7 | `/api/arduino/play` | `GET` | 933 | Kontrol Nada | Mutasi/aktuasi via `GET`; tanpa gateway/rate limit |
| 8 | `/api/arduino/play_chord` | `GET` | 940 | Kontrol Nada | Mutasi/aktuasi via `GET`; tanpa gateway/rate limit |
| 9 | `/api/arduino/play_multi` | `GET` | 954 | Kontrol Nada | Mutasi/aktuasi via `GET`; tanpa gateway/rate limit |
| 10 | `/api/songs` | `GET` | 1598 | Publik / Katalog | Daftar lagu dari folder `Songs/` |
| 11 | `/api/arduino/play_song_file` | `POST` | 1669 | Kontrol Lagu | Memutar partitur `.123` melalui `play_song_thread` |
| 12 | `/api/arduino/stop_song` | `GET` | 1722 | Kontrol Lagu | Menghentikan lagu via `GET`; mengirim nada `0` ke board 1 & 3 |
| 13 | `/api/arduino/playback_status` | `GET` | 1737 | Status | Status pemutaran lagu aktif |
| 14 | `/api/arduino/seek_song` | `POST` | 1742 | Kontrol Lagu | Menggeser posisi bar lagu |
| 15 | `/api/arduino/volume` | `POST` | 1758 | Volume / Power | Publik tanpa auth; mengirim raw command `P<durasi>` |
| 16 | `/api/record-and-classify` | `POST` | 1883 | AI / Audio | Rekam mikrofon + inferensi CRNN |
| 17 | `/api/classify-audio` | `POST` | 1937 | AI / Audio | Upload audio + inferensi CRNN |
| 18 | `/api/repeater/transcribe_vocal` | `POST` | 1989 | AI / Audio | Upload audio + transkripsi pitch |
| 19 | `/ws/pitch` | `WS` | 2052 | WebSocket | Pelacakan pitch vokal; tanpa cek origin |
| 20 | `/api/midi/devices` | `GET` | 2296 | MIDI | Daftar perangkat MIDI |
| 21 | `/api/midi/connect` | `POST` | 2325 | MIDI | Koneksi perangkat MIDI tanpa auth |
| 22 | `/api/midi/disconnect` | `POST` | 2357 | MIDI | Putus koneksi MIDI tanpa auth |
| 23 | `/api/midi/status` | `GET` | 2368 | MIDI | Status MIDI aktif |
| 24 | `/ws/midi` | `WS` | 2377 | WebSocket | Broadcast event MIDI; tanpa cek origin |
| 25 | `/` (`StaticFiles`) | `GET` | 2396 | Static | Menyajikan folder `public/` |
| 26 | `startup` | Event | 2145 | Lifecycle | Memanggil `init_midi()` |

---

## 2. Pemetaan Jalur Pengendalian Perangkat Keras

1. `get_arduino_connection(angklung_id)` (`src/api.py:690`): membuka `serial.Serial(port, BAUD_RATE, timeout=0.2)` hanya bila `SIMULATION_MODE == False` dan `HAS_SERIAL == True`.
2. `send_to_arduino(note_num, angklung_id, play_synth, wait_response)` (`src/api.py:727`):
   - `GET /api/arduino/play` (baris 937)
   - `GET /api/arduino/play_chord` (baris 951)
   - `GET /api/arduino/play_multi` (baris 962)
   - `play_song_thread()` (baris 1458, 1459, 1569, 1571, 1583, 1584)
   - `GET /api/arduino/stop_song` (baris 1730, 1731)
   - `midi_repeater_loop()` (baris 2189)
3. `send_raw_command_to_arduino(command_str, board_id)` (`src/api.py:791`):
   - `POST /api/arduino/volume` (baris 1807, 1808) mengirim perintah `P<duration_mel>` dan `P<duration_bass>`.

---

## 3. Ketidaksesuaian Blueprint vs. Kode Sumber Aktual

1. **Isolasi Versi KP:** Kode asli berada di `d:\Kuliah\KP\SORA_Angklung` (branch `production`). Salinan terpisah `d:\Kuliah\KP\RIMA_IFTER` dibuat untuk pengembangan keamanan IFTER.
2. **Lokasi Blueprint:** `security_docs/SECURITY_BLUEPRINT_RIMA_IFTER.md` belum ada di repo KP; disalin dari `Downloads` ke `RIMA_IFTER/security_docs/`.
3. **Polling & Auto-Write Frontend (`public/app.js`):**
   - Saat startup (`public/app.js:478-509`), browser mengirim `POST /api/midi/connect` dan `POST /api/arduino/volume`.
   - `checkConnections()` (`public/app.js:675-685`) berjalan setiap 6 detik dan mengirim `POST /api/config-arduino` membawa `simulation_mode` dari `localStorage` serta `sessionAdminPin`. Hal ini perlu dimigrasi di Tahap 2 agar polling publik tidak menimpa konfigurasi server.
4. **Dependensi (`requirements.txt`):** Belum di-*pin* versinya dan belum mencantumkan `cryptography`, `Authlib`, `pytest`, `httpx`, `bandit`, dan `pip-audit`.
5. **Konfigurasi Server (`src/api.py`):** Masih menggunakan `allow_origins=["*"]` (baris 112) dan `uvicorn.run(..., host="0.0.0.0", port=8000, reload=True)` (baris 2399).
