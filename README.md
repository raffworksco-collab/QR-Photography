# QR Photography

Galeri foto untuk event. Operator import JPG dari laptop atau terima JPG daripada app Android QR Photographer. Tetamu imbas QR event untuk cari, pratonton dan muat turun foto. Fail galeri dan pangkalan data berada pada laptop operator.

## Mula di Windows

1. Buka `QRPhotography.exe` daripada artifact **Windows-Operator**. Pilih **Event baharu**, tetapkan folder data, kemudian tekan **Buka panel event**. Untuk mod Wi-Fi setempat, ekstrak `QR-Photography-LAN.zip` dan jalankan `Start-Local.bat` dengan Python 3. Gunakan folder data berasingan bagi setiap event.

   ```cmd
   Start-Local.bat --data-dir "D:\QR-Photography-Data\Event-UTHM"
   ```

2. Buka **Panduan mula** dalam panel operator. Untuk upload dari telefon, sambungkan telefon ke Wi-Fi laptop dan imbas **QR Sambungan Jurugambar** dalam app Android QR Photographer.
3. Pilih **Satu JPG** atau **Bulk dari folder**. Mod folder termasuk semua JPG/JPEG dalam subfolder. Isi kod utama, sesi dan zon. Kod seperti `UTHM-00001` bernombor mengikut galeri. Jika auto-publish dimatikan, terbitkan gambar dari **Retouch & Publish**.
4. Buka **QR Galeri Tetamu**. Dialog memaparkan QR untuk event yang sedang dibuka dan membolehkan operator muat turun PNG. Imbas dari telefon, cari kod foto dan cuba muat turun.

Jika dah ada data pilot, guna `--data-dir` yang menunjuk ke folder lama untuk buka galeri dan nombor foto yang sama. Hentikan server sebelum menyalin seluruh folder untuk sandaran.

## Sambungan dan AI

**Sambungan event** menunjukkan status server laptop dan sambungan gateway bagi event yang dibuka. Dalam app Windows, QR event menggunakan pautan internet. Laptop mesti terus menjalankan event dan tersambung ke gateway. Jika gateway sedang cuba menyambung semula, guna **Buka galeri Wi-Fi** pada telefon di rangkaian yang sama. Mod `Start-Local.bat` menghasilkan QR Wi-Fi setempat.

Uji pautan Wi-Fi dari telefon. Jika gagal, semak kedua-dua peranti berada pada rangkaian yang sama, IP laptop dan Windows Firewall. Jika mod LAN memilih IP VPN, tentukan IPv4 Wi-Fi dengan `ipconfig`, kemudian jalankan `Start-Local.bat --ip IP-LAPTOP` bersama pilihan folder data asal.

Status AI ada dalam **Panduan mula**. Untuk `Start-Local.bat`, jalankan `Setup-AI.bat` sekali dengan Python 3.12 x64 dan internet, kemudian buka semula galeri untuk guna carian selfie dan retouch.

## Sambung upload batch

Panel menunjukkan jumlah gambar Live, ditahan, sudah ada, gagal, sedang diproses dan menunggu. Tekan **Jeda selepas fail ini** untuk berhenti selepas fail semasa. Jika sambungan terputus atau server masih gagal menerima fail selepas cubaan semula, batch dijeda supaya baki fail kekal menunggu.

Biarkan tab upload terbuka. Selepas sambungan pulih, tekan **Cuba semula yang gagal** dan **Sambung fail menunggu** untuk teruskan tanpa pilih semula folder. Jika tab ditutup atau dimuat semula, pilih semula folder asal. JPG yang sudah diterima dikesan sebagai pendua dan mengekalkan kod asal.

## Build dan release

GitHub Actions menjalankan ujian HTTP pada Windows, semak fail Python dan JavaScript, dan simpan ZIP sebagai artifact selepas lulus. Push tag versi seperti `v0.2.0` untuk menerbitkan ZIP kepada Releases.

Untuk jalankan ujian dan bina ZIP secara manual:

```cmd
python -m unittest discover -s tests -v
python scripts/package.py
```

Ujian CI menggunakan foto contoh dan storan sementara. Ujian imbas QR pada telefon dibuat melalui Wi-Fi laptop yang menjalankan app.

## 0.1.8 — interactive design preview

Install the AI requirements with Python 3.12 and run `python setup_ai.py`, then `python preview_server.py`. Open http://127.0.0.1:18746/gallery/index.html for guests or /gallery/admin.html for the operator. Guest submissions, moderation and four-event selfie search are local prototype features. The portrait fixture is the public-domain NASA astronaut image distributed by scikit-image. Reviewed submissions are stored in a temporary local SQLite database.
