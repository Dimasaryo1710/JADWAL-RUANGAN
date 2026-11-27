# OPAR — catatan pengerjaan

## O — Observasi

Versi awal sudah memiliki CRUD, Observer dasar, dan deteksi bentrok. Checklist akhir video minggu 8 juga meminta transactional outbox, pengiriman setelah commit, tiga kanal yang dapat ditukar, KRSInvalidator dengan Actor.SISTEM, matriks transisi, ekspor .ics, serta bukti pengujian dan dokumentasi.

## P — Perencanaan

Gunakan SQLite yang sama untuk jadwal, KRS, audit dan outbox. Pisahkan state machine, penyimpanan transaksi, dispatcher, kanal notifikasi, validator saran dan ekspor kalender. Pertahankan dashboard yang sudah ada lalu tambahkan tindakan untuk demo.

## A — Aksi

1. Tambahkan empat status KRS dan tiga aktor; definisikan enam transisi sah.
2. Simpan perubahan jadwal, audit revisi KRS dan event outbox melalui satu commit. Cache diperbarui setelah commit berhasil.
3. Tambahkan dispatcher, tiga kanal log, ledger pengiriman, subscriber persisten dan retry terbatas.
4. Saring pilihan AI terhadap kandidat dari kode; periksa ulang slot saat diterapkan dan kembalikan HTTP 409 jika sudah terisi.
5. Tambahkan kalender mingguan dengan UID tetap, SEQUENCE, zona waktu Asia/Jakarta dan batas semester.
6. Tambahkan demo, matriks tes, sequence diagram, AI Log, PR template dan panduan penggunaan.

## R — Refleksi

Notifikasi tidak boleh mendahului commit, dan AI tidak boleh menjadi sumber kebenaran ketersediaan slot. Audit membantu menjelaskan mengapa KRS kembali ke REVISION. Ledger membuat simulasi pengiriman tidak ganda saat retry; penggunaan provider nyata tetap memerlukan dukungan idempotency provider. Pengujian rollback dan pembacaan melalui koneksi database kedua memberi bukti integrasi yang lebih kuat daripada sekadar memeriksa log.

Catatan ini merupakan refleksi implementasi, bukan pernyataan pengalaman pribadi mahasiswa. Nama, NIM, dan format laporan dapat disesuaikan oleh pengumpul tugas.
