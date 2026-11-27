# Sequence diagram: perubahan jadwal dan notifikasi

```mermaid
sequenceDiagram
    participant A as Admin
    participant S as SchedulingService
    participant D as SQLite
    participant O as OutboxDispatcher
    participant N as NotificationManager
    A->>S: Terapkan alternatif
    S->>S: Periksa ulang kapasitas dan bentrok
    S->>D: BEGIN IMMEDIATE
    S->>D: UPDATE jadwal dan SEQUENCE
    S->>D: KRSInvalidator: SISTEM → REVISION
    S->>D: INSERT outbox PENDING
    alt Transaksi berhasil
        S->>D: COMMIT
        S->>O: dispatch
        O->>D: Ambil event PENDING
        O->>N: Kirim ke observer terdampak
        N->>N: Mahasiswa, dosen, admin
        N->>N: Email / SMS / Push via log
        N->>D: Simpan idempotency key tiap pengiriman
        O->>D: SENT atau retry terbatas
        S-->>A: Berhasil
    else Transaksi gagal
        S->>D: ROLLBACK
        S-->>A: Perubahan dibatalkan
    end
```

`NotificationManager` memanggil setiap observer secara terisolasi. Satu penerima atau kanal gagal tidak menghentikan penerima lain. Pengiriman yang sudah tercatat tidak diulang pada retry event yang sama. Worker berjalan tiap lima detik ketika API dijalankan, maksimal tiga percobaan per event; status akhir `FAILED` tetap tersimpan untuk pemeriksaan.
