# Cliper AI

Pemotong video otomatis berbasis AI. Tempel tautan YouTube (atau Google Drive / unggahan), pilih momennya, atur crop, subtitle, judul, dan watermark di Clip Studio, lalu unduh hasilnya.

**Cliper AI** berbasis [Cheat Clip Pro](https://github.com/galihjuansaputra/cheat-clip-pro) oleh **Galih Prastya Juansaputra (Johansa)**. Lisensi MIT asli tetap berlaku — lihat berkas `LICENSE`.

Nama aplikasi ada di satu tempat: [`brand.json`](brand.json). Ubah `name` di situ, lalu jalankan ulang aplikasinya.

---

## Cara menjalankan (paling mudah)

Yang perlu terpasang:

| Alat | Versi |
| --- | --- |
| [Node.js](https://nodejs.org/) | 18 atau lebih baru |
| [Python](https://www.python.org/downloads/release/python-3119/) | **3.10, 3.11, atau 3.12** (bukan 3.13+) |
| [FFmpeg](https://ffmpeg.org/) | wajib, sebaiknya dengan filter `subtitles` (libass) |

Lalu:

**Windows** — klik dua kali `start.bat`

**macOS / Linux**:

```bash
chmod +x start.sh
./start.sh
```

Skrip itu akan:

1. Menolak Node yang terlalu lama, Python 3.13+, atau FFmpeg yang tidak ada, dengan pesan yang jelas.
2. Membuat virtualenv `venv/` dan memasang `requirements.txt` (sekali; berikutnya dilewati).
3. Menjalankan `npm install` jika `node_modules` belum ada.
4. Menyalakan UI dan API. Jika port **27888** atau **27889** sudah dipakai, port kosong berikutnya dipilih dan **kedua server memakai port yang sama**. Tidak ada proses lain yang dimatikan. Buka URL yang tercetak di terminal.

- UI: `http://127.0.0.1:27888` (atau port pengganti yang tercetak)
- API: `http://127.0.0.1:27889`

## Kirim klip ke TikTok (Postiz)

[Postiz](https://postiz.com) adalah penjadwal media sosial. Cliper AI memakai [Public API](https://docs.postiz.com/public-api/introduction) mereka.

1. Buat akun di [postiz.com](https://postiz.com), atau jalankan Postiz sendiri.
2. Di Postiz, sambungkan akun TikTok.
3. Buka **Settings** di Postiz, buat **API key**.
4. Di Cliper AI, bagian **Posting Otomatis (Postiz)**, tempel kunci itu. Biarkan URL kosong untuk cloud (`https://api.postiz.com/public/v1`). Kalau Postiz ada di server sendiri, isi `https://server-anda/api/public/v1`.
5. Klik **Tes Koneksi**, pilih channel TikTok.
6. Setelah render, klik **Kirim ke TikTok** pada klip, atau **Kirim semua klip terpilih**.

Kunci tidak ditulis ke log. Permintaan ke Postiz lewat server lokal. TikTok yang belum diaudit sering hanya menerima privasi **Hanya saya**. Pembuatan postingan dibatasi sekitar 90 permintaan per jam (100 di cloud). Paket Postiz membatasi jumlah channel dan postingan per bulan, bukan batas per jam itu.
- Dokumentasi API: `http://127.0.0.1:27889/docs`

### Pasang FFmpeg

- **Windows:** `winget install Gyan.FFmpeg` lalu buka ulang terminal.
- **macOS:** `brew install ffmpeg-full` (dibutuhkan agar subtitle libass ada).
- **Linux:** `sudo apt update && sudo apt install ffmpeg`

### Kunci Gemini

1. Buka [Google AI Studio](https://aistudio.google.com/) → **Get API key**.
2. Tempel kuncinya di kolom API di aplikasi.
3. Ketik `mock` di kolom kunci jika hanya ingin mencoba dengan data contoh.

### Memakai aplikasi

1. Tempel tautan YouTube.
2. Pilih durasi, lalu **Analisis**.
3. Di Clip Studio atur rasio, crop / face tracking, subtitle, judul, dan watermark. Pratinjau itulah yang di-render.
4. **Batch Render**, lalu unduh MP4 atau ZIP.

---

## Docker

UI dan API berjalan dalam satu kontainer, di port **8000**:

```bash
docker compose up --build
```

Buka `http://127.0.0.1:8000`. Pemeriksaan kesehatan memakai `GET /api/health`.

Variabel opsional (boleh dikosongkan): `GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY`, `SUPADATA_API_KEYS`, `WEBSHARE_PROXY`.

---

## Masalah yang sering muncul

**Banner "backend tidak terdeteksi"**  
Backend Python masih menyala (impor pertama bisa puluhan detik) atau port-nya tidak sama dengan proxy UI. Jalankan lewat `start.bat` / `start.sh` / `npm run dev`, lalu buka URL yang tercetak — jangan menebak portnya. `PORT` di environment **tidak** lagi dipakai sebagai port API, karena itu yang membuat UI menembak proses yang salah.

**Port 27888 / 27889 sudah terpakai**  
Peluncur memilih port kosong dan menyetel UI serta API bersamaan. Vite tidak lagi pindah diam-diam ke port berikutnya (yang dulu bisa menabrak API).

**Hasil render hitam**  
Crop 9:16 dulu meminta jendela yang lebih lebar daripada video vertikal, jadi FFmpeg gagal atau pemutar menampilkan bingkai 16:9 di kanvas vertikal (pita tipis di antara bidang hitam). File sekarang ditandai piksel persegi (`setsar=1`), crop dijepit agar muat, dan encoder yang menulis bingkai hitam dicoba ulang dengan libx264.

**Hasil tidak sama dengan pratinjau**  
Judul tidak lagi dibesar-besarkan 1,30×. Posisi subtitle mengikuti persen yang ada di Clip Studio, termasuk rasio letterbox. Crop yang terlihat di pratinjau (termasuk face tracking) dikirim apa adanya ke renderer.

**`No such filter: subtitles`**  
Pasang FFmpeg dengan libass (`brew install ffmpeg-full` di Mac), lalu jalankan ulang backend.

**`Sign in to confirm you're not a bot`**  
Buka Cookies di header, ekspor `cookies.txt` dari browser, lalu tempel.

---

## English

Cliper AI turns a YouTube, Google Drive, or uploaded video into short clips with subtitles, face-aware crop, titles, and a watermark.

It is based on [Cheat Clip Pro](https://github.com/galihjuansaputra/cheat-clip-pro) by **Galih Prastya Juansaputra (Johansa)**. The original MIT license and copyright notice stay in `LICENSE`.

Change the product name in [`brand.json`](brand.json) only.

### Run

Install Node.js 18+, Python 3.10–3.12, and FFmpeg. Then double-click `start.bat` on Windows, or run `./start.sh` on macOS/Linux. The script creates `venv/`, installs dependencies, and starts both servers. If 27888 or 27889 is taken it picks a free port and keeps the UI proxy on that same API port. Open the URL it prints.

```bash
npm install
python3.11 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
npm run dev
```

Docker serves the built UI and the API together:

```bash
docker compose up --build
```

Open `http://127.0.0.1:8000`.

Paste a Gemini key from [Google AI Studio](https://aistudio.google.com/), or type `mock` to try sample data. Analyze a link, adjust the clip in Clip Studio, then batch-render.

### What was going wrong

- The UI called the API through a proxy that followed the `PORT` environment variable and, when 27888 was busy, Vite moved to the next port by itself. The page and the API stopped talking, so the app said the backend was down. Ports are chosen together now, and the page waits on `/api/health` while Python is still importing.
- A 9:16 crop of a vertical source asked FFmpeg for a window wider than the frame. Landscape sources were scaled onto 1080×1920 while keeping a 16:9 display aspect, so players drew a thin picture between black bars. The crop is clamped, pixels are square, still images are looped for the whole clip, and a black hardware encode is retried on libx264.
- Titles were drawn 30% larger than the preview, letterboxed subtitles were pushed into the lower bar, and the export re-detected the face instead of using the crop on screen. The file now uses the preview's font size, subtitle percent, and crop position.

---

## License

MIT. Copyright (c) 2026 Galih Prastya Juansaputra (Johansa). See `LICENSE`. Do not remove that notice.
