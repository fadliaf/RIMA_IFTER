# BUKU PANDUAN PENGGUNA (MANUAL BOOK)
SORA Angklung - Otomatisasi Alat Musik Angklung Berbasis AI (Project R.I.M.A)

---

## BAB I PENDAHULUAN
SORA Angklung adalah sistem otomatisasi alat musik tradisional Angklung yang memadukan kebudayaan lokal dengan teknologi *Artificial Intelligence* (AI). Sistem ini dirancang untuk beroperasi di dalam Kiosk Museum, di mana pengunjung dapat berinteraksi langsung melalui suara maupun sentuhan layar untuk memainkan angklung fisik secara otomatis.

Sistem ini dilengkapi dengan asisten pintar bernama "Nyai" yang siap memandu pengunjung dalam mengeksplorasi budaya angklung, mulai dari memainkan lagu daerah, bermain *game* ketangkasan ritme, hingga menerjemahkan nada dari nyanyian pengunjung (Repeater Vokal) ke dalam gerakan fisik angklung.

---

## BAB II KEBUTUHAN SISTEM

### 2.1. Perangkat Keras (Hardware)
*   **Komputer / Kiosk PC**:
    *   **Sistem Operasi**: Windows 10/11 (64-bit).
    *   **Prosesor (CPU)**: Minimal Intel Core i3 (Gen 8 ke atas) atau AMD Ryzen 3 setara. (Disarankan Intel Core i5 / Ryzen 5 untuk pemrosesan *real-time* AI yang lebih lancar).
    *   **RAM**: Minimal 8 GB (Disarankan 16 GB).
    *   **Penyimpanan**: Minimal 10 GB ruang kosong (SSD sangat disarankan agar proses *booting* dan memuat model AI cepat).
*   **Audio**: Disarankan menggunakan mikrofon eksternal dengan fitur peredam bising (noise-cancelling).
*   **Mikrokontroler**: Arduino Nano.
*   **Daya**: Adaptor Power Supply 12V (2 buah).
*   **Kabel Penghubung**: Kabel USB Type-C (minimal 1 meter) dan Kabel LAN.
*   **Aksesoris Musik**: Keyboard Piano MIDI beserta Kabel MIDI to USB.
*   **Aksesoris Tambahan**: Mouse dan Keyboard (digunakan hanya untuk proses *setup*/pengaturan awal).

### 2.2. Perangkat Lunak (Software)
*   Sistem Operasi: Windows 10/11.
*   Browser: Google Chrome (Wajib menggunakan Chrome untuk dukungan *Web Speech API* yang optimal).
*   Python: Versi 3.10 atau yang lebih baru.
*   Git: Untuk pembaruan versi (opsional).

---

## BAB III PANDUAN INSTALASI

### 3.1. Instalasi Perangkat Lunak Pendukung
Sebelum mengunduh proyek, pastikan beberapa *software* dasar berikut telah terinstal di PC Kiosk:
1. Python (Versi 3.10+): Unduh dari https://www.python.org/downloads/ dan pastikan opsi "Add Python to PATH" dicentang saat instalasi.
2. Git: Unduh dan instal dari https://git-scm.com/downloads.
3. VC Redistributable: Unduh dan instal melalui link berikut https://aka.ms/vs/17/release/vc_redist.x64.exe (Dibutuhkan agar pustaka audio/Python dapat berjalan dengan baik).

### 3.2. Mengunduh (Clone) Project
Buka Command Prompt (CMD) atau Terminal di folder tempat Anda ingin menyimpan proyek, lalu jalankan perintah berikut untuk *cloning* langsung dari branch `production`:
```cmd
git clone -b production --single-branch https://github.com/mhmmdziyadd14/R.I.M.A.git
cd R.I.M.A
```

### 3.3. Instalasi Dependensi (Library)
Di dalam terminal folder project yang sudah di-*clone*, jalankan perintah berikut untuk menginstal seluruh pustaka AI dan web server:
```cmd
pip install -r requirements.txt
```
*(Proses ini membutuhkan koneksi internet dan akan menginstal pustaka penting seperti PyTorch, FastAPI, dan PyAudio).*

### 3.4. Koneksi Perangkat Keras
1. Koneksi PC ke Mikrokontroler (Arduino):
   * Sambungkan kabel USB Type-C dari PC Kiosk ke dua papan Arduino yang terletak di Angklung 1 dan Angklung 3.
2. Koneksi Antar Modul (Angklung 1 ke 2):
   * Gunakan kabel LAN untuk menghubungkan *board* yang ada di Angklung 1 dengan *board* yang ada di Angklung 2.
3. Koneksi Daya (Adaptor):
   * Colokkan kedua Adaptor Power Supply ke sumber listrik, lalu sambungkan masing-masing ujung adaptor ke soket daya pada *board* di Angklung 1 dan *board* di Angklung 3.
4. Koneksi MIDI Keyboard:
   * Sambungkan kabel MIDI to USB dari *Keyboard Piano* langsung ke *port* USB di PC Kiosk.

---

## BAB IV PANDUAN PENGGUNAAN & FITUR APLIKASI

### 4.1. Cara Menghidupkan Sistem (Startup)
Untuk mempermudah pihak museum, sistem ini sudah dilengkapi dengan sistem jalankan otomatis (*auto-run*).
1. Masuk ke folder project, cari file bernama `start_kiosk.bat`.
2. Klik dua kali (Double-click) pada file tersebut.
3. Setelah perintah dijalankan:
   * Sebuah *shortcut* (R.I.M.A) otomatis akan dibuat di Desktop (berlogo Angklung). Di kemudian hari, petugas museum cukup mengklik *shortcut* di Desktop tersebut.
   * *Command Prompt* akan terbuka untuk menjalankan server Python.
   * Google Chrome akan terbuka secara otomatis dalam Mode fullscreen.

### 4.2. Menu Pengaturan (Settings) - Wajib Dilakukan Saat Awal
Sebelum menggunakan fitur lain, pastikan mikrokontroler dan alat musik terhubung dengan benar. Di pojok kanan atas layar, ketuk **ikon Kotak (Menu)** untuk membuka jendela **Pengaturan Sistem**, lalu ikuti langkah berikut:

> **[MASUKKAN GAMBAR SCREENSHOT MENU PENGATURAN DI SINI]**
> *(Misal: `![Gambar Menu Pengaturan](assets/images/settings_menu.png)`)*

1. **Koneksi Port Angklung:**
   * Terdapat dua *dropdown* port: Port Angklung 1 & 2 (Melodi & Chord) dan Port Angklung 3 (Bass).
   * Pilih COM Port yang sesuai dengan Arduino yang telah dihubungkan.
2. Koneksi MIDI Keyboard:
   * Tekan tombol Scan terlebih dahulu agar sistem mendeteksi *keyboard* yang terhubung.
   * Setelah di-scan, pilih nama *keyboard* dari menu *dropdown* Pilih Input MIDI Device.
3. Simpan dan Verifikasi Status:
   * Klik tombol besar berwarna merah Simpan Pengaturan di bagian bawah.
   * Perhatikan panel STATUS PERANGKAT di sebelah kanan. Pastikan status Angklung 1 & 2 dan Angklung 3 berubah menjadi warna hijau bertuliskan Online.
   * Pastikan juga Status MIDI di bagian bawah berubah menjadi Online.
4. Mode Simulasi (Opsional): Jika Anda hanya ingin menguji *software* tanpa menggerakkan angklung fisik, centang kotak *Mode Simulasi (Hanya suara laptop)*. Pastikan kotak ini TIDAK DICENTANG jika ingin angklung fisik bergerak.

### 4.3. Daftar Fitur dan Cara Penggunaan

Sistem SORA Angklung dilengkapi dengan berbagai fitur interaktif. Berikut adalah penjelasan masing-masing fitur beserta cara menggunakannya:

1. Asisten Pintar "Nyai" (Voice Command)
*   Deskripsi Fitur: Asisten virtual interaktif berbasis suara (AI) yang memandu pengunjung menavigasi menu dan mengeksplorasi aplikasi tanpa harus menyentuh layar secara terus-menerus.
*   Cara Penggunaan: Ketuk ikon wanita berkebaya dengan tulisan "NYAI" di pojok kiri bawah layar. Saat bingkai (border) ikon menyala hijau, sistem sedang mendengarkan. Ucapkan salah satu *keyword* (kata kunci) di bawah ini dengan jelas:
    *   Membuka Pustaka Lagu: Sebutkan kata "Pustaka Lagu". Nyai akan membuka halaman Pustaka Lagu dan membacakan daftar kategori lagu.
    *   Memutar Lagu Langsung: Anda juga bisa langsung menyebutkan "[Judul Lagu]" atau "[Nama Kategori]" secara spesifik (misal: "Manuk Dadali"). Nyai akan langsung mencarikan dan memainkannya.
    *   Membuka Kontrol Manual: Sebutkan kata "Kontrol Manual".
    *   Membuka Pengenalan Angklung: Sebutkan kata `"Pengenalan"`, `"Sejarah"`, atau `"Bambu"`. Nyai akan membuka halaman edukasi dan membacakannya.
    *   Membuka Repeater Vokal: Sebutkan kata `"Repeater"`, `"Irama"`, atau `"Ikuti"`.
    *   Membuka Game Not Angka: Sebutkan kata `"Game"`, `"Not Angka"`, atau `"Latihan"`.
    *   Membuka Deteksi Bahasa: Sebutkan kata `"Deteksi"`, `"Bahasa"`, atau `"Perintah"`.
    *   Kembali ke Menu Utama: Sebutkan `"Menu Utama"`.
    *   Menyapa Nyai: Sebutkan `"Hi Nyai"` atau `"Hai Nyai"`. Nyai akan merespons dan bersiap menerima perintah selanjutnya.
    *   Menghentikan Lagu: Jika lagu sedang dimainkan, sebutkan `"Stop lagu"`, `"Berhenti lagu"`, atau `"Matikan lagu"`.
    *   Mengganti Lagu / Kategori: Sebutkan `"Ganti lagu"` untuk memilih lagu lain, atau `"Ganti kategori"` untuk kembali ke menu pilihan kategori lagu.
    *   Kembali (Go Back): Sebutkan `"Kembali"` atau `"Balik"` untuk kembali ke halaman sebelumnya.
    *   Mematikan Nyai: Sebutkan `"Matikan agen"` atau `"Keluar mode"` untuk menghentikan Nyai dari mendengarkan.
    *(Catatan: Nyai akan merespons menggunakan suara Bahasa Indonesia untuk mengonfirmasi setiap perintah Anda).*

2. Pengenalan Angklung (Edukasi)
*   Deskripsi Fitur: Fitur ensiklopedia interaktif yang memuat informasi mengenai sejarah angklung, jenis material bambu, teknik memainkannya, serta informasi pengenalan terkait Project R.I.M.A.
*   Cara Penggunaan: Pilih menu Pengenalan Angklung dari halaman Beranda untuk membaca teks edukasi di layar. (Catatan: Asisten Nyai hanya akan membacakan teks tersebut secara otomatis jika Anda membuka halaman ini menggunakan perintah suara, bukan disentuh manual).

3. Pustaka Lagu
*   Deskripsi : Menu pemutar lagu otomatis. Sistem diprogram untuk membaca file data lagu (berisi urutan not nada), yang kemudian diterjemahkan menjadi instruksi gerak untuk memainkan berbagai lagu daerah Nusantara secara mandiri.
*   Cara Penggunaan: Buka menu Pustaka Lagu. Di dalam menu ini, Anda dapat memfilter daftar lagu berdasarkan **Kategori** daerah, atau mencari judul lagu tertentu menggunakan kolom **Pencarian (Search)**. Setelah lagu dipilih, mikrokontroler akan secara otomatis menggerakkan angklung fisik untuk memainkannya hingga selesai.

4. Kontrol Manual (Piano Tuts)
*   Deskripsi Fitur: Mode instrumen bebas yang memungkinkan pengunjung memainkan angklung layaknya bermain piano.
*   Cara Penggunaan: Buka menu Kontrol Manual. Pengunjung dapat menyentuh tuts piano virtual di layar Kiosk, atau menekan tombol pada Keyboard MIDI fisik. Setiap tuts yang ditekan akan secara real-time membunyikan bambu angklung dengan nada yang tepat sama (contoh: jika Anda menekan tuts nada 'Do', maka angklung nada 'Do' akan langsung bergerak dan berbunyi).

5. Repeater (Vokal ke Angklung)
*   Deskripsi Fitur: Fitur interaktif yang menggunakan teknologi AI untuk mengubah suara pengunjung menjadi nada angklung. Sistem akan menerjemahkan frekuensi suara (nyanyian) manusia menjadi gerakan fisik alat musik secara langsung.
*   Cara Penggunaan: Buka menu Repeater. Tekan tombol rekam/mikrofon di layar, lalu bernyanyilah (gunakan intonasi nada seperti *do-re-mi*). AI akan menganalisis frekuensi nada nyanyian Anda, dan angklung fisik akan langsung menirukan (berbunyi) mengikuti nada nyanyian tersebut.

6. Deteksi Bahasa
*   Deskripsi Fitur: Fitur interaktif yang dapat mendeteksi daerah asal berdasarkan kata sapaan khas yang diucapkan oleh pengunjung.
*   Cara Penggunaan: Buka menu Deteksi Bahasa. Tekan ikon mikrofon di layar lalu sebutkan kata sapaan khas daerah, misalnya "Sampurasun" (Jawa Barat) atau "Horas" (Sumatera Utara). Sistem akan mengenali asal daerah dari sapaan tersebut, lalu secara otomatis memutar lagu daerah dari provinsi tersebut.

7. Game Not Angka
*   Deskripsi Fitur: Permainan interaktif untuk melatih ketangkasan dan ritme dalam membaca not angka. Tujuan utama permainan ini adalah mendapatkan persentase akurasi setinggi mungkin.
*   Cara Penggunaan: Buka menu Game Not Angka. Pengunjung harus menekan tuts nada menggunakan Keyboard MIDI yang tepat sesuai dengan not angka lagu yang sedang ditampilkan secara berurutan. Anda dapat melihat skor persentase akurasi pukulan Anda secara *real-time* di bagian atas layar selama permainan berlangsung.

---

## BAB V PEMECAHAN MASALAH (TROUBLESHOOTING)

1. Nyai tidak merespon ucapan (Mikrofon tidak berfungsi)
   * Pastikan mikrofon telah diizinkan (*Allow*) oleh Google Chrome.
   * Pastikan mikrofon eksternal berfungsi di pengaturan *Sound* Windows.
   * Cek koneksi internet. *Voice Recognition* Chrome membutuhkan jaringan internet aktif untuk mengubah suara menjadi teks dengan akurat.
2. Suara Nyai berubah menjadi suara Pria / Robotik
   * Pastikan Windows memiliki paket bahasa Indonesia.
   * Tutup jendela Chrome Kiosk sepenuhnya (Tekan `Alt + F4`) lalu jalankan kembali `start_kiosk.bat` untuk memuat *cache* terbaru.
3. Aplikasi merespon, tapi Angklung Fisik diam saja
   * Buka Menu *Settings* di pojok kanan atas.
   * Pastikan Simulation Mode TIDAK dicentang.
   * Pastikan kotak COM Port sudah dipilih ke port mikrokontroler (misal: COM4).
   * Periksa kabel USB dari Mikrokontroler ke PC Kiosk.
4. Cara Keluar dari Layar Penuh (Kiosk Mode)
   * Karena mode Kiosk menutupi seluruh layar tanpa tombol *Close*, Anda bisa menggunakan *keyboard* fisik dengan menekan `Alt + F4` untuk menutup aplikasi, lalu menutup jendela CMD berwarna hitam di belakangnya.

---
Hak Cipta © 2026 SORA Angklung PKM Team. All Rights Reserved.


---

## BAB V KEAMANAN & OPERASIONAL PETUGAS (VERSI IFTER)

### 5.1. Setup Sertifikat TLS Lokal (HTTPS Port 8443)
Sebelum menjalankan `start_kiosk.bat` pada mode produksi (`https://localhost:8443`, server bind `127.0.0.1`):
1. Jalankan `python deployment/generate_certs.py` untuk membuat Local Root CA (`ca.crt`) dan sertifikat server (`server.crt`).
2. Daftarkan `ca.crt` ke Windows Certificate Store pengguna agar browser mempercayai HTTPS tanpa menonaktifkan validasi sertifikat:
   ```cmd
   certutil -user -addstore Root deployment\certs\ca.crt
   ```

### 5.2. Autentikasi Petugas (OAuth 2.0 / OIDC)
* Pengunjung umum (*Guest*) dapat menggunakan seluruh fitur edukasi, lagu, MIDI, Repeater, Speech AI, dan NYAI tanpa login.
* Petugas (*Operator* dan *Admin*) masuk melalui menu Pengaturan yang mengarah ke alur login **OAuth 2.0 + OIDC PKCE**.
* Sesi otomatis terkunci (*idle lock*) setelah **60 detik** tidak ada aksi administratif, atau seketika saat modal pengaturan ditutup (`/api/auth/lock`).

### 5.3. Emergency Stop, Resume, dan Keselamatan Motor DC
* Gunakan tombol **Emergency Stop** pada panel petugas untuk mengaktifkan *emergency latch* dan mengirim perintah henti (`0`) ke Arduino 1 dan 3 (aktuator **motor DC**).
* Sistem membedakan aktivasi *latch* (`emergency_latch: true`) dengan konfirmasi penghentian fisik (`physical_stop_confirmed`, hanya `true` bila kedua board menerima perintah serial).
* Apabila batas aman durasi/duty cycle motor DC belum dikonfirmasi oleh tim hardware, jalankan sistem dalam **Mode Simulasi terkunci** (`RIMA_LOCK_SIMULATION=true`).

### 5.4. Audit Trail & Keterbatasan Checkpoint Lokal
* Admin dapat memantau log aktivitas, memverifikasi rantai **HMAC-SHA256** dan checkpoint, serta mengekspor log (`JSONL`/`CSV`) pada tab **Audit Trail**.
* **Keterbatasan:** Penyimpanan `data/audit_checkpoint.json` pada host lokal yang sama dapat mendeteksi pemotongan log tidak sengaja, namun tidak melindungi bila penyerang memiliki akses penuh ke sistem operasi/file lokal. Untuk bukti jangka panjang, ekspor arsip log/checkpoint ke media eksternal yang terpisah.
