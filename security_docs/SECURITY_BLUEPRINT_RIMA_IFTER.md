# R.I.M.A. — Security Implementation Blueprint

**Proyek:** R.I.M.A. — Museum Sri Baduga  
**Lingkup:** versi IFTER/RIMA (pengembangan lanjutan, terpisah dari versi KP)  
**Versi dokumen:** 1.0 — 5 Desember 2026  
**Status:** rancangan implementasi; bukan laporan hasil pengujian atau sertifikasi keamanan.

## 1. Tujuan dan batasan

Memenuhi empat elemen keamanan UTS IFTER: (1) Threat Modeling STRIDE, (2) RBAC dan ABAC, (3) OAuth 2.0 dan OpenID Connect, serta (4) Encryption dan Audit Trail. Menjaga fitur edukasi dan permainan tetap dapat diakses pengunjung tanpa login, sementara konfigurasi operasional dan teknis dilindungi di backend. Melengkapi rancangan dengan pengujian fungsional, unit test, code review, SAST, SCA, DAST terkontrol, risk register, tindak lanjut temuan, dan dokumentasi Red Team/Blue Team.

Pengembangan tidak mencakup pembangunan ulang perangkat fisik atau perubahan pemetaan 48 kanal pengendalian. Dua Arduino Nano, IC 74HC595, ULN2803 dan motor DC yang sudah tersedia tetap digunakan. Firmware hanya diubah apabila pemeriksaan menunjukkan perlunya validasi atau mekanisme penghentian aman; perubahan tersebut wajib diuji secara terpisah. Tidak mengganggu versi KP/komputer museum yang sedang beroperasi. Pengujian keamanan dilakukan pada salinan IFTER dengan mode simulasi dan tanpa akses ke perangkat produksi.

### 1.1 Sumber internal dan keputusan desain

- [Proposal IFTER, BAB III Metode Pelaksanaan](https://drive.google.com/file/d/1HHT21qLGM5Gyj4K55bVBIX8b_Ry3f7A6/view): empat zona, matriks Guest/Operator/Admin, PIN, auto-lock 60 detik sebagai rancangan, kontrak API, rencana pengujian, kriteria keamanan dan privasi.
- [Folder IFTER/RIMA](https://drive.google.com/drive/folders/14_84r-qRrxUaQzVKuzR1NcZjPlhal_eL): baseline kode sumber yang ditinjau secara statis (`src/api.py`, `public/app.js`, `requirements.txt`, `start_kiosk.bat`, `.gitignore`). Nomor baris dalam dokumen merujuk pada snapshot yang ditinjau, bukan nomor permanen.
- `UTS IFTER ke 2_20262027.docx`, halaman 1: empat elemen wajib dan pengujian bersama tim lain. Header dokumen menyebut IFB-401 Manajemen Proyek; blueprint mengikuti persyaratan tertulis tanpa mengubah identitas mata kuliah.
- Keputusan baru yang diusulkan: Keycloak lokal, BFF (Backend for Frontend) pada FastAPI, sesi administratif server-side, SQLite untuk penyimpanan aplikasi, AES-256-GCM untuk data sensitif yang perlu dipersistenkan, HMAC-SHA256 untuk audit trail. Belum diterapkan. Penamaan peran `guest`, `operator`, `admin` mengikuti proposal. Hak konfigurasi COM/MIDI dan simulasi dipindahkan dari operator ke admin, sesuai pembahasan terbaru; perlu disetujui pengelola museum.

## 2. Baseline dan gap keamanan

| ID | Bukti baseline | Gap / kebutuhan perbaikan | Prioritas |
|---|---|---|---|
| G01 | `api.py` 10–51, 813–838: bcrypt, PIN hash dari `.env`, verifikasi dan perubahan PIN | PIN bersama tidak menunjukkan identitas individual; belum ada sesi server dan pembatasan percobaan yang terverifikasi | P0 |
| G02 | `api.py` 840–888: verifikasi PIN pada konfigurasi hanya ketika nilai PIN ada | Otorisasi wajib untuk setiap perubahan, termasuk perubahan mode simulasi | P0 |
| G03 | `api.py` 1758, 2325, 2357: endpoint volume dan koneksi MIDI | Belum ada dependency otorisasi per peran pada fungsi tersebut | P0 |
| G04 | `app.js` 902–920: `sessionAdminPin` menyimpan PIN di memori browser; konfigurasi dan alamat API pada localStorage | Hapus PIN dari state JS dan jangan mempercayai konfigurasi administratif dari browser | P0 |
| G05 | `app.js` 460–510, 650–695: scan port saat startup, auto-connect MIDI, inisialisasi volume dan sinkronisasi konfigurasi setiap 6 detik | Pindahkan inisialisasi dan reconnect ke backend; polling publik hanya membaca status. RBAC yang ditambahkan tanpa migrasi ini akan mengganggu fungsi publik | P0 |
| G06 | `api.py` 111–116, 2399; `start_kiosk.bat`: CORS wildcard, bind 0.0.0.0, reload, HTTP | Same-origin HTTPS/WSS; batasi listener ke loopback; nonaktifkan reload pada deployment | P0 |
| G07 | `api.py` 1669 dst.: cek lokasi file menggunakan awalan string path | Gunakan katalog ID lagu yang diizinkan, canonical path containment dan validasi ekstensi | P1 |
| G08 | `api.py` 2052–2144, 2377–2396: koneksi WebSocket, pitch queue, MIDI | Validasi origin, pembatasan koneksi, antrean terbatas, cleanup saat disconnect dan policy pada setiap aksi fisik | P1 |
| G09 | `api.py` 727–811, 933–980: beberapa jalur pengiriman nada dan perintah raw | Validasi kanal/nada, pembatasan beban dan pemeriksaan kondisi terpusat sebelum semua pengiriman serial | P0 |
| G10 | `api.py`: print log; `.gitignore` mengecualikan `.env` | Audit persisten, identitas aktor, proteksi integritas, pengelolaan kunci dan pencatatan penolakan | P1 |
| G11 | Proposal: tiga peran, PIN, auto-lock, empat zona, privasi audio | Dokumentasi bukan bukti penegakan role atau auto-lock. Implementasikan dan uji. Tidak ada OIDC atau enkripsi at rest yang ditemukan pada file utama | P0 |
| G12 | `start_kiosk.bat`: Chrome --kiosk | Mode kios bukan isolasi OS. Perlu akun OS terbatas dan pengujian konfigurasi perangkat | P1 |

P0 = wajib diselesaikan sebelum demo terintegrasi; P1 = wajib sebelum rilis kandidat. Penilaian ini bersifat awal, bukan hasil penetration testing.

## 3. Aktor, aset dan arsitektur target

### 3.1 Aktor dan entitas

| Entitas | Jenis | Hak/tanggung jawab |
|---|---|---|
| Guest (pengunjung) | Manusia, anonim | Pustaka lagu, piano virtual/MIDI, Repeater, deteksi tujuh kelas sapaan, game not angka, edukasi, NYAI. Tidak perlu akun. |
| Operator museum | Manusia, akun individual | Fitur publik, panel operasional, volume dalam batas aman, status perangkat, penghentian operasional. |
| Admin/teknisi IT | Manusia, akun individual | Hak operator, konfigurasi port/MIDI/simulasi, pengelolaan kredensial sesuai kewenangan, audit dan pemeliharaan. |
| Tim penguji | Manusia, akun uji | Tidak menjadi role produksi; akses sesuai akun pengujian dan izin tertulis pada lingkungan simulasi. |
| Chrome Kiosk | Proses klien | Menampilkan UI; bukan sumber otoritas role, sesi, kondisi robot atau konfigurasi. |
| FastAPI | Proses server/BFF/resource server | Autentikasi sesi, policy enforcement, API, WebSocket, AI, kontrol serial dan audit. |
| Keycloak lokal | Identity Provider/Authorization Server | Akun, peran, OIDC, token, sesi IdP dan event autentikasi. |
| Mikrofon, keyboard MIDI, Arduino Nano 1/2 | Perangkat | Masukan atau eksekusi perintah terbatas. Tidak diberi role manusia. |
| Web Speech API | Layanan browser, mungkin eksternal | NYAI menggunakan perintah statis dan sintesis suara; bukan LLM. Aliran keluar audio perlu ditinjau. |

Aktor tunanetra/tunadaksa memiliki kewenangan Guest yang sama; aksesibilitas tidak boleh dikurangi karena penambahan security. Akun pengelola IdP/OS dipisahkan dari hak admin aplikasi; admin aplikasi tidak otomatis memiliki hak administrator Windows atau realm administrator Keycloak.

### 3.2 Aset

| ID | Aset | Sasaran perlindungan |
|---|---|---|
| A01 | Identitas akun, kredensial, sesi, token | Kerahasiaan, integritas |
| A02 | Kunci TLS, AES, HMAC, rahasia OIDC | Kerahasiaan, integritas, ketersediaan |
| A03 | Konfigurasi port, volume, simulasi, MIDI, kebijakan | Integritas, ketersediaan; kerahasiaan bila sensitif |
| A04 | Partitur .123, model AI, kode program | Integritas, ketersediaan |
| A05 | Audio pengunjung dan hasil transkripsi | Privasi, minimisasi data |
| A06 | Audit trail | Integritas, keterlacakan, akses terbatas |
| A07 | 48 kanal, motor DC, Arduino dan koneksi serial | Keselamatan operasional, integritas perintah, ketersediaan |
| A08 | Layanan publik dan NYAI | Ketersediaan dan aksesibilitas |

### 3.3 DFD tingkat 1 (rancangan target)

Diagram mempertahankan empat zona dari proposal. Garis antar zona menunjukkan batas kepercayaan; label Protected bukan bukti bahwa zona telah aman. Jika diagram dipakai dalam dokumen laporan, gunakan placeholder **[DFD keamanan R.I.M.A. — empat zona, IdP, penyimpanan, dan batas kepercayaan]**. Diagram ini adalah DFD/arsitektur, bukan flowchart sehingga tidak membutuhkan terminator.

```mermaid
flowchart TB
  subgraph Z1[Public Zone - Untrusted]
    G[Guest]
    O[Operator]
    A[Admin]
    M[Microphone / MIDI]
  end
  subgraph Z2[Client Zone - Kiosk]
    UI[Chrome Kiosk / Web UI]
    VO[Web Speech API / NYAI]
  end
  subgraph Z3[Backend Zone - Local host]
    B[FastAPI BFF / Session]
    IDP[Keycloak OIDC]
    P[RBAC + ABAC Policy]
    E[Music / AI / MIDI Engine]
    H[Hardware Safety Gateway]
    D1[(Encrypted config / session store)]
    D2[(Audit SQLite)]
    D3[(Songs / AI models)]
    D4[(IdP database)]
  end
  subgraph Z4[Hardware Zone]
    U1[Arduino Nano 1 - 32 channels]
    U2[Arduino Nano 2 - 16 channels]
    R[74HC595 / ULN2803 / DC motors]
  end
  G --> UI
  O --> UI
  A --> UI
  M --> UI
  M --> E
  UI <--> VO
  UI <-->|HTTPS / WSS - TB2| B
  UI <-->|HTTPS login redirect - TB3| IDP
  B <-->|Code exchange / JWKS| IDP
  IDP <--> D4
  B --> P
  P --> E
  P --> H
  E --> H
  B <--> D1
  B --> D2
  P --> D2
  E --> D3
  H -->|USB serial - TB4| U1
  H -->|USB serial - TB4| U2
  U1 --> R
  U2 --> R
```

| Boundary | Aliran data | Kontrol yang direncanakan |
|---|---|---|
| TB1 Public → Client/Backend | Sentuhan, MIDI, audio | Validasi, batas ukuran/frekuensi, tidak mempercayai input pengguna/perangkat |
| TB2 Client → FastAPI | HTTP API, WebSocket, cookie | TLS/WSS, origin, sesi, CSRF, RBAC/ABAC, schema |
| TB3 Browser/FastAPI → IdP | Login, code, token, JWKS | HTTPS, redirect allowlist, state, nonce, PKCE, validasi token |
| TB4 Backend → Hardware | Serial USB, perintah nada/power | Gateway tunggal, validasi, lock, queue terbatas, fail-safe, penghentian |
| TB5 Backend → Data store | Konfigurasi, sesi, model, log | ACL OS, AEAD, transaksi, HMAC chain, backup |
| TB6 Browser → layanan suara (jika ada) | Audio/hasil recognition | Persetujuan/indikator mikrofon, kebijakan privasi, tidak mengirim kredensial atau audio ke audit; verifikasi perilaku browser |

## 4. Elemen 1 — Threat Modeling (STRIDE)

### 4.1 Risk register awal

Skala usulan likelihood (L) dan impact (I) masing-masing 1–3: rendah, sedang, tinggi. Skor L×I: 1–2 rendah, 3–4 sedang, 6–9 tinggi. Skor awal bersifat penilaian desain, bukan probabilitas hasil pengujian; risiko residual diisi setelah uji. Semua kategori STRIDE ditinjau untuk setiap proses dan boundary, dengan justifikasi N/A apabila tidak relevan.

| ID | STRIDE | Boundary/aset | Ancaman | L×I | Mitigasi dan lokasi target | Bukti uji |
|---|---|---|---|---|---|---|
| S01 | S | TB2/3 A01 | Identitas petugas dipalsukan atau PIN bersama disalahgunakan | 3×3=9 | OIDC individual, server session, rate limit, lock; `authentication.py` | T01–T05 |
| S02 | S | TB1/4 A07 | Perangkat MIDI/serial yang tidak diotorisasi | 2×3=6 | Allowlist perangkat, pemetaan board tervalidasi, ACL OS; gateway | T10, T16 |
| T01 | T | TB2 A03 | Konfigurasi port atau mode simulasi berubah tanpa kewenangan | 3×3=9 | RBAC, ABAC idle, schema, CSRF; `authorization.py`, `policies.py` | T06–T10 |
| T02 | T | TB5 A03/04 | Konfigurasi atau partitur diubah secara tidak sah | 2×3=6 | AES-GCM untuk data sensitif, ACL, katalog lagu, manifest integritas | T14, T15 |
| T03 | T | TB4 A07 | Input nada/power tidak valid atau perubahan saat robot aktif | 3×3=9 | Gateway, batas perangkat, validasi firmware, interlock | T10, T16–T18 |
| R01 | R | TB2/3 A06 | Perubahan sistem tidak dapat dikaitkan ke pengguna | 3×2=6 | Audit berdasarkan `sub` OIDC, event IdP, request ID | T19 |
| R02 | R/T | TB5 A06 | Log diedit, dihapus atau urutannya berubah | 2×3=6 | HMAC chaining, checkpoint eksternal terlindung | T20 |
| I01 | I | TB2/3 A01/02 | Kredensial atau token terbaca selama transmisi/penyimpanan | 2×3=6 | TLS, server-side token, key separation, no-store, cookie flags | T03, T12–T14 |
| I02 | I | TB1/6 A05 | Audio pengunjung disimpan atau dikirim tanpa pemahaman pengguna | 2×3=6 | Minimisasi, indikator mikrofon, verifikasi layanan browser | T21 |
| I03 | I | TB2/5 A03/04 | Akses file internal atau status teknis berlebihan | 2×2=4 | Katalog lagu, path containment, response minimization | T09, T15 |
| D01 | D | TB2 A08 | Beban login/audio/WS berlebihan | 3×2=6 | Rate limit, upload cap, timeout, koneksi terbatas, bounded queue | T05, T11 |
| D02 | D | TB4 A07 | Aktivasi motor berulang atau koneksi serial terputus | 2×3=6 | Budget aktuasi aman, watchdog jika didukung, stop, reconnect terkendali | T16–T18 |
| D03 | D | TB3/5 A08 | IdP atau disk audit tidak tersedia | 2×2=4 | Guest tetap berjalan aman; aksi administratif gagal tertutup; alert | T22 |
| E01 | E | TB2 A03 | Guest/operator memperoleh hak admin melalui API/WS | 3×3=9 | Deny by default, dependency semua route, role dari token tervalidasi | T06–T09 |
| E02 | E | TB1/2 A01 | Sesi admin tertinggal pada kios publik | 3×3=9 | Idle lock server 60 detik, logout IdP, reauth, CSRF | T04, T07 |
| E03 | E | TB1 A02 | Pengunjung keluar dari Chrome ke OS | 2×3=6 | Akun OS terbatas, kebijakan kiosk, pembatasan USB fisik yang tidak mengganggu MIDI | T23 |

### 4.2 Review per zona

| Zona/proses | S | T | R | I | D | E |
|---|---|---|---|---|---|---|
| Public/input | S02 | T03 | R01* | I02 | D01/D02 | E03 |
| Chrome Kiosk | S01 | T01 | R01 | I01/I02 | D01 | E02/E03 |
| FastAPI/API/WS/AI | S01 | T01/T03 | R01 | I01/I03 | D01 | E01 |
| Keycloak | S01 | T01 | R01 | I01 | D03 | E01/E02 |
| Store/file/audit | S01** | T02/R02 | R02 | I01/I03 | D03 | E01 |
| Serial/Arduino | S02 | T03 | R01* | N/A*** | D02 | E01/E03 |

\* Atribusi Guest hanya sebagai sesi/perangkat anonim; tidak dapat membuktikan identitas individu.  
\** Ancaman identitas pada akses proses/store, bukan database menyamar sebagai manusia.  
\*** Kerahasiaan isi perintah nada bukan tujuan utama; jika kredensial atau data pribadi ditambahkan ke protokol, review ulang.

**Tahapan:** (1) konfirmasi DFD dan inventaris route; (2) walkthrough setiap boundary; (3) setujui skor risiko dan PIC; (4) tautkan setiap mitigasi ke issue/commit; (5) uji dan catat bukti; (6) hitung risiko residual, catat penerimaan oleh penanggung jawab, review ulang saat arsitektur berubah.

## 5. Elemen 2 — RBAC dan ABAC

### 5.1 Matriks RBAC target

| Aksi | Guest | Operator | Admin |
|---|:---:|:---:|:---:|
| Fitur publik/NYAI/edukasi/game/piano | Ya | Ya | Ya |
| Play/seek/stop lagu biasa | Ya | Ya | Ya |
| Status publik tanpa detail port/HWID | Ya | Ya | Ya |
| Panel operasional, status detail | Tidak | Ya | Ya |
| Pengaturan volume dalam batas operator | Tidak | Ya | Ya |
| Stop operasional (latch) | Tidak | Ya | Ya |
| Resume setelah stop operasional | Tidak | Ya* | Ya* |
| Scan/ubah port Arduino dan konfigurasi MIDI | Tidak | Tidak | Ya* |
| Ubah mode simulasi/konfigurasi teknis/power limit | Tidak | Tidak | Ya* |
| Lihat/ekspor/verifikasi audit trail | Tidak | Tidak | Ya |
| Pemeliharaan lagu/model AI | Tidak | Tidak | Ya* |
| Kelola akun/peran | Tidak | Tidak | Admin IdP terpisah** |
| Keluar dari lingkungan kios | Tidak | Sesuai SOP OS | Sesuai SOP OS |

\* Tetap tunduk pada ABAC.  
\** Jika fitur pengelolaan akun di aplikasi tidak dibangun, lakukan melalui konsol Keycloak yang hanya dapat diakses pengelola IdP. Jangan memberi `realm-admin` kepada semua admin aplikasi. Pembaruan lagu/model dapat dilakukan melalui SOP pemeliharaan lokal; tidak perlu menambah endpoint upload model untuk UTS.

### 5.2 Inventaris route dan kebijakan target

Nama dan metode awal berasal dari snapshot `src/api.py`; kolom target merupakan rancangan. Seluruh route baru wajib memiliki deklarasi kebijakan eksplisit; unknown role ditolak. Aksi tulis dipindahkan ke POST/PATCH; frontend dimigrasikan bersamaan. Jangan menyisakan route GET mutasi tanpa proteksi.

| Route baseline | Metode awal | Hak target | Perubahan |
|---|---|---|---|
| `/api/health`, `/api/songs` | GET | Guest | Respons minimal, katalog lagu |
| `/api/arduino/status`, `/api/midi/status`, `/api/arduino/playback_status` | GET | Guest | Ringkas status publik; detail teknis dipisah ke endpoint operator/admin |
| `/api/arduino/play`, `/api/arduino/play_chord`, `/api/arduino/play_multi` | GET | Guest | POST, schema, same-origin, safety gateway, batas beban |
| `/api/arduino/play_song_file`, `/api/arduino/seek_song` | POST | Guest | ID lagu yang valid, pembatasan frekuensi, safety gateway |
| `/api/arduino/stop_song` | GET | Guest | POST, penghentian biasa; selalu dapat berhenti meski jam tutup |
| `/api/record-and-classify`, `/api/classify-audio`, `/api/repeater/transcribe_vocal` | POST | Guest | Batas audio, ukuran, durasi, concurrency, validasi, privasi |
| `/ws/pitch`, `/ws/midi` | WS | Guest | Origin allowlist, pembatasan sesi/koneksi dan aksi, pesan terstruktur |
| `/api/arduino/volume` | POST | Operator/Admin | Field allowlist per role; volume operasi terpisah dari perubahan limit teknis |
| `/api/ports`, `/api/midi/devices` | GET | Admin | Tidak menampilkan HWID/port kepada Guest |
| `/api/config-arduino` | POST | Admin | Hapus PIN opsional, validasi sesi/role/idle/local, validasi dua board |
| `/api/midi/connect`, `/api/midi/disconnect` | POST | Admin | Sesi, role, idle, allowlist; reconnect otomatis dilakukan internal oleh backend |
| `/api/verify-pin`, `/api/change-pin` | POST | Pensiunkan | Ganti OIDC; jika PIN dipertahankan, hanya step-up setelah OIDC dan tidak memberi role |
| Static mount `/` | GET | Guest | Hanya folder public; jangan expose data, `.env`, model atau log |
| `/api/auth/login`, `/api/auth/callback`, `/api/auth/session`, `/api/auth/logout` | Baru | Sesuai flow | Login/callback terkontrol, session read minimal, logout POST+CSRF |
| `/api/operator/emergency-stop`, `/api/operator/resume` | Baru | Operator/Admin | Stop tidak dibatasi jam/idle; resume membutuhkan kondisi aman dan sesi valid |
| `/api/admin/audit`, `/api/admin/audit/export`, `/api/admin/audit/verify` | Baru | Admin | Paginasi, filter allowlist, audit ekspor, reauth untuk ekspor jika ditetapkan |

### 5.3 Kebijakan ABAC target

- Subject: `sub`, role, sesi aktif, `auth_time`/level autentikasi yang terverifikasi.
- Resource/action: jenis endpoint, konfigurasi, board, operasi read/write/stop/resume.
- Environment: alamat peer yang tervalidasi, status robot, waktu lokal Asia/Jakarta, mode simulasi, interlock, kondisi koneksi.
- Semua atribut bersumber dari backend/IdP; nilai role, jam, kondisi robot, atau IP yang dikirim browser tidak dipercaya. Jangan mempercayai `X-Forwarded-For` dari klien; konfigurasi trusted proxy eksplisit bila digunakan.

| Policy | Aturan | Penolakan |
|---|---|---|
| P01 | Aksi konfigurasi port/MIDI/simulasi: admin + sesi aktif + peer loopback/allowlist + robot idle (termasuk playback, Repeater, MIDI aktif, queue/in-flight) | 401 tanpa sesi, 403 policy, 409 konflik keadaan |
| P02 | Volume operator: operator/admin + sesi aktif + nilai dalam batas aman server; perubahan limit teknis hanya admin saat idle | 401/403/422/409 |
| P03 | Pemutaran fisik semua jalur: izin aksi + jam operasional + mode fisik diizinkan + tidak emergency latch + board siap + batas aktuasi | 403/409/429/503 sesuai sebab; UI menjelaskan |
| P04 | Stop biasa dan penghentian darurat tidak terhalang jam, idle atau kuota play; stop operasional operator/admin; jalur penghentian fisik/SOP tetap tersedia meski IdP gagal | Stop jalur yang sah selalu diprioritaskan |
| P05 | Resume: operator/admin + autentikasi valid + kondisi perangkat aman + konfirmasi; tidak auto-resume setelah crash/reconnect | 403/409 |
| P06 | Perubahan kredensial, role, ekspor audit sensitif: admin berwenang + autentikasi ulang yang masih segar | 401/403 |
| P07 | Lingkungan test: mode simulasi terkunci oleh konfigurasi server; tidak dapat diubah menjadi fisik melalui request | 403 |

Status 401 = identitas administratif tidak ada/tidak valid; 403 = izin tidak cukup; 409 = konflik keadaan; 422 = input tidak valid; 429 = pembatasan; 503 = dependensi tidak tersedia. Jam museum, rentang jaringan, batas duty cycle, durasi pulse, jumlah aktuasi dan nilai volume harus dikonfirmasi; jangan mengarang angka aman motor. Kebijakan diuji dengan clock/mock hardware. Pemeriksaan state dan perubahan konfigurasi dilakukan dalam critical section yang sama agar tidak terjadi race condition.

### 5.4 Tahapan implementasi

1. Inventaris semua HTTP/WS handler, startup task, thread MIDI, Repeater dan pemanggilan `send_to_arduino`/`send_raw_command_to_arduino`.
2. Pisahkan router public/operator/admin dan policy dependency FastAPI. Gunakan rule deny-by-default untuk route tanpa klasifikasi; endpoint publik dinyatakan eksplisit.
3. Implementasi `Principal`, `Action`, `Resource`, `Context`, `Decision` dalam modul policy. Validasi role/sesi dari OIDC/BFF; identitas anonim default Guest hanya pada route publik.
4. Pindahkan state konfigurasi ke server. Hilangkan `sessionAdminPin`, konfigurasi API host yang dapat diedit, dan pengiriman konfigurasi berkala dari frontend. Gunakan relative URL/same-origin. Pindahkan auto-connect MIDI/volume startup ke lifecycle backend dari konfigurasi tervalidasi. Polling enam detik hanya membaca status.
5. Implementasikan gateway kontrol fisik tunggal. Semua jalur API, scheduler partitur, MIDI dan Repeater harus melewati pemeriksaan yang sama. Jangan menjadikan route API satu-satunya enforcement point. Batasi queue, perintah, kanal dan durasi menurut batas tervalidasi; hentikan dan kosongkan antrean secara aman pada emergency latch. Verifikasi perilaku perintah reset firmware (bukan mengasumsikan reset pasti mematikan motor).
6. Pisahkan pengaturan operasional/teknis di UI. UI menggunakan `/api/auth/session` hanya untuk rendering; backend tetap memutuskan izin. Tampilkan kesalahan akses secara aksesibel.
7. Uji regresi seluruh fitur Guest, termasuk NYAI dan keyboard MIDI; uji semua role positif/negatif pada API, bukan hanya klik UI.

## 6. Elemen 3 — OAuth 2.0 dan OpenID Connect

### 6.1 Pilihan arsitektur

Keycloak lokal sebagai IdP/Authorization Server; FastAPI sebagai confidential OIDC client (BFF) dan resource server. Gunakan library OIDC/JWT yang telah diuji (misalnya Authlib dan library JOSE yang sesuai), bukan implementasi protokol/kriptografi sendiri. Browser hanya memegang cookie sesi opaque; token berada di backend. Tidak menggunakan Resource Owner Password Credentials, implicit grant atau Client Credentials untuk login manusia. Client Credentials hanya opsional bila kelak ada kebutuhan machine-to-machine terpisah. [RFC 9700](https://www.rfc-editor.org/rfc/rfc9700.html) mendukung keputusan tersebut.

### 6.2 Konfigurasi IdP yang diusulkan

| Item | Nilai awal usulan |
|---|---|
| Realm | `rima` |
| OIDC client | `rima-kiosk-bff`, confidential |
| API audience | `rima-api` (konfigurasi audience mapper dan role mapper yang sesuai) |
| Grant | Authorization Code, PKCE S256 wajib |
| Scope | `openid` dan scope minimal yang dibutuhkan, role claim yang disepakati |
| Redirect URI | `https://localhost:8443/api/auth/callback` (contoh; exact match) |
| IdP issuer | `https://localhost:9443/realms/rima` (contoh; konsisten dengan metadata dan TLS) |
| Akun | Satu akun untuk setiap operator/admin, bukan akun bersama; Guest tanpa akun |
| Access token lifetime | Usulan 5 menit, disesuaikan hasil pengujian |
| Idle lock aplikasi | 60 detik sejak interaksi administratif yang sah sesuai proposal; background polling tidak memperpanjang |
| Absolute session | Usulan 15 menit; refresh hanya selama sesi aktif, tidak melampaui absolute timeout |
| Direct access grants / implicit | Dinonaktifkan |

Port/host contoh adalah target, bukan konfigurasi yang sudah ada. Jalankan Keycloak pada mode deployment yang sesuai, bukan `start-dev` untuk museum. Database IdP persisten dan dicadangkan; pilih distribusi dan versi yang didukung, kunci dependensi setelah uji di Windows. Docker bukan syarat; semua installer/artefak perlu disiapkan sebelum offline. Operasi inti lokal tidak boleh membutuhkan internet, tetapi NYAI mungkin tetap membutuhkan layanan browser eksternal.

### 6.3 Alur login dan otorisasi

```mermaid
flowchart TD
  A([Mulai]) --> B[/Pilih panel operasional atau teknis/]
  B --> C[BFF membuat state, nonce, PKCE dan redirect]
  C --> D[/Masukkan kredensial pada halaman IdP/]
  D --> E{Identitas valid?}
  E -- Tidak --> F[Catat penolakan di IdP]
  F --> G[/Tampilkan pesan gagal/]
  G --> Z([Selesai])
  E -- Ya --> H[BFF menerima code dan memvalidasi state]
  H --> I[Tukar code dengan token melalui TLS]
  I --> J{Token dan nonce valid?}
  J -- Tidak --> K[Batalkan sesi dan catat kegagalan]
  K --> G
  J -- Ya --> L[Buat sesi server-side dan cookie aman]
  L --> M[/Masukan aksi administratif/]
  M --> N[Validasi sesi, RBAC, ABAC dan CSRF]
  N --> O{Aksi diizinkan?}
  O -- Tidak --> P[Catat penolakan]
  P --> Q[/Tampilkan penolakan/]
  O -- Ya --> R[Jalankan aksi dan catat hasil]
  R --> S[/Tampilkan hasil/]
  Q --> T{Logout atau sesi berakhir?}
  S --> T
  T -- Tidak --> M
  T -- Ya --> U[Hapus sesi dan logout IdP]
  U --> V[/Kembali ke mode publik/]
  V --> Z
```

### 6.4 Tahapan implementasi

1. Siapkan sertifikat lokal terpercaya untuk aplikasi dan IdP; konfigurasi realm, client, audience, role dan akun individual. Aktifkan logging event login/gagal/logout IdP dan proteksi brute-force.
2. Discovery melalui `.../realms/rima/.well-known/openid-configuration`; gunakan endpoint authorization/token/userinfo/JWKS dari metadata yang diizinkan. Jangan membuat tiruan endpoint standar di FastAPI.
3. Login route membangkitkan state, nonce, dan code verifier acak; simpan sementara server-side, berumur pendek dan sekali pakai. Redirect browser ke IdP. Callback memvalidasi state, menukar authorization code menggunakan PKCE, memvalidasi ID token (signature, issuer, audience, expiry, nonce) serta access token (signature, issuer, audience API, expiry, nbf jika ada, scope/role dan tipe yang sesuai). Gunakan algoritma allowlist, JWKS cache terbatas, rotasi kunci yang sah. Tidak menerima ID token sebagai access token.
4. Simpan token/refresh token hanya dalam sesi server-side; cookie opaque menggunakan `HttpOnly`, `Secure`, `SameSite=Lax`, path yang sesuai (prefer `__Host-` bila memenuhi syarat). Rotasi ID sesi saat login; simpan hash ID sesi, batasi TTL, jangan menyimpan token di localStorage/sessionStorage atau URL. Session store bisa in-memory untuk demo satu worker (restart logout semua); jika persisten, enkripsi token dengan AES-GCM.
5. Setiap aksi administratif melalui BFF memeriksa sesi dan access token yang valid. Jangan menyediakan jalur publik alternatif yang langsung memanggil fungsi admin. Mutasi cookie-auth membutuhkan CSRF token dan pemeriksaan Origin; WebSocket wajib cek origin dan revalidasi jika mempunyai akses privat. Logout menghapus sesi lokal, mengakhiri sesi IdP/revoke refresh token bila didukung; jika IdP tidak tersedia, sesi lokal tetap dibatalkan dan login baru perlu autentikasi ulang.
6. Auto-lock 60 detik diterapkan server-side; UI menutup panel dan membersihkan data sensitif. Polling status dan refresh token tidak dihitung sebagai interaksi petugas. Wajib reauth ketika kembali dari timeout, termasuk mencegah silent SSO pada kios bersama. Gunakan `Cache-Control: no-store` pada auth/admin, hindari caching service worker untuk route tersebut.
7. PIN lama dipensiunkan dari alur login, verifikasi dan perubahan PIN. Jika museum meminta PIN sebagai step-up, buat fitur terpisah setelah sesi OIDC, hash bcrypt, rate limit dan audit; tidak pernah berfungsi sebagai pemberi hak admin. Untuk tahap UTS, cukup gunakan OIDC + reauth agar tidak menambah mekanisme kredensial yang tak diperlukan.
8. Uji autentikasi saat jaringan internet terputus; IdP down harus membuat fungsi administrasi gagal aman tanpa mematikan fungsi Guest yang tidak bergantung pada IdP.

## 7. Elemen 4 — Encryption dan Audit Trail

### 7.1 Encryption in transit

- Gunakan CA lokal tepercaya dan sertifikat dengan SAN sesuai hostname/IP yang dipakai. Lindungi private key; distribusi CA hanya ke komputer yang diizinkan. Tidak menonaktifkan verifikasi TLS pada browser atau library Python.
- Uvicorn bind loopback `127.0.0.1`, tanpa reload; endpoint contoh `https://localhost:8443`. Keycloak lokal pada origin berbeda dengan HTTPS, misalnya `https://localhost:9443`. Sesuaikan firewall Windows; tidak mengekspos IdP/API ke LAN bila tidak diperlukan. Jika LAN dibutuhkan, gunakan reverse proxy/TLS, allowlist dan trusted proxy yang benar.
- Same-origin API dan WSS dengan URL turunan `location.origin`/protocol; hilangkan wildcard CORS dan konfigurasi host yang dapat diubah browser. CORS bukan mekanisme otorisasi.
- Perbarui `start_kiosk.bat` agar memastikan IdP/backend sehat sebelum membuka Chrome pada HTTPS. Jangan memakai fixed delay sebagai bukti readiness. Pisahkan mode development dan deployment.
- TLS melindungi transport browser-server/IdP; bukan klaim bahwa USB serial Arduino dienkripsi. Lindungi jalur serial melalui akses fisik/OS dan validasi gateway.

### 7.2 Encryption at rest dan pengelolaan rahasia

| Jenis data | Mekanisme |
|---|---|
| Password IdP | Mekanisme hashing bawaan Keycloak dengan kebijakan kuat; bukan AES |
| PIN legacy (jika masih dibutuhkan) | bcrypt; tidak menyimpan PIN plaintext |
| Token/sesi yang dipersistenkan dan cadangan konfigurasi sensitif | AES-256-GCM, kunci 32 byte, nonce unik 12 byte per enkripsi pada kunci yang sama, AAD record ID/schema version |
| Rahasia OIDC dan kunci AES/HMAC/TLS | Kunci terpisah, file/secret store dengan ACL Windows untuk service account; tidak dimasukkan ke git atau disimpan bersama ciphertext backup tanpa proteksi |
| Port COM dan konfigurasi umum | Integritas, validasi dan ACL; enkripsi seluruh config boleh digunakan untuk konsistensi namun bukan karena port dianggap rahasia |
| Lagu, model dan materi edukasi | ACL, manifest integritas dan backup; tidak perlu enkripsi hanya untuk memenuhi syarat |
| Audio pengunjung | Tidak dipersistenkan secara default; verifikasi perilaku sementara masing-masing fitur dan browser |

Fernet tidak identik dengan AES-256; gunakan `cryptography.hazmat.primitives.ciphers.aead.AESGCM` untuk pilihan AES-256-GCM. Generate kunci secara kriptografis, simpan dengan `key_id`, format envelope versi + nonce + ciphertext/tag + metadata AAD; jangan gunakan ulang nonce dengan kunci sama. Jangan log kunci/token. Uji perubahan ciphertext, kunci salah dan rotasi; gagal dekripsi harus menolak data, bukan fallback plaintext. Backup dan recovery key diuji di lingkungan test. Bila kunci hilang, jangan membuat kunci baru diam-diam dan menimpa data yang belum dipulihkan.

### 7.3 Audit Trail

Gunakan SQLite lokal (`data/audit.db`) dengan transaksi, parameterized query, append-only pada level aplikasi, ACL OS dan serialisasi penulisan. Tabel `audit_events` berisi:

| Field | Keterangan |
|---|---|
| `seq`, `event_id`, `timestamp_utc` | Urutan, ID unik, waktu ISO-8601 UTC |
| `request_id`, `actor_id`, `role` | Korelasi request, `sub` IdP atau `anonymous`/service principal, role |
| `action`, `resource`, `endpoint`, `client_ip` | Jenis aksi, target, endpoint, peer tervalidasi |
| `outcome`, `reason_code`, `policy_id` | Success/denied/failure, alasan terstruktur, kebijakan |
| `details` | Field yang berubah dan nilai yang telah disanitasi; tanpa rahasia |
| `key_id`, `previous_mac`, `current_mac` | Identitas kunci dan HMAC rantai |

Catat login sukses/gagal (kegagalan kredensial terjadi di Keycloak, ambil event IdP melalui mekanisme read-only yang disetujui), logout, idle lock, 401/403, perubahan role/akun yang tersedia dalam event IdP, konfigurasi, volume, mode simulasi, MIDI, emergency stop/resume, rotasi kunci dan ekspor/verifikasi audit. Event anonim tidak membuktikan identitas personal. Hindari log setiap nada, audio, PIN, password, cookie, authorization code, access/refresh/ID token, atau seluruh request body. Sanitasi string/CRLF dan batasi panjang metadata.

**Integritas:** serialisasi canonical JSON field audit (tanpa MAC saat ini), gunakan HMAC-SHA256 dengan kunci audit terpisah atas versi, urutan, previous MAC dan isi record. Penulisan record dan update head dilakukan atomik dalam transaksi. Verifikasi urutan, MAC dan checkpoint terpercaya; simpan checkpoint berkala di lokasi terpisah yang tidak dapat ditulis oleh akun layanan biasa, misalnya ekspor bertanda tangan yang disimpan pengelola. Rantai tanpa checkpoint tidak cukup mendeteksi penghapusan ujung log. HMAC chain bersifat tamper-evident, bukan tamper-proof; penyerang yang menguasai host dan kunci tetap merupakan risiko residual. Rotasi key mempertahankan key lama yang diperlukan verifikasi dalam penyimpanan aman.

**Kegagalan audit:** tolak perubahan administratif non-darurat apabila audit tidak dapat ditulis; tampilkan peringatan. Jangan memblokir penghentian motor karena audit disk gagal. Catat upaya/hasil aksi secara andal, bedakan tindakan yang gagal setelah dimulai; tindakan hardware dan commit DB tidak bisa dianggap transaksi atomik tunggal. Tetapkan retensi (misalnya usulan 30 hari, konfirmasi museum), ekspor arsip/checkpoint dan pembatasan akses. Hindari spreadsheet formula injection ketika ekspor CSV; JSONL terstruktur merupakan alternatif.

**UI admin:** tabel waktu, aktor, role, aksi, hasil, reason; filter/paginasi; tombol verifikasi integritas dan ekspor. Hanya admin berwenang; akses ekspor juga dicatat. [PLACEHOLDER: tangkapan layar audit trail setelah implementasi dan pengujian dengan data dummy].

## 8. Hardening dan keamanan fisik

- Gunakan akun Windows kiosk non-admin, batasi akses OS/desktop sesuai kemampuan edisi Windows, kebijakan browser dan izin file. Kiosk mode bukan sandbox OS; validasi konfigurasi aktual. Keyboard MIDI tetap didukung; pengamanan port USB tidak boleh mengganggu Arduino dan MIDI sah.
- Terapkan validasi schema ketat (Pydantic), reject extra fields untuk operasi sensitif, batas payload dan tipe audio, batas durasi, concurrent inference dan WebSocket; bounded queue serta cleanup mikrofon. Parameter rate limit adalah konfigurasi awal yang harus dituning terhadap penggunaan musik real-time, bukan angka aman perangkat fisik. Prioritaskan stop.
- Validasi input dari partitur, metadata, query pencarian dan hasil AI; gunakan `textContent`/DOM safe rendering untuk konten dinamis, tinjau `innerHTML`; CSP sesuai aset lokal, no-sniff, frame restriction, referrer policy; jangan memasukkan nilai sensitif ke cache PWA.
- Simpan lagu berdasarkan katalog ID/allowlist; canonical path containment, validasi symlink/reparse point dan `.123`; jangan mempercayai path dari client. Model AI dimuat hanya dari artefak tepercaya yang diverifikasi integritasnya.
- Pemeriksaan serial dan batas aktuasi diterapkan juga untuk MIDI, scheduler, Repeater, dan jalur raw internal. Periksa firmware kedua board, durasi pulse aktual, watchdog dan mekanisme reset; jika hardware tidak menyediakan feedback, jangan mengklaim motor benar-benar berhenti hanya karena API merespons sukses. Sediakan SOP penghentian fisik yang disetujui museum. Jangan menguji beban berlebihan pada motor asli.

## 9. Struktur file target dan migrasi

```text
RIMA/
├── src/
│   ├── api.py                       # integrasi router dan lifecycle
│   ├── config.py                    # konfigurasi yang sudah ada, tinjau ulang
│   ├── audio_processing.py
│   ├── ai_architectures.py
│   ├── security/
│   │   ├── __init__.py
│   │   ├── authentication.py        # OIDC BFF, validasi token, session
│   │   ├── authorization.py         # dependencies dan role mapping
│   │   ├── policies.py              # ABAC, context dan keputusan
│   │   ├── encryption.py            # envelope AES-GCM, key handling
│   │   ├── audit.py                 # SQLite, chain, verifikasi
│   │   └── rate_limiter.py          # batas per jenis operasi
│   └── hardware_gateway.py          # validasi dan safety gate semua jalur
├── public/                         # index.html, app.js, style.css, sw.js
├── deployment/                     # konfigurasi Keycloak/TLS tanpa rahasia
├── security_docs/
│   ├── SECURITY_BLUEPRINT_RIMA_IFTER.md
│   ├── STRIDE.md / RISK_REGISTER.md
│   ├── RBAC_ABAC_MATRIX.md
│   ├── SECURITY_TEST_REPORT.md
│   └── evidence/                   # bukti yang telah disanitasi
├── tests/security/                 # pytest, test fixtures, simulated hardware
├── data/                           # database runtime (tidak di git)
├── .env.example                    # hanya nama variabel dan placeholder
├── .gitignore
├── requirements.txt / lockfile
└── start_kiosk.bat
```

Dependensi tambahan kandidat: Authlib/library JWT terawat, `cryptography`, `pytest`, `httpx` untuk pengujian; SQLite melalui standard library Python. Bandit dan pip-audit sebagai tool dev/CI; OWASP ZAP sebagai tool pengujian terkontrol. Pilih versi kompatibel, audit dan pin versi setelah uji dependency; tidak menambah tool yang tidak diperlukan runtime. Satu proses pengendali hardware untuk tahap awal; jangan mengaktifkan multi-worker tanpa koordinasi state/serial dan session/rate limiter yang konsisten.

| File baseline | Perubahan wajib |
|---|---|
| `src/api.py` | Deklarasi kebijakan seluruh route, validasi schema, auth router, audit, gateway, startup backend, status minimal, TLS dan CORS |
| `public/app.js` | Hapus PIN/state dan auto-write publik, same-origin, sesi/csrf, panel operator/admin, penanganan 401/403/409, WS WSS |
| `public/index.html`, `style.css` | UI login/lock/logout, panel operasional, audit, aksesibilitas dan indikator mikrofon |
| `public/sw.js` | Tinjau strategi cache; bypass auth/admin/API mutasi dan data sensitif |
| `start_kiosk.bat` | Startup IdP/backend, readiness, HTTPS, konfigurasi environment, shutdown SOP |
| `.gitignore`, `.env.example` | Kecualikan private key, secret config, DB, log aktual, artefak kredensial dan hasil test sensitif; template tanpa secret |
| `requirements.txt` | Dependensi runtime/dev terpisah, versi terkunci |
| `MANUAL_BOOK.md` | Petunjuk operator/admin, login/lock, stop, recovery, backup, offline dan batasan NYAI |

## 10. Tahap implementasi dan definition of done

| Tahap | Pekerjaan berurutan | Definition of done |
|---|---|---|
| 0 — Baseline | Salin/branch IFTER, inventaris route dan call graph hardware, buat mock serial, dokumentasikan baseline | Versi KP tetap utuh; uji regresi baseline tersedia; tidak ada motor produksi pada lingkungan uji |
| 1 — Design | Validasi DFD/STRIDE, risk register, matriks role dan parameter kebijakan bersama tim | Semua aset/ancaman utama dipetakan; PIC dan test ID tersedia |
| 2 — Core & migration | Pindahkan konfigurasi ke backend, hapus auto-write frontend, perbaiki optional PIN dan validasi input; fail closed sebelum IdP siap | Tidak ada write konfigurasi anonim; Guest tetap berfungsi pada mock hardware |
| 3 — IdP/TLS | Siapkan CA lokal, Keycloak, realm/client/roles, OIDC code+PKCE, BFF, sesi dan logout | Login individual, token tervalidasi, TLS/WSS, offline login dan timeout terbukti |
| 4 — RBAC/ABAC | Router policy, gateway, stop/resume, konfigurasi terproteksi dan panel sesuai role | Matriks akses dan context test lulus; tidak ada jalur hardware yang melewati gate |
| 5 — Encryption/Audit | AES-GCM, key management, log IdP/app, chain, checkpoint, UI audit | Dekripsi valid, data rusak ditolak, audit persisten, verifikasi chain dan ekspor lulus |
| 6 — Hardening/CI | Rate limit, WS limits, input, secrets, code review, dependency lock, CI, kiosk SOP | Unit test + SAST + SCA lulus sesuai kebijakan; temuan ditriase |
| 7 — UTS validation | DAST terkontrol, Red/Blue Team, perbaikan dan retest, video/demo | Bukti empat elemen tersedia, risk register residual diperbarui, tidak ada klaim uji yang belum dilakukan |

Pembagian implementasi dapat mengikuti peran proposal IFTER (Project Manager, Hardware Engineer, Software Engineer) dengan review silang; PIC nama dan tanggal tidak ditetapkan tanpa persetujuan tim.

## 11. Rencana pengujian dan acceptance criteria

Seluruh hasil saat ini **NOT RUN**. Jalankan pengujian negatif dan positif dengan akun dummy dan mode simulasi terkunci. Bukti berupa test report, screenshot, response yang disanitasi, atau log dummy. Jangan merekam token, password, private key, suara pengunjung, atau data produksi.

| ID | Skenario | Hasil yang diharapkan |
|---|---|---|
| T01 | Login operator/admin yang sah melalui OIDC | Identitas individual dan role benar; sesi terbentuk |
| T02 | Kredensial salah / callback state atau nonce invalid | Ditolak; tidak ada sesi; event tercatat |
| T03 | Token salah issuer/audience/signature/expired atau ID token dipakai untuk API | Ditolak; cookie aman; token tidak ada di browser storage |
| T04 | Idle 60 detik, logout, absolute timeout; polling berjalan | Sesi admin berakhir di server, aksi berikutnya 401, login ulang perlu autentikasi |
| T05 | Percobaan login berulang dengan batas rendah di test | Pembatasan aktif, Guest normal tetap tersedia |
| T06 | Guest mengakses endpoint administratif tanpa login | 401, konfigurasi tidak berubah |
| T07 | Operator meminta aksi admin dan akses audit | 403, tidak ada efek samping |
| T08 | Operator mengatur volume dalam batas; admin melakukan aksi sah | Berhasil sesuai role; tercatat |
| T09 | Semua route administratif dan field campuran; status Guest | Policy konsisten, field tak diizinkan ditolak, status tanpa detail rahasia |
| T10 | Admin mengubah port ketika playing/queue aktif/peer tidak diizinkan | Ditolak; saat idle dan atribut sah diterima |
| T11 | Audio/WS terlalu besar atau koneksi melebihi batas test; origin asing | Ditolak aman, antrean terbatas, cleanup benar |
| T12 | Verifikasi sertifikat HTTPS/WSS, TLS invalid | Sertifikat sah diterima; yang tidak dipercaya ditolak, tidak ada fallback HTTP |
| T13 | Mutasi tanpa CSRF / cross-origin | Ditolak, state tidak berubah |
| T14 | Enkripsi/dekripsi konfigurasi sensitif dummy, perubahan ciphertext, kunci salah | Round-trip valid, perubahan/kunci salah ditolak, tidak ada plaintext di file target |
| T15 | ID lagu tidak valid/path luar katalog/model tidak sah | Akses ditolak, tanpa pembacaan atau perubahan file tak diizinkan |
| T16 | Nada/board/power di luar batas, MIDI dan Repeater | Ditolak oleh gateway; tidak ada write mock serial terlarang |
| T17 | Stop saat playback/di luar jam, emergency latch, resume | Stop segera diprioritaskan; antrean dibatalkan; tidak auto-resume |
| T18 | Cabut koneksi serial simulasi/reconnect, race config/play | Tidak crash; status tepat; tidak ada aktuasi tanpa izin |
| T19 | Login/gagal, perubahan konfigurasi, penolakan dan ekspor | Event lengkap, tanpa rahasia, actor benar; kegagalan IdP tercakup |
| T20 | Ubah/hapus/urut ulang record pada salinan audit, termasuk tail truncation | Verifikasi MAC/urutan/checkpoint mendeteksi kerusakan |
| T21 | AI audio, Repeater, NYAI, cache dan temporary file | Tidak ada penyimpanan permanen yang tidak disetujui; perilaku layanan eksternal terdokumentasi |
| T22 | Internet terputus, IdP down, disk audit gagal | Login lokal saat IdP sehat; admin gagal aman jika IdP/audit tak tersedia; stop tetap bekerja |
| T23 | Validasi kiosk OS dan hak file dengan akun test | Akses OS/secret sesuai kebijakan; klaim pembatasan hanya berdasarkan hasil aktual |
| T24 | Semua fitur Guest dan aksesibilitas NYAI setelah migrasi | Pustaka lagu, piano, game, Repeater, klasifikasi, edukasi dan NYAI tetap berfungsi sesuai baseline |

### 11.1 Pipeline keamanan

1. Commit/PR pada branch IFTER; reviewer lain memeriksa route baru, policy dan perubahan hardware gateway.
2. Install dependensi terkunci dalam environment uji; jalankan `pytest tests/security` dan tes regresi aplikasi dengan mock serial/IdP atau IdP lokal khusus uji.
3. SAST: Bandit pada kode Python; SCA: pip-audit pada dependensi terkunci; secret scanning (mis. Gitleaks) dengan pengecualian yang ditinjau. Jangan mengunggah rahasia atau repository privat ke layanan eksternal tanpa persetujuan.
4. DAST: OWASP ZAP pada target lokal yang diizinkan, mode simulasi, batas request dan cakupan yang disepakati. Tidak scan server/robot museum produksi.
5. Simpan laporan, triase false positive dengan alasan, issue untuk perbaikan, reviewer dan retest. Jangan release kandidat jika ada temuan high/critical yang belum ditangani tanpa penerimaan risiko eksplisit; risiko keselamatan fisik tidak boleh diabaikan demi demo.

### 11.2 Red Team / Blue Team

- Sepakati tim mitra, cakupan target lokal, waktu, akun test, izin, batas beban, larangan menyentuh perangkat fisik, kondisi berhenti dan kontak penanggung jawab.
- Baseline dan bukti awal: demonstrasi fitur publik; pemeriksaan autentikasi, otorisasi, validasi input, TLS dan audit menggunakan data dummy. Rekam aktivitas pengujian yang diotorisasi, bukan kredensial.
- Blue Team: identifikasi temuan berdasarkan log/report, perbaiki pada branch, code review, verifikasi dengan test yang sama. Red Team dan Blue Team bertukar peran sesuai soal.
- Laporan per temuan: ID, aset, kondisi uji, dampak, tingkat risiko, bukti tersanitasi, mitigasi, commit, hasil retest, risiko residual. Video menunjukkan before/after dan hasil nyata, bukan hanya slide teori.

## 12. Deliverable UTS

| Elemen | Artefak | Bukti implementasi yang harus tersedia |
|---|---|---|
| STRIDE | DFD, risk register, matriks ancaman, mitigasi, keputusan desain | Pemetaan threat → policy/kode → test → hasil |
| RBAC/ABAC | Matriks role, kebijakan per action dan atribut | Guest/operator/admin berbeda; konteks mengubah keputusan; API negatif/positif |
| OAuth/OIDC | Konfigurasi realm/client tanpa rahasia, flow, dokumentasi login | Login individual, access/ID token sesuai fungsi, validasi, logout, offline lokal |
| Encryption/Audit | Dokumentasi TLS/AES-GCM/key management, schema audit | HTTPS/WSS, ciphertext dummy, penolakan modifikasi, log persisten dan verifikasi integritas |
| Testing | Unit, review, SAST/SCA/DAST report, issue dan video | Hasil nyata, retest, kedua tim bertukar peran |

## 13. Keputusan yang perlu dikonfirmasi

- Jam operasional museum dan jaringan yang diizinkan; default demo loopback dan simulasi terkunci.
- Batas volume/durasi aktuasi dan duty cycle aman, protokol stop/reset kedua Arduino, kemampuan watchdog dan feedback.
- Kemampuan PC museum menjalankan Keycloak lokal (RAM/CPU/disk, edisi Windows); jika tidak memadai, gunakan host lokal terpisah yang terlindungi, bukan menulis IdP sendiri tanpa review.
- Persetujuan pemindahan konfigurasi port/MIDI/simulasi dari operator ke admin, serta prosedur darurat dan maintenance.
- Apakah PIN legacy perlu dipertahankan sebagai step-up. Rekomendasi awal: pensiunkan sebagai autentikasi mandiri.
- Retensi audit, lokasi checkpoint/backup, custodian kunci, dan kebijakan audio/layanan suara.
- Kepanjangan R.I.M.A. berbeda antara proposal IFTER dan laporan KP; blueprint menggunakan nama singkat tanpa mengubah salah satu dokumen.

## 14. Referensi teknis

- IETF. (2025). RFC 9700, *Best Current Practice for OAuth 2.0 Security*. https://www.rfc-editor.org/rfc/rfc9700.html
- IETF. (2012). RFC 6749, *The OAuth 2.0 Authorization Framework*. https://www.rfc-editor.org/rfc/rfc6749
- OpenID Foundation. *OpenID Connect Core 1.0*. https://openid.net/specs/openid-connect-core-1_0.html
- Keycloak. *Securing applications and services with OpenID Connect*. https://www.keycloak.org/securing-apps/oidc-layers
- OWASP. *Authorization Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html
- OWASP. *WebSocket Security Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html
- OWASP. *Logging Cheat Sheet*. https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
- PyCA cryptography. *Authenticated encryption*. https://cryptography.io/en/latest/hazmat/primitives/aead/

**Status akhir:** blueprint ini adalah spesifikasi target dan rencana uji. Tidak ada kode sumber proyek yang dimodifikasi, IdP yang dipasang, sertifikat yang dibuat, atau hasil penetration testing yang diklaim. Semua keputusan desain dan hasil aktual harus ditinjau sebelum menyatakan empat elemen UTS terpenuhi.
