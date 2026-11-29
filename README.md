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

## Testing the mobile workflow (0.1.9)

1. Open the Windows event desk. Create and open four events on the same laptop. In each desk, open **Settings → Guest gallery banner**, enter the same **Search group**, and save.
2. Connect the guest phone to the laptop Wi-Fi. Scan **Guest gallery pass** with the phone camera. Select an image under **Share your event photos** and tap **Send for review**.
3. Open **Review & publish** on that event desk, refresh the list and filter by **Guest submission**. Select the photo and click **Publish selected**. Refresh the gallery on the phone.
4. Publish a photo of the same person in each event and allow time for indexing. Tap **Find photos with a selfie**, supply a clear single-face selfie and run the search. Results identify the source event. Stop one event and repeat to see partial results. Try a selfie with two visible faces to check the validation message.
5. Install the Android APK for the photographer workflow. Start USB transfer or select JPGs, then use **Connect to event** to scan the crew pass, or open the shared crew link on the event Wi-Fi. Guests use their mobile browser.

The internet gateway must run this version's guest assets and upload route for remote access.

### Windows and Android UI in 0.1.10

Open **Photography workspace** in the Windows launcher and select an event card. The operator desk opens on **Overview**. Its sidebar leads to **Import photos**, **Review & publish**, **Connection**, **Guest submissions**, and **Settings → Guest gallery banner**. The guest and photographer passes are under **Event access**. The Android camera station groups event pairing, photo transfer and receipt history into separate panels.

### 0.1.11 settings and guest sharing

**Settings** contains publishing, photo zones, guest cover text and linked selfie search. Auto-publish applies to new operator imports and photographer transfers. Guest photos always enter **Review & publish**. Select **Guest submission** in the photographer filter to find them. Removing a zone keeps existing photo metadata. **Delete event** removes the registration from the launcher and preserves the event folder.

**Event Wi-Fi** is a direct connection to the laptop. **Internet** uses the Render gateway and requires the event laptop to stay online. **Connection** shows gateway status, the available gallery links and local AI readiness. Guests can share the QR image through the phone share sheet on supported browsers, or share the gallery link on WhatsApp and attach the saved QR image.

### 0.1.12 event workflow

New events use the built-in gallery cover and start with auto-publish off. In Settings, choose a JPG or PNG up to 8 MB (recommended 1920 × 1080), edit the banner beside its preview, then save. Select the same registered event name in each linked event’s Search group dropdown. Existing saved group names remain selectable.

Import reads the EXIF capture time first and uses the displayed fallback when EXIF has no readable timestamp. Review & publish opens on Awaiting review in arrival order. Guest submissions are ordered by receipt, earliest first.

Delete event stops the host, backs up the received originals to a verified ZIP beside the event folder, then deletes the folder. ZIP entries are grouped by guest, photographer or operator. Older unnamed photographer uploads shared the operator credit and appear under Operator. Additional files inside the managed photo store are preserved; folders containing unrelated top-level items are protected.

QR Photographer shows the installed version and connected event. Disconnect stops USB capture and pauses that event’s queue until you pair with it again.
