# XsCRAPERsX inventory and integration map

The XsCRAPERsX source checkpoint is `961cb85`. HIVE's pre-integration
checkpoint is `7d0d8de`. All 14 project Python scripts parsed under Python
3.12. Static inspection and the older tool guides supply the legacy status
below. This inventory does not certify live provider access.

| Scripts | Acquisition, conversion and output | Evidence and limits | HIVE route |
|---|---|---|---|
| `auto_download_docs.py`, `auto_download_docs/auto_download_docs.py` | Python, FastAPI and Twilio documentation, HTML to text, `W:\FEED THE BRAIN\DOCs`, JSON manifest with normalized-text hashes and original URLs | Byte-identical variants. Import can install packages and create the output directory. Earlier guide records limited provider testing. | Curated documentation reads the subfolder's literal `DOC_URLS`; HIVE preserves response bytes. |
| `1recursive_crawler.py`, `recursive_crawler/1recursive_crawler.py` | Breadth-first documentation crawl, HTML to text, `W:\FEED THE BRAIN\recursive_rag_docs`, terminal progress, URL-based duplicate suppression | Enhanced subfolder variant adds route bounds, retries, rate limits and normalization. Earlier guide reports 27 Python HOWTO and 91 Git pages at depth 1. Original scripts can overwrite exports and install on import. | Scoped documentation crawl uses the enhanced variant's literal seed catalog and depth. Both versions remain available separately. |
| `old_books_scraper.py`, `old_books_scraper/old_books_scraper.py` | Gutendex and Gutenberg search/download, Internet Archive search and rights metadata checks, cleaned text, JSON deduplication and CSV logs | Root writes to `RELIGION`, subfolder writes to `BOOK`. Shared configured `_logs` paths can mix their state. Earlier guide reports endpoint checks without a full standalone run. | Fixed books from the subfolder's literal Gutenberg catalog. Topic and Archive searches remain standalone. |
| `HolyScraper.py`, `holy_scraper/HolyScraper.py` | Gutendex discovery, Gutenberg text, sacred-texts.com chapters, Tanzil text, `RELIGION`, normalized hash index and timestamped stdout | Subfolder adds a per-topic candidate cap and remembers identifiers before downloading. Guide records partial Gutenberg tests and inconsistent Gutendex; live chapter and Tanzil access unverified. | Sacred Texts and Tanzil catalogs run through the native fetcher. A separate output adapter imports explicitly selected text directories. Gutendex discovery stays standalone. |
| `scrape.py`, `gallery_scraper/scrape.py` | GeePeeKay-oriented JPG link discovery and download, dated `GALLERIES` paths, console output | Top-level prompt, cross-site traversal, no request timeout and same-name overwrite risk. Existing JPG collection under `gpkscarper/ans1`; runtime not verified. | A read-only output adapter imports JPGs with collector provenance and filename indexing. The `xs-gallery-live` collector crawls one same-site gallery address through HIVE's transport. |
| `bulk-musicvideo-find.py`, `bulk_musicvideo_find/bulk-musicvideo-find.py` | Tkinter folder picker, yt-dlp YouTube top-three discovery from audio names, appends a text report, progress in GUI | Byte-identical variants. `folder_video_links.txt` exists at repository root; default writer targets `W:\FEED THE BRAIN\MUSIC_LINKS`. No durable checkpoint or duplicate suppression. | A read-only output adapter imports folder_video_links.txt from a selected directory. YouTube search stays standalone. |
| `musicvideo-find.py` | Tkinter single audio selection, yt-dlp discovery, appends `library_links.txt`, VLC plays top result | Top-level GUI and playback. Requires python-vlc plus system VLC beyond current dependency list. | A read-only output adapter imports library_links.txt from a selected directory. Playback stays standalone. |
| `setup_project.py`, `setup.bat` | Bootstrap venv, pip and Git, may stage available files automatically | `requirements.txt` lists requests, beautifulsoup4, yt-dlp. Environment setup has side effects. | Operational utilities, independent of HIVE. |

No legacy Git or GitHub repository collector or generic download manager was
found. HIVE reuses its existing folder, local Git, GitHub and HTTP intake
adapters. HIVE has its own dependency lock and does not run the legacy setup.
`rag-2.5.0.zip` contains 770 archive entries and was inventoried without
extraction. Existing collections, ZIP and media were excluded from checkpoints.
Configured `W:` output paths were read from source without touching their contents.
