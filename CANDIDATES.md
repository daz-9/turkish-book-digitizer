# Historical Turkish Scanned Book Candidates (674 Verified PDFs)

A curated, deduplicated catalog of **674 openly downloadable historical Turkish scanned PDFs** from the Internet Archive (plus 6 institutional open-access archives), compiled as OCR candidates for `turkish-book-digitizer`.

All 4 already-digitized works in [`catalog.csv`](catalog.csv) (*İmlâ Lûgati 1928*, *Tarama Dergisi Cilt 2 1934*, *Cep Kılavuzu 1935*, *Felsefe ve Gramer Terimleri 1942*) have been excluded.

- **Full machine-readable list (674 PDFs):** [`candidates.csv`](candidates.csv)
- **Filter rules:** Openly downloadable PDFs only (no `inlibrary` / borrow-only locks), deduplicated by title/year, excluding modern 1990+ born-digital textbooks and test-prep PDFs.
- **Estimated OCR volume:**
  - 138 items with explicit page counts total **64,840 pages** (avg. **470 pages/item**).
  - Estimated total across all **674 candidates**: **~317,000 pages** (~$475+ in Google Cloud Vision `DOCUMENT_TEXT_DETECTION` credits at $1.50 / 1,000 pages).

## Category Breakdown

| Category | Candidates | Known Pages (Subset) | Best Fit For |
|---|---:|---:|---|
| `1_TDK_Language_Reform` | 50 | 5,056 (9 items) | Direct drop-in for TDK lexicon/EPUB pipeline |
| `2_TDK_and_Turkish_Terminologies` | 174 | 20,384 (28 items) | Structured JSON/CSV headword extraction |
| `3_Grammar_Philology_Folklore` | 30 | 68 (1 item) | Early grammars, dialectology, *Dede Korkut*, *Orhun* |
| `4_TTK_Maarif_Halkevleri_History` | 16 | 1,264 (8 items) | Early Republic history & regional Halkevi journals |
| `5_Early_Republic_1928_1955` | 320 | 9,142 (48 items) | Clean Latin-script early Republic literature/history |
| `6_Bilingual_Ottoman_Lexicons_Pre1928` | 58 | 26,508 (40 items) | RTL/bilingual OCR (like `imla_lugati_to_epub.py`) |
| `7_Historical_Periodicals_Yearbooks` | 26 | 2,418 (4 items) | Multi-volume serials & *İl Yıllıkları* |
| **Total** | **674** | **64,840 (138 items)** | |

## Tier 1 Highlights: TDK, Dil Encümeni & Early Lexicons

| Identifier | Title | Creator | Year | Pages | Link |
|---|---|---|---:|---:|---|
| `tarama-dergisi` | *Tarama Dergisi 1934* (Cilt 1) | T.D.K. | 1934 | — | [archive.org](https://archive.org/details/tarama-dergisi) |
| `derleme-dergisi` | *Derleme Dergisi 1939–1942* | T.D.K. | 1939 | 1,590 | [archive.org](https://archive.org/details/derleme-dergisi) |
| `sozluk-1945` | *Türkçe Sözlük 1945* (1st edition) | T.D.K. | 1945 | 684 | [archive.org](https://archive.org/details/sozluk-1945) |
| `imla-kilavuzu` | *İmlâ Kılavuzu 1941* | T.D.K. | 1941 | 274 | [archive.org](https://archive.org/details/imla-kilavuzu) |
| `muhtasar-turkce-gramer` | *Muhtasar Türkçe Gramer 1928* | Dil Encümeni | 1928 | 74 | [archive.org](https://archive.org/details/muhtasar-turkce-gramer) |
| `lahikalar` | *Türkçede Kelime Teşkiline Yarayan Lahikalar* | Dil Encümeni | 1929 | 32 | [archive.org](https://archive.org/details/lahikalar) |
| `turk-dili-tetkik-cemiyeti-bulteni` | *Türk Dili Tetkik Cemiyeti Bülteni* | T.D.K. | 1933 | — | [archive.org](https://archive.org/details/turk-dili-tetkik-cemiyeti-bulteni) |
| `turk-dil-kurultaylari` | *Türk Dil Kurultayları (1933–1945)* | T.D.K. | 1933 | — | [archive.org](https://archive.org/details/turk-dil-kurultaylari) |
| `YeniTaramaSozlugu` | *Yeni Tarama Sözlüğü* | T.D.K. | — | — | [archive.org](https://archive.org/details/YeniTaramaSozlugu) |
| `tda_c_1-27_1953-1979` | *Türk Dili Araştırmaları Yıllığı Belleten Cilt 1–27 (1953–1979)* | T.D.K. | 1953 | — | [archive.org](https://archive.org/details/tda_c_1-27_1953-1979) |
| `tdd_c_1-8_s_1-96_1952-1959` | *Türk Dili Dil ve Edebiyat Dergisi Cilt 1–8 (1952–1959)* | T.D.K. | 1952 | — | [archive.org](https://archive.org/details/tdd_c_1-8_s_1-96_1952-1959) |
| `edebiyatlgati00olguuoft` | *Edebiyat Lügati* | Tahir Olgun | 1936 | 188 | [archive.org](https://archive.org/details/edebiyatlgati00olguuoft) |
| `muallimlerlemahs0001di` | *Muallimlere Mahsus Yeni Harflerle Türkçe Okuma Yazma Dersleri* | İbrahim Necmi Dilmen | 1928 | 70 | [archive.org](https://archive.org/details/muallimlerlemahs0001di) |

## Tier 2 Highlights: Monumental Ottoman & Bilingual Lexicons

| Identifier | Title | Creator | Year | Pages | Link |
|---|---|---|---:|---:|---|
| `kamusitrki00emse` | *Kamus-i Türki* | Şemseddin Sâmî | 1899 | 1,594 | [archive.org](https://archive.org/details/kamusitrki00emse) |
| `resimlikamusifra0001se` | *Resimli Kamus-i Fransevi (Fransızcadan Türkçeye)* | Şemseddin Sâmî | 1905 | 2,256 | [archive.org](https://archive.org/details/resimlikamusifra0001se) |
| `kamusifiransavid00emseuoft` | *Kamus-i Firansavi (Dictionnaire turc-français)* | Şemseddin Sâmî | 1883 | 1,234 | [archive.org](https://archive.org/details/kamusifiransavid00emseuoft) |
| `kamusirmrmcadant00pana` | *Kamus-i Rûmî (Rûmca'dan Türkçe'ye Lugât)* | I. P. Panagiotides | 1897 | 1,356 | [archive.org](https://archive.org/details/kamusirmrmcadant00pana) |
| `lugatiebzziya00ebuoft` | *Lugat-i Ebüzziya* | Ebüzziya Tevfik | 1888 | 612 | [archive.org](https://archive.org/details/lugatiebzziya00ebuoft) |
| `lexiconenglishtu00redhrich` | *A Lexicon, English and Turkish* | Sir James W. Redhouse | 1884 | 862 | [archive.org](https://archive.org/details/lexiconenglishtu00redhrich) |
| `redhousesturkis00asgoog` | *Redhouse's Turkish Dictionary (2 parts)* | Sir James W. Redhouse | 1880 | 907 | [archive.org](https://archive.org/details/redhousesturkis00asgoog) |
| `dictionnairetur00biangoog` | *Dictionnaire turc-français* | Kieffer & Bianchi | 1835 | 826 | [archive.org](https://archive.org/details/dictionnairetur00biangoog) |
| `dictionnairefran01bianuoft` | *Dictionnaire français-turc* | T. X. Bianchi | 1843 | 934 | [archive.org](https://archive.org/details/dictionnairefran01bianuoft) |
| `istansiklopedisi_201912` | *İstanbul Ansiklopedisi* | Reşat Ekrem Koçu | 1958 | — | [archive.org](https://archive.org/details/istansiklopedisi_201912) |
| `hayat-kucuk-ansiklopedi` | *Hayat Küçük Ansiklopedi* | Hayat | 1968 | 1,238 | [archive.org](https://archive.org/details/hayat-kucuk-ansiklopedi) |
| `FarscaTurkceLugatZiyaSukun` | *Farsça-Türkçe Lügat: Gencine-i Güftar (Ferheng-i Ziya)* | Ziya Şükün | — | — | [archive.org](https://archive.org/details/FarscaTurkceLugatZiyaSukun) |

## Batch Download Snippet

```bash
pip install internetarchive

python -c "
import csv, subprocess
with open('candidates.csv', encoding='utf-8') as f:
    for r in csv.DictReader(f):
        if r['category'] == '1_TDK_Language_Reform':
            subprocess.run(['ia', 'download', r['identifier'], '--glob=*.pdf', '--destdir=downloads/tdk'])
"
```

## Additional Institutional Digital Archives

- **TBMM Kütüphanesi Açık Erişim** (`https://acikerisim.tbmm.gov.tr`) — Direct-download PDFs of early Republic laws, proceedings, *Eski Harfli Türkçe (EHT)* rare books, and historical dictionaries.
- **SALT Research** (`https://archives.saltresearch.org`) — 2M+ digitized pages covering late Ottoman & early Republic periodicals, monographs, and archives.
- **TDK E-Kütüphane** (`https://ekitap.tdk.gov.tr`) — Facsimile PDFs of classical Turkic dictionaries and historical TDK publications.
- **HathiTrust Digital Library (Full View Only)** (`https://www.hathitrust.org`) — Filter by `Language: Turkish` + `Full View Only` for public-domain 19th/early-20th-century lexicons and grammars.
- **Gallica (BnF)** (`https://gallica.bnf.fr`) — Public-domain French-Ottoman/Turkish dictionaries and early prints with direct PDF export.
- **İSAM Kütüphanesi** (`https://isam.org.tr`) — Digitized Ottoman *Salnameler* and historical periodicals.
