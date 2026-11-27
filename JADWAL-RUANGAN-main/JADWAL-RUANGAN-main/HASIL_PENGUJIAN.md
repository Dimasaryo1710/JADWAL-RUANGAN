# Hasil pengujian versi sesuai video

Tanggal: 27 November 2026.

## Suite otomatis

Perintah yang dijalankan: `python verify_success_criteria.py`.

**107 tes lulus, tanpa failure/error.**

| Kelompok | Jumlah | Hasil |
|---|---:|---|
| Tes awal modul | 25 | PASS |
| Regresi PDF/API | 17 | PASS |
| Matriks KRS — transisi sah | 6 | PASS |
| Matriks KRS — transisi ilegal | 42 | PASS |
| Persyaratan video dan integrasi | 17 | PASS |
| Total | 107 | PASS |

Empat tes inti video: notifikasi tidak ganda, isolasi observer gagal, KRS APPROVED/SUBMITTED menjadi REVISION oleh SISTEM, dan saran FakeLLM yang tidak valid ditolak.

Pengujian tambahan mencakup rollback jadwal/KRS/outbox secara atomik, larangan dispatch sebelum commit, pembacaan data yang telah commit dari koneksi SQLite kedua, pemulihan pending event dan subscriber setelah restart, retry kanal tanpa mengulang email berhasil, batas tiga attempt, penolakan apply saran basi, validasi submit KRS, kalender berulang dengan UID tetap/SEQUENCE meningkat, UTF-8 line folding, serta dua ID ruangan berbeda dengan nama sama.

## Demo HTTP yang dijalankan

Server API dan dashboard dijalankan sebagai proses terpisah dengan database sementara. `seed_demo.py` dijalankan, lalu seluruh tindakan di bawah dilakukan melalui proxy HTTP dashboard:

1. KRS001 awal SUBMITTED dan KRS002 awal APPROVED.
2. Impor data bentrok menghasilkan room_conflict dan lecturer_conflict yang bisa ditampilkan.
3. API memberikan tiga alternatif valid; pilihan pertama berhasil diterapkan.
4. Bentrok sumber daya terselesaikan.
5. Kedua KRS menjadi REVISION; audit terakhir beraktor SISTEM.
6. Seluruh event yang didemokan berstatus SENT.
7. Ledger mencatat EMAIL, SMS, PUSH untuk StudentObserver, LecturerObserver dan AdminObserver.
8. Unduhan .ics melalui proxy menghasilkan text/calendar dengan UID SCH001 yang tetap dan SEQUENCE:1.
9. Setelah slot rekomendasi berikutnya diisi oleh kelas lain, penerapan rekomendasi lama ditolak HTTP 409.

Bukti ringkas: `docs/http_demo_evidence.json`. Contoh kalender dari demo: `docs/example_calendar.ics`.

## Pemeriksaan lain

- Sintaks JavaScript dashboard diperiksa menggunakan `node --check`: PASS.
- Demo lokal `python demo.py`: PASS.
- Output prompt dan rekomendasi lokal direproduksi di `docs/ai_example.json`.
- Tes AI memakai mock/FakeLLM. API LLM online belum diuji dengan kredensial asli.
- Pengiriman Email/SMS/Push adalah simulasi log sesuai tugas, tanpa pesan eksternal sungguhan.

Arsip hasil versi lama ada di docs/legacy dan tidak digunakan sebagai bukti untuk versi ini.
