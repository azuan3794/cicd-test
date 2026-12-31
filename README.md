# semak-cicd-test

Skill untuk Claude: semak sama ada sesebuah repo ada CI/CD pipeline dan test, ikut lima lapisan.

| Lapisan | Soalan yang dijawab |
|---|---|
| CI/CD pipeline | Ada pipeline yang jalankan test pada setiap push/PR? |
| Unit test | Fungsi individu diuji? |
| Integration test | Beberapa unit diuji bersama? |
| End-to-end test | Aliran penuh dari UI ke database diuji? |
| Performance test | Ada had prestasi yang menggagalkan build? |

Claude akan imbas repo, sahkan dapatan, kemudian beri jadual status, jurang paling berisiko dan langkah seterusnya.

Skill ni turut menyemak lima lubang keselamatan: database terbuka, storan fail awam, login boleh dilangkau, kunci rahsia terdedah dan tiada had kadar.

## Pasang (Claude Code)

```
/plugin marketplace add azuan3794/cicd-test
/plugin install semak-cicd-test@semak-cicd-test
```

Kemudian tanya: "semak repo ni ada CI/CD dan test tak".

## Guna pengimbas sahaja

Tak perlukan Claude, cuma Python 3:

```bash
python3 skills/semak-cicd-test/scripts/semak.py /path/ke/repo
python3 skills/semak-cicd-test/scripts/semak.py /path/ke/repo --json
```

```bash
python3 skills/semak-cicd-test/scripts/keselamatan.py /path/ke/repo --sejarah
```

Untuk menggagalkan CI bila ada kunci terdedah atau dapatan pasti lain, tambah `--strict`:

```bash
python3 skills/semak-cicd-test/scripts/keselamatan.py . --sejarah --strict
```

Pengimbas baca fail sahaja. Dapatannya heuristik (nama fail dan kata kunci), jadi buka bukti yang disenaraikan untuk sahkan.

## Uji skill ni sendiri

```bash
python3 -m unittest discover -s tests   # ujian unit
python3 tests/simulate.py               # simulator
```

Simulator membina 87 repo tiruan dengan jawapan yang diketahui (Next.js, Django, Rails, Go, Rust, Java, PHP, Firebase, Supabase dan lain-lain, termasuk perangkap salah kesan), menjalankan kedua-dua pengimbas, dan menyenaraikan setiap tempat ia tersilap dalam `sim-report/report.md`. CI menjalankannya pada setiap push.
