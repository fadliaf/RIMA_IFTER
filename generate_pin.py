"""
Script untuk generate atau mengganti PIN Admin sistem R.I.M.A.
Jalankan sekali oleh pengembang/operator saat instalasi awal atau saat ganti PIN.

Usage:
    python generate_pin.py

Hasil hash akan disalin secara otomatis ke file .env
"""

import os
from pathlib import Path
from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def generate_and_save_pin():
    print("=" * 50)
    print("   R.I.M.A - Generator PIN Admin")
    print("=" * 50)
    
    # Minta input PIN baru
    while True:
        pin = input("\nMasukkan PIN baru (6 digit angka): ").strip()
        if pin.isdigit() and len(pin) == 6:
            break
        print("[ERROR] PIN harus berupa 6 digit angka. Coba lagi.")

    confirm = input("Konfirmasi PIN: ").strip()
    if pin != confirm:
        print("[ERROR] PIN tidak cocok. Proses dibatalkan.")
        return

    # Generate hash bcrypt
    hashed = pwd_context.hash(pin)
    print(f"\n[OK] Hash berhasil dibuat.")

    # Lokasi file .env di root project
    env_path = Path(__file__).parent / ".env"

    # Baca isi .env yang sudah ada (kalau ada)
    existing_lines = []
    if env_path.exists():
        with open(env_path, "r") as f:
            existing_lines = f.readlines()

    # Update atau tambahkan baris ADMIN_PIN_HASH
    updated = False
    new_lines = []
    for line in existing_lines:
        if line.startswith("ADMIN_PIN_HASH="):
            new_lines.append(f"ADMIN_PIN_HASH={hashed}\n")
            updated = True
        else:
            new_lines.append(line)

    if not updated:
        new_lines.append(f"ADMIN_PIN_HASH={hashed}\n")

    with open(env_path, "w") as f:
        f.writelines(new_lines)

    print(f"[OK] PIN berhasil disimpan ke file: {env_path}")
    print("\n[PENTING] Jangan bagikan file .env ini kepada siapapun.")
    print("=" * 50)

if __name__ == "__main__":
    generate_and_save_pin()
