# Static Application Security Testing (SAST) Report — R.I.M.A. IFTER

**Tanggal Pemindaian:** 8 Desember 2026  
**Tool:** `bandit 1.9.4` (Python 3.12.0)  
**Target:** `src/` dan `deployment/` (`3.961` baris kode dipindai, `0` baris dilewati, `0` `#nosec`)  
**Perintah:** `python -m bandit -r src deployment -f txt`

---

## 1. Ringkasan Metrik Bandit
| Severity | Jumlah | Confidence High | Confidence Medium |
|---|---:|---:|---:|
| **High** | 0 | 0 | 0 |
| **Medium** | 3 | 1 | 2 |
| **Low** | 23 | 18 | 5 |
| **Total** | **26** | **19** | **7** |

---

## 2. Detail Temuan & Evaluasi False Positive

### A. Severity Medium (3 Temuan)

| ID | Rule / CWE | Lokasi | Penyebab | Evaluasi & Status | Rekomendasi Mitigasi |
|---|---|---|---|---|---|
| SAST-01 | `B614: pytorch_load` (CWE-502) | `src/api.py:138` | `torch.load(model_path, map_location=device)` memuat bobot `best_model_CRNN.pth` tanpa `weights_only=True`. | **True Positive (Risiko Terkontrol Lokal).** Menggunakan pickle secara default jika file `.pth` diganti penyerang lokal. | Gunakan `torch.load(model_path, map_location=device, weights_only=True)` dan verifikasi integritas/hash SHA-256 artefak model sebelum dimuat. |
| SAST-02 | `B608: hardcoded_sql_expressions` (CWE-89) | `src/security/audit.py:213` | Konstruksi `f"SELECT COUNT(*) FROM audit_events {where_sql}"`. | **False Positive.** `where_sql` hanya dibangun dari daftar kondisi statis (`outcome = ?`, `action = ?`, `actor_id = ?`) dan seluruh nilai user dikirim sebagai *parameterized query* (`params`). | Pertahankan *parameterized query*; opsional tambahkan `# nosec B608` atau pisahkan query builder statis agar tidak memicu peringatan CI. |
| SAST-03 | `B608: hardcoded_sql_expressions` (CWE-89) | `src/security/audit.py:215` | Konstruksi `f"SELECT * FROM audit_events {where_sql} ORDER BY seq DESC LIMIT ? OFFSET ?"`. | **False Positive.** Sama seperti SAST-02, seluruh nilai filter, `limit`, dan `offset` diikat dengan `?` placeholder. | Sama seperti SAST-02. |

### B. Severity Low (23 Temuan)

| Rule / CWE | Jumlah | Lokasi | Penyebab | Evaluasi & Rekomendasi |
|---|---:|---|---|---|
| `B110: try_except_pass` (CWE-703) | 17 | `src/api.py` (baris 719, 804, 846, 916, 924, 933, 942, 1238, 1250, 1254, 1589, 1714, 2166, 2476, 2490, 2638, 2680) | Blok `except: pass` saat menutup port serial, parsing header `.123`, broadcast WS, dan `pygame.midi`. | **True Positive (Code Quality / Observability).** Berpotensi menyembunyikan error teknis. Ganti dengan `except Exception as e:` dan pencatatan log minimal (kecuali cleanup `ser.close()` yang memang best-effort). |
| `B311: blacklist` (`random.choice`, CWE-330) | 1 | `src/api.py:2155` | `random.choice(candidate_songs)` untuk memilih lagu daerah acak setelah deteksi sapaan AI. | **False Positive.** Digunakan untuk variasi hiburan lagu daerah, bukan token/kunci kriptografi. |
| `B105: hardcoded_password_string` (CWE-259) | 5 | `src/security/authentication.py` (baris 546 `"id"`, 560 `"access"`, 579 `"Bearer"`, 646 `"id"`, 660 `"access"`) | Bandit mendeteksi literal string pada key `"token_use"` dan `"token_type"` sebagai dugaan password hardcoded. | **False Positive.** Nilai tersebut adalah standar klaim/tipe token OAuth 2.0 & OIDC (`token_type="Bearer"`, `token_use="id"/"access"`), bukan rahasia. |

---

## 3. Kesimpulan SAST
* Tidak ditemukan kerentanan **High** atau **Critical**.
* Satu-satunya temuan **True Positive Medium** yang perlu ditindaklanjuti pada siklus perbaikan berikutnya adalah **`B614` (`torch.load` tanpa `weights_only=True`)** di `src/api.py:138`, serta perapian `B110` (`try/except/pass`) di `src/api.py`.
