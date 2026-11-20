# QR Photography

Pilot galeri event pada Wi-Fi tempatan. Operator upload JPG dari browser laptop, kemudian pelanggan imbas QR untuk cari, preview dan muat turun foto pada telefon.

## Ujian di Windows

1. Muat turun `QR-Photography-LAN.zip` daripada GitHub Releases atau artifact Actions, kemudian extract.
2. Sambungkan laptop dan telefon ke Wi-Fi yang sama.
3. Jalankan `Start-Local.bat` pada laptop dengan Python 3. Untuk guna semula galeri, buka CMD di folder app dan tetapkan laluan data.

   ```cmd
   Start-Local.bat --data-dir "D:\QR-Photography-Data"
   ```

4. Dalam Admin Upload, pilih **Satu JPG** atau **Bulk dari folder**. Pilihan bulk mengambil semua JPG dan JPEG dalam folder induk dan subfolder. Isi **Kod utama**, contohnya `UTHM`, dan pilih sesi serta zon untuk batch itu. Nombor sambung mengikut kod utama dalam galeri yang sama. Imbas kod QR galeri dari telefon, cari kod foto dan uji download.

Jika dah ada data daripada pilot sebelum ini, gunakan `--data-dir` untuk menunjuk ke folder `data` lama. Hentikan server sebelum membuat salinan sandaran.

## Build dan release

GitHub Actions menjalankan ujian HTTP pada Windows, semak fail Python dan JavaScript, dan simpan ZIP sebagai artifact selepas lulus. Push tag versi seperti `v0.2.0` untuk menerbitkan ZIP kepada Releases.

Untuk jalankan ujian dan bina ZIP secara manual:

```cmd
python -m unittest discover -s tests -v
python scripts/package.py
```

Ujian CI menggunakan foto contoh dan storan sementara. Ujian imbas QR pada telefon dibuat melalui Wi-Fi laptop yang menjalankan app.
