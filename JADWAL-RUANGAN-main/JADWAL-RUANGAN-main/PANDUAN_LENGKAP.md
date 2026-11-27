# Panduan lengkap — versi sesuai checklist video minggu 8

Acuan: PDF modul jadwal/ruangan dan [video PBO minggu 08](https://youtu.be/HpGKeEh--Co?t=1605), khususnya checklist akhir sekitar menit 26:45. Dokumen versi lama berada di `docs/legacy/`.

## 1. Menjalankan aplikasi

Gunakan Python 3.10+. Buka terminal di folder proyek:

```sh
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\activate
pip install -r requirements.txt
python start.py
```

Linux/macOS:

```sh
source .venv/bin/activate
pip install -r requirements.txt
python start.py
```

Buka http://127.0.0.1:5001. API berada di http://127.0.0.1:5000/api. Ctrl+C menghentikan kedua server. Alternatif: jalankan `python api.py` dan `python web_dashboard.py` dalam dua terminal. Jika akses dashboard dari perangkat lain, gunakan alamat IP komputer server pada port 5001; proxy dashboard meneruskan request ke API lokal server.

Data tersimpan di `data/krs.sqlite3`: ruangan, jadwal, status KRS, enrollment, audit, subscriber, outbox dan ledger pengiriman. Nama database dipertahankan untuk kompatibilitas. `KRS_DB_PATH` dapat mengubah lokasinya. Cache jadwal dipulihkan saat server mulai kembali. Semua perubahan jadwal, revisi KRS dan event outbox menggunakan satu transaksi SQLite. Cache baru diubah setelah commit berhasil.

## 2. Demo yang disarankan untuk penilaian

1. Jalankan server pada database kosong. Jika menggunakan data lama untuk demo baru, hentikan server dan pindahkan folder `data` sebagai cadangan terlebih dahulu.
2. Di terminal kedua, jalankan `python seed_demo.py` sekali. Dibuat dua ruangan, SCH001, dua KRS (KRS001 SUBMITTED dan KRS002 APPROVED), serta subscriber mahasiswa/dosen/admin. SCH002 kemudian **diimpor sebagai data bentrok** agar Conflict Resolver dapat didemokan. Pembuatan jadwal normal selalu menolak bentrok.
3. Buka Conflicts. SCH001 dan SCH002 memakai dosen dan ruangan sama pada waktu overlap.
4. Buka Suggestions → masukkan SCH001 → Get Suggestions. Pilih nomor alternatif → Terapkan alternatif. Sistem memeriksa kembali kapasitas, dosen, ruangan dan jadwal mahasiswa sebelum commit. Jika slot sudah dipakai, HTTP 409 dan muat ulang saran.
5. Buka KRS & Notifikasi → Lihat status KRS. Kedua KRS menjadi REVISION. Audit mencatat aktor SISTEM, status lama/baru, alasan dan waktu.
6. Lihat outbox. Event jadwal tersimpan setelah commit dan diproses menjadi SENT. Lihat pengiriman Email/SMS/Push untuk melihat ledger tiga kanal. Terminal API juga menampilkan simulasi ketiga kanal untuk mahasiswa, dosen dan admin yang berlangganan.
7. Isi ID KRS001, tekan Submit KRS. Setelah jadwal bebas bentrok dan isi KRS valid, status kembali SUBMITTED. Tombol Setujui sebagai dosen wali mengubahnya menjadi APPROVED. Tombol Minta revisi berlaku untuk SUBMITTED.
8. Isi awal/akhir semester, misalnya 2026-11-01 sampai 2027-01-31. Klik Unduh kalender .ics. Jika ID KRS diisi, ekspor hanya mata kuliah dalam KRS tersebut; kosongkan ID untuk semua jadwal.
9. Ubah jadwal lagi lalu ekspor ulang dengan rentang semester yang sama. UID event tetap, SEQUENCE naik, dan tanggal/jam event mencerminkan perubahan.

Demo tanpa HTTP/server: `python demo.py` atau `python quick_start.py`. Demo menggunakan database dalam memori, sehingga tidak mengubah database aplikasi. Log diikuti ringkasan KRS REVISION, outbox SENT dan isi kalender.

## 3. Pemetaan checklist video

| Checklist | Implementasi / bukti |
|---|---|
| CRUD, bentrok 3 dimensi, capacity check | SchedulingService; interval index per hari; API dan dashboard |
| ScheduleSubject + 3 observer | ScheduleSubject, StudentObserver, LecturerObserver, AdminObserver |
| Email/SMS/Push via log | NotificationManager + EmailChannel/SMSChannel/PushChannel |
| Outbox + OutboxDispatcher setelah commit | SQLite unit of work; tabel outbox; dispatcher setelah CRUD commit |
| KRSInvalidator + Actor.SISTEM | workflow.py; audit SUBMITTED/APPROVED → REVISION |
| 42 transisi ilegal | test_video_requirements.TransitionMatrixTests: 48 tes terpisah, 6 sah dan 42 ilegal |
| Prompt Step 3 + saring_saran | rescheduling.py; bangun_prompt dan saring_saran |
| Conflict Resolver | Dashboard Conflicts/Suggestions; apply diperiksa ulang |
| Sequence diagram di docs/ | docs/observer_sequence.md |
| Ekspor .ics | calendar_export.py; API dan tombol dashboard |
| Empat tes utama | test_01_observer…, test_02_observer…, test_03_approved…, test_04_fake_llm… |
| AI Log + OPAR + PR template | docs/AI_LOG.md, docs/OPAR.md, .github/pull_request_template.md |

## 4. Aturan jadwal dan rekomendasi

Interval waktu bersifat setengah terbuka: 08:00–10:00 tidak berbenturan dengan 10:00–12:00. Indeks berupa BST seimbang dengan maximum end time pada subtree, dikelompokkan per hari. Kasus semua jadwal overlap masih dapat menghasilkan kuadratik banyak pasangan; tidak mengklaim semua kasus O(n log n).

Jenis `room_conflict` dan `lecturer_conflict` memblokir perubahan normal. Kelas paralel dengan ruangan dan dosen berbeda menghasilkan `time_overlap` severity low sebagai informasi; diperbolehkan selama tidak menabrak mata kuliah mahasiswa pada KRS terkait. `capacity_exceeded` disediakan engine untuk pemeriksaan data eksternal; create/update normal menolak sebelum tersimpan.

Kapasitas menggunakan maksimum angka peserta pada jadwal dan jumlah KRS terdaftar. Durasi rekomendasi tetap sama dengan kelas semula; slot 08:00–18:00 dihitung dari kode. Kandidat diperiksa kapasitas, ruangan, dosen dan KRS terkait, lalu diberi ranking pagi/siang dan gangguan minimal. Hasil boleh kurang dari tiga jika kandidat valid tidak cukup. Alternatif yang sama dengan slot asal atau duplikat disingkirkan.

`POST /api/schedules/import` adalah jalur eksplisit untuk data bentrok warisan/demo, tetap memeriksa kapasitas dan rentang waktu. Dashboard membuat jadwal melalui endpoint normal; tombol penerapan alternatif tidak memakai jalur import.

## 5. Outbox, Observer dan kanal

Urutan simpan: BEGIN → ubah jadwal/SEQUENCE → KRSInvalidator dan audit → insert outbox → COMMIT → dispatcher → observer/kanal → ledger → SENT. Bila transaksi gagal, jadwal/KRS/outbox rollback bersama dan tidak ada delivery baru. Pengujian memakai trigger SQLite yang menggagalkan insert outbox untuk membuktikannya.

Subscriber dengan jenis dan ID sama didaftarkan satu kali; pendaftaran ulang memperbarui alamat/scope. `schedule_ids` membatasi penerima pada jadwal terdampak. Subscriber tanpa scope menerima semua jadwal. Subscriber disimpan agar pending event dapat diproses setelah restart.

Setiap kanal dapat diganti melalui daftar `service.notifications.channels`. Implementasi yang disertakan hanya EmailChannel, SMSChannel dan PushChannel **simulasi log**. Ledger memakai kunci `event_id:recipient:channel`; keberhasilan satu kanal tidak dikirim ulang saat kanal lain dicoba ulang. Kesalahan satu observer diisolasi dari observer lain.

Dispatcher mencoba ulang event PENDING, maksimal tiga attempt per event, lalu FAILED. Saat API dijalankan langsung, worker melakukan dispatch tiap lima detik. Tombol Proses retry tertunda juga dapat dipakai. FAILED tetap tersimpan untuk pemeriksaan; tombol tersebut tidak mereset batas percobaan. Jaminan pengiriman tidak ganda berlaku pada simulasi dengan ledger. Integrasi provider email/SMS sungguhan memerlukan idempotency provider untuk menutup celah crash antara pengiriman eksternal dan commit ledger.

## 6. Status KRS

Lihat [enam transisi sah](docs/krs_state.md). Pendaftaran KRS baru menghasilkan DRAFT. Isinya hanya dapat diedit ketika DRAFT/REVISION. Submit selalu memeriksa kembali keberadaan jadwal, kapasitas, bentrok sumber daya dan overlap mata kuliah mahasiswa. KRS SUBMITTED/APPROVED yang terdampak update/delete jadwal kembali REVISION oleh SISTEM. DRAFT/REVISION tidak diubah otomatis.

`Actor` pada UI/API adalah simulasi peran untuk tugas. Tidak ada login; server demonstrasi belum mengikat aktor ke identitas pengguna atau sistem kampus eksternal.

## 7. AI online dan fallback

Tanpa key, `source=local_constraint_search`: ranking constraint lokal. Untuk menggunakan LLM, isi environment variable sebelum menjalankan server. `.env.example` hanya contoh, tidak dibaca otomatis.

PowerShell:

```powershell
$env:OPENAI_API_KEY="ISI_API_KEY_SENDIRI"
$env:OPENAI_MODEL="gpt-4o-mini"
python start.py
```

Linux/macOS:

```sh
export OPENAI_API_KEY="ISI_API_KEY_SENDIRI"
export OPENAI_MODEL="gpt-4o-mini"
python start.py
```

Model hanya memilih ID dari maksimum 30 kandidat yang sudah lolos pemeriksaan. ID dipetakan menjadi JSON objek hari, jam, ruangan dan reason, lalu diperiksa `saring_saran`. Struktur/ID salah, duplikat, timeout atau error layanan memicu fallback lokal. Model tidak mendapat nama/email mahasiswa, daftar KRS atau API key dalam prompt. Respons mencantumkan source=openai hanya pada pilihan model yang diterima.

Pengujian menggunakan FakeLLM/mock, tanpa menghubungi API online. Pemakaian online memerlukan API key dan dapat dikenai biaya layanan. Rujukan: https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat.

## 8. API utama

| Method | Endpoint | Fungsi |
|---|---|---|
| POST/GET | /api/rooms | Tambah/list ruangan |
| POST/GET | /api/schedules | Tambah/list jadwal |
| GET/PUT/DELETE | /api/schedules/{id} | Detail/edit/hapus |
| GET | /api/conflicts | Daftar bentrok |
| POST | /api/suggestions | Kandidat alternatif |
| POST/GET | /api/krs | Simpan draft/revisi, list status dan audit |
| POST | /api/krs/{id}/transition | Transisi target + actor |
| POST | /api/observers | Daftar/update subscriber |
| GET | /api/notifications | Riwayat event notifikasi |
| GET | /api/deliveries | Pengiriman Email/SMS/Push yang berhasil |
| GET | /api/outbox | Status event dan attempt |
| POST | /api/outbox/dispatch | Proses PENDING |
| GET | /api/calendar.ics | Ekspor jadwal berulang satu semester |
| POST | /api/schedules/import | Impor eksplisit data bentrok demo |

Contoh payload:

```json
{"krs_id":"KRS001","student_id":"M001","email":"m@example.test","schedule_ids":["SCH001"]}
```

```json
{"target":"SUBMITTED","actor":"MAHASISWA","reason":"Pengajuan KRS"}
```

```json
{"schedule_id":"SCH001","num_suggestions":3}
```

Kalender: `/api/calendar.ics?start=2026-11-01&end=2027-01-31&krs_id=KRS001`. Rentang tanggal wajib valid; tanpa parameter, rentang default hari ini sampai 16 minggu berikutnya. Kalender berisi VEVENT berulang mingguan, VTIMEZONE Asia/Jakarta, UID stabil, SEQUENCE, escape teks dan line folding UTF-8. Event yang dihapus tidak disertakan dalam ekspor berikutnya; feed pembatalan kalender otomatis tidak termasuk demo ini.

## 9. Pengujian

```sh
python verify_success_criteria.py
```

Atau:

```sh
python -m unittest discover -p "test_*.py" -v
```

107 tes: 25 tes awal, 17 regresi, 48 matriks transisi (6 legal/42 ilegal), dan 17 tes persyaratan video. Hasil rinci serta validasi HTTP ada di HASIL_PENGUJIAN.md. `test_api.py` lama berupa demo HTTP terpisah, tidak dihitung sebagai unittest.

## 10. Migrasi dari versi sebelumnya

Status lama `valid` dimigrasikan menjadi DRAFT; `invalid` menjadi REVISION. Kolom audit baru ditambahkan otomatis. Versi lama hanya menyimpan KRS secara persisten, sehingga jadwal lama yang sebelumnya hanya ada dalam memori tidak dapat dipulihkan dari database. Versi ini menyimpan jadwal dan ruangan juga. Gunakan database kosong untuk mengikuti seed_demo secara persis; jangan jalankan seed dua kali pada database yang sama.
