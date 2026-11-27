# Jadwal & Ruangan — PBO Minggu 7–8

Implementasi tugas berdasarkan PDF dan checklist akhir video minggu 8: CRUD jadwal, deteksi bentrok, pemeriksaan kapasitas, Observer dengan Email/SMS/Push simulasi log, transactional outbox, integrasi state machine KRS, saran jadwal, dan ekspor kalender semester.

```sh
pip install -r requirements.txt
python start.py
```

Dashboard: http://127.0.0.1:5001. Gunakan virtual environment sesuai [PANDUAN_LENGKAP.md](PANDUAN_LENGKAP.md).

- [Panduan lengkap dan demo](PANDUAN_LENGKAP.md)
- [Sequence diagram](docs/observer_sequence.md)
- [Matriks status KRS](docs/krs_state.md)
- [AI Log](docs/AI_LOG.md)
- [OPAR](docs/OPAR.md)
- [Hasil pengujian](HASIL_PENGUJIAN.md)
- [PR template](.github/pull_request_template.md)

Tes: `python verify_success_criteria.py` — 107 tes, termasuk enam transisi sah dan 42 transisi ilegal. Demo lokal tanpa server: `python demo.py`. Demo dashboard setelah server aktif: `python seed_demo.py` pada database kosong.

AI online memerlukan `OPENAI_API_KEY`; tanpa key, rekomendasi memakai pencarian constraint lokal. Tidak ada email, SMS, atau push asli yang dikirim. Semua data contoh bersifat simulasi. Dokumen lama di `docs/legacy/` adalah arsip.
