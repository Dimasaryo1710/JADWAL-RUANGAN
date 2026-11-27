# AI Log

Tanggal pengerjaan: 27 November 2026. Acuan: video PBO minggu 08, khususnya checklist akhir sekitar menit 26:45, dan PDF modul jadwal/ruangan.

## Bantuan AI selama pengembangan

Permintaan: lengkapi implementasi jadwal/ruangan agar memenuhi video. Area yang dikerjakan: transactional outbox, Observer dan tiga kanal, transisi KRS, saran alternatif, kalender serta pengujian. Hasil kode diperiksa dengan tes otomatis dan demo HTTP. Tidak ada token API asli atau data mahasiswa nyata yang dipakai dalam pengujian.

## Prompt Step 3 untuk aplikasi

Pembentuk prompt ada di `rescheduling.bangun_prompt`. Masukan berisi jadwal asal dan daftar kandidat yang dihasilkan kode. Instruksi pokok:

> Anda adalah scheduling assistant. Pilih maksimal tiga alternatif HANYA dari kandidat yang diberikan. Prioritaskan minimal disruption dan pagi/siang. Kembalikan JSON dengan ID unik yang tersedia.

ID digunakan sebagai representasi pilihan model agar model tidak bisa mengarang waktu atau ruangan. Aplikasi memetakan ID ke objek `{hari, jam, ruangan, reason}` yang sudah diperiksa. Data yang dikirim tidak mencakup nama/email mahasiswa, KRS ID atau API key dalam prompt.

## Eksperimen yang benar-benar diuji

| Kasus | Input simulasi | Hasil |
|---|---|---|
| FakeLLM valid | `{"ids":[1,0]}` untuk dua kandidat | Urutan kandidat mengikuti pilihan; source=openai pada respons mock yang valid |
| FakeLLM di luar daftar | `{"ids":[999]}` | Ditolak; fallback lokal |
| JSON rusak | `not json` | saring_saran mengembalikan daftar kosong |
| Ruangan karangan | Kandidat dengan ruangan Imaginary | Ditolak |
| Duplikat | Alternatif sama dua kali | Hanya satu hasil |
| Slot terisi setelah saran dibuat | Tambahkan jadwal lain pada slot kandidat | Terapkan ditolak HTTP 409; jadwal/KRS semula tetap |

Respons model pada tabel adalah **mock test**, bukan respons dari layanan AI online. Tidak dilakukan klaim hasil live LLM. Ranking online tersedia melalui OPENAI_API_KEY; tanpa key, source=local_constraint_search. Layanan gagal/timeout/JSON tidak sah memicu fallback lokal yang tetap melewati validator.

Contoh prompt dan hasil lokal yang direproduksi disertakan dalam `docs/ai_example.json`. Langkah manual: jalankan server, isi API key bila ingin memakai model online, minta saran, periksa source, lalu terapkan salah satu alternatif.
