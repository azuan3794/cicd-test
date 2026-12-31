---
name: semak-cicd-test
description: Semak sama ada sesebuah repo ada CI/CD pipeline dan test (unit, integration, end-to-end, performance), kemudian laporkan jurang dan langkah seterusnya. Turut menyemak lima lubang keselamatan (database terbuka, storan awam, login boleh dilangkau, kunci rahsia terdedah, tiada had kadar). Guna bila user tanya "app aku selamat tak", "repo aku ada CI/CD tak", "ada test tak", "semak test coverage", "repo ni production-ready tak", atau minta audit kualiti/kesediaan release sesebuah codebase.
---

# Semak CI/CD dan test

Prinsip di sebalik skill ni: menulis kod dengan AI itu laju, tapi kod tu cuma jadi
software engineering bila ada sistem yang menjamin ia selamat di-release. Sistem tu
ialah test automatik yang dijalankan oleh CI/CD pada setiap perubahan. Skill ni
mengukur sejauh mana sesebuah repo dah ada sistem tu, ikut lima lapisan:

1. **CI/CD pipeline** – jalan sendiri pada setiap push/PR, dan betul-betul jalankan test.
2. **Unit test** – uji satu fungsi: satu input, satu output.
3. **Integration test** – beberapa unit dirantai sekali.
4. **End-to-end test** – satu input di hujung (cth. klik butang), merentasi UI → API → logik → database.
5. **Performance test** – ada had masa/saiz yang menggagalkan build bila dilanggar.

## Langkah

### 1. Jalankan pengimbas

```bash
python3 <folder skill ni>/scripts/semak.py <path repo>
```

Tanpa path, ia imbas folder semasa. Tambah `--json` kalau nak output berstruktur.
Skrip ni baca fail sahaja; ia tak ubah apa-apa dan tak jalankan kod repo.

### 2. Sahkan dapatan, jangan percaya bulat-bulat

Pengimbas guna corak nama fail dan kata kunci, jadi ia boleh tersilap dua arah.
Buka bukti yang ia senaraikan dan semak:

- **CI yang tak jalankan test.** Workflow wujud tapi cuma lint/deploy bukan pipeline test. Baca fail workflow tu.
- **Test dengan nama luar biasa.** Skrip macam `simulate.js` atau `check.sh` mungkin sebenarnya E2E test. Cari skrip dalam `package.json`, `Makefile` dan README.
- **Test yang tak boleh gagal.** Test cuma berguna dalam CI kalau ia keluar dengan kod bukan sifar bila gagal. Semak `process.exit`, `sys.exit` atau assertion.
- **Deploy tanpa pagar.** `netlify.toml`, `vercel.json` dan seumpamanya auto-deploy pada push. Kalau tiada branch protection, CI merah pun tetap sampai ke production.

Kalau `gh` ada dan repo di GitHub, semak juga keadaan sebenar:

```bash
gh api repos/<owner>/<repo>/actions/workflows --jq '.total_count'
gh api "repos/<owner>/<repo>/actions/runs?per_page=5" --jq '.workflow_runs[] | "\(.name) \(.conclusion)"'
```

Workflow dalam fail tapi tak pernah jalan, atau sentiasa merah, bukan CI yang berfungsi.

### 3. Jalankan test kalau selamat

Kalau test boleh dijalankan tempatan tanpa rahsia atau servis luar, jalankan sekali dan
laporkan lulus/gagal dengan bilangan. Kalau tak dijalankan, cakap terus terang yang
status lulus belum disahkan.

### 4. Laporkan

Mulakan dengan satu ayat keputusan (cth. "Test ada separuh, CI/CD tak ada"), kemudian
jadual lima lapisan:

| Lapisan | Status | Bukti |
|---|---|---|
| CI/CD pipeline | Ada / Separa / Tak ada | fail atau sebab |
| Unit test | … | … |
| Integration test | … | … |
| End-to-end test | … | … |
| Performance test | … | … |

Guna "Separa" bila sesuatu wujud tapi tak lengkap, contohnya CI yang tak jalankan test,
CI yang cuma jalan secara manual atau berjadual, CI yang belum sampai ke branch utama,
atau test yang cuma jalan secara manual.

Selepas jadual: apa yang dah bagus, jurang paling berisiko, dan langkah seterusnya ikut
keutamaan. Urutan lalai keutamaan:

1. Pasang CI yang jalankan test sedia ada pada setiap push dan PR.
2. Pagar deploy: branch protection yang wajibkan CI lulus.
3. Unit test untuk logik tulen (kiraan, validasi, parsing).
4. E2E untuk aliran yang melibatkan duit, data pengguna atau borang.
5. Had prestasi yang menggagalkan build.

Tawarkan untuk buat langkah pertama, tapi jangan ubah repo sebelum user setuju.

## Semakan keselamatan (sebelum ship)

Test yang lulus tak bermaksud app selamat. Jalankan juga:

```bash
python3 <folder skill ni>/scripts/keselamatan.py <path repo> --sejarah
```

`--sejarah` turut mengimbas sejarah git: kunci yang dah dibuang dari fail masih boleh dibaca di situ.
`--strict` keluar dengan kod 1 bila ada dapatan pasti, untuk dipasang dalam CI. `--json` untuk output berstruktur.
Pengimbas hanya mencetak fail dan baris, tak pernah nilai kunci.

Baca statusnya begini:

- **Perlu semak** – ada bukti. Buka fail tu dan sahkan sebelum melapor.
- **Semak manual** – pengimbas nampak app guna benda ni tapi tak boleh menilainya dari repo.
- **Tiada tanda** – tiada bukti dijumpai. Ini bukan bukti selamat.

Kemudian sahkan kelima-limanya sendiri, termasuk yang "Tiada tanda":

1. **Database terbuka.** Row-level security (RLS) hidup pada setiap jadual, dan polisi hadkan baris kepada pemiliknya. RLS hanya berkaitan bila database boleh diakses terus dari klien (Supabase, PostgREST); untuk SQLite atau MySQL di belakang server sendiri, yang penting ialah semakan di server (lubang 3). `using (true)` pada data peribadi sama seperti tiada RLS. Untuk Firebase, tiada `allow ...: if true` pada data pengguna.
2. **Storan fail awam.** Bucket fail pengguna mesti private; beri pautan bertandatangan yang tamat tempoh.
3. **Login boleh dilangkau.** Semakan di browser sahaja boleh dipintas. Buka setiap endpoint atau server function dan pastikan sesi serta pemilikan data disemak di server pada setiap request. Bila pengimbas kata ada "auth global", buka fail tu dan pastikan middleware itu benar-benar dipasang sebelum semua route yang perlu dilindungi. Pengimbas cuma cari kata kunci auth: endpoint yang ada kata kunci tu masih boleh salah, dan endpoint yang tiada mungkin dilindungi middleware atau memang awam (webhook, health check).
4. **Kunci rahsia terdedah.** Apa-apa dalam front end boleh disalin. Rahsia hanya di server. Kalau kunci pernah masuk repo atau sejarah git, **tukar (rotate) kunci tu**; buang dari kod tak cukup. "Mungkin rahsia" dan kunci dalam folder test selalunya data contoh, tapi tengok dulu.
5. **Tiada had kadar.** Hadkan request setiap pengguna (dan IP) pada endpoint mahal seperti AI, serta tetapkan had perbelanjaan di akaun penyedia.

RLS, bucket dan had perbelanjaan selalunya ditetapkan di dashboard, bukan dalam repo. Kalau tak boleh disahkan dari repo, cakap begitu dan minta user semak. Kalau app tak ada database, login atau upload, tandakan "Tak berkaitan". Jangan sekali-kali cetak nilai rahsia; sebut fail dan baris sahaja. Jangan uji endpoint production tanpa kebenaran user.

Laporkan sebagai jadual kedua selepas jadual lima lapisan test, dengan lajur Lubang, Status dan Bukti.

## Nota

- Repo tanpa kod aplikasi (dokumen, nota, config sahaja) tak perlukan lima lapisan ni; cakap begitu daripada melaporkan semuanya "tak ada".
- "Setiap baris dilindungi test" ialah sasaran, bukan syarat lulus. Nilai ikut risiko: logik bayaran tanpa test lebih serius daripada halaman statik tanpa test.
