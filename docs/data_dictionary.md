# Kamus Data

## Sumber dataset

| Item | Keterangan |
|---|---|
| Nama | AI4I 2020 Predictive Maintenance Dataset |
| Sumber | UCI Machine Learning Repository - https://archive.ics.uci.edu/dataset/601/ai4i |
| DOI | 10.24432/C5HS5C |
| Lisensi | Creative Commons Attribution 4.0 (CC BY 4.0) |
| Tanggal unduh | **ISI** |
| Unit observasi | Satu observasi kondisi operasi mesin (satu baris = satu UDI) |
| Ukuran | 10.000 baris x 14 kolom |
| Sifat | Data **sintetis**; tidak memiliki timestamp pengukuran |

> Catatan: berkas `data/source/ai4i2020.csv` pada proyek ini memakai pemisah `;`, BOM UTF-8, dan angka desimal
> yang rusak (mis. `298.01.00` untuk 298.1). Pipeline mendeteksi dan memperbaikinya secara otomatis pada tahap
> validasi, dan jumlah nilai yang diperbaiki dicatat di `reports/data_quality_report.json` (`repairs`).

## Kolom data mentah

| Kolom mentah | Nama pipeline | Tipe | Satuan | Deskripsi |
|---|---|---|---|---|
| UDI | udi | int | - | ID unik observasi (primary key) |
| Product ID | product_id | string | - | Kode kualitas + nomor seri |
| Type | type | string (L/M/H) | - | Kualitas produk: Low 50%, Medium 30%, High 20% |
| Air temperature [K] | air_temperature | float | K | Temperatur udara sekitar |
| Process temperature [K] | process_temperature | float | K | Temperatur proses |
| Rotational speed [rpm] | rotational_speed | int | rpm | Kecepatan putar |
| Torque [Nm] | torque | float | Nm | Torsi |
| Tool wear [min] | tool_wear | int | menit | Lama pemakaian/keausan alat |
| Machine failure | machine_failure | int (0/1) | - | **Target**: 1 jika salah satu mode kegagalan terjadi |
| TWF, HDF, PWF, OSF, RNF | twf, hdf, pwf, osf, rnf | int (0/1) | - | Mode kegagalan (analisis pendukung, **bukan fitur**) |

## Kolom hasil transformasi (`data/processed/machine_observations_clean.parquet`)

| Kolom | Deskripsi |
|---|---|
| type_encoded | Ordinal tipe produk (L=0, M=1, H=2) |
| temp_diff | process_temperature - air_temperature (K) |
| power_w | torque x rpm x 2pi / 60 (watt) |
| temperature_category | Low/Medium/High dari process_temperature (tertil) |
| speed_category | Low/Medium/High dari rotational_speed (tertil) |
| torque_category | Low/Medium/High dari torque (tertil) |
| wear_category | Low/Medium/High dari tool_wear (tertil) |
| ingestion_timestamp, source_file | Metadata lineage dari tahap ingestion |

Batas kategori tersimpan di `reports/category_thresholds.json`.

## Kontrak data (validasi)

| Kolom | Aturan |
|---|---|
| udi | Integer, unik |
| product_id | Tidak kosong |
| type | L, M, atau H |
| air_temperature, process_temperature, torque | Numerik, > 0, dalam rentang kewajaran |
| rotational_speed | Integer > 0 |
| tool_wear | Integer >= 0 |
| machine_failure, twf, hdf, pwf, osf, rnf | 0 atau 1 |

Rentang kewajaran: `src/config.py` (`RANGES`). Batas penolakan: `MAX_REJECT_RATIO = 5%`.
Ketidakkonsistenan `machine_failure` vs mode kegagalan **dicatat** (profiling), tidak ditolak.

## Fitur model

`type`, `air_temperature`, `process_temperature`, `rotational_speed`, `torque`, `tool_wear`.
TWF/HDF/PWF/OSF/RNF, UDI, dan Product ID **tidak** dipakai (target leakage / identitas).
