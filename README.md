# Process Mining Event Log Analyzer (Tahap 1 + Tahap 2)

Aplikasi desktop (Python, Tkinter, PM4Py) untuk menganalisis event log.

- **Tahap 1 - analisis event log yang dinamis.** Pengguna memuat log, menyusun
  pertanyaannya sendiri dari filter yang bisa ditumpuk, lalu melihat jumlah case,
  cycle time, bukti event, dan mengekspor hasilnya. Soal-soal Bab 11 (11.7 A-E,
  11.15, 11.18, 11.22) hanyalah **preset** di atas mesin yang sama, sehingga soal
  baru bisa dijawab tanpa mengubah kode.
- **Tahap 2 - process discovery dan kualitas model (log Sepsis).** Menu
  *Discovery* menjalankan Alpha Miner dan Inductive Miner, menampilkan Petri net,
  lalu menghitung soundness dan empat metrik kualitas model dengan fungsi PM4Py.

Aplikasi bersifat umum: tidak ada nama aktivitas, nama berkas, atau hasil yang
ditanam di kode, sehingga dapat dipakai pada log XES atau CSV lain.

## Prasyarat

| Kebutuhan | Keterangan |
| --- | --- |
| Python | 3.11 atau lebih baru (diuji dengan Python 3.12.5 di Windows) |
| Tkinter | Sudah termasuk installer Python untuk Windows dan macOS. Di Debian/Ubuntu: `sudo apt install python3-tk` |
| **Graphviz** | **Wajib** untuk menggambar Petri net (menu Discovery). Perintah `dot` harus bisa dijalankan dari terminal (lihat di bawah) |
| Dataset | Tidak disertakan di repository karena ukurannya besar (lihat [Dataset](#dataset)) |

### Memasang Graphviz

- **Windows:** `winget install Graphviz.Graphviz`, atau unduh installer dari
  <https://graphviz.org/download/> dan centang opsi **Add Graphviz to the system PATH**.
  Setelah itu **tutup dan buka lagi terminal**.
- **macOS:** `brew install graphviz`
- **Debian/Ubuntu:** `sudo apt install graphviz`

Cek pemasangan (harus menampilkan versi, bukan error):

```bash
dot -V
```

## Instalasi

**Windows (Command Prompt):**

```bat
git clone https://github.com/dndxray/bpic17-event-log-analyzer.git
cd bpic17-event-log-analyzer

python -m venv .venv
.venv\Scripts\activate

python -m pip install --upgrade pip
pip install -r requirements.txt
```

**Linux / macOS:**

```bash
git clone https://github.com/dndxray/bpic17-event-log-analyzer.git
cd bpic17-event-log-analyzer

python3 -m venv .venv
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt
```

Dependency (`requirements.txt`): `pm4py==2.7.23.12`, `pandas==3.1.1`,
`numpy==2.5.5`, `pytest==9.2.0`, `Pillow>=10.0`.

### Dataset

Buat folder `data/` di root proyek lalu simpan berkas log di dalamnya (folder ini
diabaikan git).

| Dataset | Dipakai untuk | Sumber |
| --- | --- | --- |
| BPI Challenge 2017 | Tahap 1 | 4TU.ResearchData: <https://data.4tu.nl/articles/dataset/BPI_Challenge_2017/12696884> |
| Sepsis Cases - Event Log | Tahap 2 | 4TU.ResearchData (cari "Sepsis Cases - Event Log") |

Berkas `.xes.gz` dapat dibuka langsung tanpa diekstrak.

## Menjalankan aplikasi

Aktifkan venv, lalu dari folder root proyek (folder yang berisi `main.py`):

```bash
python main.py
```

Menu di sisi kiri: **Overview**, **Filter Builder**, **Case Explorer**,
**Discovery**, **About**. Tombol **Hitung ulang** memproses ulang log yang aktif;
**Reset** mengosongkan semua hasil.

Alur umum:

1. **Impor**: klik `Pilih file log`, pilih berkas `.xes`, `.xes.gz`, atau `.csv`/`.tsv`.
   Jika kolom tidak standar (atau berkas CSV), muncul dialog **pemetaan kolom**.
2. Ringkasan log tampil (jumlah case, event, aktivitas, atribut, dan pemetaan kolom).
3. Pilih menu sesuai kebutuhan (Filter Builder untuk Tahap 1, Discovery untuk Tahap 2).

Impor pertama pada log besar bisa lama karena PM4Py membaca seluruh XES. Hasilnya
disimpan sebagai cache `.pkl` di samping berkas log, sehingga impor berikutnya cepat.

## Panduan Tahap 2: Discovery

Semua nilai dihitung dari log yang dimuat lewat GUI, tanpa nilai, nama berkas, atau
nama aktivitas yang ditanam.

| Kode | Fitur | Lokasi |
| --- | --- | --- |
| F08 | Impor XES, ringkasan (case, event, aktivitas, atribut, pemetaan case/activity/timestamp), pesan error berkas tidak valid | `import_panel.py`, `validation.py`, `log_summary.py` |
| F09 | Alpha Miner (default) dan Inductive Miner (`noise_threshold=0.0`); menghasilkan Petri net, initial marking, dan final marking | `discovery.py` |
| F10 | Visualisasi Petri net, zoom (scroll mouse), Fit, 100%, ekspor PNG dan SVG; marking ditampilkan sebagai teks | `discovery_panel.py` |
| F11 | Soundness lewat `pm4py.check_soundness` (Sound / Not Sound / N/A + alasan) | `quality.py` |
| F12 | Fitness, precision, generalization, simplicity lewat fungsi bawaan PM4Py (parameter default) | `quality.py` |

### Langkah penggunaan

1. Klik `Pilih file log`, pilih berkas Sepsis (`.xes` atau `.xes.gz`), lalu lihat ringkasan log.
2. Buka menu **Discovery**.
3. Pilih algoritma `alpha` (tanpa parameter tambahan), lalu klik **Jalankan Discovery**.
   Untuk `inductive`, isi `noise` = `0.0`.
4. Setelah selesai, panel menampilkan aturan/parameter dan versi PM4Py, jumlah case,
   event, place, transition, **initial dan final marking**, status **soundness** beserta
   alasannya, empat metrik, waktu discovery dan evaluasi, serta Petri net (zoom dengan
   scroll, tombol `Fit` dan `100%`). Untuk Inductive Miner, process tree juga ditampilkan.
5. Simpan gambar dengan `Simpan PNG...` atau `Simpan SVG...`.
6. Catat hasil dengan **Catat hasil ke CSV...** (baris ditambahkan; header berisi nama
   log, preprocessing, algoritma, parameter, versi PM4Py, jumlah case/event, waktu
   discovery, jumlah place/transition, soundness, alasan, dan empat metrik). Ulangi
   dengan algoritma lain ke berkas CSV yang sama.
7. Tombol **Arti metrik** menjelaskan makna tiap dimensi kualitas.

### Fungsi PM4Py yang dipanggil

`discover_petri_net_alpha`, `discover_process_tree_inductive` (lalu
`convert_to_petri_net`), `check_soundness`, `fitness_token_based_replay` (nilai
`log_fitness`), `precision_token_based_replay`, `generalization_tbr`,
`simplicity_petri_net`. Jika suatu fungsi gagal atau menghasilkan NaN, GUI menampilkan
**N/A** beserta penyebabnya (bukan 0), dan hasil lama dikosongkan. Hasil
`check_soundness` berupa tuple `(bool, diagnostik)`; yang dibaca adalah elemen pertama.

### Protokol evaluasi

- Kedua algoritma memakai log yang sama dengan urutan event yang sama (`prepare_log`:
  urut per case lalu timestamp, stabil).
- Waktu discovery hanya mengukur pemanggilan miner (tidak termasuk impor dan render).
  Untuk Inductive Miner, waktu itu sudah termasuk konversi process tree ke Petri net.
- Satu model diproses pada satu waktu.
- Soundness dijalankan di proses terpisah dengan batas waktu yang dapat diatur di GUI
  (bawaan 600 detik). Jika lewat batas, hasilnya N/A beserta alasannya.
- Gambar Petri net dibuat PM4Py lewat **Graphviz**. Proses berjalan di background
  thread sehingga GUI tetap responsif.

### Catatan: percepatan soundness (`fast_mct.py`)

Soundness tetap dihitung dengan memanggil `pm4py.check_soundness` (Woflan). Selama
pemanggilan itu, `quality.py` sementara mengganti fungsi pembangun minimal coverability
tree dengan `fast_mct.py`: logikanya sama dengan PM4Py, tetapi pencarian marking
memakai hash/bitmap dan bukan pemindaian linear. Penggantian dipulihkan setelah
pemeriksaan. Kesamaan hasil diuji di `tests/test_fast_mct.py` (80 net acak: node,
marking, dan edge identik) dan `tests/test_quality.py` (status soundness sama dengan
pemanggilan PM4Py biasa).

## Konfigurasi dan hasil eksperimen Sepsis

| Butir | Nilai |
| --- | --- |
| Dataset | Sepsis Cases - Event Log (4TU.ResearchData), berkas `Sepsis Cases - Event Log.xes.gz` |
| Log yang dievaluasi | log penuh (tanpa subset): 1.050 case, 15.214 event, 16 aktivitas, 32 atribut |
| Pemetaan | Case ID = `case:concept:name`, Aktivitas = `concept:name`, Timestamp = `time:timestamp`, Lifecycle = `lifecycle:transition` |
| Preprocessing | urut per case lalu timestamp (stabil); sama untuk kedua algoritma |
| Alpha Miner | pengaturan default PM4Py |
| Inductive Miner | `noise_threshold = 0.0` (varian IM) |
| Evaluasi | `check_soundness`, `fitness_token_based_replay` (`log_fitness`), `precision_token_based_replay`, `generalization_tbr`, `simplicity_petri_net`, semuanya parameter default |
| Lingkungan | PM4Py 2.7.23.12, Python 3.12.5, Windows |

### Hasil per model (Sepsis, log penuh)

| Model | Place | Transition | Waktu discovery (dtk) | Soundness | Fitness | Precision | Generalization | Simplicity |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Alpha Miner | 6 | 16 | 0,046 | Not Sound | 0,2659 | 0,4426 | 0,9132 | 0,4783 |
| Inductive Miner (noise 0,0) | 39 | 50 | 0,520 | Sound | 1,0000 | 0,2576 | 0,9025 | 0,6224 |

Waktu evaluasi (detik): Alpha: soundness 4,7; fitness 0,9; precision 2,5;
generalization 0,8; simplicity 0,0. Inductive: soundness 68,8; fitness 1,5;
precision 27,0; generalization 1,5; simplicity 0,0.

Diagnostik soundness Alpha: "Petri Net is not a workflow net". Inductive: "Petri Net is
a workflow net; every place is covered by s-components". Berkas hasil lengkap ada di
folder `hasil csv/`.

### Interpretasi singkat

- **Soundness**: Alpha tidak menghasilkan workflow net pada log Sepsis, sehingga Not
  Sound. Inductive Miner menghasilkan workflow net yang sound.
- **Fitness**: Alpha hanya mampu memutar ulang sebagian kecil perilaku log (0,27).
  Inductive dengan noise 0,0 memutar ulang seluruh log (1,00).
- **Precision**: kedua model rendah (Alpha 0,44; Inductive 0,26), artinya keduanya
  mengizinkan perilaku yang tidak muncul di log; Inductive lebih longgar karena memuat
  banyak percabangan dan pengulangan.
- **Generalization**: tinggi untuk keduanya (sekitar 0,90 sampai 0,91). Pada Alpha, nilai
  ini tidak berarti model baik karena fitness dan precision-nya rendah.
- **Simplicity**: Inductive (0,62) lebih tinggi daripada Alpha (0,48), walaupun place dan
  transition-nya lebih banyak.
- Fitness dan precision dari model yang tidak sound (Alpha) perlu dibaca hati-hati.

## Fitur Tahap 1

- **Impor log**: XES (`.xes`, `.xes.gz`) lewat PM4Py, serta CSV/TSV. Jika nama kolom
  tidak standar (atau berkas CSV), muncul dialog **pemetaan kolom** (Case ID,
  Aktivitas, Timestamp, Lifecycle, Resource) dengan tebakan otomatis.
- **Filter Builder**: tambah filter satu per satu, ditumpuk dengan AND, tiap filter bisa
  *keep* (pertahankan) atau *remove* (buang). Hasil langsung tampil.

  | Filter | Parameter |
  | --- | --- |
  | Contains | aktivitas (satu atau banyak), syarat salah satu/semua, lifecycle (opsional) |
  | Endpoint | awal atau akhir trace, aktivitas, lifecycle |
  | Occurrence | aktivitas, lifecycle, operator (`>= = <= > < !=`), jumlah |
  | Same resource | aktivitas, lifecycle, minimal kali (resource kosong diabaikan) |
  | Follows | aktivitas 1 dan 2, eventually atau directly, jeda maksimum |
  | Elapsed time | waktu minimum/maksimum antara dua aktivitas |
  | Durasi case | min/maks, satuan detik/menit/jam/hari |
  | Rentang waktu | mulai, akhir, cakupan (di dalam / beririsan / mulai di / selesai di) |
  | Varian proses | N varian teratas, minimal N case, minimal P% case, atau penutup P% case |
  | Hari / jam | awal/akhir case atau salah satu event, hari dalam seminggu, rentang jam |
  | Atribut apa saja | kolom apa pun, operator (in, contains, regex, `> >= < <=`, between, kosong, tidak kosong), level case atau event |

  Pilihan aktivitas, lifecycle, kolom, dan nilai diambil dari log yang dimuat.
- **Preset**: berkas JSON di folder `presets/`. `bpic17_bab11.json` berisi 11.7 A-E,
  11.15, 11.18, 11.22, serta slow/fast cases (Contoh 11.10). Tambahkan berkas JSON
  lain untuk soal baru, atau simpan/muat filter sendiri lewat tombol *Simpan filter...*
  / *Muat JSON...*.
- **Log aktif**: hasil filter dipakai oleh **Overview** dan **Case Explorer** (ada
  keterangan "Log hasil filter: X dari Y case"). Discovery (Tahap 2) selalu memakai log
  penuh yang diimpor.
- **Hasil per filter**: jumlah case, denominator, persentase, mean dan median cycle time,
  jumlah event, aturan tiap langkah, daftar case dengan bukti, dan event bukti per case
  (klik dua kali untuk membuka di Case Explorer).
- **Ekspor CSV** (4 berkas, `utf-8-sig`): `_ringkasan`, `_langkah`, `_case`, `_bukti`.
- **About**: versi Python, Tk, PM4Py, pandas, NumPy.

### Contoh: soal baru tanpa mengubah kode

"Berapa case yang memuat `A_Cancelled`, tidak memuat `O_Refused`, dan berakhir di
`A_Pending`?" Di Filter Builder: *Contains* `A_Cancelled` (keep), *Contains*
`O_Refused` (**remove**), *Endpoint* akhir `A_Pending` (keep). Jawabannya muncul
beserta bukti dan bisa diekspor.

## Aturan perhitungan

- **Cycle time** = timestamp event terakhir - timestamp event pertama seluruh event
  case. Filter memilih/membuang case utuh, sehingga durasi tidak berubah. Satu-satunya
  pengecualian adalah filter atribut level *event* (diberi peringatan di GUI).
- **Urutan event**: timestamp, lalu urutan baris asli jika timestamp sama.
- **Contains**: satu case dihitung sekali walau event muncul berkali-kali.
- **Endpoint**: hanya event pertama/terakhir trace yang diperiksa.
- **Occurrence**: lifecycle diperiksa tanpa membedakan huruf besar/kecil; operator `=` dan
  `<=` ikut memperhitungkan case dengan 0 kemunculan.
- **Same resource**: hanya resource terisi yang dihitung.
- **Follows**: pasangan posisi `i < j` (eventually) atau `j = i + 1` (directly).
- **Persentase** = case lolos / seluruh case pada log yang dimuat x 100% (denominator
  ditampilkan).
- Nama aktivitas dicocokkan tanpa membedakan huruf besar/kecil.

## Hasil pada BPIC17

BPIC17 memiliki 31.509 case dan 1.202.267 event. Angka berikut diuji otomatis oleh
`tests/test_bpic17_integration.py` dan cocok dengan aplikasi:

| Kode | Jumlah case | Mean cycle time (hari) |
| --- | --- | --- |
| 11.7 A / B | 31.509 | 21,90 |
| 11.7 C (successful) | 17.228 | 18,13 |
| 11.7 D (unsuccessful) | 3.720 | 16,88 |
| 11.7 E (canceled) | 4.436 | 23,51 |
| 11.15 | 13 | - |
| 11.18 | 3 | - |
| 11.22 | 902 (2,86%) | - |
