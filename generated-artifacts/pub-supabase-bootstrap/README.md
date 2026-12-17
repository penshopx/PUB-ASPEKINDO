# Paket bootstrap Supabase PUB ASPEKINDO — lokal, belum diterapkan

Target yang disetujui: proyek PUB ASPEKINDO di Singapura (`jmkjomjomkwiztjusdbz`).

## Isi

- `bootstrap.sql` — gabungan 95 migrasi, sesuai urutan versi/nama file.
- `migration-manifest.csv` — urutan, ukuran, dan SHA-256 setiap sumber migrasi.
- `bootstrap.sql.sha256` — checksum untuk file gabungan.
- `migrations/` di dalam ZIP — salinan 95 file sumber asli.

File ini hanya disiapkan di workspace. Tidak ada koneksi database yang dibuka,
SQL jarak jauh yang dijalankan, secret yang dibaca/diubah, atau runtime aplikasi
yang dialihkan.

## Periksa sebelum menjalankan

1. Pastikan dashboard yang terbuka adalah proyek PUB ASPEKINDO di Singapura dengan ref di atas.
2. Pastikan proyek benar-benar baru/kosong. Inventaris lokal tidak dapat membuktikan isi database hosted.
3. Pemilik sudah mengonfirmasi bahwa akun bootstrap Super Admin yang ditetapkan dalam `20260831010000_manage_aspekindo_admin_accounts.sql` dipertahankan untuk proyek baru.
4. Tinjau `20260228045441_f542fd08-3821-4d26-b52e-032b2078bcfc.sql`: migrasi menghapus lalu mengisi ulang tabel konten inovasi. Ini aman hanya bila target memang baru dan tidak ada data yang perlu dipertahankan.
5. Migrasi mengatur bucket dan kebijakan Storage, tetapi tidak memulihkan file lama, akun Auth, data peserta, atau berkas proyek yang terhapus.

## Pilihan penerapan

**Lebih disarankan:** gunakan Supabase CLI dengan 95 file sumber aslinya, bukan file gabungan, setelah target dan identitas admin diverifikasi. Ini menjaga riwayat migrasi.

Jika tetap menggunakan SQL Editor secara manual, jalankan hanya pada proyek baru yang telah diverifikasi dan pahami bahwa:

- paket gabungan tidak dibungkus menjadi satu transaksi global; bila terjadi error di tengah, sebagian migrasi sebelumnya mungkin sudah berlaku;
- jangan langsung menjalankan ulang seluruh paket setelah kegagalan; hentikan, catat migrasi terakhir yang berhasil, lalu periksa skema sebelum melanjutkan;
- eksekusi manual tidak otomatis mencatat 95 versi ke tabel riwayat migrasi Supabase. Jangan gunakan `supabase db push` sesudahnya sampai riwayat migrasi diperbaiki melalui mekanisme CLI yang sesuai dan status setiap migrasi diverifikasi.

Tidak ada langkah di atas yang dilakukan oleh Agent. Penerapan database dan pengalihan runtime masih memerlukan persetujuan serta verifikasi target terpisah.

## Batas verifikasi

Pemeriksaan lokal memastikan 95 file tersedia, versi unik, urutan stabil, dan checksum cocok. SQL belum diuji pada proyek Supabase baru; skema hosted, Auth, Storage, dan alur aplikasi belum tervalidasi.
