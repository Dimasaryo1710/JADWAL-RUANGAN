# State machine KRS

Empat status, tiga aktor. Seluruh kombinasi 4 × 4 × 3 = 48 diperiksa oleh tes otomatis.

| Asal | Tujuan | Aktor | Kegunaan |
|---|---|---|---|
| DRAFT | SUBMITTED | MAHASISWA | Ajukan KRS pertama |
| REVISION | SUBMITTED | MAHASISWA | Ajukan kembali setelah koreksi |
| SUBMITTED | APPROVED | DOSEN_WALI | Persetujuan |
| SUBMITTED | REVISION | DOSEN_WALI | Minta revisi |
| SUBMITTED | REVISION | SISTEM | Jadwal berubah |
| APPROVED | REVISION | SISTEM | Jadwal berubah setelah disetujui |

Enam kombinasi di atas sah, 42 kombinasi lain ditolak, termasuk transisi ke status yang sama. `KRSInvalidator` hanya menyentuh SUBMITTED/APPROVED. DRAFT/REVISION tetap diperiksa ulang saat submit. Setiap transisi sah mencatat aktor, status lama/baru, alasan dan waktu UTC.

Saat KRS masih SUBMITTED/APPROVED, isinya tidak boleh diedit langsung. Dosen wali dapat mengembalikan SUBMITTED ke REVISION; perubahan jadwal dapat mengembalikan SUBMITTED/APPROVED ke REVISION sebagai SISTEM. Setelah diperbaiki, mahasiswa harus menekan Submit lagi.

Aktor pada endpoint demo dipilih secara eksplisit, belum terikat autentikasi role. Aturan transisi tetap ditegakkan di layanan, sedangkan penerapan ke sistem kampus produksi memerlukan pemetaan aktor dari sesi pengguna.
