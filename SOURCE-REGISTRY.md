# Source registry

| Source kind | Configuration |
|---|---|
| `folder` | Absolute directory with optional recurring schedule. |
| `git` | Standard local Git checkout with a real `.git` directory. Reads HEAD. |
| `github` | Public github.com owner/repository URL. Downloads the default-branch ZIP. |
| `website` | Single public HTTP(S) document on a standard port. |
| `xs-docs` | Documentation catalog key, exact URL or `all`. |
| `xs-crawl` | Catalog seed URL or `all`. Bounded depth, origin and path. |
| `xs-books` | Fixed Gutenberg key, exact URL or `all`. |

Additional registry entries include the Sacred Texts and Tanzil catalogs and read-only output adapters for religious text files, gallery JPG images and single or bulk music report files. The [inventory](SCRAPER-INVENTORY.md) maps all existing copies
and explains where to find their outputs.
