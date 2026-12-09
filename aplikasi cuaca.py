"""
Aplikasi Informasi Cuaca
Dibuat sesuai flowchart: pilih daerah -> pilih menu informasi
(1. Suhu dan Kondisi Cuaca, 2. Informasi Cuaca, 3. Pencegahan, 4. Prediksi Cuaca)
-> tampilkan hasil -> ulangi menu / ganti daerah / selesai.

Sumber data cuaca: BMKG (Badan Meteorologi, Klimatologi, dan Geofisika)
via Data Prakiraan Cuaca Terbuka BMKG (https://data.bmkg.go.id/prakiraan-cuaca/).
Jika data BMKG tidak bisa diambil (tanpa internet / API gangguan),
program memakai data contoh agar tetap berjalan.
"""

import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

SUMBER = "BMKG (Badan Meteorologi, Klimatologi, dan Geofisika)"
API_URL = "https://api.bmkg.go.id/publik/prakiraan-cuaca?adm4={kode}"

# Kode wilayah (adm4 = kelurahan/desa) yang mewakili tiap daerah.
# Ubah sesuai kota yang diinginkan. Kode wilayah Jakarta (Gambir) berasal dari
# contoh resmi BMKG; kode Kalimantan & Sulawesi perlu Anda cek/sesuaikan.
# Nama lokasi hasil dari BMKG akan ditampilkan agar mudah memeriksa.
DAERAH = {
    "1": {"nama": "Kalimantan", "adm4": "63.71.01.1001"},
    "2": {"nama": "Sulawesi", "adm4": "73.71.05.1001"},
    "3": {"nama": "Jakarta", "adm4": "31.71.01.1001"},
}

# Pembagian waktu prakiraan: (nama, jam mulai, jam selesai, label)
PERIODE = [
    ("Pagi", 5, 11, "05.00-11.00"),
    ("Siang", 11, 15, "11.00-15.00"),
    ("Sore", 15, 18, "15.00-18.00"),
    ("Malam", 18, 5, "18.00-05.00"),
]

# Data contoh (cadangan jika BMKG tidak bisa diakses)
DATA_CONTOH = {
    "1": {"suhu": 32, "kondisi": "Hujan Lebat", "kelembapan": 85,
          "angin": 10, "arah_angin": "Barat", "awan": 90, "jarak_pandang": "8"},
    "2": {"suhu": 30, "kondisi": "Berawan", "kelembapan": 75,
          "angin": 12, "arah_angin": "Timur", "awan": 60, "jarak_pandang": "10"},
    "3": {"suhu": 34, "kondisi": "Cerah Berawan", "kelembapan": 70,
          "angin": 8, "arah_angin": "Utara", "awan": 40, "jarak_pandang": "10"},
}


def tampilkan_judul():
    print("=" * 44)
    print("       APLIKASI INFORMASI CUACA")
    print(f"  Sumber data: {SUMBER}")
    print("=" * 44)


# ---------- Pengambilan data cuaca ----------

def pilih_slot_terdekat(cuaca_per_hari):
    """Pilih prakiraan (per 3 jam) yang waktunya paling dekat dengan sekarang."""
    semua = [slot for hari in cuaca_per_hari for slot in hari]
    sekarang = datetime.now(timezone.utc)

    def selisih(slot):
        try:
            waktu = datetime.strptime(slot["utc_datetime"], "%Y-%m-%d %H:%M:%S")
            return abs((waktu.replace(tzinfo=timezone.utc) - sekarang).total_seconds())
        except (KeyError, ValueError):
            return float("inf")

    return min(semua, key=selisih)


def nama_periode(jam):
    """Mengembalikan nama periode (Pagi/Siang/Sore/Malam) untuk jam lokal tertentu."""
    if 5 <= jam < 11:
        return "Pagi"
    if 11 <= jam < 15:
        return "Siang"
    if 15 <= jam < 18:
        return "Sore"
    return "Malam"  # 18.00-05.00


def slot_ke_dict(slot):
    """Ubah satu slot prakiraan BMKG menjadi dict data cuaca."""
    return {
        "suhu": slot.get("t"),
        "kondisi": slot.get("weather_desc", "-"),
        "kelembapan": slot.get("hu"),
        "angin": slot.get("ws"),
        "arah_angin": slot.get("wd", "-"),
        "awan": slot.get("tcc"),
        "jarak_pandang": slot.get("vs_text", "-"),
        "waktu": slot.get("local_datetime", "-"),
    }


def pilih_slot_per_periode(cuaca_per_hari):
    """Kelompokkan slot prakiraan (per 3 jam) ke Pagi/Siang/Sore/Malam.

    Untuk tiap periode dipakai kejadian terdekat yang belum lewat, lalu dipilih
    slot yang waktunya paling dekat dengan sekarang. Malam (18.00-05.00)
    melewati tengah malam, jadi jam 00.00-04.59 dihitung ke malam hari sebelumnya.
    """
    sekarang = datetime.now(timezone.utc)
    kelompok = {}  # (nama periode, tanggal acuan) -> list (waktu_utc, slot)
    for hari in cuaca_per_hari:
        for slot in hari:
            try:
                lokal = datetime.strptime(slot["local_datetime"], "%Y-%m-%d %H:%M:%S")
                utc = datetime.strptime(slot["utc_datetime"], "%Y-%m-%d %H:%M:%S")
                utc = utc.replace(tzinfo=timezone.utc)
            except (KeyError, ValueError):
                continue
            nama = nama_periode(lokal.hour)
            tanggal = lokal.date()
            if nama == "Malam" and lokal.hour < 5:
                tanggal -= timedelta(days=1)
            kelompok.setdefault((nama, tanggal), []).append((utc, slot))

    hasil = {}
    for nama, _, _, _ in PERIODE:
        kandidat = sorted(
            (tgl, isi) for (n, tgl), isi in kelompok.items() if n == nama
        )
        # kejadian pertama yang belum lewat; jika semua lewat, ambil yang terakhir
        pilihan = next(
            (isi for _, isi in kandidat if max(u for u, _ in isi) >= sekarang),
            kandidat[-1][1] if kandidat else None,
        )
        if pilihan:
            _, slot = min(pilihan, key=lambda x: abs((x[0] - sekarang).total_seconds()))
            hasil[nama] = slot_ke_dict(slot)
    return hasil


def ambil_cuaca_bmkg(kode_adm4):
    """Ambil cuaca dari BMKG. Mengembalikan dict, atau None jika gagal."""
    req = urllib.request.Request(
        API_URL.format(kode=kode_adm4),
        headers={"User-Agent": "aplikasi-cuaca-belajar/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.load(resp)
        lokasi = data["lokasi"]
        slot = pilih_slot_terdekat(data["data"][0]["cuaca"])
        return {
            "lokasi": f"{lokasi.get('desa', '-')}, {lokasi.get('kecamatan', '-')}, "
                      f"{lokasi.get('kotkab', '-')}, {lokasi.get('provinsi', '-')}",
            "suhu": slot.get("t"),
            "kondisi": slot.get("weather_desc", "-"),
            "kelembapan": slot.get("hu"),
            "angin": slot.get("ws"),
            "arah_angin": slot.get("wd", "-"),
            "awan": slot.get("tcc"),
            "jarak_pandang": slot.get("vs_text", "-"),
            "waktu": slot.get("local_datetime", "-"),
            "sumber": SUMBER,
            "periode": pilih_slot_per_periode(data["data"][0]["cuaca"]),
        }
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, IndexError):
        return None


def ambil_cuaca(kode_daerah):
    """Ambil cuaca dari BMKG; jika gagal pakai data contoh."""
    daerah = DAERAH[kode_daerah]
    print(f"\nMengambil data cuaca {daerah['nama']} dari BMKG...")
    cuaca = ambil_cuaca_bmkg(daerah["adm4"])
    if cuaca is None:
        print("Gagal mengambil data BMKG, menampilkan data contoh.")
        cuaca = dict(DATA_CONTOH[kode_daerah])
        cuaca["lokasi"] = daerah["nama"]
        cuaca["waktu"] = "-"
        cuaca["sumber"] = "Data contoh (bukan data aktual)"
        # data contoh tidak punya rincian waktu, jadi sama untuk semua periode
        cuaca["periode"] = {n: dict(DATA_CONTOH[kode_daerah], waktu="-")
                            for n, _, _, _ in PERIODE}
    return cuaca


# ---------- Menu ----------

def pilih_daerah():
    """Menampilkan menu daerah dan mengembalikan pilihan yang valid."""
    while True:
        print("\nPilih Daerah:")
        print("1. Kalimantan")
        print("2. Sulawesi")
        print("3. Jakarta")
        pilihan = input("Masukkan pilihan (1-3): ").strip()
        if pilihan in DAERAH:
            return pilihan
        print("Pilihan tidak valid, silakan coba lagi.")


def pilih_menu():
    """Menampilkan menu informasi dan mengembalikan pilihan yang valid."""
    while True:
        print("\nMenu Informasi:")
        print("1. Suhu dan Kondisi Cuaca")
        print("2. Informasi Cuaca")
        print("3. Pencegahan")
        print("4. Prediksi Cuaca")
        pilihan = input("Masukkan pilihan (1-4): ").strip()
        if pilihan in ("1", "2", "3", "4"):
            return pilihan
        print("Pilihan tidak valid, silakan coba lagi.")


def pilih_waktu():
    """Menampilkan menu waktu prediksi dan mengembalikan nama periode yang dipilih."""
    while True:
        print("\nPilih Waktu Prediksi:")
        for i, (nama, _, _, label) in enumerate(PERIODE, start=1):
            print(f"{i}. {nama} {label}")
        pilihan = input("Masukkan pilihan (1-4): ").strip()
        if pilihan in ("1", "2", "3", "4"):
            return PERIODE[int(pilihan) - 1][0]
        print("Pilihan tidak valid, silakan coba lagi.")


def buat_tips(kondisi, suhu):
    """Tips pencegahan berdasarkan kondisi cuaca dan suhu."""
    k = str(kondisi).lower()
    tips = []
    if "hujan" in k:
        tips.append("Bawa payung atau jas hujan")
    if "petir" in k:
        tips.append("Hindari area terbuka dan pohon tinggi saat ada petir")
    if any(x in k for x in ("kabur", "kabut", "asap")):
        tips.append("Berkendara hati-hati, kurangi aktivitas luar ruangan, gunakan masker")
    if isinstance(suhu, (int, float)) and suhu >= 33:
        tips.append("Minum air yang cukup dan gunakan tabir surya")
    if not tips:
        tips.append("Cuaca relatif aman, tetap jaga kesehatan")
    return tips


def buat_potensi_hujan(kondisi, kelembapan, awan):
    """Perkiraan potensi hujan berdasarkan kondisi, kelembapan, dan tutupan awan."""
    k = str(kondisi).lower()
    if "hujan" in k or "petir" in k:
        return "Tinggi"
    lembap = kelembapan if isinstance(kelembapan, (int, float)) else 0
    tutup = awan if isinstance(awan, (int, float)) else 0
    if lembap >= 80 and tutup >= 70:
        return "Tinggi"
    if lembap >= 70 or tutup >= 60:
        return "Sedang"
    return "Rendah"


def tampilkan_informasi(cuaca, menu):
    """Menu 1-3: tampilkan hasil cuaca saat ini (tanpa pilih waktu)."""
    print(f"\n--- {cuaca['lokasi']} ---")
    if cuaca.get("waktu", "-") != "-":
        print(f"Prakiraan waktu setempat: {cuaca['waktu']}")
    if menu == "1":
        print(f"Suhu dan Kondisi Cuaca: {cuaca['suhu']}°C, {cuaca['kondisi']}")
    elif menu == "2":
        print("Informasi Cuaca:")
        print(f"  Kelembapan   : {cuaca['kelembapan']}%")
        print(f"  Angin        : {cuaca['angin']} km/jam dari {cuaca['arah_angin']}")
        print(f"  Tutupan awan : {cuaca['awan']}%")
        print(f"  Jarak pandang: {cuaca['jarak_pandang']} km")
        print(f"  Potensi hujan: "
              f"{buat_potensi_hujan(cuaca['kondisi'], cuaca['kelembapan'], cuaca['awan'])}")
    else:
        print("Tips Pencegahan:")
        for tip in buat_tips(cuaca["kondisi"], cuaca["suhu"]):
            print(f"  - {tip}")
    print(f"\nSumber: {cuaca['sumber']}")


def tampilkan_prediksi(cuaca, waktu_pilihan):
    """Menu 4: tampilkan hasil prediksi untuk waktu yang dipilih."""
    label = next(l for n, _, _, l in PERIODE if n == waktu_pilihan)
    data = cuaca.get("periode", {}).get(waktu_pilihan)
    print(f"\n--- {cuaca['lokasi']} ---")
    print(f"\n[{waktu_pilihan} ({label})]")
    if data is None:
        print("  Data prakiraan tidak tersedia")
    else:
        if data.get("waktu", "-") != "-":
            print(f"Prakiraan waktu setempat: {data['waktu']}")
        print("Hasil Prediksi:")
        print(f"1. Informasi Prediksi Perkiraan Suhu: {data['suhu']}°C")
        print("2. Informasi Prediksi Perkiraan Cuaca:")
        print(f"  Kondisi      : {data['kondisi']}")
        print(f"  Kelembapan   : {data['kelembapan']}%")
        print(f"  Angin        : {data['angin']} km/jam dari {data['arah_angin']}")
        print(f"  Tutupan awan : {data['awan']}%")
        print(f"  Jarak pandang: {data['jarak_pandang']} km")
        print(f"  Potensi hujan: "
              f"{buat_potensi_hujan(data['kondisi'], data['kelembapan'], data['awan'])}")
        print("3. Tips Pencegahan:")
        for tip in buat_tips(data["kondisi"], data["suhu"]):
            print(f"  - {tip}")
    print(f"\nSumber: {cuaca['sumber']}")


def tanya_ya_tidak(pertanyaan):
    """Mengembalikan True jika jawaban 'ya', False jika 'tidak'."""
    while True:
        jawab = input(f"\n{pertanyaan} (ya/tidak): ").strip().lower()
        if jawab in ("ya", "y"):
            return True
        if jawab in ("tidak", "t"):
            return False
        print("Jawab dengan 'ya' atau 'tidak'.")


def main():
    # Mulai -> tampilkan judul aplikasi
    tampilkan_judul()

    ganti_daerah = True
    while ganti_daerah:
        # Menu pilih daerah, lalu ambil data cuacanya
        daerah = pilih_daerah()
        cuaca = ambil_cuaca(daerah)

        menu_lain = True
        while menu_lain:
            # Menu informasi (Suhu / Informasi / Pencegahan / Prediksi)
            menu = pilih_menu()
            if menu == "4":
                # Prediksi Cuaca -> pilih waktu prediksi -> tampilkan hasil
                waktu_pilihan = pilih_waktu()
                tampilkan_prediksi(cuaca, waktu_pilihan)
            else:
                tampilkan_informasi(cuaca, menu)

            # Ingin menu lain? (dalam daerah yang sama)
            menu_lain = tanya_ya_tidak("Ingin menu lain (dalam daerah yang sama)?")

        # Ingin pilih daerah lain?
        ganti_daerah = tanya_ya_tidak("Ingin pilih daerah lain?")

    # Selesai
    print("\nTerima kasih telah menggunakan aplikasi. Selesai.")


if __name__ == "__main__":
    main()