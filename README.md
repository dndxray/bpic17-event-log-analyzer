# Process Mining Event Log Analyzer (Tahap 1 + Tahap 2)

Aplikasi desktop (Python, Tkinter, PM4Py) untuk menganalisis event log.
**Tahap 1** adalah analisis event log yang *dinamis*: pengguna memuat log,
menyusun pertanyaannya sendiri dari filter yang bisa ditumpuk, lalu melihat
jumlah case, cycle time, bukti event, dan mengekspor hasilnya. Soal-soal Bab 11
(11.7 A-E, 11.15, 11.18, 11.22) hanyalah **preset** di atas mesin yang sama,
sehingga soal baru bisa dijawab tanpa mengubah kode. **Tahap 2** (menu
Discovery) tidak berubah.

## Fitur Tahap 1

- **Impor log**: XES (`.xes`, `.xes.gz`) lewat PM4Py, serta CSV/TSV. Jika nama
  kolom tidak standar (atau berkas CSV), muncul dialog **pemetaan kolom**
  (Case ID, Aktivitas, Timestamp, Lifecycle, Resource) dengan tebakan otomatis.
- **Filter Builder** (menu *Filter Builder*): tambah filter satu per satu,
  ditumpuk dengan AND, tiap filter bisa *keep* atau *remove*.

  | Filter | Parameter |
  | --- | --- |
  | Contains | aktivitas, lifecycle (opsional) |
  | Endpoint | awal/akhir trace, aktivitas, lifecycle |
  | Occurrence | aktivitas, lifecycle, operator (`>= = <= > <`), jumlah |
  | Same resource | aktivitas, lifecycle, minimal kali (resource kosong diabaikan) |
  | Follows | aktivitas 1 dan 2, eventually atau directly, jeda maksimum |
  | Durasi case | min/maks, satuan detik/menit/jam/hari |
  | Rentang waktu | mulai, akhir, cakupan (di dalam / beririsan / mulai di / selesai di) |
  | Nilai atribut | kolom apa pun, nilai, level case atau event |

  Pilihan aktivitas, lifecycle, kolom, dan nilai diambil dari log yang
  dimuat. Tidak ada nama aktivitas yang ditanam di kode.
- **Preset**: berkas JSON di folder `presets/`. `bpic17_bab11.json` berisi
  11.7 A-E, 11.15, 11.18 (dua langkah: 11.15 lalu same resource), 11.22, dan
  slow/fast cases (Contoh 11.10). Tambahkan berkas JSON lain untuk soal baru,
  atau simpan/muat filter sendiri lewat tombol *Simpan filter...* / *Muat JSON...*.
- **Log aktif**: hasil filter dipakai oleh **Overview** dan **Case Explorer**
  (ada keterangan "Log hasil filter: X dari Y case"). Discovery (Tahap 2)
  tetap memakai log penuh.
- **Hasil per filter**: jumlah case, denominator, persentase, mean dan median
  cycle time, jumlah event, aturan tiap langkah, daftar case dengan bukti, dan
  event bukti per case (klik dua kali untuk membuka di Case Explorer).
- **Ekspor CSV** (4 berkas, `utf-8-sig`): `_ringkasan`, `_langkah`, `_case`,
  `_bukti`.
- **Hitung ulang / Reset**, dan **About** (versi Python, Tk, PM4Py, pandas, NumPy).

### Contoh: soal baru tanpa mengubah kode

"Berapa case yang memuat `A_Cancelled`, tidak memuat `O_Refused`, dan berakhir
di `A_Pending`?" Di Filter Builder: *Contains* `A_Cancelled` (keep), *Contains*
`O_Refused` (**remove**), *Endpoint* akhir `A_Pending` (keep). Jawabannya
muncul beserta bukti dan bisa diekspor.

## Aturan Perhitungan

- **Cycle time** = timestamp event terakhir - timestamp event pertama seluruh
  event case. Filter memilih/membuang case utuh, sehingga durasi tidak berubah.
  Satu-satunya pengecualian adalah filter atribut level *event* (diberi
  peringatan di GUI).
- **Urutan event**: timestamp, lalu urutan baris asli jika timestamp sama.
- **Contains**: satu case dihitung sekali walau event muncul berkali-kali.
- **Endpoint**: hanya event pertama/terakhir trace yang diperiksa.
- **Occurrence**: lifecycle diperiksa tanpa membedakan huruf besar/kecil;
  operator `=` dan `<=` ikut memperhitungkan case dengan 0 kemunculan.
- **Same resource**: hanya resource terisi yang dihitung.
- **Follows**: pasangan posisi `i < j` (eventually) atau `j = i + 1` (directly).
- **Persentase** = case lolos / seluruh case pada log yang dimuat x 100%
  (denominator ditampilkan).
- Nama aktivitas dicocokkan tanpa membedakan huruf besar/kecil.

## Hasil pada BPIC17 (31.509 case, 1.202.267 event)

Dihitung ulang secara independen dan cocok dengan aplikasi:

| Kode | Jumlah case | Mean cycle time (hari) |
| --- | --- | --- |
| 11.7 A / B | 31.509 | 21,90 |
| 11.7 C (successful) | 17.228 | 18,13 |
| 11.7 D (unsuccessful) | 3.720 | 16,88 |
| 11.7 E (canceled) | 4.436 | 23,51 |
| 11.15 | 13 | - |
| 11.18 | 3 | - |
| 11.22 | 902 (2,86%) | - |

## Tahap 2: Process Discovery dan Kualitas Model (Sepsis, Exercise 11.10)

Menu **Discovery** dikembangkan untuk Tahap 2. Semua nilai dihitung dari log
yang dimuat lewat GUI (tidak ada nilai, nama berkas, atau nama aktivitas yang
ditanam), jadi dapat dipakai pada log XES lain.

| Kode | Fitur | Lokasi |
| --- | --- | --- |
| F08 | Impor XES, ringkasan (case, event, aktivitas, atribut, pemetaan case/activity/timestamp), pesan error berkas tidak valid | `import_panel.py`, `validation.py`, `log_summary.py` |
| F09 | Alpha Miner (default) dan Inductive Miner (`noise_threshold=0.0`); menghasilkan Petri net + initial/final marking | `discovery.py` |
| F10 | Visualisasi Petri net, zoom (scroll), Fit, 100%, ekspor PNG dan SVG | `discovery_panel.py` |
| F11 | Soundness lewat `pm4py.check_soundness` (Sound / Not Sound / N/A + alasan) | `quality.py` |
| F12 | Fitness, precision, generalization, simplicity lewat fungsi bawaan PM4Py (parameter default) | `quality.py` |

Fungsi PM4Py yang dipanggil: `check_soundness`, `fitness_token_based_replay`
(nilai `log_fitness`), `precision_token_based_replay`, `generalization_tbr`,
`simplicity_petri_net`. Jika suatu fungsi gagal atau menghasilkan NaN, GUI
menampilkan **N/A** beserta penyebabnya (bukan 0). Hasil `check_soundness`
berupa tuple `(bool, diagnostik)`; yang dibaca adalah elemen pertama.

Protokol: kedua algoritma memakai log yang sama dengan urutan event yang sama
(`prepare_log`: urut per case lalu timestamp, stabil). Waktu discovery hanya
mengukur pemanggilan miner (tidak termasuk impor dan render); untuk Inductive Miner,
waktu itu sudah termasuk konversi process tree ke Petri net. Satu model
diproses pada satu waktu; jika gagal, hasil lama dikosongkan.

Langkah demo:

1. Pilih file Sepsis (`.xes` atau `.xes.gz`) -> lihat ringkasan log.
2. Menu Discovery -> algoritma `alpha` -> Jalankan Discovery.
3. Catat hasil dengan **Catat hasil ke CSV...** (baris ditambahkan; header
   berisi versi PM4Py, jumlah case/event, parameter, waktu discovery, soundness,
   dan empat metrik). Ulangi dengan `inductive` (noise 0.0) ke berkas CSV yang sama.

Soundness memakai `pm4py.check_soundness` (Woflan) di proses terpisah dengan batas
waktu yang dapat diatur di GUI (bawaan 600 detik); jika lewat batas, hasilnya N/A
beserta alasannya. Selama pemeriksaan, penggabungan node pada graf coverability
dilakukan di tempat (`copy=False`) agar tidak menyalin seluruh graf tiap
penggabungan; hasilnya identik dengan perilaku bawaan (diuji pada model
Alpha/Inductive/Heuristics) tetapi jauh lebih cepat.

Catatan: gambar Petri net dibuat PM4Py lewat **Graphviz**; pasang program
Graphviz (perintah `dot` harus ada di PATH). Evaluasi pada seluruh Sepsis log
bisa memakan waktu beberapa menit untuk Alpha Miner; GUI tetap responsif karena
berjalan di background thread.

### Konfigurasi eksperimen Sepsis

| Butir | Nilai |
| --- | --- |
| Dataset | Sepsis Cases - Event Log (4TU.ResearchData, Exercise 11.10), berkas `Sepsis Cases - Event Log.xes.gz` |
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

Waktu evaluasi (detik): Alpha: soundness 4,7; fitness 0,9; precision 2,5; generalization 0,8; simplicity 0,0.
Inductive: soundness 68,8; fitness 1,5; precision 27,0; generalization 1,5; simplicity 0,0.
Diagnostik soundness Alpha: "Petri Net is not a workflow net". Inductive: "Petri Net is a workflow net;
every place is covered by s-components". Berkas hasil lengkap: folder `hasil csv/`.

Interpretasi singkat:

- **Soundness**: Alpha tidak menghasilkan workflow net pada log Sepsis, sehingga Not Sound. Inductive Miner
  menghasilkan workflow net yang sound.
- **Fitness**: Alpha hanya mampu memutar ulang sebagian kecil perilaku log (0,27). Inductive dengan
  noise 0,0 memutar ulang seluruh log (1,00).
- **Precision**: kedua model rendah (Alpha 0,44; Inductive 0,26), artinya keduanya mengizinkan perilaku yang
  tidak muncul di log; Inductive lebih longgar karena memuat banyak percabangan dan pengulangan.
- **Generalization**: tinggi untuk keduanya (sekitar 0,90 sampai 0,91). Pada Alpha, nilai ini tidak berarti
  model baik karena fitness dan precision-nya rendah.
- **Simplicity**: Inductive (0,62) lebih tinggi daripada Alpha (0,48), walaupun place dan transition-nya
  lebih banyak.
- Fitness dan precision dari model yang tidak sound (Alpha) perlu dibaca hati-hati.

### Catatan: percepatan soundness (`fast_mct.py`)

Soundness tetap dihitung dengan memanggil `pm4py.check_soundness` (Woflan). Selama pemanggilan itu,
`quality.py` sementara mengganti fungsi pembangun minimal coverability tree dengan `fast_mct.py`:
logikanya sama dengan PM4Py, tetapi pencarian marking memakai hash/bitmap dan bukan pemindaian linear.
Penggantian dipulihkan setelah pemeriksaan. Kesamaan hasil diuji di `tests/test_fast_mct.py`
(80 net acak: node, marking, dan edge identik) dan `tests/test_quality.py`
(status soundness sama dengan pemanggilan PM4Py biasa).

## Struktur Folder

```
├── main.py                       # jendela utama, sidebar, log aktif
├── README.md  requirements.txt  pytest.ini
├── presets/bpic17_bab11.json     # preset soal (data, bisa ditambah)
├── src/
│   ├── filters.py                # mesin filter generik (8 jenis, keep/remove, ditumpuk)
│   ├── results.py                # ringkasan, tabel case, bukti, ekspor CSV
│   ├── presets.py                # baca/simpan preset dan filter JSON
│   ├── mapping.py                # pemetaan kolom + pembaca CSV
│   ├── filter_builder_panel.py   # GUI Filter Builder
│   ├── import_panel.py           # impor log + dialog pemetaan kolom
│   ├── loader.py  validation.py  columns.py  worker.py  theme.py  about.py
│   ├── overview.py  overview_panel.py
│   ├── case_explorer.py  case_explorer_panel.py
│   ├── synthetic_log.py          # builder log sintetis untuk test
│   └── (Tahap 2) discovery.py  discovery_panel.py  quality.py  fast_mct.py
│       log_summary.py  results_export.py
└── tests/                        # test_filters, test_presets, test_mapping, ...
```

## Prasyarat

- Python 3.11 atau lebih baru (proyek diuji dengan Python 3.12.5 di Windows).
- Tkinter (biasanya sudah termasuk Python; di Linux perlu paket sistem).
- Event log dalam format `.xes`, `.xes.gz`, atau `.csv` (contoh: BPIC17). Dataset tidak disertakan
  di repository karena ukurannya besar.

Di Debian/Ubuntu, Tkinter dapat dipasang dengan:

```bash
sudo apt install python3-tk
```

## Instalasi

```bash
git clone <url-repository>
cd bpic17-event-log-analyzer

python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install --upgrade pip
pip install -r requirements.txt
```

## Menjalankan Aplikasi

```bash
python3 main.py
```

Jalankan dari folder root proyek (folder yang sama dengan `main.py`).

Alur pemakaian:

1. **Impor**: klik `Pilih file log`. Untuk CSV atau kolom non-standar, petakan kolom.
2. **Overview**: lihat total case/event, rentang waktu, dan frekuensi aktivitas.
3. **Filter Builder**: pilih preset (mis. 11.22) atau rakit filter sendiri. Klik
   case untuk melihat event bukti; klik dua kali untuk membuka di Case Explorer.
4. **Case Explorer** dan **Overview** otomatis memakai log hasil filter.
5. **Ekspor CSV** dari Filter Builder.

Tombol **Hitung ulang** memproses ulang log yang sedang aktif. Tombol **Reset**
mengosongkan hasil dan kembali ke kondisi awal.

## Testing

```bash
pytest
```

Konfigurasi `pytest.ini` menambahkan `src` ke `pythonpath`, sehingga test dapat
diimpor langsung. Test integrasi BPIC17 (`test_bpic17_integration.py`) dilewati otomatis jika
`data/BPI_Challenge_2017.xes.gz` tidak tersedia.

## Troubleshooting

- **`ModuleNotFoundError: No module named 'tkinter'`** – pasang paket Tkinter
  sistem (lihat bagian Prasyarat).
- **File XES gagal dibaca** – pastikan ekstensi `.xes` atau `.xes.gz` dan file
  tidak rusak.
- **Hasil lama masih muncul setelah mengganti file** – klik `Reset` lalu impor
  ulang, atau gunakan `Hitung ulang` untuk memproses ulang log aktif.
- **Impor terasa lambat pertama kali** – PM4Py membaca seluruh XES; impor
  berikutnya memakai cache `.pkl`.